# 依赖固定清单（CTF profile）

`ctf-asset-digests.tsv` 是 `docs/ctf-tools-inventory.md` 的机器可读固定资产清单，共 36 条数据记录（含表头 37 行），供构建阶段与 CI 逐项复算。列顺序：

| 列 | 含义 |
| --- | --- |
| tool | 工具名 |
| tier | `analysis-candidate` 或 `offensive` |
| version | 固定版本（标签、发行号或 40 位 commit） |
| artifact | 主资产文件名 |
| sha256 | 主资产 SHA-256 |
| secondary_artifact | 备选资产文件名（wheel 与 sdist 并存时为另一件；无则空） |
| secondary_sha256 | 备选资产 SHA-256 |
| source | 上游发行页或仓库地址 |

## 复算

对单个资产：

```sh
sha256sum <artifact>
```

对下载后再校验：

```sh
curl -fLSs -o "$(basename URL)" URL
printf '%s  %s\n' SHA256 "$(basename URL)" | sha256sum -c --strict -
```

git 类条目同时固定 40 位 commit 与 `codeload` 定版 tarball 的 SHA-256；两者都要核对，只核对其一不足以证明来源。

## 与 VM 证据的关系

VM 上的原始采集件保留在 `evidence/ctf-asset-digests.tsv`，本目录是入仓库的复算副本。版本变化时三处必须同步：`docs/ctf-tools-inventory.md` 表格、本文件、VM 的 `evidence/` 原件。

`docs/evidence/jwt-tool-vhdx.md` 是 jwt_tool 归属证据的仓库副本，原始比对记录同样保留在 VM 的 `evidence/`。
