"""Write a fingerprint and optional file identification for a local sample."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import struct
import subprocess
from tempfile import NamedTemporaryFile


PROBE_SIZE = 1024 * 1024
ELF_ARCHITECTURES = {
    3: "x86",
    8: "mips",
    20: "powerpc",
    21: "powerpc64",
    22: "s390",
    40: "arm",
    62: "x86_64",
    183: "aarch64",
    243: "riscv",
    258: "loongarch",
}


def open_sample(path):
    if not path.is_file():
        raise OSError(f"expected a regular file: {path}")

    def open_without_blocking(name, flags):
        return os.open(name, flags | getattr(os, "O_NONBLOCK", 0))

    stream = open(path, "rb", buffering=0, opener=open_without_blocking)
    try:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise OSError(f"expected a regular file: {path}")
    except BaseException:
        stream.close()
        raise
    return stream


def fingerprint(path):
    """Return the fields supported by the original JSON fingerprint API."""
    return inspect_sample(path)


def inspect_sample(path, *, identify=False):
    digest = hashlib.sha256()
    with open_sample(path) as stream:
        prefix = stream.read(PROBE_SIZE)
        digest.update(prefix)
        size = len(prefix)
        while True:
            block = stream.read(PROBE_SIZE)
            if not block:
                break
            digest.update(block)
            size += len(block)
        if identify:
            stream.seek(0)
            mime_type = identify_mime(stream)
    report = {"name": path.name, "size_bytes": size, "sha256": digest.hexdigest()}
    if identify:
        report["mime_type"] = mime_type
        architecture = elf_architecture(prefix)
        if architecture is not None:
            report["architecture"] = architecture
    return report


def identify_mime(stream):
    try:
        result = subprocess.run(
            ["file", "-E", "-b", "--mime-type", "-P", f"bytes={PROBE_SIZE}", "-"],
            stdin=stream, capture_output=True,
            check=True, timeout=10,
        )
    except FileNotFoundError as error:
        raise OSError("file identification requires the 'file' command") from error
    except subprocess.CalledProcessError as error:
        message = (error.stderr or error.stdout).decode("utf-8", errors="replace").strip()
        raise OSError(f"file identification failed: {message or error.returncode}") from error
    except subprocess.TimeoutExpired as error:
        raise OSError("file identification timed out") from error
    mime_type = result.stdout.decode("utf-8", errors="replace").strip()
    return mime_type or "application/octet-stream"


def elf_architecture(prefix):
    if len(prefix) < 16 or prefix[:4] != b"\x7fELF" or prefix[6] != 1:
        return None
    elf_class, byte_order = prefix[4:6]
    layout = {1: "HHIIIIIHHHHHH", 2: "HHIQQQIHHHHHH"}.get(elf_class)
    endian = {1: "<", 2: ">"}.get(byte_order)
    if layout is None or endian is None:
        return None
    header = struct.Struct(endian + layout)
    if len(prefix) < 16 + header.size:
        return None
    _, machine, version, _, _, _, _, header_size, *_ = header.unpack_from(prefix, 16)
    if version != 1 or header_size != 16 + header.size:
        return None
    return ELF_ARCHITECTURES.get(machine)


def format_markdown(report):
    fields = (
        ("Name", json.dumps(report["name"], ensure_ascii=False)[1:-1]),
        ("Size (bytes)", report["size_bytes"]),
        ("SHA-256", report["sha256"]),
        ("MIME type", report["mime_type"]),
        ("ELF architecture", report.get("architecture", "Unknown")),
    )
    lines = ["# Sample report", "", "| Field | Value |", "| --- | --- |"]
    for label, value in fields:
        cell = re.sub(r"[^\w .-]", lambda match: f"&#{ord(match[0])};", str(value))
        lines.append(f"| {label} | {cell} |")
    return "\n".join(lines)


def write_report(output, sample, contents):
    try:
        if output.samefile(sample):
            raise OSError(f"report path refers to the sample: {output}")
    except FileNotFoundError:
        pass
    stream = NamedTemporaryFile(mode="w", encoding="utf-8", errors="backslashreplace", newline="\n",
                                dir=output.parent, prefix=f".{output.name}.", delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            stream.write(contents + "\n")
        os.replace(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sample", type=Path)
    parser.add_argument("--identify", action="store_true", help="include a MIME type (requires file)")
    parser.add_argument("--format", choices=("json", "markdown"), default="json",
                        help="report format (Markdown includes identification)")
    parser.add_argument("--output", type=Path, help="write the report to a file instead of stdout")
    args = parser.parse_args()
    try:
        report = inspect_sample(args.sample, identify=args.identify or args.format == "markdown")
        contents = format_markdown(report) if args.format == "markdown" else json.dumps(report)
        if args.output is None:
            print(contents)
        else:
            write_report(args.output, args.sample, contents)
    except OSError as error:
        parser.exit(1, f"{error}\n")
