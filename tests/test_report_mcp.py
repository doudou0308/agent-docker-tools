import asyncio
from datetime import timedelta
import hashlib
import importlib.util
import os
from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(importlib.util.find_spec("mcp"), "MCP SDK is needed for the stdio smoke test")
class ReportMcpTests(unittest.TestCase):
    def test_stdio_reports_only_files_inside_samples(self):
        asyncio.run(self.check_stdio())

    async def check_stdio(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            samples = root / "samples"
            samples.mkdir()
            name = "样本.txt"
            (samples / name).write_bytes(b"report fixture")
            external = root / "external"
            external.write_bytes(b"outside")
            if os.name != "nt":
                (samples / "external link").symlink_to(external)
            params = StdioServerParameters(
                command=sys.executable,
                args=["-m", "scripts.report_mcp", "--samples-dir", str(samples)],
                cwd=ROOT,
            )
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=10)) as client:
                    await client.initialize()
                    tools = (await client.list_tools()).tools
                    self.assertEqual([tool.name for tool in tools], ["adt_identify"])
                    self.assertTrue(tools[0].annotations.readOnlyHint)
                    result = await client.call_tool("adt_identify", {"sample": name})
                    self.assertFalse(result.isError)
                    self.assertEqual(result.structuredContent, {
                        "name": name,
                        "size_bytes": 14,
                        "sha256": hashlib.sha256(b"report fixture").hexdigest(),
                    })
                    denied = ["../external", str(external)]
                    if os.name != "nt":
                        denied.append("external link")
                    for sample in denied:
                        result = await client.call_tool("adt_identify", {"sample": sample})
                        self.assertTrue(result.isError)
