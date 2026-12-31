"""Verify the SHA-256 manifest of an extracted Windows offline bundle."""

import argparse
import hashlib
from pathlib import Path
import re


MANIFEST = "SHA256SUMS"
CLIENT_FILES = (
    "scripts/analyze_offline.py", "scripts/kali_evidence.py", "scripts/sample_info.py",
    "scripts/verify_windows_bundle.py", "scripts/offline_ui.py", "scripts/benchmark_offline.py", "scripts/offline_acceptance.py",
    "scripts/offline_ui_static/index.html", "scripts/offline_ui_static/app.css",
    "scripts/offline_ui_static/app.js", "LICENSE",
    "scripts/compare_manifests.py", "scripts/manifest_review.html",
    "scripts/manifest_history.py", "scripts/history_report.py", "scripts/manifest_history.html",
    "examples/review-before.jsonl", "examples/review-middle.jsonl", "examples/review-after.jsonl",
)
# The pinned CPython 3.14.11 distribution has a fixed inventory. Keep it
# independent of SHA256SUMS so an incomplete copy of both cannot pass.
PYTHON_FILES = """
python.exe pythonw.exe python314.dll python3.dll vcruntime140.dll vcruntime140_1.dll
LICENSE.txt pyexpat.pyd select.pyd unicodedata.pyd winsound.pyd _asyncio.pyd
_bz2.pyd _ctypes.pyd _decimal.pyd _elementtree.pyd _hashlib.pyd _lzma.pyd
_multiprocessing.pyd _overlapped.pyd _queue.pyd _remote_debugging.pyd _socket.pyd
_sqlite3.pyd _ssl.pyd _uuid.pyd _wmi.pyd _zoneinfo.pyd _zstd.pyd libcrypto-3.dll
libffi-8.dll libssl-3.dll libtommath.dll sqlite3.dll python314.zip python314._pth python.cat
""".split()
EXPECTED = set(CLIENT_FILES) | {"python/" + name for name in PYTHON_FILES} | {
    "README.md", "SOURCES.json", "analyze.cmd", "verify.cmd", "open-ui.cmd", "benchmark.cmd",
    "sample-info.cmd", "compare-manifests.cmd", "manifest-history.cmd",
    "examples/problem.txt", "examples/transfer.log", "examples/topic.txt", "examples/binary.txt",
    "examples/header.elf", "acceptance.cmd",
}


# One hex digest, two spaces and up to CRLF per fixed ASCII path.
MAX_MANIFEST_BYTES = sum(68 + len(name) for name in EXPECTED)


def sha256_file(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def verify(root):
    root = root.resolve()
    remaining = EXPECTED.copy()
    with (root / MANIFEST).open("rb") as stream:
        manifest = stream.read(MAX_MANIFEST_BYTES + 1)
    if len(manifest) > MAX_MANIFEST_BYTES:
        raise ValueError("Manifest exceeds the bundle inventory size limit.")
    for line in manifest.decode("ascii").splitlines():
        checksum, _, name = line.partition("  ")
        if not re.fullmatch(r"[a-f0-9]{64}", checksum) or name not in remaining:
            raise ValueError(f"Invalid or duplicate manifest entry: {name}")
        remaining.remove(name)
        path = root / name
        if path.resolve() != path or not path.is_file():
            raise ValueError(f"Missing or invalid bundle file: {name}")
        if sha256_file(path) != checksum:
            raise ValueError(f"SHA-256 mismatch: {name}")
    if remaining:
        raise ValueError("Incomplete manifest: " + ", ".join(sorted(remaining)))
    # Allow reports and user workspaces alongside the client.
    for directory in ("python", "scripts"):
        for path in (root / directory).rglob("*"):
            name = path.relative_to(root).as_posix()
            if name not in EXPECTED and name != "scripts/offline_ui_static":
                raise ValueError(f"Unexpected program file: {name}")
    return len(EXPECTED)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    args = parser.parse_args()
    try:
        print(f"SHA-256 verified for {verify(args.bundle)} files.")
    except (OSError, ValueError) as error:
        parser.exit(1, f"Bundle verification failed: {error}\n")


if __name__ == "__main__":
    main()
