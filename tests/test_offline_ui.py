from http.client import HTTPConnection
import hashlib
import json
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import MagicMock, Mock, patch

from scripts import analyze_offline as client
from scripts.offline_ui import AppServer, selected_paths, workspace_path


class OfflineUiTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = workspace_path(directory.name)
        self.server = AppServer(str(self.root))
        self.addCleanup(self.server.server_close)
        self.worker = Thread(target=self.server.serve_forever, args=(0.02,))
        self.worker.start()
        self.addCleanup(self.worker.join)
        self.addCleanup(self.server.shutdown)

    def request(self, path, payload=None, key=None, status=200):
        conn = HTTPConnection("127.0.0.1", self.server.server_port, timeout=5)
        headers = {"X-ADT-Session": self.server.key if key is None else key}
        try:
            if payload is None:
                conn.request("GET", path, headers=headers)
            else:
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                conn.request("POST", path, body=body, headers=headers)
            response = conn.getresponse()
            data = response.read().decode("utf-8")
            self.assertEqual(response.status, status, data)
            return json.loads(data) if path.startswith("/api/") else data
        finally:
            conn.close()

    def test_config_and_assets(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")
        self.request("/api/config", key="wrong", status=403)
        self.request("/api/quit", {}, key="", status=403)
        config = self.request("/api/config")
        self.assertEqual(config["model"], client.MODEL_ID)
        self.assertEqual(config["modelBaseUrl"], client.MODEL_BASE_URL)
        self.assertEqual(config["maxSamples"], client.MAX_SAMPLES)
        self.assertEqual(config["workspace"], str(self.root))
        html = self.request("/")
        for asset in ("/app.css", "/app.js"):
            self.assertIn(asset, html)
            self.assertTrue(self.request(asset))

    def test_workspace_selection(self):
        (self.root / "nested").mkdir()
        (self.root / "nested" / "other").touch()
        sample = self.root / "样本.txt"
        sample.write_bytes(b"demo")
        result = self.request("/api/workspace", {"workspace": str(self.root)})
        self.assertEqual(result["files"], [{"name": sample.name, "size": 4}])
        self.assertEqual(selected_paths(self.root, [sample.name]), [sample])
        for names in (["../outside"], ["sub\\file"], ["C:file"], [".."], ["nested"],
                      [sample.name, sample.name], ["x"] * (client.MAX_SAMPLES + 1)):
            with self.subTest(names=names), self.assertRaises(ValueError):
                selected_paths(self.root, names)

    def test_workspace_listing_survives_a_removed_entry(self):
        sample = self.root / "present.txt"
        sample.write_bytes(b"demo")
        present = Mock(name="present")
        present.name = sample.name
        present.stat.return_value = sample.stat()
        removed = Mock(name="removed")
        removed.stat.side_effect = FileNotFoundError
        listing = MagicMock()
        listing.__enter__.return_value = iter([removed, present])
        with patch("scripts.offline_ui.os.scandir", return_value=listing):
            result = self.request("/api/workspace", {"workspace": str(self.root)})
        self.assertEqual(result["files"], [{"name": sample.name, "size": 4}])

    def test_prompt_and_optional_clues(self):
        with patch.object(client, "run_analysis", return_value=("初读报告", None)) as run:
            result = self.request("/api/analyze", {"prompt": "整理题意"})
            self.assertFalse(result["partial"])
            self.assertEqual(result["report"], "初读报告")
            self.assertEqual(list(run.call_args.args[0]), ["P1"])
            self.request("/api/analyze", {"prompt": "整理题意", "evidence": "证据" * 3000})
            self.assertTrue(run.call_args.args[0]["E1"]["truncated"])

    def test_missing_attachment_preserves_evidence(self):
        sample = self.root / "样本.txt"
        sample.write_bytes(b"demo")
        with patch.object(client, "cross_check") as check, patch.object(
            client, "analyze", return_value={"summary": {"text": "初读", "evidence_refs": ["P1.text"]}, "inferences": [], "checks": []}
        ):
            result = self.request("/api/analyze", {
                "prompt": "核对内容", "workspace": str(self.root),
                "samples": [sample.name, "missing.txt"], "evidence": "一条线索",
            })
            check.assert_not_called()
        self.assertTrue(result["partial"])
        for value in ("一条线索", "样本.txt", "missing.txt", hashlib.sha256(b"demo").hexdigest()):
            self.assertIn(value, result["report"])

    def test_unreadable_zip_directory_preserves_fingerprint(self):
        sample = self.root / "broken.zip"
        content = b"PK\x03\x04"
        sample.write_bytes(content)
        with patch.object(client, "analyze", return_value={"summary": {"text": "初读", "evidence_refs": ["P1.text"]}, "inferences": [], "checks": []}):
            result = self.request("/api/analyze", {
                "prompt": "核对附件目录", "workspace": str(self.root), "samples": [sample.name],
            })
        self.assertTrue(result["partial"])
        self.assertIn("ZIP 目录不可用", result["report"])
        self.assertIn(hashlib.sha256(content).hexdigest(), result["report"])

    def test_kali_requires_explicit_opt_in_and_preserves_local_result_on_failure(self):
        sample = self.root / "notes.txt"
        sample.write_bytes(b"demo")
        payload = {"prompt": "核对内容", "workspace": str(self.root), "samples": [sample.name]}
        with patch.object(client, "cross_check", side_effect=ValueError("复核不可用")) as check, patch.object(
            client, "analyze", return_value={"summary": {"text": "初读", "evidence_refs": ["P1.text"]}, "inferences": [], "checks": []}
        ):
            self.request("/api/analyze", dict(payload, kali="false"), status=400)
            self.request("/api/analyze", dict(payload, kali=True, samples=[]), status=400)
            check.assert_not_called()
            result = self.request("/api/analyze", dict(payload, kali=True))
            check.assert_called_once()
        self.assertTrue(result["partial"])
        self.assertIn("复核不可用", result["report"])
        self.assertIn(hashlib.sha256(b"demo").hexdigest(), result["report"])

    def test_model_memory_shortage_reaches_the_ui_and_allows_a_later_request(self):
        message = "GPU busy: 1200 MiB of VRAM free, the model needs 4000 (min_free_vram_mib)"
        payload = {"prompt": "整理题意"}
        with patch.object(client, "HTTPConnection") as http:
            response = http.return_value.getresponse.return_value
            response.status = 503
            response.read.return_value = json.dumps({"error": {"message": message}}).encode()
            partial = self.request("/api/analyze", payload)
            self.assertIn("还差 2800 MiB", partial["report"])
            self.assertTrue(partial["modelFailed"])
            self.assertEqual(partial["evidence"]["records"]["P1"]["text"], payload["prompt"])
            http.assert_called_once()
        with patch.object(client, "run_analysis", return_value=("第二次报告", None)):
            self.assertEqual(self.request("/api/analyze", payload)["report"], "第二次报告")

    def test_invalid_input_and_model_error_release_lock(self):
        with patch.object(client, "run_analysis", side_effect=RuntimeError("模型不可用")) as run:
            self.request("/api/analyze", {"prompt": " "}, status=400)
            self.request("/api/analyze", {"prompt": "文", "evidence": []}, status=400)
            with self.server.run_lock:
                self.request("/api/quit", {}, status=409)
                self.request("/api/analyze", {"prompt": "文"}, status=409)
            run.assert_not_called()
            error = self.request("/api/analyze", {"prompt": "文"}, status=502)
            self.assertIn("模型不可用", error["error"])
        self.assertTrue(self.request("/api/quit", {})["closed"])
        self.worker.join(2)
        self.assertFalse(self.worker.is_alive())
