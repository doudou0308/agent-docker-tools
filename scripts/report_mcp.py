"""Expose read-only local sample reports over MCP stdio."""

import argparse
from pathlib import Path

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

from scripts.sample_info import inspect_sample


def create_server(samples: Path) -> FastMCP:
    root = samples.resolve()
    server = FastMCP("agent-docker-tools-reports")

    @server.tool(annotations=ToolAnnotations(readOnlyHint=True, openWorldHint=False))
    def adt_identify(sample: str, identify: bool = False) -> dict[str, str | int]:
        """Return size and SHA-256 for a file relative to the samples directory.

        Set identify to include MIME type and recognized ELF architecture.
        """
        relative = Path(sample)
        if relative.anchor or ".." in relative.parts:
            raise ValueError("sample must be a path relative to the samples directory")
        try:
            path = (root / relative).resolve(strict=True)
        except (OSError, RuntimeError) as error:
            raise ValueError("sample could not be resolved") from error
        if not path.is_relative_to(root):
            raise ValueError("sample must resolve inside the samples directory")
        try:
            return inspect_sample(path, identify=identify)
        except OSError as error:
            raise ValueError(error.strerror or str(error).replace(str(path), sample)) from error

    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples-dir", type=Path, default=Path(__file__).resolve().parents[1] / "samples",
                        help="directory the server may read")
    create_server(parser.parse_args().samples_dir).run(transport="stdio")
