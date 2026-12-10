import contextlib
import io
import os
import runpy
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from scripts import rexec


def completed(stdout=b"", stderr=b"", status=0):
    def execute(args, **kwargs):
        if "stdout" in kwargs:
            kwargs["stdout"].write(stdout)
            kwargs["stderr"].write(stderr)
        return subprocess.CompletedProcess(args, status)
    return execute


class RexecTests(unittest.TestCase):
    def test_failed_preview_copy_does_not_leave_a_partial_log(self):
        def fail_after_write(_stream, log):
            log.write(b"partial")
            raise OSError("simulated full disk")

        with TemporaryDirectory() as directory, patch.object(rexec.tempfile, "tempdir", directory):
            with patch.object(rexec.shutil, "copyfileobj", side_effect=fail_after_write):
                with self.assertRaisesRegex(OSError, "full disk"):
                    rexec._preview(io.BytesIO(b"x" * (rexec.OUTPUT_LIMIT + 1)))
            self.assertEqual(list(Path(directory).iterdir()), [])

    @patch("scripts.rexec.subprocess.run")
    def test_second_overflow_failure_removes_both_temporary_logs(self, execute):
        data = b"x" * (rexec.OUTPUT_LIMIT + 1)
        execute.side_effect = completed(data, data)
        copy = rexec.shutil.copyfileobj

        calls = 0

        def fail_on_second(stream, log):
            nonlocal calls
            calls += 1
            if calls == 2:
                log.write(b"partial")
                raise OSError("second log failed")
            copy(stream, log)
        with TemporaryDirectory() as directory, patch.object(rexec.tempfile, "tempdir", directory):
            with patch.object(rexec.shutil, "copyfileobj", side_effect=fail_on_second):
                with self.assertRaisesRegex(OSError, "second log failed"):
                    rexec.run("produce both streams")
            self.assertEqual(list(Path(directory).iterdir()), [])

    @patch("scripts.rexec.subprocess.run")
    def test_preview_does_not_replace_a_split_utf8_character(self, execute):
        prefix = b"x" * (rexec.OUTPUT_LIMIT - 1)
        data = prefix + "样".encode("utf-8") + b"suffix"
        execute.side_effect = completed(data)
        result = rexec.run("produce UTF-8 output")
        log = Path(result.output_files["stdout"])
        try:
            self.assertEqual(result.stdout.encode("utf-8"), prefix)
            self.assertEqual(log.read_bytes(), data)
        finally:
            log.unlink()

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
    def test_cli_preserves_exit_status_when_pipe_cannot_encode_output(self, execute):
        execute.side_effect = completed("样\n".encode(), "é\n".encode(), status=7)
        output, error = io.BytesIO(), io.BytesIO()
        with io.TextIOWrapper(output, encoding="ascii", newline="\n") as stdout, \
             io.TextIOWrapper(error, encoding="ascii", newline="\n") as stderr, \
             patch.object(sys, "argv", [rexec.__file__, "sh", "sample"]), \
             contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            with self.assertRaises(SystemExit) as exited:
                runpy.run_path(rexec.__file__, run_name="__main__")
            self.assertEqual(exited.exception.code, 7)
            stdout.flush()
            stderr.flush()
            self.assertEqual(output.getvalue(), b"\\u6837\n")
            self.assertEqual(error.getvalue(), b"\\xe9\n")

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
        execute.side_effect = completed(b"x" * 6000)
        self.assertEqual(rexec.sh("printf example"), "x" * 6000)
        execute.assert_called_once()

    @patch("scripts.rexec.subprocess.run")
    def test_long_command_retains_failure(self, execute):
        command = "true; " * 80 + "exit 7"
        execute.side_effect = completed(b"output", b"error", status=7)
        result = rexec.run(command, "/root/path with spaces")
        self.assertEqual((result.returncode, result.stdout, result.stderr), (7, "output", "error"))
        args = execute.call_args.args[0]
        self.assertEqual(args[:7], ["docker", "exec", "-w", "/root/path with spaces",
                                    rexec.CONTAINER, "python3", "-c"])
        self.assertEqual(args[-3], "300.0")
        self.assertEqual(args[-1], command)
        self.assertEqual(execute.call_args.kwargs["timeout"], 310)

    @patch("subprocess.run")
    def test_environment_applies_to_exec_and_copy(self, execute):
        execute.return_value = subprocess.CompletedProcess([], 0, "", "")
        with patch.dict(os.environ, ADT_CONTAINER="test-core", ADT_WORK_DIR="/reports", ADT_TIMEOUT="12.5"):
            bridge = runpy.run_path(rexec.__file__)
            bridge["run"]("true")
            self.assertEqual(execute.call_args.args[0][2:5], ["-w", "/reports", "test-core"])
            self.assertEqual(execute.call_args.args[0][-3], "12.5")
            self.assertEqual(execute.call_args.kwargs["timeout"], 22.5)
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
        execute.side_effect = lambda args, **kwargs: completed(args[-1].encode() * 6000)(args, **kwargs)
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(list(pool.map(rexec.sh, ["a", "b"])), ["a" * 6000, "b" * 6000])
        self.assertEqual(execute.call_count, 2)

    @patch("scripts.rexec.subprocess.run")
    def test_truncated_streams_save_exact_bytes(self, execute):
        stdout = b"X" * (rexec.OUTPUT_LIMIT + 1)
        stderr = b"Y" * (rexec.OUTPUT_LIMIT + 2)
        execute.side_effect = completed(stdout, stderr)
        result = rexec.run("produce output")
        try:
            self.assertTrue(result.truncated)
            self.assertEqual(result.stdout, "X" * rexec.OUTPUT_LIMIT)
            self.assertIn("stderr truncated", result.stderr)
            self.assertEqual(Path(result.output_files["stdout"]).read_bytes(), stdout)
            self.assertEqual(Path(result.output_files["stderr"]).read_bytes(), stderr)
        finally:
            for path in result.output_files.values():
                Path(path).unlink()

    @patch("scripts.rexec.subprocess.run")
    def test_watchdog_timeout_is_distinct_from_exit_124(self, execute):
        execute.side_effect = completed(b"ordinary output", status=124)
        self.assertEqual(rexec.run("exit 124", timeout=1).returncode, 124)
        execute.side_effect = lambda args, **kwargs: completed(
            b"partial", b"diagnostic" + args[-2].encode(), status=124,
        )(args, **kwargs)
        with self.assertRaises(subprocess.TimeoutExpired) as raised:
            rexec.run("sleep 2", timeout=1)
        self.assertEqual(raised.exception.timeout, 1)
        self.assertEqual((raised.exception.stdout, raised.exception.stderr), ("partial", "diagnostic"))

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
        rexec.cp_to("-")
        self.assertEqual(execute.call_args.args[0],
                         ["docker", "cp", "--", "./-", f"{rexec.CONTAINER}:/root/-"])
        rexec.cp_from("/root/report.txt", "-")
        self.assertEqual(execute.call_args.args[0],
                         ["docker", "cp", "--", f"{rexec.CONTAINER}:/root/report.txt", "./-"])
        rexec.cp_to("--some-file")
        self.assertEqual(execute.call_args.args[0],
                         ["docker", "cp", "--", "--some-file", f"{rexec.CONTAINER}:/root/--some-file"])
        rexec.cp_from("/root/report.txt", "reports:local")
        self.assertEqual(execute.call_args.args[0],
                         ["docker", "cp", "--", f"{rexec.CONTAINER}:/root/report.txt", "./reports:local"])
