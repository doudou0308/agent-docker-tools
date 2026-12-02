import contextlib
import io
import os
import runpy
import subprocess
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from scripts import rexec


class RexecTests(unittest.TestCase):
    @patch("subprocess.run")
    def test_invalid_cli_arguments_do_not_invoke_docker(self, execute):
        for args in ([], ["unknown", "value"], ["cp_to", "source", "dest", "extra"]):
            with self.subTest(args=args):
                stderr = io.StringIO()
                with patch.object(sys, "argv", [rexec.__file__, *args]), contextlib.redirect_stderr(stderr):
                    with self.assertRaises(SystemExit) as exited:
                        runpy.run_path(rexec.__file__, run_name="__main__")
                self.assertEqual(exited.exception.code, 2)
                self.assertIn("Usage:", stderr.getvalue())
        execute.assert_not_called()

    @patch("subprocess.run")
    def test_cli_translates_signal_exit_to_shell_status(self, execute):
        execute.return_value = subprocess.CompletedProcess([], -15, "", "")
        for mode in ("sh", "cp_from"):
            with self.subTest(mode=mode):
                with patch.object(sys, "argv", [rexec.__file__, mode, "sample"]), \
                     contextlib.redirect_stderr(io.StringIO()):
                    with self.assertRaises(SystemExit) as exited:
                        runpy.run_path(rexec.__file__, run_name="__main__")
                self.assertEqual(exited.exception.code, 143)

    @patch("scripts.rexec.subprocess.run")
    def test_long_output_runs_once(self, execute):
        execute.return_value = subprocess.CompletedProcess([], 0, "x" * 6000, "")
        self.assertEqual(rexec.sh("printf example"), "x" * 6000)
        execute.assert_called_once()

    @patch("scripts.rexec.subprocess.run")
    def test_long_command_retains_failure(self, execute):
        command = "true; " * 80 + "exit 7"
        execute.return_value = subprocess.CompletedProcess([], 7, "output", "error")
        result = rexec.run(command, "/root/path with spaces")
        self.assertEqual((result.returncode, result.stdout, result.stderr), (7, "output", "error"))
        execute.assert_called_once_with(
            ["docker", "exec", "-w", "/root/path with spaces", rexec.CONTAINER, "bash", "-c", command],
            capture_output=True, encoding="utf-8", errors="replace", timeout=300,
        )

    @patch("subprocess.run")
    def test_environment_applies_to_exec_and_copy(self, execute):
        execute.return_value = subprocess.CompletedProcess([], 0, "", "")
        with patch.dict(os.environ, ADT_CONTAINER="test-core", ADT_WORK_DIR="/reports", ADT_TIMEOUT="12.5"):
            bridge = runpy.run_path(rexec.__file__)
            bridge["run"]("true")
            self.assertEqual(execute.call_args.args[0][2:5], ["-w", "/reports", "test-core"])
            self.assertEqual(execute.call_args.kwargs["timeout"], 12.5)
            bridge["run"]("true", "/tmp", None)
            self.assertEqual(execute.call_args.args[0][3], "/tmp")
            self.assertIsNone(execute.call_args.kwargs["timeout"])
            bridge["cp_to"]("sample.txt")
            self.assertEqual(execute.call_args.args[0][-1], "test-core:/reports/sample.txt")
            self.assertEqual(execute.call_args.kwargs["timeout"], 12.5)
            bridge["cp_from"]("/reports/sample.txt")
            self.assertEqual(execute.call_args.args[0][-2], "test-core:/reports/sample.txt")

    @patch("subprocess.run")
    def test_invalid_timeout_does_not_invoke_docker(self, execute):
        for value in ("0", "-1", "NaN", "inf", "slow"):
            with self.subTest(value=value), patch.dict(os.environ, ADT_TIMEOUT=value):
                with self.assertRaisesRegex(ValueError, "ADT_TIMEOUT"):
                    rexec.run("true")
        execute.assert_not_called()

    @patch("scripts.rexec.subprocess.run", side_effect=subprocess.TimeoutExpired([], 300))
    def test_timeout(self, execute):
        self.assertIn("TIMEOUT", rexec.sh("sleep 301"))
        execute.assert_called_once()

    @patch("scripts.rexec.subprocess.run")
    def test_concurrent_calls_capture_their_own_output(self, execute):
        execute.side_effect = lambda args, **_: subprocess.CompletedProcess(args, 0, args[-1] * 6000, "")
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(list(pool.map(rexec.sh, ["a", "b"])), ["a" * 6000, "b" * 6000])
        self.assertEqual(execute.call_count, 2)

    @patch("subprocess.run")
    def test_copy_cli_reports_failure_on_stderr(self, execute):
        execute.return_value = subprocess.CompletedProcess([], 7, "", "permission denied")
        for mode in ("cp_to", "cp_from"):
            with self.subTest(mode=mode):
                output, error = io.StringIO(), io.StringIO()
                with patch.object(sys, "argv", [rexec.__file__, mode, "sample.txt"]), \
                     contextlib.redirect_stdout(output), contextlib.redirect_stderr(error):
                    with self.assertRaises(SystemExit) as exited:
                        runpy.run_path(rexec.__file__, run_name="__main__")
                self.assertEqual(exited.exception.code, 7)
                self.assertEqual(output.getvalue(), "")
                self.assertIn("permission denied", error.getvalue())

    @patch("subprocess.run")
    def test_copy_python_api_keeps_text_results(self, execute):
        execute.return_value = subprocess.CompletedProcess([], 0, "", "")
        self.assertEqual(rexec.cp_to("sample.txt"), "[rexec] Copied sample.txt -> /root/sample.txt")
        self.assertEqual(rexec.cp_from("/root/sample.txt"), "[rexec] Copied /root/sample.txt -> .")
        execute.return_value = subprocess.CompletedProcess([], 1, "", "permission denied")
        self.assertEqual(rexec.cp_to("sample.txt"), "[rexec] CP ERROR: permission denied")
        self.assertEqual(rexec.cp_from("/root/sample.txt"), "[rexec] CP ERROR: permission denied")

    @patch("scripts.rexec.subprocess.run")
    def test_copy_protects_literal_local_paths(self, execute):
        execute.return_value = subprocess.CompletedProcess([], 0, "", "")
        rexec.cp_to("--some-file")
        self.assertEqual(execute.call_args.args[0],
                         ["docker", "cp", "--", "--some-file", f"{rexec.CONTAINER}:/root/--some-file"])
        rexec.cp_from("/root/report.txt", "reports:local")
        self.assertEqual(execute.call_args.args[0],
                         ["docker", "cp", "--", f"{rexec.CONTAINER}:/root/report.txt", "./reports:local"])
