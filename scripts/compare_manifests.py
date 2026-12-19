"""Compare the names and SHA-256 digests in two sample_info.py batch manifests."""

import argparse
import json
from pathlib import Path
import re

from sample_info import ensure_distinct_output, write_report


def _unique_fields(pairs):
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError(f"repeated JSON field {key!r}")
        fields[key] = value
    return fields


def _invalid_number(token):
    raise ValueError(f"invalid JSON number {token}")


def read_manifest(path):
    entries = {}
    with path.open("rb") as stream:
        for number, line in enumerate(stream, 1):
            try:
                row = json.loads(line.decode("utf-8"), object_pairs_hook=_unique_fields,
                                 parse_constant=_invalid_number)
                if not isinstance(row, dict):
                    raise ValueError("expected a JSON object")
                if "error" in row:
                    raise ValueError("incomplete manifest: sample has an error record")
                digest = row.get("sha256")
                if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", digest):
                    raise ValueError("missing or invalid SHA-256")
                duplicates = row.get("duplicates", [])
                if not isinstance(duplicates, list):
                    raise ValueError("duplicates must be a list of names")
                for name in [row.get("name"), *duplicates]:
                    if not isinstance(name, str) or not name:
                        raise ValueError("expected a nonempty filename")
                    if name in entries:
                        raise ValueError(f"repeated filename {name!r}")
                    entries[name] = digest.lower()
            except ValueError as error:
                raise ValueError(f"{path}:{number}: {error}") from error
    return entries


def compare(before, after):
    return {
        "added": sorted(after.keys() - before.keys()),
        "removed": sorted(before.keys() - after.keys()),
        "changed": [
            {"name": name, "before": before[name], "after": after[name]}
            for name in sorted(before.keys() & after.keys())
            if before[name] != after[name]
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--output", type=Path, help="write JSON to a file instead of stdout")
    parser.add_argument("--check", action="store_true", help="return 1 if the manifests differ")
    args = parser.parse_args()
    try:
        if args.output is not None:
            for source in (args.before, args.after):
                ensure_distinct_output(args.output, source)
        changes = compare(read_manifest(args.before), read_manifest(args.after))
        write_report(args.output, (json.dumps(changes, indent=2),))
    except (OSError, ValueError) as error:
        parser.exit(2, f"{error}\n")
    parser.exit(1 if args.check and any(changes.values()) else 0)
