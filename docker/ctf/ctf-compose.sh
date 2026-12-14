#!/usr/bin/env bash
# CTF profile 统一 compose 入口。
#
# 校验 ADT_CTF_NET 枚举，并按取值选择 overlay；任何非法值（包括旧语义的
# 0/1）在渲染前 fail-fast，不会落到 docker compose。
#
#   off     仅 docker-compose.yml + compose.ctf.yml（isolated）
#   egress  + compose.ctf-net-egress.yml
#   target  + compose.ctf-net-target.yml（需 ADT_CTF_TARGET_NET，且网络应 --internal）
#   both    + compose.ctf-net.yml（需 ADT_CTF_TARGET_NET）
#
# 用法：
#   ./docker/ctf/ctf-compose.sh config
#   ADT_CTF_NET=egress ./docker/ctf/ctf-compose.sh up -d --wait
#   ADT_CTF_NET=both ADT_CTF_TARGET_NET=ctf-lab ./docker/ctf/ctf-compose.sh config
set -euo pipefail

repo_root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$repo_root"

net=${ADT_CTF_NET:-off}
case "$net" in
    off|egress|target|both) ;;
    *)
        printf "error: ADT_CTF_NET must be one of off|egress|target|both (got '%s')\n" "$net" >&2
        exit 2
        ;;
esac

dev=${ADT_CTF_DEV:-0}
case "$dev" in
    0|1) ;;
    *)
        printf "error: ADT_CTF_DEV must be 0 or 1 (got '%s')\n" "$dev" >&2
        exit 2
        ;;
esac

args=(-f docker-compose.yml -f compose.ctf.yml)
case "$net" in
    egress) args+=(-f compose.ctf-net-egress.yml) ;;
    target) args+=(-f compose.ctf-net-target.yml) ;;
    both)   args+=(-f compose.ctf-net.yml) ;;
esac

exec docker compose "${args[@]}" "$@"
