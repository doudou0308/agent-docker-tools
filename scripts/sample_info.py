"""Write a fingerprint and optional file identification for a local sample."""

import argparse
import codecs
from fnmatch import fnmatchcase
import hashlib
import heapq
import json
import os
from pathlib import Path
import re
import stat
import struct
import subprocess
import sys
from tempfile import NamedTemporaryFile
from zipfile import BadZipFile, ZipFile


PROBE_SIZE = 1024 * 1024
ELF_HEADER_BYTES = 64
ZIP_METADATA_BYTES = 512 * 1024
ZIP_ENTRY_LIMIT = 12
ZIP_NAME_LIMIT = 96
SIGNATURES = (
    (b"\x7fELF", "ELF"), (b"MZ", "MZ"), (b"PK\x03\x04", "ZIP"),
    (b"PK\x05\x06", "ZIP"), (b"\x1f\x8b", "gzip"),
    (b"\x89PNG\r\n\x1a\n", "PNG"), (b"%PDF-", "PDF"),
)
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


def inspect_sample(path, *, identify=False, mime_cache=None, elf_details=False, preview_bytes=0):
    if not 0 <= preview_bytes <= PROBE_SIZE:
        raise ValueError(f"preview size must be between 0 and {PROBE_SIZE} bytes")
    digest = hashlib.sha256()
    prefix = b""
    prefix_limit = max(ELF_HEADER_BYTES, preview_bytes) if identify or elf_details or preview_bytes else 0
    with open_sample(path) as stream:
        initial = os.fstat(stream.fileno())
        buffer = memoryview(bytearray(min(PROBE_SIZE, max(ELF_HEADER_BYTES, initial.st_size))))
        size = 0
        while count := stream.readinto(buffer):
            if size < prefix_limit:
                prefix += bytes(buffer[:min(count, prefix_limit - size)])
            digest.update(buffer[:count])
            size += count
        sha256 = digest.hexdigest()
        if preview_bytes:
            preview = sample_preview(stream, prefix, size, preview_bytes)
        if identify:
            mime_type = mime_cache.get(sha256) if mime_cache is not None else None
            if mime_type is None:
                stream.seek(0)
                mime_type = identify_mime(stream)
        final = os.fstat(stream.fileno())
        if (initial.st_size, initial.st_mtime_ns, initial.st_ctime_ns) != (
            final.st_size, final.st_mtime_ns, final.st_ctime_ns,
        ):
            raise OSError(f"sample changed during inspection: {path.name}")
    report = {"name": path.name, "size_bytes": size, "sha256": sha256}
    if identify:
        if mime_cache is not None:
            mime_cache[sha256] = mime_type
        report["mime_type"] = mime_type
    if preview_bytes:
        report.update(preview)
    if identify or elf_details or preview_bytes:
        header = elf_header(prefix)
        architecture = ELF_ARCHITECTURES.get(header["machine"]) if header else None
        if architecture is not None:
            report["architecture"] = architecture
        if elf_details and header is not None:
            report["elf"] = header
        if preview_bytes and header is not None:
            kind = int.from_bytes(prefix[16:18], header["byte_order"])
            report["elf_class"] = f"ELF{header['class_bits']}"
            report["byte_order"] = header["byte_order"] + " endian"
            report["elf_type"] = {0: "NONE", 1: "REL", 2: "EXEC", 3: "DYN", 4: "CORE"}.get(kind, f"0x{kind:04x}")
    return report


def decode_text(raw, *, truncated):
    """Accept a UTF-8 BOM and ignore only an incomplete final character in a clipped preview."""
    return codecs.getincrementaldecoder("utf-8-sig")().decode(raw, final=not truncated)


class _ZipDirectoryReader:
    """Limit metadata reads before ZipFile materializes the entire central directory."""

    def __init__(self, stream):
        self.stream = stream
        self.seek = stream.seek
        self.tell = stream.tell
        self.remaining = ZIP_METADATA_BYTES

    def read(self, size=-1):
        if size > self.remaining:
            raise OverflowError
        data = self.stream.read(self.remaining + 1 if size < 0 else size)
        self.remaining -= len(data)
        if self.remaining < 0:
            raise OverflowError
        return data


def zip_directory(stream):
    try:
        with ZipFile(_ZipDirectoryReader(stream)) as archive:
            infos = archive.infolist()
            names = [info.orig_filename for info in infos[:ZIP_ENTRY_LIMIT]]
            clipped = len(names) < len(infos) or any(len(name) > ZIP_NAME_LIMIT for name in names)
            names = [name if len(name) <= ZIP_NAME_LIMIT else name[:ZIP_NAME_LIMIT - 1] + "…" for name in names]
            return {"entry_count": len(infos), "entries": names, "truncated": clipped}
    except OverflowError:
        return {"error": "ZIP 目录元数据超出读取上限", "truncated": True}
    except (BadZipFile, NotImplementedError, OSError, ValueError, struct.error):
        return {"error": "ZIP 目录无法读取或格式不受支持", "truncated": False}


def sample_preview(stream, prefix, size, preview_bytes):
    signature = next((label for magic, label in SIGNATURES if prefix.startswith(magic)), None)
    preview = {"header_hex": prefix[:32].hex(" "), "signature": signature}
    if signature == "ZIP":
        preview["zip_directory"] = zip_directory(stream)
    truncated = size > preview_bytes
    try:
        text = decode_text(prefix[:preview_bytes], truncated=truncated)
    except UnicodeDecodeError:
        return preview
    if text and all(char.isprintable() or char in "\r\n\t" for char in text):
        preview.update(text_preview=text, text_truncated=truncated)
    return preview


def identify_mime(stream):
    try:
        result = subprocess.run(
            ["file", "-E", "-b", "--mime-type", "-P", f"bytes={PROBE_SIZE}", "-"],
            stdin=stream, capture_output=True,
            check=True, timeout=10, env={**os.environ, "LC_ALL": "C"},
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


def elf_header(prefix):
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
    return {"class_bits": {1: 32, 2: 64}[elf_class],
            "byte_order": {1: "little", 2: "big"}[byte_order], "machine": machine}


def elf_architecture(prefix):
    header = elf_header(prefix)
    return ELF_ARCHITECTURES.get(header["machine"]) if header else None


def format_markdown(report):
    fields = (
        ("Name", json.dumps(report["name"], ensure_ascii=False)[1:-1]),
        ("Size (bytes)", report["size_bytes"]),
        ("SHA-256", report["sha256"]),
        ("MIME type", report["mime_type"]),
        ("ELF architecture", report.get("architecture", "Unknown")),
    )
    if elf := report.get("elf"):
        fields += (
            ("ELF class (bits)", elf["class_bits"]),
            ("ELF byte order", elf["byte_order"]),
            ("ELF machine", elf["machine"]),
        )
    lines = ["# Sample report", "", "| Field | Value |", "| --- | --- |"]
    for label, value in fields:
        cell = re.sub(r"[^\w ./-]", lambda match: f"&#{ord(match[0])};", str(value))
        lines.append(f"| {label} | {cell} |")
    return "\n".join(lines)


def ensure_distinct_output(output, sample):
    try:
        if output.samefile(sample):
            raise OSError(f"report path refers to the sample: {output}")
    except FileNotFoundError:
        pass


def write_report(output, lines, *, overwrite=True):
    if output is None:
        encoding = getattr(sys.stdout, "encoding", None)
        for line in lines:
            # Preserve names even when stdout silently replaces or drops characters.
            if encoding and not line.isascii():
                line = line.encode(encoding, "xmlcharrefreplace").decode(encoding)
            print(line)
        return
    stream = NamedTemporaryFile(mode="w", encoding="utf-8", errors="backslashreplace", newline="\n",
                                dir=output.parent, prefix=".adt-report-", delete=False)
    temporary = Path(stream.name)
    try:
        with stream:
            for line in lines:
                stream.write(line + "\n")
        if overwrite:
            os.replace(temporary, output)
        elif os.name == "nt":
            os.rename(temporary, output)  # Windows rename fails if the destination already exists.
        else:
            os.link(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)


def report_directory(directory, output, *, identify, unique=False, elf_details=False,
                     include=(), exclude=(), recursive=False):
    if output is not None:
        output_dir = output.parent.resolve()
        sample_dir = directory.resolve()
        if output_dir == sample_dir or sample_dir in output_dir.parents:
            raise OSError(f"batch output must be outside the input directory: {output}")
    # A directory sorts before all its descendants. Expand it on demand so
    # "a.txt" still precedes "a/file" without buffering the whole tree.
    pending = [(path.name, path) for path in directory.iterdir()]
    heapq.heapify(pending)
    failed = False
    mime_cache = {} if unique and identify else None

    def records():
        nonlocal failed
        while pending:
            name, sample = heapq.heappop(pending)
            selected = (
                (not include or any(fnmatchcase(sample.name, pattern) for pattern in include))
                and not any(fnmatchcase(sample.name, pattern) for pattern in exclude)
            )
            if not selected and not recursive:
                continue
            try:
                info = sample.lstat()
                if stat.S_ISDIR(info.st_mode):
                    # Windows reports junctions as directories with the reparse point attribute.
                    attributes = getattr(info, "st_file_attributes", 0)
                    if not recursive or attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT:
                        continue
                    for child in sample.iterdir():
                        heapq.heappush(pending, (name + "/" + child.name, child))
                    continue
                if not selected or stat.S_ISLNK(info.st_mode):
                    continue
                report = inspect_sample(
                    sample, identify=identify, mime_cache=mime_cache, elf_details=elf_details,
                )
                report["name"] = name
            except OSError as error:
                failed = True
                report = {"name": name, "error": error.strerror or str(error)}
            yield report

    reports = records()
    if unique:
        by_digest = {}
        inventory = []
        for report in reports:
            digest = report.get("sha256")
            if digest is None:
                inventory.append(report)
            elif digest in by_digest:
                by_digest[digest]["duplicates"].append(report["name"])
            else:
                report["duplicates"] = []
                by_digest[digest] = report
                inventory.append(report)
        reports = inventory
    write_report(output, (json.dumps(report) for report in reports))
    return int(failed)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sample", type=Path)
    parser.add_argument("--batch", action="store_true",
                        help="inspect a directory's immediate files and write one JSON record per line")
    parser.add_argument("--recursive", action="store_true",
                        help="include subdirectories in batch mode and report paths relative to the input directory")
    parser.add_argument("--unique", action="store_true", help="group batch files by SHA-256")
    parser.add_argument("--include", action="append", metavar="GLOB", default=[],
                        help="include batch filenames matching any supplied case-sensitive pattern")
    parser.add_argument("--exclude", action="append", metavar="GLOB", default=[],
                        help="skip matching batch filenames even when included")
    parser.add_argument("--expect-sha256", metavar="HEX", help="return 1 if the single file's SHA-256 differs")
    parser.add_argument("--identify", action="store_true", help="include a MIME type (requires file)")
    parser.add_argument("--elf-details", action="store_true", help="include class, byte order and machine for ELF files")
    parser.add_argument("--format", choices=("json", "markdown"), default="json",
                        help="report format (Markdown includes identification)")
    parser.add_argument("--output", type=Path, help="write the report to a file instead of stdout")
    args = parser.parse_args()
    if (args.include or args.exclude) and not args.batch:
        parser.error("--include and --exclude require --batch")
    if args.expect_sha256 is not None:
        if args.batch:
            parser.error("--expect-sha256 requires a single file")
        if not re.fullmatch(r"[0-9a-fA-F]{64}", args.expect_sha256):
            parser.error("--expect-sha256 requires 64 hexadecimal digits")
    if args.batch and args.format == "markdown":
        parser.error("--batch writes JSON Lines and cannot be used with Markdown")
    if args.unique and not args.batch:
        parser.error("--unique requires --batch")
    if args.recursive and not args.batch:
        parser.error("--recursive requires --batch")
    try:
        if args.batch:
            status = report_directory(
                args.sample, args.output, identify=args.identify, unique=args.unique, elf_details=args.elf_details,
                include=args.include, exclude=args.exclude, recursive=args.recursive,
            )
        else:
            if args.output is not None:
                ensure_distinct_output(args.output, args.sample)
            report = inspect_sample(
                args.sample, identify=args.identify or args.format == "markdown", elf_details=args.elf_details,
            )
            contents = format_markdown(report) if args.format == "markdown" else json.dumps(report)
            write_report(args.output, (contents,))
            status = 0
            if args.expect_sha256 is not None and report["sha256"] != args.expect_sha256.lower():
                print(f"SHA-256 mismatch: expected {args.expect_sha256}, got {report['sha256']}", file=sys.stderr)
                status = 1
    except OSError as error:
        parser.exit(1, f"{error}\n")
    parser.exit(status)
