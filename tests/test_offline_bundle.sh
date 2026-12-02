#!/usr/bin/env bash
set -euo pipefail

archive=${1:?pass the compressed Docker image archive}
image=${2:?pass the expected image tag}
dind_image=docker.io/library/docker:29-dind@sha256:4eea5f48923988bc80515bf582ffec1eece35f5c13bceae1b2074dc80ead1e3d

fixtures=$(mktemp -d)
daemon=
cleanup() {
    local status=$?
    if [[ -n "$daemon" ]]; then
        if ((status != 0)); then docker logs "$daemon" >&2 || true; fi
        docker rm -f -v "$daemon" >/dev/null || true
    fi
    rm -f -- "$fixtures/samples/offline.txt" "$fixtures/reports/report.jsonl"
    rmdir -- "$fixtures/samples" "$fixtures/reports" "$fixtures"
}
trap cleanup EXIT
mkdir "$fixtures/samples" "$fixtures/reports"
printf 'Disconnected Docker fixture.\n' > "$fixtures/samples/offline.txt"

docker pull "$dind_image"
daemon=$(docker run --detach --privileged --network none --entrypoint dockerd \
    --mount "type=bind,src=$fixtures,dst=/fixtures" "$dind_image" \
    --host=unix:///var/run/docker.sock --storage-driver=vfs \
    --iptables=false --ip6tables=false --bridge=none)
docker_in_namespace=(docker exec "$daemon" docker)
for ((attempt = 0; attempt < 30; attempt++)); do
    if "${docker_in_namespace[@]}" info >/dev/null 2>&1; then break; fi
    sleep 1
done
"${docker_in_namespace[@]}" info --format '{{.OSType}}/{{.Architecture}}'
test "$(docker exec "$daemon" ls /sys/class/net)" = lo
test -z "$("${docker_in_namespace[@]}" image ls -q)"
docker exec -i "$daemon" docker image load < "$archive"
test "$("${docker_in_namespace[@]}" image inspect --format '{{.Os}}/{{.Architecture}}' "$image")" = linux/amd64
"${docker_in_namespace[@]}" run --rm --pull=never --network none --read-only \
    --cap-drop ALL --security-opt no-new-privileges --user "$(id -u):$(id -g)" \
    --mount type=bind,src=/fixtures/samples,dst=/samples,readonly \
    --mount type=bind,src=/fixtures/reports,dst=/reports \
    "$image" --batch --identify /samples --output /reports/report.jsonl

python3 - "$fixtures" <<'PY'
import hashlib
import json
import sys
from pathlib import Path

fixtures = Path(sys.argv[1])
data = (fixtures / "samples/offline.txt").read_bytes()
assert json.loads((fixtures / "reports/report.jsonl").read_text()) == {
    "name": "offline.txt",
    "size_bytes": len(data),
    "sha256": hashlib.sha256(data).hexdigest(),
    "mime_type": "text/plain",
}
PY
