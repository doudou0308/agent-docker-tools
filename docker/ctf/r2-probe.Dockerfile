# radare2 安装探针（Step 2 第一段）
#
# 用途：只核验上游 amd64 deb 的 SHA-256、Debian 13（trixie）依赖可解性、安装体积与
# rabin2 运行版本。该文件不进入 Dockerfile.ctf 的任何最终阶段；探针镜像验证后删除
# 其 tag，最终 ctf 镜像与进攻镜像中都不出现本层或 radare2。
#
# 基底说明：VM 内到 registry-1.docker.io 的连接超时，核心 Dockerfile 固定的
# debian:13-slim@sha256:ab3b3c8c5159eebfca4376430132d53c4d425f869c765ecbe47177a030da575d
# 未在本地缓存。本地 debian:13-slim 的 rootfs 层
# sha256:54ae9782e24f4abba5eebc5cc388f983b590abb011b69f20e0e592240bb7a698
# 与核心镜像的第一层完全相同（docker image inspect 对比），因此探针用本地 digest 构建，
# 依赖解析结论可迁移到核心镜像。
#
# 构建示例：
#   sudo docker build --progress=plain -f docker/ctf/r2-probe.Dockerfile \
#     -t adt-r2-probe:local .
ARG CORE_IMAGE=docker.io/library/debian:13-slim@sha256:8aa5a7bf5a1955bddbe7d74fcdd0b91ab30e74362a8b73af672b0481b35b44a0
FROM ${CORE_IMAGE}

ARG RADARE2_DEB_URL=https://github.com/radareorg/radare2/releases/download/6.2.6/radare2_6.2.6_amd64.deb
ARG RADARE2_DEB_SHA256=0dddf90e217e38a6a658881b9ec7e217198487c75b7f82a332b3cbd30834636f
ARG DEBIAN_FRONTEND=noninteractive

RUN set -eu; \
    mkdir -p /probe; \
    apt-get -o Acquire::Retries=3 update > /probe/apt-update.log 2>&1; \
    apt-get -o Acquire::Retries=3 install -y --no-install-recommends \
        ca-certificates curl > /probe/apt-bootstrap.log 2>&1; \
    cd /tmp; \
    curl -fLSs --retry 3 -o radare2.deb -- "$RADARE2_DEB_URL"; \
    printf '%s  radare2.deb\n' "$RADARE2_DEB_SHA256" \
        | sha256sum -c --strict - | tee /probe/asset-sha256.txt; \
    sha256sum radare2.deb >> /probe/asset-sha256.txt; \
    dpkg-query -W -f='${Package}\n' | sort > /probe/pkgs-before.txt; \
    apt-get -s install -y --no-install-recommends ./radare2.deb \
        > /probe/apt-resolve.txt 2>&1; \
    apt-get -o Acquire::Retries=3 install -y --no-install-recommends ./radare2.deb \
        > /probe/apt-install.log 2>&1; \
    dpkg-query -W -f='${Package}\n' | sort > /probe/pkgs-after.txt; \
    comm -13 /probe/pkgs-before.txt /probe/pkgs-after.txt > /probe/pkgs-added.txt; \
    xargs -r dpkg-query -W -f='${Package}\t${Version}\t${Installed-Size}\n' \
        < /probe/pkgs-added.txt > /probe/added-versions.txt; \
    awk -F'\t' '{k += $3} END {print k + 0}' /probe/added-versions.txt \
        > /probe/added-installed-kb.txt; \
    apt-cache policy radare2 > /probe/apt-policy.txt 2>&1 || true; \
    rabin2 -v > /probe/rabin2-version.txt 2>&1; \
    printf 'radare2: ' >> /probe/rabin2-version.txt; \
    radare2 -v >> /probe/rabin2-version.txt 2>&1 || true; \
    du -sk /usr/bin/rabin2 /usr/lib/x86_64-linux-gnu/libr_core.so \
        > /probe/du-artifacts.txt 2>/dev/null || true; \
    dpkg -s radare2 > /probe/dpkg-status.txt 2>&1; \
    echo "--- asset ---"; cat /probe/asset-sha256.txt; \
    echo "--- added ---"; cat /probe/added-versions.txt; \
    echo "--- added installed KB ---"; cat /probe/added-installed-kb.txt; \
    echo "--- rabin2 ---"; cat /probe/rabin2-version.txt
