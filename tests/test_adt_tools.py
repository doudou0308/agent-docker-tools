import asyncio
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "docker"))
import adt_tools


class ToolboxTests(unittest.TestCase):
    def test_cli_list_preserves_localized_text_with_ascii_stdout(self):
        result = subprocess.run(
            [sys.executable, adt_tools.__file__, "list"],
            env={**os.environ, "PYTHONIOENCODING": "ascii"},
            check=True, capture_output=True,
        )
        catalog = json.loads(result.stdout.decode("ascii"))
        self.assertEqual(catalog[0]["purpose"], adt_tools.TOOLS[catalog[0]["id"]].purpose)

    def test_cli_run_preserves_unicode_output_with_ascii_stdout(self):
        script = """
import importlib.util
import sys
from unittest.mock import AsyncMock
spec = importlib.util.spec_from_file_location("adt_tools", sys.argv[1])
toolbox = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = toolbox
spec.loader.exec_module(toolbox)
toolbox.adt_run_tool = AsyncMock(return_value={
    "tool_id": "strings", "sample": "sample.txt", "output": chr(0x6837),
    "exit_code": 0, "timed_out": False, "truncated": False,
})
sys.argv = [toolbox.__file__, "run", "strings", "sample.txt"]
sys.exit(toolbox.main())
"""
        result = subprocess.run(
            [sys.executable, "-c", script, adt_tools.__file__],
            env={**os.environ, "PYTHONIOENCODING": "ascii"},
            check=True, capture_output=True,
        )
        self.assertEqual(json.loads(result.stdout.decode("ascii"))["output"], "样")

    @unittest.skipUnless(importlib.util.find_spec("mcp"), "requires the MCP SDK")
    def test_stdio_discovery_and_dispatch_validation(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        async def check():
            params = StdioServerParameters(command=sys.executable, args=[adt_tools.__file__, "mcp"])
            async with stdio_client(params) as (read, write), ClientSession(read, write) as client:
                await client.initialize()
                tools = {t.name: t for t in (await client.list_tools()).tools}
                self.assertEqual(set(tools), {"adt_list_tools", "adt_run_tool"})
                self.assertIsNotNone(tools["adt_run_tool"].outputSchema)
                listed = await client.call_tool("adt_list_tools", {})
                self.assertFalse(listed.isError)
                entries = listed.structuredContent["result"]
                self.assertEqual({entry["id"] for entry in entries}, set(adt_tools.TOOLS))
                for arguments in ({"tool_id": "unknown"}, {"tool_id": "elf_header"},
                                  {"tool_id": "ghidra_port", "sample": "other-host"}):
                    self.assertTrue((await client.call_tool("adt_run_tool", arguments)).isError)

        asyncio.run(check())

    @unittest.skipUnless(sys.platform == "linux", "Linux file descriptors")
    def test_sample_boundary(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            samples = root / "samples"
            nested = samples / "nested"
            nested.mkdir(parents=True)
            (nested / "- input").write_bytes(b"data")
            with adt_tools.open_input(samples, "nested/- input") as stream:
                self.assertEqual(stream.read(), b"data")
            (root / "outside").write_text("private")
            (samples / "link").symlink_to(root / "outside")
            (samples / "parent").symlink_to(root)
            os.mkfifo(samples / "fifo")
            for name in ("../outside", str(root / "outside"), "link", "parent/outside", "nested", "fifo"):
                with self.subTest(name=name), self.assertRaises((OSError, ValueError)):
                    adt_tools.open_input(samples, name)
            (samples / "thin.a").write_bytes(b"!<thin>\n")
            with patch.object(adt_tools, "SAMPLES", samples), self.assertRaisesRegex(ValueError, "ELF"):
                asyncio.run(adt_tools.adt_run_tool("elf_header", "thin.a"))

    @unittest.skipUnless(sys.platform == "linux", "Linux subprocess limits")
    def test_output_limit_timeout_and_tool_error(self):
        def run(code):
            return asyncio.run(adt_tools.run_native([sys.executable, "-c", code], subprocess.DEVNULL))

        with patch.object(adt_tools, "OUTPUT_LIMIT", 32):
            exact = run("print('x' * 32, end='')")
            self.assertFalse(exact["truncated"])
            large = run("print('x' * 1000000)")
            self.assertTrue(large["truncated"])
            self.assertEqual(large["output"], "x" * 32)
        with patch.object(adt_tools, "TIMEOUT", 0.2):
            self.assertTrue(run("import time; time.sleep(30)")["timed_out"])
        self.assertEqual(run("raise SystemExit(7)")["exit_code"], 7)
