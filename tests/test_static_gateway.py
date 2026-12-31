import hashlib
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from threading import Lock
import unittest
from unittest.mock import Mock, patch

from scripts import static_gateway


class StaticGatewayTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        (self.root / "sample.txt").write_text("test", encoding="utf-8")
        self.audit = StringIO()
        self.lock = Lock()

    def run_tool(self, **request):
        return static_gateway.run_static(request, self.root, self.audit, self.lock)

    def events(self):
        return [json.loads(line) for line in self.audit.getvalue().splitlines()]

    def test_denied_requests_are_audited_before_docker(self):
        with patch.object(static_gateway.subprocess, "run") as child:
            for tool, name, reason in (
                ("not-in-catalog", "sample.txt", "unknown_tool"),
                ("file_type", "../outside.txt", "invalid_sample"),
                ("file_type", str(self.root / "sample.txt"), "invalid_sample"),
                ("file_type", "missing.txt", "invalid_sample"),
            ):
                with self.subTest(tool=tool, sample=name):
                    self.assertEqual(self.run_tool(tool_id=tool, sample=name)["policy_reason"], reason)
            extra = self.run_tool(tool_id="file_type", sample="sample.txt", args=["--unexpected"])
            self.assertEqual(extra["policy_reason"], "invalid_arguments")
            child.assert_not_called()
        self.assertTrue(all(event["decision"] == "denied" for event in self.events()))
        self.assertNotIn("outside.txt", self.audit.getvalue())
        self.assertNotIn("--unexpected", self.audit.getvalue())
        self.assertNotIn("not-in-catalog", self.audit.getvalue())

    def test_symbolic_link_is_denied_before_docker(self):
        link = self.root / "link.txt"
        try:
            link.symlink_to(self.root / "sample.txt")
        except OSError:
            self.skipTest("symbolic links are unavailable")
        with patch.object(static_gateway.subprocess, "run") as child:
            self.assertEqual(self.run_tool(tool_id="file_type", sample=link.name)["policy_reason"], "invalid_sample")
            child.assert_not_called()

    def test_success_uses_networkless_container_and_audits_only_preview_digest(self):
        output = "bounded sample preview"
        reply = {"output": output, "exit_code": 0, "truncated": True}
        completed = subprocess.CompletedProcess([], 1, json.dumps(reply).encode("utf-8"))
        with patch.dict(os.environ, {"DOCKER_CONTEXT": "other"}), patch.object(
            static_gateway.subprocess, "run", return_value=completed
        ) as child:
            self.assertEqual(self.run_tool(tool_id="file_type", sample="sample.txt"), reply)
        args = child.call_args.args[0]
        self.assertIn("--network=none", args)
        self.assertIn("--read-only", args)
        self.assertIn("--pull=never", args)
        self.assertIn("--cap-drop=ALL", args)
        self.assertNotIn("DOCKER_CONTEXT", child.call_args.kwargs["env"])
        self.assertEqual(args[-4:], ["run", "file_type", "--", "sample.txt"])
        allowed, executed = self.events()
        self.assertEqual(allowed["decision"], "allowed")
        self.assertEqual(allowed["request_id"], executed["request_id"])
        self.assertEqual(executed["captured_output_sha256"], hashlib.sha256(output.encode()).hexdigest())
        self.assertTrue(executed["truncated"])
        self.assertNotIn(output, self.audit.getvalue())
        self.assertNotIn("sample.txt", self.audit.getvalue())

    def test_audit_write_failure_prevents_child_creation(self):
        audit = Mock()
        audit.flush.side_effect = OSError("disk full")
        with patch.object(static_gateway.subprocess, "run") as child:
            with self.assertRaisesRegex(OSError, "disk full"):
                static_gateway.run_static({"tool_id": "file_type", "sample": "sample.txt"}, self.root, audit, self.lock)
            child.assert_not_called()

    def test_temporary_mount_is_limited_to_zsteg(self):
        for name in ("file_type", "pngcheck", "zsteg_check"):
            with self.subTest(name=name):
                command = static_gateway.container_command(self.root, "fixture", name, "sample.txt")
                self.assertIn("--read-only", command)
                if name == "zsteg_check":
                    tmpfs = command[command.index("--tmpfs") + 1]
                    self.assertEqual(tmpfs.split(":", 1)[0], "/tmp")
                    self.assertTrue({"noexec", "nosuid", "nodev", "size=16m", "mode=0700", "uid=65534"}
                                    .issubset(tmpfs.split(":", 1)[1].split(",")))
                else:
                    self.assertNotIn("--tmpfs", command)
