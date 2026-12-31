import asyncio
from io import BytesIO
from pathlib import Path
import sys
import unittest
from unittest.mock import AsyncMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "docker"))
from ctf import ctf_tools


class CtfStaticPolicyTests(unittest.TestCase):
    def test_bad_requests_do_not_start_native_tools(self):
        with patch.object(ctf_tools, "run_native", new_callable=AsyncMock) as native:
            for tool, arguments, reason in (
                ("unknown", ["sample.png"], "unknown_tool"),
                ("pngcheck", ["sample.png", "--unexpected"], "invalid_arguments"),
                ("pngcheck", ["../sample.png"], "invalid_sample"),
                ("binwalk_scan", ["C:/sample.txt"], "invalid_sample"),
            ):
                with self.subTest(tool=tool, arguments=arguments):
                    result = asyncio.run(ctf_tools._run_sync(tool, arguments))
                    self.assertEqual(result["policy_reason"], reason)
            native.assert_not_called()

    def test_allowed_tool_receives_fixed_argv_and_opened_input(self):
        stream = BytesIO(b"PNG fixture")
        result = {"exit_code": 0, "output": "ok", "truncated": False, "timed_out": False}
        with patch.object(ctf_tools, "_available", return_value=True), patch.object(
            ctf_tools, "open_input", return_value=stream
        ) as open_input, patch.object(ctf_tools, "run_native", return_value=result) as native:
            reply = asyncio.run(ctf_tools._run_sync("pngcheck", ["nested/sample.png"]))
        open_input.assert_called_once_with(ctf_tools.SAMPLES, "nested/sample.png")
        native.assert_awaited_once_with(("pngcheck", "-v", "/proc/self/fd/0"), stream, timeout=15)
        self.assertEqual(reply, {"tool_id": "pngcheck", **result})
        self.assertTrue(stream.closed)

    def test_checksec_stops_on_truncation_before_remaining_commands(self):
        partial = {"exit_code": -9, "output": "preview", "truncated": True, "timed_out": False}
        with patch.object(ctf_tools, "_available", return_value=True), patch.object(
            ctf_tools, "open_input", return_value=BytesIO(b"\x7fELF")
        ), patch.object(ctf_tools, "run_native", return_value=partial) as native:
            self.assertEqual(asyncio.run(ctf_tools._run_sync("checksec", ["sample.elf"])),
                             {"tool_id": "checksec", **partial})
        native.assert_awaited_once()
