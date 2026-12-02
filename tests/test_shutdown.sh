#!/usr/bin/env bash
set -euo pipefail

source "$(dirname "${BASH_SOURCE[0]}")/../docker/stop-children.sh"
ready=$(mktemp -d)
workers=()
cleanup() {
    if ((${#workers[@]})); then
        kill -KILL "${workers[@]}" 2>/dev/null || true
        wait "${workers[@]}" 2>/dev/null || true
    fi
    rm -f -- "$ready/stalled" "$ready/graceful"
    rmdir -- "$ready"
}
trap cleanup EXIT

python3 - "$ready/stalled" <<'PY' &
import signal
import sys
import time
from pathlib import Path

signal.signal(signal.SIGTERM, signal.SIG_IGN)
Path(sys.argv[1]).write_text("ready")
time.sleep(30)
PY
workers+=("$!")

python3 - "$ready/graceful" <<'PY' &
import signal
import sys
import time
from pathlib import Path

ready = Path(sys.argv[1])

def stop(signum, frame):
    ready.write_text("stopped")
    sys.exit(0)

signal.signal(signal.SIGTERM, stop)
ready.write_text("ready")
time.sleep(30)
PY
workers+=("$!")

for ((attempt = 0; attempt < 50; attempt++)); do
    if [[ -s "$ready/stalled" && -s "$ready/graceful" ]]; then
        break
    fi
    sleep 0.1
done
[[ -s "$ready/stalled" && -s "$ready/graceful" ]]

started=$SECONDS
stop_children "${workers[@]}"
((SECONDS - started >= 4 && SECONDS - started < 10))
for worker in "${workers[@]}"; do
    if kill -0 "$worker" 2>/dev/null; then
        printf 'Worker %s survived shutdown.\n' "$worker" >&2
        exit 1
    fi
done
workers=()
[[ $(< "$ready/graceful") == stopped ]]
