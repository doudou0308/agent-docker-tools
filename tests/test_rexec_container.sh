#!/usr/bin/env bash
set -euo pipefail

cd "${1:?pass the checkout or standalone package directory}"
: "${ADT_CONTAINER:?set the name of the running test container}"
fixture=$(docker exec "$ADT_CONTAINER" mktemp -d /tmp/adt-rexec-test.XXXXXXXX)
trap 'docker exec "$ADT_CONTAINER" rm -f "$fixture/child" "$fixture/-"; docker exec "$ADT_CONTAINER" rmdir "$fixture"' EXIT

set +e
ADT_TIMEOUT=3 python3 scripts/rexec.py sh "bash -c 'trap \"\" TERM; echo \$\$ > $fixture/child; exec sleep 120' & wait"
status=$?
set -e
test "$status" = 124
pid=$(docker exec "$ADT_CONTAINER" cat "$fixture/child")
[[ "$pid" =~ ^[1-9][0-9]*$ ]]
for ((attempt = 0; attempt < 25; attempt++)); do
    if ! docker exec "$ADT_CONTAINER" kill -0 "$pid" 2>/dev/null; then
        break
    fi
    sleep 0.2
done
! docker exec "$ADT_CONTAINER" kill -0 "$pid" 2>/dev/null

python3 - "$fixture" <<'PY'
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from scripts import rexec

result = rexec.run("head -c 40000 /dev/zero", timeout=10)
assert result.returncode == 0, result.stderr
log = Path(result.output_files["stdout"])
try:
    assert result.truncated
    assert len(result.stdout) == rexec.OUTPUT_LIMIT
    assert log.read_bytes() == bytes(40000)
finally:
    log.unlink()

working_directory = Path.cwd()
with TemporaryDirectory() as local_fixture:
    os.chdir(local_fixture)
    try:
        sample = Path("-")
        sample.write_bytes(b"literal dash path\n")
        assert rexec.cp_to("-", sys.argv[1]).startswith("[rexec] Copied")
        sample.unlink()
        assert rexec.cp_from(f"{sys.argv[1]}/-", "-").startswith("[rexec] Copied")
        assert sample.read_bytes() == b"literal dash path\n"
    finally:
        os.chdir(working_directory)
PY
