"""Run inside a healthy core container with the release-check sample fixtures."""

import asyncio
import hashlib
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def main():
    params = StdioServerParameters(command="adt-tools", args=["mcp"])
    async with stdio_client(params) as (read, write), ClientSession(read, write) as client:
        await client.initialize()
        index = await client.call_tool("adt_list_tools", {})
        entries = index.structuredContent["result"]
        assert all(entry["available"] for entry in entries), entries
        digest = hashlib.sha256(Path("/root/challenges/sample.txt").read_bytes()).hexdigest()
        cases = {
            "file_type": ("sample.txt", "ASCII text"),
            "sha256": ("sample.txt", digest),
            "hex_header": ("sample.txt", "00000000:"),
            "strings": ("sample.txt", "plain text fixture"),
            "elf_header": ("toolbox.elf", "ELF64"),
            "elf_sections": ("toolbox.elf", ".text"),
            "elf_segments": ("toolbox.elf", "LOAD"),
            "elf_dynamic": ("toolbox.elf", "(NEEDED)"),
            "elf_notes": ("toolbox.elf", "Build ID"),
            "archive_list": ("toolbox.tar", "sample.txt"),
            "json_shape": ("toolbox.json", '["demo"]'),
            "ghidra_port": (None, "8766/tcp open"),
        }
        assert set(cases) == {entry["id"] for entry in entries}
        for name, (sample, expected) in cases.items():
            args = {"tool_id": name}
            if sample:
                args["sample"] = sample
            response = await client.call_tool("adt_run_tool", args)
            assert not response.isError, response.content
            result = response.structuredContent
            assert result["exit_code"] == 0 and not result["truncated"] and not result["timed_out"], result
            assert expected in " ".join(result["output"].split()), result
        invalid = await client.call_tool("adt_run_tool", {"tool_id": "json_shape", "sample": "sample.txt"})
        assert invalid.structuredContent["exit_code"] != 0, invalid
        empty = await client.call_tool("adt_run_tool", {"tool_id": "json_shape", "sample": "empty.json"})
        assert empty.structuredContent["exit_code"] != 0, empty
        for filename, expected in (("array.json", '{"length":2}'), ("null.json", '"null"')):
            response = await client.call_tool("adt_run_tool", {"tool_id": "json_shape", "sample": filename})
            assert not response.isError, response.content
            result = response.structuredContent
            assert result["exit_code"] == 0 and result["output"].strip() == expected, result
        multiple = await client.call_tool("adt_run_tool", {"tool_id": "json_shape", "sample": "multiple.json"})
        assert not multiple.isError, multiple.content
        result = multiple.structuredContent
        assert result["exit_code"] != 0 and "expected exactly one JSON value" in result["output"], result
        assert not result["output"].startswith("["), result


if __name__ == "__main__":
    asyncio.run(main())
