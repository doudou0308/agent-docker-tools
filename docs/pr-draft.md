# 新增可选 CTF profile

## 摘要

base: master（130fa8e）← feat/ctf-profile（534b45e）

在既有 Debian 13 核心镜像上增加独立的 CTF 分析层和 Compose overlay，复用 Ghidra 12.1.4、GhidraMCP 7.0.0 及核心容器入口。默认分析档有 19 个工具 ID（12 个核心 ID 加 7 个分析 ID），offensive 选装档有 33 个工具 ID（12 加 21）。R2 由独立开关控制，仅提供 CLI。默认安装范围为分析档，`ADT_CTF_NET=off` 使容器只连接核心内部隔离网络。

bulk-extractor 与 RsaCtfTool 经书面裁决排除本轮（理由见工具清单），列后续评估。

## 核心构建例外

### `d2dec9c` · 核心 Python 传递依赖

经用户一次授权，在核心 Dockerfile 的既有 pip 安装行中追加 `pydantic==2.11.10` 和 `pydantic-core==2.33.2`。这是修复官方源从零构建时 `ResolutionImpossible` 的最小改动。原有 `mcp==1.28.1`、GhidraMCP wheel 和下载源沿用原配置。[提交 d2dec9c](https://github.com/doudou0308/agent-docker-tools/commit/d2dec9c)

### `0b857be` · 构建上下文白名单

`.dockerignore` 追加 `Dockerfile.ctf`、`docker/ctf/` 和 `docker/ctf/**` 三条白名单规则，使选装镜像能够读取自己的构建文件和代码。[提交 0b857be](https://github.com/doudou0308/agent-docker-tools/commit/0b857be)

核心 Dockerfile 的其余指令、`docker-compose.yml`、核心 entrypoint、healthcheck 和 `release-check.yml` 与 `master` 一致。共享的 `docker/adt_tools.py` 增加了受 `ADT_CTF_PROFILE=1` 控制的注册钩子，核心默认仍保留原有 12 个工具 ID。

## 镜像体积

体积和增量均以字节计。CI 列使用 GitHub Actions run 的压缩体积口径，VM 列使用 Kali 上解压后的本地镜像体积。两列来自不同环境和存储表示，体积与增量只在同列比较。

| 镜像 | 增量参照 | CI 压缩体积 | CI 增量 | VM 解压体积 | VM 增量 |
| --- | --- | ---: | ---: | ---: | ---: |
| Core | — | 878,038,065 | — | 1,566,875,237 | — |
| CTF 默认档 | Core | 1,596,317,773 | +718,279,708 | 3,773,282,803 | +2,206,407,566 |
| CTF + R2 | CTF 默认档 | 1,608,963,408 | +12,645,635 | 3,818,113,375 | +44,830,572 |
| CTF + offensive | CTF 默认档 | 1,978,416,225 | +382,098,452 | 4,771,708,065 | +998,425,262 |

CI 列取自 run 49114928731 的 layer-sizes 输出。VM 列为 Kali 本地 `docker inspect` 解压口径实测。两者存储表示不同，仅同列可比。 [GitHub Actions run 49114928731](https://github.com/doudou0308/agent-docker-tools/actions/runs/49114928731)

## CI 验收

Push run `49114928731` 对应 head `534b45e`，8 个 job 全部通过。三个派生镜像的 `base_id` 均为 `sha256:fd0a54f61c9d27ab3e8b27b9422c98af1e76d02cb162b305ae87c093c975d163`。[逐 job 结果](https://github.com/doudou0308/agent-docker-tools/actions/runs/49114928731)

| Job | 结论 | 耗时 |
| --- | --- | ---: |
| `isolation` | success | 6 s |
| `core-build` | success | 130 s |
| `default-build` | success | 204 s |
| `r2-build` | success | 190 s |
| `offensive-build` | success | 240 s |
| `offensive-smoke-default` | success | 172 s |
| `default-smoke` | success | 200 s |
| `layer-sizes` | success | 2 s |

修复链

- `fa519a6` 为功能分支增加 push 触发，沿用路径过滤。
- `082a561` 将核心镜像改为单次构建后共享，修正构建来源记录和选装 smoke 接线。
- `bacbdee` 为所有共享核心的消费 job 补齐对 `core-build` 的依赖。
- `534b45e` 将三个默认档构建步骤改为 YAML 块标量，修正 shell 续行的解析。

`layer-sizes` 先按来源校验 `base_id`，CI 派生档必须匹配本次 CI core，VM 派生档必须匹配 VM core。基线不一致时报告失败。同名 CI 实测记录覆盖 VM 记录后标记为 `ci-measured`，报告保留新旧镜像 ID 和来源。只有 VM 实测值的档位标为 `local-measured`。

## 安全边界与供应链

默认环境使用内部隔离网络和 `no-new-privileges`，`SYS_PTRACE` 仅由 debug overlay 提供。Gadget 类 smoke 只使用非 ELF 错误路径和无害夹具验证接线、作业生命周期和超时语义。真实 gadget 地址、`one_gadget` 偏移及其他可利用输出均排除在 smoke 范围之外。[CTF profile 文档](https://github.com/doudou0308/agent-docker-tools/blob/534b45e/docs/ctf-profile.md)

第三方许可目录收录 54 个清单条目和 74 份许可、版权及 NOTICE 原文文件，覆盖默认档和选装档。基础镜像按 digest 固定，项目的下载资产按版本或 commit 和 SHA-256 记录。[许可清单](https://github.com/doudou0308/agent-docker-tools/blob/534b45e/docker/licenses/ctf/README.md) · [依赖固定清单](https://github.com/doudou0308/agent-docker-tools/blob/534b45e/docker/pins/README.md) · [资产 SHA-256](https://github.com/doudou0308/agent-docker-tools/blob/534b45e/docker/pins/ctf-asset-digests.tsv)

## 测试矩阵

| 验证面 | 结果 |
| --- | --- |
| Kali VM 四档镜像实测 | Core、默认、R2、offensive 的镜像体积和基线关系均已核对 |
| Kali VM 默认档 smoke | CLI、MCP、隔离、三条错误路径及恢复 `off` 后复测 19 个工具 ID 均通过 |
| GitHub Actions | 本次 run 8 个 job 全部通过 |
| 报告合成用例 | 六项通过，覆盖 CI 覆盖留痕、纯 CI 四档、缺档、CI 基线不一致、缺少 CI core、VM 数据未标来源 |

非 ELF 夹具验证了以下工具的原生退出码保真。输出诊断与作业或同步状态一并判断。

| 入口 | 原生退出码 | 错误路径判定 |
| --- | ---: | --- |
| `ropgadget_scan` | 1 | 作业完成，捕获不支持该二进制格式的诊断 |
| `ropper_search` | 0 | 作业完成，捕获工具的错误报告提示；退出码 0 仍可伴随输入失败 |
| `one_gadget` | 1 | 同步返回非 ELF 输入的诊断 |

后台夹具覆盖 `running`、8 KiB 状态尾部、`busy`、`finished`、32 KiB 分页和 EOF。同步超时夹具以明确的 `timed_out=true` 结束，Kali 实测 15.025 秒。
