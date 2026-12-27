"""Compare the names and SHA-256 digests in two sample_info.py batch manifests."""

import argparse
from html import escape
import json
from pathlib import Path
import re
from string import Template
import sys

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


def _unique_names_by_digest(entries, names):
    """Keep a name only when the digest has exactly one candidate on this side."""
    by_digest = {}
    for name in names:
        digest = entries[name]
        by_digest[digest] = None if digest in by_digest else name
    return by_digest


def compare(before, after, *, detect_renames=False):
    added = after.keys() - before.keys()
    removed = before.keys() - after.keys()
    renamed = []
    if detect_renames:
        # Names present in both manifests take precedence, even if their content changed.
        sources = _unique_names_by_digest(before, removed)
        targets = _unique_names_by_digest(after, added)
        for digest, source in sources.items():
            target = targets.get(digest)
            if source is not None and target is not None:
                removed.remove(source)
                added.remove(target)
                renamed.append({"from": source, "to": target, "sha256": digest})

    changes = {
        "added": sorted(added),
        "removed": sorted(removed),
        "changed": [
            {"name": name, "before": before[name], "after": after[name]}
            for name in sorted(before.keys() & after.keys())
            if before[name] != after[name]
        ],
    }
    if detect_renames:
        changes["renamed"] = sorted(renamed, key=lambda pair: pair["from"])
    return changes


REVIEW_LABELS = {"changed": "内容变更", "added": "新增", "removed": "移除", "renamed": "改名候选"}


def display_name(name):
    # Make control characters and undecodable filesystem bytes visible.
    return escape(name if name.isprintable() else repr(name))


def review_row(kind, index, item, before, after):
    path_id = f"path-{kind}-{index}"
    if kind == "renamed":
        paths = (f'<bdi>{display_name(item["from"])}</bdi> <span class="arrow">→</span> '
                 f'<bdi>{display_name(item["to"])}</bdi>')
        digests = [("共同摘要", item["sha256"])]
    else:
        name = item["name"] if kind == "changed" else item
        paths = f'<bdi>{display_name(name)}</bdi>'
        digests = [(label, files[name]) for label, files in (("之前", before), ("之后", after)) if name in files]
    hashes = "".join(f'<dt>{label}</dt><dd><code>{digest}</code></dd>' for label, digest in digests)
    return (
        f'<article data-kind="{kind}">'
        f'<label><input type="checkbox" aria-label="已复核" aria-describedby="{path_id}"></label>'
        f'<details><summary><span class="tag {kind}">{REVIEW_LABELS[kind]}</span>'
        f'<span class="paths" id="{path_id}">{paths}</span><code>{digests[-1][1][:12]}</code></summary>'
        f'<dl>{hashes}</dl></details></article>'
    )


def review_page(changes, before, after, before_name, after_name):
    template = Path(__file__).with_name("manifest_review.html").read_text(encoding="utf-8")
    header, footer = template.split("<!-- rows -->")
    total = sum(map(len, changes.values()))
    filters = "".join(
        f'<button type="button" class="{kind}" data-filter="{kind}" aria-pressed="false">'
        f'{label} <strong>{len(changes[kind])}</strong></button>'
        for kind, label in REVIEW_LABELS.items() if kind in changes
    )
    yield Template(header).substitute(
        before=display_name(before_name), after=display_name(after_name), total=total,
        before_count=len(before), after_count=len(after), filters=filters,
    )
    for kind in REVIEW_LABELS:
        for index, item in enumerate(changes.get(kind, ())):
            yield review_row(kind, index, item, before, after)
    if not total:
        yield '<p class="empty">两份清单中的文件名和内容一致。</p>'
    yield footer


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--output", type=Path, help="write the comparison to a file instead of stdout")
    parser.add_argument("--format", choices=("json", "html"), default="json",
                        help="write JSON (default) or a self-contained HTML review")
    parser.add_argument("--check", action="store_true", help="return 1 if the manifests differ")
    parser.add_argument("--detect-renames", action="store_true",
                        help="report unique SHA-256 matches between removed and added files as possible renames")
    args = parser.parse_args()
    try:
        if args.output is not None:
            for source in (args.before, args.after):
                ensure_distinct_output(args.output, source)
        before, after = read_manifest(args.before), read_manifest(args.after)
        changes = compare(before, after, detect_renames=args.detect_renames)
        if args.format == "html":
            if args.output is None:
                sys.stdout.reconfigure(encoding="utf-8")
            lines = review_page(changes, before, after, args.before.name, args.after.name)
        else:
            lines = (json.dumps(changes, indent=2),)
        write_report(args.output, lines)
    except (OSError, ValueError) as error:
        parser.exit(2, f"{error}\n")
    parser.exit(1 if args.check and any(changes.values()) else 0)
