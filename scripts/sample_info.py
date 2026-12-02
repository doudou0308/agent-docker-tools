"""Write a fingerprint and optional file identification for a local sample."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess


PROBE_SIZE = 1024 * 1024


def open_sample(path):
    if not path.is_file():
        raise OSError(f"expected a regular file: {path}")

    def open_without_blocking(name, flags):
        return os.open(name, flags | getattr(os, "O_NONBLOCK", 0))

    stream = open(path, "rb", opener=open_without_blocking)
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
    report = {"name": path.name, "size_bytes": size, "sha256": digest.hexdigest()}
    if identify:
        report["mime_type"] = identify_mime(prefix)
    return report


def identify_mime(prefix):
    try:
        result = subprocess.run(
            ["file", "-b", "--mime-type", "-"], input=prefix, capture_output=True,
            check=True, timeout=10,
        )
    except FileNotFoundError as error:
        raise OSError("file identification requires the 'file' command") from error
    except subprocess.CalledProcessError as error:
        message = error.stderr.decode("utf-8", errors="replace").strip()
        raise OSError(f"file identification failed: {message or error.returncode}") from error
    except subprocess.TimeoutExpired as error:
        raise OSError("file identification timed out") from error
    mime_type = result.stdout.decode("utf-8", errors="replace").strip()
    return mime_type or "application/octet-stream"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sample", type=Path)
    parser.add_argument("--identify", action="store_true", help="include a MIME type (requires file)")
    args = parser.parse_args()
    try:
        report = inspect_sample(args.sample, identify=args.identify)
    except OSError as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(report))
