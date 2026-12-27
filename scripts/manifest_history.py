"""Track file changes across two or more batch manifests in the supplied order."""

import argparse
import json
from pathlib import Path
import sys

from compare_manifests import read_manifest
from sample_info import ensure_distinct_output, write_report


def change_kind(first, last):
    if first is None:
        return "transient" if last is None else "added"
    if last is None:
        return "removed"
    return "restored" if first == last else "changed"


def build_history(paths):
    stable = read_manifest(paths[0])
    snapshots = [{"name": paths[0].name, "files": len(stable)}]
    changed = {}
    for index, path in enumerate(paths[1:], 1):
        current = read_manifest(path)
        snapshots.append({"name": path.name, "files": len(current)})

        # Allocate a timeline only on the first change, filling in earlier states.
        for name, states in changed.items():
            states.append(current.pop(name, None))
        for name in list(stable):
            digest = current.pop(name, None)
            if digest != stable[name]:
                changed[name] = [stable.pop(name)] * index + [digest]
        for name, digest in current.items():
            changed[name] = [None] * index + [digest]

    files = []
    for name in sorted(changed):
        states = changed[name]
        files.append({"name": name, "kind": change_kind(states[0], states[-1]), "states": states})
    return {"snapshots": snapshots, "unchanged": len(stable), "files": files}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifests", type=Path, nargs="+", help="JSON Lines manifests, oldest first")
    parser.add_argument("--format", choices=("json", "html"), default="json")
    parser.add_argument("--output", type=Path, help="write the report to a file instead of stdout")
    parser.add_argument("--check", action="store_true", help="return 1 if any adjacent manifests differ")
    args = parser.parse_args()
    if len(args.manifests) < 2:
        parser.error("at least two manifests are required")
    try:
        if args.output is not None:
            for path in args.manifests:
                ensure_distinct_output(args.output, path)
        history = build_history(args.manifests)
        if args.format == "html":
            from history_report import render_html

            report = render_html(history)
            if args.output is None:
                sys.stdout.reconfigure(encoding="utf-8")
        else:
            report = json.dumps(history, indent=2)
        write_report(args.output, (report,))
    except (OSError, ValueError) as error:
        parser.exit(2, f"{error}\n")
    parser.exit(1 if args.check and history["files"] else 0)
