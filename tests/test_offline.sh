#!/usr/bin/env bash
set -euo pipefail

cd "${1:?pass the standalone package directory}"
compose=(docker compose -f docker/compose/offline.yml)
runner=(run --rm -T --user "$(id -u):$(id -g)" offline)

"${compose[@]}" config --quiet
"${compose[@]}" build offline

mkdir -p samples/offline-fixtures
printf 'Offline sample report fixture.\n' > samples/offline-fixtures/offline-text.txt
printf '\177ELF' > samples/offline-fixtures/offline-damaged
cc -x c -o samples/offline-fixtures/offline-elf - <<'C'
int main(void) { return 0; }
C

"${compose[@]}" "${runner[@]}" --identify /samples/offline-fixtures/offline-text.txt --output /reports/offline-text.json
"${compose[@]}" "${runner[@]}" --identify /samples/offline-fixtures/offline-elf --output /reports/offline-elf.json
"${compose[@]}" "${runner[@]}" --identify /samples/offline-fixtures/offline-damaged --output /reports/offline-damaged.json
"${compose[@]}" "${runner[@]}" --format markdown /samples/offline-fixtures/offline-elf > ctf-solutions/offline-elf.md
"${compose[@]}" "${runner[@]}" --batch --identify /samples/offline-fixtures --output /reports/batch.jsonl

python3 - <<'PY'
import hashlib
import json
from pathlib import Path

reports = []
for name in ("offline-text.txt", "offline-elf", "offline-damaged"):
    sample = Path("samples/offline-fixtures") / name
    report = json.loads((Path("ctf-solutions") / (sample.stem + ".json")).read_text())
    reports.append(report)
    assert report["name"] == name, report
    assert report["size_bytes"] == sample.stat().st_size, report
    assert report["sha256"] == hashlib.sha256(sample.read_bytes()).hexdigest(), report
    if name == "offline-elf":
        assert report["architecture"] == "x86_64", report
        assert report["mime_type"] in ("application/x-executable", "application/x-pie-executable"), report
    else:
        assert "architecture" not in report, report
        if name.endswith(".txt"):
            assert report["mime_type"] == "text/plain", report

markdown = Path("ctf-solutions/offline-elf.md").read_text()
assert "| ELF architecture | x86_64 |" in markdown, markdown
batch_path = Path("ctf-solutions/batch.jsonl")
batch = [json.loads(line) for line in batch_path.read_text().splitlines()]
assert batch == sorted(reports, key=lambda report: report["name"]), batch
PY

unique_samples=$(mktemp -d samples/offline-unique.XXXXXXXX)
cleanup_unique() {
    rm -f -- "$unique_samples/first.txt" "$unique_samples/nested/last.txt" "$unique_samples/other.elf" "$unique_samples/middle.pipe"
    rmdir -- "$unique_samples/nested" "$unique_samples"
}
trap cleanup_unique EXIT
mkdir "$unique_samples/nested"
cp samples/offline-fixtures/offline-text.txt "$unique_samples/first.txt"
cp samples/offline-fixtures/offline-text.txt "$unique_samples/nested/last.txt"
cp samples/offline-fixtures/offline-elf "$unique_samples/other.elf"
"${compose[@]}" "${runner[@]}" --batch --recursive --identify --unique "/$unique_samples" --output /reports/unique.jsonl

python3 - <<'PY'
import json
from pathlib import Path

reports = Path("ctf-solutions")
text = json.loads((reports / "offline-text.json").read_text())
elf = json.loads((reports / "offline-elf.json").read_text())
groups = [json.loads(line) for line in (reports / "unique.jsonl").read_text().splitlines()]
assert groups == [
    {**text, "name": "first.txt", "duplicates": ["nested/last.txt"]},
    {**elf, "name": "other.elf", "duplicates": []},
], groups
PY

mkfifo "$unique_samples/middle.pipe"
status=0
"${compose[@]}" "${runner[@]}" --batch --recursive --identify --unique "/$unique_samples" --output /reports/partial.jsonl || status=$?
test "$status" -eq 1

python3 - <<'PY'
import json
from pathlib import Path

reports = Path("ctf-solutions")
groups = [json.loads(line) for line in (reports / "unique.jsonl").read_text().splitlines()]
partial = [json.loads(line) for line in (reports / "partial.jsonl").read_text().splitlines()]
assert [item["name"] for item in partial] == ["first.txt", "middle.pipe", "other.elf"], partial
assert "regular file" in partial[1]["error"], partial
assert partial[0::2] == groups, partial
PY

"${compose[@]}" run --rm -T --user "$(id -u):$(id -g)" --entrypoint python3 offline - <<'PY'
from pathlib import Path

assert {entry.name for entry in Path("/sys/class/net").iterdir()} == {"lo"}
mounts = {}
for line in Path("/proc/self/mountinfo").read_text().splitlines():
    fields = line.split()
    mounts[fields[4]] = fields[5].split(",")
for directory in ("/samples", "/scripts", "/"):
    assert "ro" in mounts[directory], (directory, mounts[directory])
assert "rw" in mounts["/reports"], mounts["/reports"]
PY
