"""Small offline tests for cache validation, archives and loopback checks."""
import json
import os
import tempfile
from time import monotonic
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from zipfile import ZipFile

import model


class ModelTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        for key, path in (("ROOT", self.root), ("RUNTIME", self.root / "runtime")):
            p = patch.object(model, key, path)
            p.start()
            self.addCleanup(p.stop)

    def test_reuse_and_reject_changed_cache(self):
        cache = self.root / "downloads"
        cache.mkdir()
        path = cache / "part"
        path.write_bytes(b"abc")
        source = ("https://example.org/part", 3, model.digest(path))
        with patch("subprocess.run") as run:
            self.assertEqual(model.download(source), path)
            path.write_bytes(b"bad")
            with self.assertRaises(ValueError):
                model.download(source)
            run.assert_not_called()

    def test_archive_layouts(self):
        for i, prefix in enumerate(("", "nested/")):
            archive = self.root / f"{i}.zip"
            with ZipFile(archive, "w") as z:
                z.writestr(prefix + "strata.py", "ok")
            out = self.root / str(i)
            model.unpack(archive, out, "strata.py")
            self.assertEqual((out / "strata.py").read_text(), "ok")

    def test_archive_can_be_retried_after_missing_marker(self):
        archive = self.root / "control.zip"
        destination = self.root / "control"
        with ZipFile(archive, "w") as source:
            source.writestr("nested/other.txt", "fixture")
        with self.assertRaisesRegex(ValueError, "expected one strata.py, found 0"):
            model.unpack(archive, destination, "strata.py")
        self.assertEqual(list(self.root.iterdir()), [archive])
        with ZipFile(archive, "w") as source:
            source.writestr("nested/strata.py", "fixture")
        model.unpack(archive, destination, "strata.py")
        self.assertTrue((destination / "strata.py").is_file())
        self.assertEqual(set(self.root.iterdir()), {archive, destination})

    def test_partial_runtime_is_not_accepted(self):
        model.RUNTIME.mkdir()
        (model.RUNTIME / "SHA256SUMS").write_text("")
        with self.assertRaises(ValueError):
            model.verify()
        with self.assertRaises(ValueError):
            model.prepare()

    def test_runtime_manifest_rejects_duplicate_and_ambiguous_entries(self):
        model.RUNTIME.mkdir()
        path = model.RUNTIME / "file.bin"
        path.write_bytes(b"contents")
        sha = model.digest(path)
        manifest = model.RUNTIME / "SHA256SUMS"
        for rows in (["file.bin", "file.bin"], ["file.bin", "FILE.bin"],
                     ["./file.bin"], ["sub/../file.bin"], ["sub\\file.bin"], ["/file.bin"]):
            with self.subTest(rows=rows):
                manifest.write_text("".join(f"{sha}  {name}\n" for name in rows), encoding="utf-8")
                with self.assertRaisesRegex(ValueError, "Invalid or duplicate runtime manifest"):
                    model.verify()

    def test_no_redirect_or_proxy(self):
        with patch("http.client.HTTPConnection") as http:
            http.return_value.getresponse.return_value.status = 302
            with self.assertRaises(ValueError):
                model.check()
            http.assert_called_once_with("127.0.0.1", model.get_port(), timeout=300)

    def test_port_applies_to_service_and_check(self):
        model.RUNTIME.mkdir()
        (model.RUNTIME / "SHA256SUMS").touch()
        with patch.dict(os.environ, {"QWEN4_PORT": "18081"}), patch("subprocess.run") as run:
            model.start()
            command = run.call_args.args[0]
            config = json.loads((self.root / "state/18081/server.json").read_text(encoding="utf-8"))
            self.assertEqual((config["host"], config["port"]), ("127.0.0.1", 18081))
            self.assertEqual(command[command.index("--port") + 1], "18081")
            with patch("http.client.HTTPConnection") as http:
                http.return_value.getresponse.return_value.status = 503
                with self.assertRaisesRegex(ValueError, "503"):
                    model.check()
                http.assert_called_once_with("127.0.0.1", 18081, timeout=300)

    def test_invalid_port_stops_before_connecting_or_starting(self):
        for value in ("wrong", "0", "-1", "65536"):
            with self.subTest(value=value), patch.dict(os.environ, {"QWEN4_PORT": value}):
                with patch("http.client.HTTPConnection") as http:
                    for action in (model.check, model.start):
                        with self.assertRaisesRegex(ValueError, "QWEN4_PORT"):
                            action()
                    http.assert_not_called()

    def test_oversized_response_with_valid_json_prefix(self):
        with patch("http.client.HTTPConnection") as http:
            response = http.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = b"{}".ljust(1 << 20) + b"!"
            with self.assertRaisesRegex(ValueError, "1 MiB"):
                model.request("models")
            response.read.assert_called_once_with((1 << 20) + 1)
            http.return_value.close.assert_called_once_with()

    def test_check_requires_standalone_ready(self):
        models = {"data": [{"id": model.MODEL}]}
        for content in ("NOT READY", "ALREADY", "", None, ["READY"], " ready\r\n"):
            reply = {"choices": [{"message": {"content": content}}]}
            with self.subTest(content=content), patch.object(model, "request", side_effect=[models, reply]):
                if content == " ready\r\n":
                    model.check()
                else:
                    with self.assertRaisesRegex(ValueError, "Unexpected response"):
                        model.check()

    def test_malformed_responses_have_endpoint_diagnostics(self):
        with patch.object(model, "request", return_value={"data": None}):
            with self.assertRaisesRegex(ValueError, "/v1/models"):
                model.check()
        for reply in (None, {}, {"choices": []}, {"choices": [{"message": None}]}):
            with patch.object(model, "request", side_effect=[{"data": [{"id": model.MODEL}]}, reply]):
                with self.assertRaisesRegex(ValueError, "/v1/chat/completions"):
                    model.check()

    def test_capability_probe_requires_the_expected_structured_result(self):
        models = {"data": [{"id": model.MODEL}]}
        reply = {"choices": [{"message": {"content": '{"status":"READY"}'}}]}
        with patch.object(model, "request", side_effect=[models, reply]) as request:
            model.require_model()
            model.check_structured_output()
            body = request.call_args.args[1]
            self.assertEqual(body["response_format"]["type"], "json_schema")
            self.assertTrue(body["response_format"]["json_schema"]["strict"])
        reply["choices"][0]["message"]["content"] = '{"status":"READY","extra":true}'
        with patch.object(model, "request", side_effect=[models, reply]):
            with self.assertRaisesRegex(ValueError, "Structured output check failed"):
                model.check_capabilities()

    def test_tool_probe_checks_one_function_and_exact_arguments(self):
        call = {"type": "function", "function": {"name": "echo_status", "arguments": '{"status":"READY"}'}}
        for calls in ([call], [], [call, call], [
            {"type": "function", "function": {"name": "different", "arguments": '{"status":"READY"}'}}
        ], [{"type": "function", "function": {"name": "echo_status", "arguments": '{"status":"NO"}'}}]):
            with self.subTest(calls=calls), patch.object(model, "probe_completion", return_value={"tool_calls": calls}):
                if calls == [call]:
                    model.check_tool_calls()
                else:
                    with self.assertRaisesRegex(ValueError, "Tool call check failed"):
                        model.check_tool_calls()

    def test_wrong_model_prevents_inference(self):
        with patch.object(model, "request", return_value={"data": [{"id": "other"}]}) as req:
            with self.assertRaises(ValueError):
                model.check()
            req.assert_called_once_with("models")


    def test_owned_startup_ready_record_and_offline_command(self):
        model.RUNTIME.mkdir()
        (model.RUNTIME / "SHA256SUMS").touch()
        command, _, _ = model.server_command(0, self.root)
        self.assertIn("--offline", command)
        self.assertEqual(command[command.index("--port") + 1], "0")

        readiness = self.root / "ready.json"
        data = {"pid": 4321, "bound_host": "127.0.0.1", "bound_port": 45123, "model_id": model.MODEL,
                "api_state": "ready", "model_state": "unloaded"}
        readiness.write_text(json.dumps(data), encoding="utf-8")
        owned = Mock(pid=4321)
        owned.poll.return_value = None
        self.assertEqual(model.wait_for_ready(owned, readiness, monotonic() + 1), data)
        owned.pid = 4322
        with self.assertRaisesRegex(ValueError, "does not identify"):
            model.wait_for_ready(owned, readiness, monotonic() + 1)


if __name__ == "__main__":
    unittest.main()
