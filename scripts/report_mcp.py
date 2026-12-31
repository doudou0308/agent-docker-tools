"""Expose read-only local analysis tools over MCP stdio."""

import argparse
import codecs
import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import time
from contextlib import ExitStack, contextmanager, nullcontext
from datetime import datetime, timezone
from functools import wraps
from heapq import nsmallest
from pathlib import Path
from threading import Lock
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations

if __package__:
    from .sample_info import inspect_sample, open_sample
    from .static_gateway import run_static
else:
    from sample_info import inspect_sample, open_sample
    from static_gateway import run_static


REPORT_LIMIT = 32768
MIN_REPORT_BYTES = 4
REPORT_LIST_LIMIT = 100
REPORT_SUFFIXES = {".json", ".jsonl", ".md", ".txt"}
ROOT = Path(__file__).resolve().parents[1]
READ_ONLY = ToolAnnotations(readOnlyHint=True, openWorldHint=False)


def container_name(value):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]*", value):
        raise ValueError("invalid Docker container name")
    return value


def resolve_file(root, name):
    relative = Path(name)
    if not relative.parts or relative.anchor or ".." in relative.parts:
        raise ValueError("path must be relative to its configured directory")
    if os.name == "nt" and any(":" in part for part in relative.parts):
        raise ValueError("path must name an ordinary file")
    try:
        path = (root / relative).resolve(strict=True)
    except (OSError, RuntimeError) as error:
        raise ValueError("file could not be resolved") from error
    if not path.is_relative_to(root):
        raise ValueError("file must resolve inside its configured directory")
    return path


@contextmanager
def scan_report_directory(root, directory):
    relative = Path(directory)
    if relative.anchor or any(part.startswith(".") for part in relative.parts):
        raise ValueError("directory must be relative and visible inside the report root")
    with ExitStack() as stack:
        if os.name == "nt":
            folder = root
            for part in relative.parts:
                if ":" in part:
                    raise ValueError("directory must name an ordinary directory")
                folder /= part
                info = folder.lstat()
                if not stat.S_ISDIR(info.st_mode) or info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                    raise ValueError("directory must not be a link")
        else:
            flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
            folder = os.open(root, flags)
            stack.callback(os.close, folder)
            for part in relative.parts:
                folder = os.open(part, flags, dir_fd=folder)
                stack.callback(os.close, folder)
        with os.scandir(folder) as entries:
            yield relative, entries


@contextmanager
def open_report(root, path):
    if os.name == "nt":
        with open_sample(path) as stream:
            yield stream
        return

    # Anchor the open to the report directory when a container can write there.
    # Replacing a checked path component with a symlink must not redirect a read.
    directories = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    folder = os.open(root, directories)
    try:
        parts = path.relative_to(root).parts
        for part in parts[:-1]:
            child = os.open(part, directories, dir_fd=folder)
            os.close(folder)
            folder = child
        fd = os.open(parts[-1], os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=folder)
        with os.fdopen(fd, "rb") as stream:
            if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
                raise OSError("expected a regular file")
            yield stream
    finally:
        os.close(folder)


def report_revision(stream):
    info = os.fstat(stream.fileno())
    fields = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
    return hashlib.sha256(repr(fields).encode("ascii")).hexdigest()


def read_report(root, path, offset=0, revision=None, *, max_bytes=REPORT_LIMIT):
    with open_report(root, path) as stream:
        before = report_revision(stream)
        if revision is not None and revision != before:
            raise ValueError("report revision changed; restart at offset zero")
        stream.seek(offset)
        data = stream.read(max_bytes + 1)
        if report_revision(stream) != before:
            raise ValueError("report changed during reading; retry from offset zero")
        return data, before


def create_server(samples: Path, reports: Path = ROOT / "ctf-solutions",
                  container: str = "agent-docker-tools", audit=None, *, static_tools=False) -> FastMCP:
    samples, reports = samples.resolve(), reports.resolve()
    container_name(container)
    server = FastMCP("agent-docker-tools-reports")
    audit_lock = Lock()
    if static_tools:
        if audit is None:
            raise ValueError("static tools require a host audit log")

        @server.tool(annotations=ToolAnnotations(readOnlyHint=False, openWorldHint=False))
        def adt_run_static(request: dict[str, Any]) -> dict[str, Any]:
            """Run a static sample check in a networkless container. Supply only tool_id and sample."""
            return run_static(request, samples, audit, audit_lock)

    def record(tool):
        if audit is None:
            return tool

        @wraps(tool)
        def call(*args, **kwargs):
            start = time.monotonic()
            success = False
            try:
                result = tool(*args, **kwargs)
                success = "error" not in result
                return result
            finally:
                entry = {
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "tool": tool.__name__,
                    "success": success,
                    "elapsed_ms": round(1000 * (time.monotonic() - start)),
                }
                with audit_lock:
                    audit.write(json.dumps(entry) + "\n")
                    audit.flush()
        return call

    @server.tool(annotations=READ_ONLY)
    @record
    def adt_identify(sample: str, identify: bool = False) -> dict[str, str | int]:
        """Return size and SHA-256 for a file relative to the samples directory.

        Set identify to include MIME type and recognized ELF architecture.
        """
        path = resolve_file(samples, sample)
        try:
            return inspect_sample(path, identify=identify)
        except OSError as error:
            raise ValueError(error.strerror or str(error).replace(str(path), sample)) from error

    @server.tool(annotations=READ_ONLY)
    @record
    def adt_list_reports(after: str = "", directory: str = "",
                         limit: int = REPORT_LIST_LIMIT) -> dict[str, list[str] | bool]:
        """List visible text reports at the report root or inside a named subdirectory.

        Paths are relative to the report root and sorted by name. For the next
        page, pass the same directory and the last returned path as after.
        """
        if not 1 <= limit <= REPORT_LIST_LIMIT:
            raise ValueError(f"limit must be between 1 and {REPORT_LIST_LIMIT}")
        try:
            with scan_report_directory(reports, directory) as (relative, entries):
                paths = ((relative / entry.name).as_posix() for entry in entries
                    if not entry.name.startswith(".")
                    and Path(entry.name).suffix.lower() in REPORT_SUFFIXES
                    and entry.is_file(follow_symlinks=False)
                )
                names = nsmallest(limit + 1, (path for path in paths if path > after))
        except OSError as error:
            raise ValueError("reports directory could not be listed") from error
        return {"reports": names[:limit], "truncated": len(names) > limit}

    @server.tool(annotations=READ_ONLY)
    @record
    def adt_get(report: str, offset_bytes: int | None = None,
                revision: str | None = None,
                max_bytes: int = REPORT_LIMIT) -> dict[str, str | int | bool | None]:
        """Read a local text report. Set offset_bytes=0 to start a paginated read."""
        if not MIN_REPORT_BYTES <= max_bytes <= REPORT_LIMIT:
            raise ValueError(f"max_bytes must be between {MIN_REPORT_BYTES} and {REPORT_LIMIT}")
        if offset_bytes is not None and not 0 <= offset_bytes <= sys.maxsize:
            raise ValueError("offset_bytes must be a non-negative file offset")
        if revision is not None and offset_bytes is None:
            raise ValueError("revision requires offset_bytes")
        def validate_report_path(relative):
            if relative.suffix.lower() not in REPORT_SUFFIXES or any(
                part.startswith(".") for part in relative.parts
            ):
                raise ValueError("report must be a visible JSON, JSONL, Markdown, or text file")

        relative = Path(report)
        validate_report_path(relative)
        path = resolve_file(reports, report)
        validate_report_path(path.relative_to(reports))
        try:
            data, current_revision = read_report(
                reports, path, offset_bytes or 0, revision, max_bytes=max_bytes,
            )
        except OSError as error:
            raise ValueError("report could not be read") from error
        truncated = len(data) > max_bytes
        decoder = codecs.getincrementaldecoder("utf-8")("replace")
        result = {
            "report": report,
            "text": decoder.decode(data[:max_bytes], final=not truncated),
            "truncated": truncated,
        }
        if offset_bytes is not None:
            pending, _ = decoder.getstate()
            result["next_offset_bytes"] = offset_bytes + max_bytes - len(pending) if truncated else None
            result["revision"] = current_revision
        return result

    @server.tool(annotations=READ_ONLY)
    @record
    def adt_status() -> dict[str, str | bool]:
        """Read the configured local container's state and health summary."""
        try:
            result = subprocess.run(
                ["docker", "container", "ls", "--all", "--filter", f"name=^/{re.escape(container)}$",
                 "--format", "{{.State}}\t{{.Status}}"],
                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=5,
            )
        except (OSError, subprocess.TimeoutExpired):
            return {"container": container, "error": "Docker is unavailable or did not respond"}
        if result.returncode:
            return {"container": container, "error": "Docker could not list containers"}
        rows = result.stdout.splitlines()
        if not rows:
            return {"container": container, "running": False, "state": "missing", "status": ""}
        if len(rows) != 1 or "\t" not in rows[0]:
            return {"container": container, "error": "Docker returned unexpected container status"}
        state, status = rows[0].split("\t", 1)
        return {"container": container, "running": state == "running", "state": state,
                "status": status}

    @server.tool(annotations=READ_ONLY)
    @record
    def adt_capabilities() -> dict[str, str | int | bool]:
        """Describe the local report listing and preview limits and optional dependencies."""
        return {
            "report_preview_bytes": REPORT_LIMIT,
            "report_min_preview_bytes": MIN_REPORT_BYTES,
            "report_list_max_entries": REPORT_LIST_LIMIT,
            "docker_cli_available": shutil.which("docker") is not None,
            "mime_detection_available": shutil.which("file") is not None,
            "transport": "stdio",
        }

    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--samples-dir", type=Path, default=ROOT / "samples",
                        help="directory the server may read")
    parser.add_argument("--reports-dir", type=Path, default=ROOT / "ctf-solutions",
                        help="directory containing text reports")
    parser.add_argument("--container", default=os.environ.get("ADT_CONTAINER") or "agent-docker-tools",
                        help="container queried by adt_status")
    parser.add_argument("--audit-log", type=Path, help="optional host-only JSONL audit path")
    parser.add_argument("--static-tools", action="store_true", help="enable the audited offline static tool")
    parser.add_argument("--run-static", nargs=2, metavar=("TOOL", "SAMPLE"),
                        help="run one audited offline static check and print JSON")
    args = parser.parse_args()
    if (args.static_tools or args.run_static) and not args.audit_log:
        parser.error("static tools require --audit-log outside samples and reports")
    try:
        container_name(args.container)
    except ValueError as error:
        parser.error(str(error))
    if args.audit_log and any(
        args.audit_log.resolve().is_relative_to(root.resolve())
        for root in (args.samples_dir, args.reports_dir)
    ):
        parser.error("--audit-log must be outside the samples and reports directories")
    audit_context = args.audit_log.open("a", encoding="utf-8") if args.audit_log else nullcontext()
    with audit_context as audit:
        if args.run_static:
            tool_id, sample = args.run_static
            result = run_static({"tool_id": tool_id, "sample": sample}, args.samples_dir.resolve(), audit, Lock())
            print(json.dumps(result, ensure_ascii=True))
            sys.exit(2 if "policy_reason" in result else int(
                "error" in result or bool(result.get("exit_code")) or result.get("timed_out") or result.get("truncated")
            ))
        create_server(args.samples_dir, args.reports_dir, args.container, audit,
                      static_tools=args.static_tools).run(transport="stdio")
