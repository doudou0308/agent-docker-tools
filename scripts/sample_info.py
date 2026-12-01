"""Write a JSON fingerprint for a local sample."""

import argparse
import hashlib
import json
from pathlib import Path


def fingerprint(path):
    if not path.is_file():
        raise OSError(f"expected a regular file: {path}")
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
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
