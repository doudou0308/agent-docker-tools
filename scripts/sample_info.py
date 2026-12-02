"""Write a JSON fingerprint for a local sample."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import stat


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
    digest = hashlib.sha256()
    size = 0
    with open_sample(path) as stream:
        while True:
            block = stream.read(1024 * 1024)
            if not block:
                break
            digest.update(block)
            size += len(block)
    return {"name": path.name, "size_bytes": size, "sha256": digest.hexdigest()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sample", type=Path)
    args = parser.parse_args()
    try:
        report = fingerprint(args.sample)
    except OSError as error:
        parser.exit(1, f"{error}\n")
    print(json.dumps(report))
