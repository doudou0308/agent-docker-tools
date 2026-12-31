import asyncio
from datetime import timedelta
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


@unittest.skipUnless(importlib.util.find_spec("mcp"), "MCP SDK is needed for the stdio smoke test")
class ReportMcpTests(unittest.TestCase):
    def test_static_cli_and_mcp_enforce_same_policy(self):
        asyncio.run(self.check_static_policy())

    async def check_static_policy(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "samples").mkdir()
            (root / "reports").mkdir()
            log = root / "audit.jsonl"
            args = [str(ROOT / "scripts" / "report_mcp.py"), "--samples-dir", str(root / "samples"),
                    "--reports-dir", str(root / "reports"), "--audit-log", str(log)]
            cli = subprocess.run([sys.executable, *args, "--run-static", "file_type", "../outside.txt"],
                                 capture_output=True, check=False, timeout=10)
            self.assertEqual(cli.returncode, 2)
            self.assertEqual(json.loads(cli.stdout)["policy_reason"], "invalid_sample")
            params = StdioServerParameters(command=sys.executable, args=[*args, "--static-tools"])
            async with stdio_client(params) as (read, write), ClientSession(read, write) as client:
                await client.initialize()
                model = next(tool for tool in (await client.list_tools()).tools if tool.name == "adt_run_static")
                self.assertFalse(model.annotations.readOnlyHint)
                reply = await client.call_tool("adt_run_static", {
                    "request": {"tool_id": "file_type", "sample": "../outside.txt"},
                })
                self.assertFalse(reply.isError)
                self.assertEqual(reply.structuredContent["policy_reason"], "invalid_sample")
            events = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
            self.assertEqual([event["reason"] for event in events], ["invalid_sample", "invalid_sample"])
            self.assertNotIn("outside.txt", log.read_text(encoding="utf-8"))

    def test_stdio_reports_only_files_inside_samples(self):
        asyncio.run(self.check_stdio())

    async def check_stdio(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            samples = root / "samples"
            samples.mkdir()
            reports = root / "reports"
            reports.mkdir()
            nested = reports / "case"
            nested.mkdir()
            (nested / "a.md").write_text("xxx样!", encoding="utf-8")
            (nested / "b.txt").write_text("second", encoding="utf-8")
            (nested / ".hidden.txt").touch()
            audit = root / "audit.jsonl"
            report_name = "报告.md"
            (reports / report_name).write_bytes(b"x" * 40000)
            (reports / "boundary.txt").write_bytes(b"x" * 32767 + "样本".encode())
            for index in range(100):
                (reports / f"a-{index:03d}.txt").touch()
            (reports / "skip.elf").touch()
            (reports / ".private.jsonl").write_bytes(b"private")
            name = "样本.txt"
            (samples / name).write_bytes(b"report fixture")
            external = root / "external"
            external.write_bytes(b"outside")
            if os.name != "nt":
                (samples / "external link").symlink_to(external)
                (reports / "external.md").symlink_to(external)
                (reports / "hidden.md").symlink_to(reports / ".private.jsonl")
                os.mkfifo(reports / "pipe.txt")
                (reports / "case-link").symlink_to(nested, target_is_directory=True)
            params = StdioServerParameters(
                command=sys.executable,
                args=[str(ROOT / "scripts" / "report_mcp.py"), "--samples-dir", str(samples),
                      "--reports-dir", str(reports), "--audit-log", str(audit),
                      "--container", "adt-reports-mcp-test-unavailable"],
                cwd=root,
            )
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write, read_timeout_seconds=timedelta(seconds=10)) as client:
                    await client.initialize()
                    tools = (await client.list_tools()).tools
                    self.assertCountEqual(
                        [tool.name for tool in tools],
                        ["adt_identify", "adt_list_reports", "adt_get", "adt_status", "adt_capabilities"],
                    )
                    self.assertTrue(all(tool.annotations.readOnlyHint for tool in tools))
                    caps = (await client.call_tool("adt_capabilities", {})).structuredContent
                    self.assertEqual(caps["report_min_preview_bytes"], 4)
                    self.assertEqual(caps["report_preview_bytes"], 32768)
                    self.assertEqual(caps["report_list_max_entries"], 100)
                    page = (await client.call_tool("adt_list_reports", {})).structuredContent
                    self.assertEqual(len(page["reports"]), 100)
                    self.assertTrue(page["truncated"])
                    tail = await client.call_tool("adt_list_reports", {"after": page["reports"][-1]})
                    self.assertEqual(tail.structuredContent, {
                        "reports": ["boundary.txt", report_name], "truncated": False,
                    })
                    subdir = await client.call_tool("adt_list_reports", {"directory": "case"})
                    self.assertEqual(subdir.structuredContent, {
                        "reports": ["case/a.md", "case/b.txt"], "truncated": False,
                    })
                    subdir_tail = await client.call_tool(
                        "adt_list_reports", {"directory": "case", "after": "case/a.md", "limit": 1},
                    )
                    self.assertEqual(subdir_tail.structuredContent["reports"], ["case/b.txt"])
                    bounded = await client.call_tool("adt_list_reports", {"directory": "case", "limit": 1})
                    self.assertEqual(bounded.structuredContent, {"reports": ["case/a.md"], "truncated": True})
                    for limit in (0, 101):
                        denied_limit = await client.call_tool("adt_list_reports", {"limit": limit})
                        self.assertTrue(denied_limit.isError)
                    discovered = await client.call_tool("adt_get", {"report": "case/b.txt"})
                    self.assertEqual(discovered.structuredContent["text"], "second")
                    small = (await client.call_tool(
                        "adt_get", {"report": "case/a.md", "offset_bytes": 0, "max_bytes": 4},
                    )).structuredContent
                    self.assertEqual((small["text"], small["next_offset_bytes"]), ("xxx", 3))
                    remainder = (await client.call_tool("adt_get", {
                        "report": "case/a.md", "offset_bytes": 3, "max_bytes": 4, "revision": small["revision"],
                    })).structuredContent
                    self.assertEqual((remainder["text"], remainder["next_offset_bytes"]), ("样!", None))
                    for maximum in (3, 32769):
                        invalid_budget = await client.call_tool(
                            "adt_get", {"report": "case/a.md", "max_bytes": maximum},
                        )
                        self.assertTrue(invalid_budget.isError)
                    invalid_directories = ["../reports", str(reports), ".hidden"]
                    if os.name != "nt":
                        invalid_directories.append("case-link")
                    for directory in invalid_directories:
                        result = await client.call_tool("adt_list_reports", {"directory": directory})
                        self.assertTrue(result.isError, directory)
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
                    else:
                        stream = await client.call_tool("adt_identify", {"sample": name + ":data"})
                        self.assertTrue(stream.isError)
                        self.assertIn("ordinary file", stream.content[0].text)
                    for sample in denied:
                        result = await client.call_tool("adt_identify", {"sample": sample})
                        self.assertTrue(result.isError)
                    result = await client.call_tool("adt_get", {"report": report_name})
                    self.assertFalse(result.isError)
                    self.assertEqual(result.structuredContent, {
                        "report": report_name, "text": "x" * 32768, "truncated": True,
                    })
                    denied_reports = [".private.jsonl", "../external", str(reports / report_name)]
                    boundary = await client.call_tool("adt_get", {"report": "boundary.txt"})
                    self.assertEqual(boundary.structuredContent["text"], "x" * 32767)
                    self.assertTrue(boundary.structuredContent["truncated"])
                    first_page = await client.call_tool("adt_get", {"report": "boundary.txt", "offset_bytes": 0})
                    offset = first_page.structuredContent["next_offset_bytes"]
                    revision = first_page.structuredContent["revision"]
                    self.assertEqual(offset, 32767)
                    next_page = await client.call_tool("adt_get", {
                        "report": "boundary.txt", "offset_bytes": offset, "revision": revision,
                    })
                    self.assertEqual(next_page.structuredContent, {
                        "report": "boundary.txt", "text": "样本", "truncated": False, "next_offset_bytes": None,
                        "revision": revision,
                    })
                    replacement = reports / "replacement"
                    replacement.write_bytes(b"B" * 32773)
                    replacement.replace(reports / "boundary.txt")
                    stale = await client.call_tool("adt_get", {
                        "report": "boundary.txt", "offset_bytes": offset, "revision": revision,
                    })
                    self.assertTrue(stale.isError)
                    self.assertIn("revision changed", stale.content[0].text)
                    invalid_offset = await client.call_tool("adt_get", {"report": "boundary.txt", "offset_bytes": -1})
                    self.assertTrue(invalid_offset.isError)
                    if os.name != "nt":
                        denied_reports.extend(["external.md", "hidden.md", "pipe.txt"])
                    for report in denied_reports:
                        result = await client.call_tool("adt_get", {"report": report})
                        self.assertTrue(result.isError)
                    status = await client.call_tool("adt_status", {})
                    self.assertFalse(status.isError)
                    state = status.structuredContent
                    self.assertTrue(state.get("error") or state["state"] == "missing")
            events = [json.loads(line) for line in audit.read_text(encoding="utf-8").splitlines()]
            self.assertTrue(any(event["tool"] == "adt_get" and event["success"] for event in events))
            self.assertTrue(any(event["tool"] == "adt_get" and not event["success"] for event in events))
            self.assertTrue(all(set(event) == {"tool", "timestamp", "elapsed_ms", "success"}
                                for event in events))
