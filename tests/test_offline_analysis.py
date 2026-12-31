import hashlib
from contextlib import redirect_stderr
from io import StringIO
import json
import os
from socket import timeout as SocketTimeout
import struct
import tempfile
import unittest
from unittest import mock
from pathlib import Path

from scripts.analyze_offline import (
    MAX_RESPONSE_BYTES, StructuredOutputError, analyze, collect_evidence, main,
    read_text, report_markdown, request_json,
)
from scripts.sample_info import inspect_sample, write_report


def analysis_reply(summary, *, inferences=(), checks=()):
    result = {
        "summary": {"text": summary, "evidence_refs": ["P1.text"]},
        "inferences": list(inferences),
        "checks": list(checks),
    }
    return {"choices": [{"message": {"content": json.dumps(result)}, "finish_reason": "stop"}]}


class OfflineEvidenceTests(unittest.TestCase):
    def test_vram_shortage_reports_the_server_threshold_without_retrying(self):
        message = ("the GPU is in use by another program: 1853 MiB of VRAM free, the model needs "
                   "4200 (min_free_vram_mib) - it stays unloaded until that is free")
        with mock.patch("scripts.analyze_offline.HTTPConnection") as http:
            response = http.return_value.getresponse.return_value
            response.status = 503
            response.read.return_value = json.dumps({"error": {"message": message}}).encode()
            with self.assertRaisesRegex(RuntimeError, r"HTTP 503.*显存.*1853 MiB.*4200 MiB.*2347 MiB"):
                analyze({})
            http.assert_called_once()
            http.return_value.close.assert_called_once()

    def test_other_service_errors_do_not_assume_a_vram_shortage_or_echo_the_body(self):
        detail = "5000 MiB of VRAM free, the model needs 4200 (min_free_vram_mib)"
        for status, data in (
            (503, b"not json"), (503, b'{"error":{"message":[]}}'),
            (503, b'{"error":{"message":"private detail"}}'),
            (503, json.dumps({"error": {"message": detail}}).encode()),
            (503, json.dumps({"error": {"message": detail.replace("5000", "5000.5")}}).encode()),
            (503, b'{"error":{"message":"first","message":"1 MiB of VRAM free, the model needs 2 (min_free_vram_mib)"}}'),
            (500, json.dumps({"error": {"message": detail.replace("5000", "0")}}).encode()),
        ):
            with self.subTest(data=data), mock.patch("scripts.analyze_offline.HTTPConnection") as http:
                response = http.return_value.getresponse.return_value
                response.status = status
                response.read.return_value = data
                with self.assertRaisesRegex(RuntimeError, f"HTTP {status}") as failure:
                    request_json({})
                self.assertNotIn("显存", str(failure.exception))
                self.assertNotIn("private detail", str(failure.exception))

    def test_structured_output_failure_retries_once_and_validates(self):
        records = {"P1": {"name": "题面", "text": "核对两条记录。"}}
        diagnostic = {}
        expected = {"summary": {"text": "对照", "evidence_refs": ["P1.text"]}, "inferences": [], "checks": []}
        reply = {"choices": [{"message": {"content": json.dumps(expected)}, "finish_reason": "stop"}]}
        with mock.patch("scripts.analyze_offline.HTTPConnection") as http:
            failure, success = mock.Mock(status=502), mock.Mock(status=200)
            failure.read.return_value = b'{"error":{"code":"structured_output_failed"}}'
            success.read.return_value = json.dumps(reply).encode()
            http.return_value.getresponse.side_effect = [failure, success]
            self.assertEqual(analyze(records, diagnostic), expected)
            self.assertTrue(diagnostic["retried"])
            first, second = http.return_value.request.call_args_list
            self.assertIn("response_format", json.loads(first.args[2]))
            self.assertNotIn("response_format", json.loads(second.args[2]))
            for connection in http.call_args_list:
                self.assertEqual(connection.args, ("127.0.0.1", 8080))
        reply["choices"][0]["message"]["content"] = '{"summary":"缺少其他字段"}'
        with mock.patch("scripts.analyze_offline.request_json", side_effect=[StructuredOutputError(), reply]) as req:
            with self.assertRaisesRegex(RuntimeError, "结构化分析"):
                analyze(records)
            self.assertEqual(req.call_count, 2)

    def test_oversize_and_unrelated_server_errors_do_not_retry(self):
        for status, data in ((200, b"X" * (MAX_RESPONSE_BYTES + 1)), (502, b"gateway failed"), (302, b"")):
            with self.subTest(status=status), mock.patch("scripts.analyze_offline.HTTPConnection") as http:
                response = http.return_value.getresponse.return_value
                response.status = status
                response.read.return_value = data
                with self.assertRaises(RuntimeError):
                    analyze({})
                http.assert_called_once()
                response.read.assert_called_once_with(MAX_RESPONSE_BYTES + 1)
                http.return_value.close.assert_called_once()

    def test_duplicate_model_fields_are_rejected(self):
        reply = {"choices": [{"finish_reason": "stop", "message": {
            "content": '{"summary":"第一项","summary":"第二项","inferences":[],"checks":[]}',
        }}]}
        with mock.patch("scripts.analyze_offline.request_json", return_value=reply):
            with self.assertRaisesRegex(RuntimeError, "结构化分析"):
                analyze({})

    def test_model_summary_cannot_become_a_markdown_block(self):
        for raw, escaped in (("---", r"\---"), ("- item", r"\- item"), ("- - -", r"\- - -"),
                             ("1. item", r"1\. item"), ("===", r"\===")):
            with self.subTest(raw=raw):
                report = report_markdown({}, {"summary": {"text": raw, "evidence_refs": ["P1.text"]}, "inferences": [], "checks": []})
                self.assertIn("\n\n" + escaped + "（证据：`P1.text`）\n\n", report)

    def test_model_cannot_cite_unknown_records_or_fields(self):
        records = {"P1": {"name": "problem.txt", "text": "读取附件。"}, "A1": {"name": "a.bin", "signature": None}}
        for ref in ("A2.name", "A1.sha256", "A1.signature"):
            check = {"text": "核对附件", "evidence_refs": [ref]}
            with self.subTest(ref=ref), mock.patch(
                "scripts.analyze_offline.request_json", return_value=analysis_reply("初读", checks=[check])
            ), self.assertRaisesRegex(RuntimeError, "不存在或无值"):
                analyze(records)

    def test_cli_keeps_evidence_and_partial_report_when_model_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            problem = root / "problem.txt"
            problem.write_text("核对附件格式。", encoding="utf-8")
            sample = root / "attached.bin"
            sample.write_bytes(b"MZ\x00\x01")
            output = root / "report.md"
            evidence = root / "report.evidence.json"
            args = ["--problem", str(problem), "--sample", str(sample), "--output", str(output)]

            def fail_after_evidence_is_saved(body):
                records = json.loads(body["messages"][1]["content"])
                self.assertEqual(json.loads(evidence.read_text(encoding="utf-8")),
                                 {"schema_version": 1, "records": records})
                raise RuntimeError("本地推理服务超时")

            with mock.patch("scripts.analyze_offline.request_json", side_effect=fail_after_evidence_is_saved):
                with redirect_stderr(StringIO()):
                    self.assertEqual(main(args), 3)
            report = output.read_text(encoding="utf-8")
            self.assertIn("本地推理服务超时", report)
            self.assertIn("模型未提供推断", report)
            self.assertIn(hashlib.sha256(sample.read_bytes()).hexdigest(), report)

            original = evidence.read_bytes()
            output.unlink()
            with mock.patch("scripts.analyze_offline.request_json") as request:
                with redirect_stderr(StringIO()), self.assertRaises(SystemExit) as rejected:
                    main(args)
                self.assertEqual(rejected.exception.code, 1)
                request.assert_not_called()
            self.assertEqual(evidence.read_bytes(), original)
            self.assertFalse(output.exists())

    def test_cli_preserves_partial_report_and_never_overwrites_it(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            problem = root / "题面.txt"
            problem.write_text("核对", encoding="utf-8")
            output = root / "报告.md"
            args = ["--problem", str(problem), "--sample", str(root / "absent"), "--output", str(output)]
            with mock.patch("scripts.analyze_offline.analyze", return_value={
                "summary": {"text": "初读", "evidence_refs": ["P1.text"]}, "inferences": [], "checks": []
            }) as model:
                self.assertEqual(main(args), 3)
                original = output.read_bytes()
                self.assertIn("absent 未能读取", original.decode("utf-8"))
                with self.assertRaises(SystemExit) as error:
                    main(args)
                self.assertEqual(error.exception.code, 1)
                self.assertEqual(output.read_bytes(), original)
                model.assert_called_once()

    def test_report_preserves_elf_facts_and_missing_attachment(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            problem = root / "problem.txt"
            problem.write_text("读取二进制文件的 ELF 头。", encoding="utf-8-sig")
            elf = root / "data.bin"
            ident = b"\x7fELF" + bytes([2, 1, 1]) + bytes(9)
            content = ident + struct.pack("<HHIQQQIHHHHHH", 3, 183, 1, 0, 0, 0, 0, 64, 0, 0, 0, 0, 0)
            elf.write_bytes(content)

            records = collect_evidence(problem, [elf, root / "missing.bin"], None)
            report = report_markdown(records, {"summary": {"text": "初读", "evidence_refs": ["P1.text"]}, "inferences": [], "checks": []})

            self.assertNotIn("header_hex", inspect_sample(elf))
            self.assertEqual(records["A1"]["sha256"], hashlib.sha256(content).hexdigest())
            self.assertEqual(records["A1"]["elf_type"], "DYN")
            self.assertIn('"architecture": "aarch64"', report)
            self.assertIn('"byte_order": "little endian"', report)
            self.assertIn("A2 missing.bin 未能读取", report)

    def test_text_limit_does_not_split_utf8(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "text.txt"
            path.write_bytes(b"a" * 4095 + "字".encode("utf-8"))
            self.assertEqual(read_text(path), {"name": "text.txt", "text": "a" * 4095, "truncated": True})
            preview = inspect_sample(path, preview_bytes=256)
            self.assertEqual(preview["text_preview"], "a" * 256)
            self.assertTrue(preview["text_truncated"])

    def test_truncated_text_is_listed_as_missing_information(self):
        records = {
            "P1": {"name": "题面.txt", "text": "开头", "truncated": True},
            "A1": {"name": "附件.txt", "text_preview": "节选", "text_truncated": True},
            "E1": {"name": "线索.txt", "text": "全文", "truncated": False},
        }
        report = report_markdown(records, {"summary": {"text": "初读", "evidence_refs": ["P1.text"]}, "inferences": [], "checks": []})
        missing = report.partition("## 待验证的推断与缺失信息")[2]
        self.assertIn("P1 题面.txt 的文本仅展示节选", missing)
        self.assertIn("A1 附件.txt 的文本仅展示节选", missing)
        self.assertNotIn("E1 线索.txt 的文本仅展示节选", missing)

    def test_report_includes_model_diagnostics_and_length_error(self):
        records = {"P1": {"name": "problem.txt", "text": "读取 ELF 头。", "truncated": False}}
        report = report_markdown(records, {"summary": {"text": "初读", "evidence_refs": ["P1.text"]}, "inferences": [], "checks": []}, {
            "finish_reason": "stop", "input_tokens": 100, "output_tokens": 50,
            "elapsed_seconds": 1.25, "requested_max_tokens": 640,
        })
        self.assertIn("**模型调用诊断**", report)
        self.assertEqual(sum(line.startswith("## ") for line in report.splitlines()), 4)
        self.assertIn("finish_reason=stop", report)
        self.assertIn("输入 100 tokens", report)
        self.assertIn("输出 50 tokens", report)
        self.assertIn("请求耗时 1.25s", report)
        self.assertIn("请求上限 max_tokens=640", report)

        truncated = {
            "choices": [{"message": {"content": "{\"summary\":"}, "finish_reason": "length"}],
            "usage": {"prompt_tokens": 100, "completion_tokens": 640, "total_tokens": 740},
        }
        with mock.patch("scripts.analyze_offline.request_json", return_value=truncated):
            with self.assertRaises(RuntimeError) as raised:
                analyze(records)
        self.assertIn("finish_reason=length", str(raised.exception))
        self.assertIn("输入 100 tokens", str(raised.exception))
        self.assertIn("输出 640 tokens", str(raised.exception))
        self.assertIn("max_tokens=960", str(raised.exception))

    def test_report_publication_preserves_existing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "report.md"
            write_report(path, ("first",), overwrite=False)
            with self.assertRaises(FileExistsError):
                write_report(path, ("second",), overwrite=False)
            self.assertEqual(path.read_text(encoding="utf-8"), "first\n")
            self.assertEqual(list(path.parent.iterdir()), [path])

    def test_server_timings_are_optional_and_separate_from_request_time(self):
        records = {"P1": {"name": "中文.txt", "text": "标签 <sample>", "truncated": False}}
        reply = {
            "choices": [{"message": {"content": '{"summary":{"text":"初读","evidence_refs":["P1.text"]},"inferences":[],"checks":[]}'},
                         "finish_reason": "stop"}],
            "timings": {"prompt_ms": 500, "predicted_ms": 250.5, "predicted_per_second": 32.2,
                        "cache_n": 0},
        }
        with mock.patch("scripts.analyze_offline.request_json", return_value=reply) as request:
            diagnostic = {}
            result = analyze(records, diagnostic)
            content = request.call_args.args[0]["messages"][1]["content"]
            self.assertEqual(json.loads(content), records)
            self.assertIn(r"\u003csample>", content)
            report = report_markdown({}, result, diagnostic)
            self.assertIn("请求耗时", report)
            self.assertIn("预填充 500ms、解码 250.5ms、生成 32.2 tokens/s、复用 0 个输入 tokens", report)

            del reply["timings"]
            diagnostic = {}
            result = analyze(records, diagnostic)
            self.assertNotIn("服务端计时", report_markdown({}, result, diagnostic))

    def test_custom_port_only_changes_the_loopback_port(self):
        with mock.patch.dict(os.environ, {"QWEN4_PORT": "18081"}), mock.patch(
            "scripts.analyze_offline.HTTPConnection"
        ) as http:
            response = http.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = b"{}"
            self.assertEqual(request_json({}), {})
            http.assert_called_once_with("127.0.0.1", 18081, timeout=120)
        with mock.patch.dict(os.environ, {"QWEN4_PORT": "https://example.org"}), mock.patch(
            "scripts.analyze_offline.HTTPConnection"
        ) as http:
            with self.assertRaisesRegex(ValueError, "QWEN4_PORT"):
                request_json({})
            http.assert_not_called()

    def test_timeout_identifies_local_service_and_wait_limit(self):
        with mock.patch("scripts.analyze_offline.HTTPConnection") as http:
            connection = http.return_value
            connection.getresponse.side_effect = SocketTimeout("timed out")
            with self.assertRaisesRegex(RuntimeError, r"本地推理服务超时.*17 秒"):
                request_json({}, timeout=17)
            connection.close.assert_called_once_with()
