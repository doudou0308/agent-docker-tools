"""Render a file history as a standalone, offline HTML table."""

from collections import Counter
from html import escape
from pathlib import Path
import re


LABELS = {
    "restored": "恢复原样", "transient": "临时出现", "added": "新增",
    "removed": "移除", "changed": "内容变更",
}
HUES = (177, 25, 253, 205, 342, 91)


def display_name(name):
    return escape(name if name.isprintable() else repr(name))


def version_badge(index):
    # Allocate A … Z, AA … AZ, etc. in order of first appearance on each path.
    number = index + 1
    label = ""
    while number:
        number, letter = divmod(number - 1, 26)
        label = chr(ord("A") + letter) + label
    hue = HUES[index % len(HUES)]
    return f'<span class="version" style="--hue:{hue}">{label}</span>'


def timeline_row(item, index):
    states = item["states"]
    versions = {}
    cells = []
    for pos, digest in enumerate(states):
        if digest is None:
            cells.append('<td class="state missing" title="文件不存在"><span class="version">–</span></td>')
            continue
        if digest not in versions:
            versions[digest] = version_badge(len(versions))
        state = "start"
        if pos:
            state = "same" if states[pos - 1] == digest else "different"
        cells.append(f'<td class="state {state}" title="{digest}">{versions[digest]}</td>')

    kind = item["kind"]
    keys = "".join(f"<dt>{badge}</dt><dd><code>{digest}</code></dd>" for digest, badge in versions.items())
    return (
        f'<tr data-kind="{kind}"><th scope="row">'
        f'<button class="toggle" type="button" aria-expanded="true" aria-controls="detail-{index}">'
        f'<bdi>{display_name(item["name"])}</bdi><span class="kind">{LABELS[kind]}</span></button>'
        f'</th>{"".join(cells)}</tr>\n'
        f'<tr class="detail" id="detail-{index}"><td colspan="{len(states) + 1}">'
        f'<dl>{keys}</dl></td></tr>'
    )


def render_html(history):
    template = Path(__file__).with_name("manifest_history.html").read_text(encoding="utf-8")
    headers = []
    for i, snapshot in enumerate(history["snapshots"], 1):
        name = display_name(snapshot["name"])
        headers.append(
            f'<th scope="col" title="{name}"><span>{i:02d}</span><bdi>{name}</bdi>'
            f'<small>{snapshot["files"]} 个文件</small></th>'
        )
    files = history["files"]
    counts = Counter(item["kind"] for item in files)
    fields = {
        "COUNT": len(headers), "UNCHANGED": history["unchanged"], "TOTAL": len(files),
        "HIDDEN": counts["restored"] + counts["transient"],
        "HEADERS": "".join(headers),
        "ROWS": "\n".join(timeline_row(item, i) for i, item in enumerate(files)),
        **{kind.upper(): counts[kind] for kind in LABELS},
    }
    # Substitute once so marker-like text in a filename stays literal.
    return re.sub(r"@@([A-Z]+)@@", lambda match: str(fields[match[1]]), template)
