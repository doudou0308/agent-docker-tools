"""Assemble the standalone core source archive."""

import argparse
import hashlib
import os
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE_ROOT = "agent-docker-tools-core"
FILES = {
    "docs/operations.md": "docs/operations.md",
    ".dockerignore": ".dockerignore",
    "Dockerfile": "Dockerfile",
    "docker/Dockerfile.offline": "docker/Dockerfile.offline",
    "LICENSE": "LICENSE",
    "README.md": "docs/core-release.md",
    "agent-work/.mcp.json": "agent-work/.mcp.json",
    "agent-work/README.md": "agent-work/README.md",
    "agent-work/adt-toolbox-kali.mcp.json": "agent-work/adt-toolbox-kali.mcp.json",
    "agent-work/dsh-registration.yml": "agent-work/dsh-registration.yml",
    "docker/compose/hardened.yml": "docker/compose/hardened.yml",
    "docker/compose/offline.yml": "docker/compose/offline.yml",
    "compose.yml": "docker-compose.yml",
    "docker/compose/debug.yml": "docker/compose/debug.yml",
    "docker-compose.yml": "docker-compose.yml",
    "docker/adt_tools.py": "docker/adt_tools.py",
    "docker/entrypoint.sh": "docker/entrypoint.sh",
    "docker/healthcheck.py": "docker/healthcheck.py",
    "docker/mcp_relay.py": "docker/mcp_relay.py",
    "docker/licenses/ghidra-mcp.LICENSE": "docker/licenses/ghidra-mcp.LICENSE",
    "docker/licenses/ghidra-mcp.NOTICE": "docker/licenses/ghidra-mcp.NOTICE",
    "docker/stop-children.sh": "docker/stop-children.sh",
    "scripts/compare_manifests.py": "scripts/compare_manifests.py",
    "scripts/manifest_review.html": "scripts/manifest_review.html",
    "scripts/analysis_smoke.py": "scripts/analysis_smoke.py",
    "scripts/rexec.py": "scripts/rexec.py",
    "scripts/history_report.py": "scripts/history_report.py",
    "scripts/manifest_history.py": "scripts/manifest_history.py",
    "scripts/manifest_history.html": "scripts/manifest_history.html",
    "scripts/report_mcp.py": "scripts/report_mcp.py",
    "scripts/static_gateway.py": "scripts/static_gateway.py",
    "scripts/sample_bundle.py": "scripts/sample_bundle.py",
    "scripts/sample_info.py": "scripts/sample_info.py",
}


def hash_archive(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def package(output: Path) -> str:
    contents = {
        destination: (ROOT / source).read_bytes().replace(b"\r\n", b"\n")
        for destination, source in FILES.items()
    }
    for directory in ("samples", "ctf-solutions"):
        contents[f"{directory}/.gitkeep"] = b""
    contents["SHA256SUMS"] = "".join(
        f"{hashlib.sha256(content).hexdigest()}  {name}\n"
        for name, content in sorted(contents.items())
    ).encode("ascii")

    output.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=output.parent, prefix=".adt-core-", delete=False) as handle:
        temporary = Path(handle.name)
    try:
        with ZipFile(temporary, "w") as archive:
            for name, content in sorted(contents.items()):
                entry = ZipInfo(f"{ARCHIVE_ROOT}/{name}")
                entry.create_system = 3
                mode = 0o755 if content.startswith(b"#!") else 0o644
                entry.external_attr = (0o100000 | mode) << 16
                archive.writestr(entry, content, compress_type=ZIP_DEFLATED, compresslevel=9)
        checksum = hash_archive(temporary)
        os.replace(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)
    return checksum


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="path to the source ZIP")
    parser.add_argument("--verify", metavar="SHA256", help="check an existing ZIP against a release checksum")
    args = parser.parse_args()
    if args.archive.suffix.lower() != ".zip":
        parser.error("archive must have a .zip extension")
    # Preserve the exact filename when the checksum is redirected to a file.
    sys.stdout.reconfigure(encoding="utf-8", errors="surrogateescape", newline="\n")
    try:
        if args.verify is None:
            print(f"{package(args.archive)}  {args.archive.name}")
        else:
            if not re.fullmatch(r"[0-9a-fA-F]{64}", args.verify):
                parser.error("--verify expects a 64-character hexadecimal SHA-256")
            if hash_archive(args.archive) != args.verify.lower():
                parser.exit(1, f"{args.archive.name}: SHA-256 mismatch\n")
            print(f"{args.archive.name}: OK")
    except OSError as error:
        parser.exit(1, f"{error}\n")
