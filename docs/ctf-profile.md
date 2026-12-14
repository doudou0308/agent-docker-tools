# 可选 CTF Profile

CTF profile 从核心 Debian 13 镜像派生，沿用核心的 Ghidra、GhidraMCP、entrypoint 和 healthcheck。默认档用于本地样本分析，包括归档、固件签名、图片、Android 字节码和离线抓包。版本、校验值与接口契约见[工具清单](ctf-tools-inventory.md)，第三方条款见[许可清单](../docker/licenses/ctf/README.md)。

## 启用默认分析档

先在仓库根目录构建核心，再加载 CTF overlay。以下命令使用默认隔离网络。

~~~sh
docker compose build agent
ADT_CTF_NET=off docker compose -f docker-compose.yml -f compose.ctf.yml build agent
ADT_CTF_NET=off docker compose -f docker-compose.yml -f compose.ctf.yml up -d --wait
~~~

| 构建设置 | 默认 | 作用 |
| --- | --- | --- |
| `CORE_IMAGE` | `agent-docker-tools:local` | 为 CTF 派生镜像指定核心基础镜像 |
| `ADT_CTF_OFFENSIVE` | `0` | 选装工具层的安装开关，与运行时网络权限独立 |
| `ADT_CTF_R2` | `0` | radare2 独立层的安装开关，与运行时网络权限独立 |
| `ADT_CTF_DEV` | `0` | `1` 启用 dev 层。CTF Compose 包装脚本遇到其他值立即退出，退出码为 `2`。 |

约 2 GiB 内存的主机可在 `.env` 中设置以下上限，给 JVM 和 MCP 进程预留空间。

~~~dotenv
ADT_GHIDRA_MEM=768m
ADT_MEM_LIMIT=1500m
~~~

在小内存主机上依次完成启动检查、停止 Compose 服务和独立自检，避免两个 JVM 同时占用内存。

## 网络模式 v3.1

`ADT_CTF_NET` 默认是 `off`。四种模式均保留核心内部网络。

| 值 | 出口网络 | 靶场网络 |
| --- | --- | --- |
| `off` | 无。容器只有内部隔离网络 | 无 |
| `egress` | 专用 egress bridge，可出网 | 无 |
| `target` | 无 | 预先存在的外部 internal bridge |
| `both` | 专用 egress bridge，可出网 | 预先存在的外部 internal bridge |

`ADT_CTF_EGRESS_SUBNET` 仅在 `egress` 和 `both` 生效，默认 `172.31.77.0/24`。这两个模式的出网能力来自专用 egress 网络。

`ADT_CTF_TARGET_NET` 仅在 `target` 和 `both` 必填，其他模式忽略该设置。靶场网络由运维提前通过 `docker network create --internal` 创建，并以 external 网络引用。普通 bridge 的 masquerade 已在 Kali 实测中造成外网可达，`Internal=true` 是接受靶场网络的条件。可用 `docker network inspect` 核对实际属性。Step 6 的 CLI smoke 将在 `target` 或 `both` 下验证这一条件。

通过仓库的 [Compose 校验入口](../docker/ctf/ctf-compose.sh) 渲染时，遇到非法值立即报错，包括旧数字 `0` 和 `1`。迁移时请将旧 `0` 改为 `off`、旧 `1` 改为 `both`。这两个对照用于迁移说明。任何模式均禁止 host 网络、`NET_ADMIN` 和 `privileged`。软件安装和网络选择各自生效。

## Dev 选装档（v4）

`ADT_CTF_DEV=0` 为默认值，镜像省略 dev 层的工具。`1` 启用 dev 档。该开关的合法值为
`0` 和 `1`，CLI 自检遇到其他值立即退出。开启 dev 档时加入 Node.js 与 npm、Yarn、PostgreSQL、独立的
Python 3.11、uv 和 Git。Yarn 使用 Debian 的 `yarnpkg`。trixie 的 PostgreSQL 主版本是 17，
原始素材为 18。Python 3.11 使用独立入口，核心 Python 3.13 继续承担原有进程。

dev 开关与其他安装开关和 `ADT_CTF_NET` 独立。默认仅连接核心内部网络。依赖下载或访问外部
Git 服务需要显式启用出网。使用 `target` 或 `both` 时，外部靶场网络须具有 `Internal=true`。
CLI presence 检查在无网络的容器中执行，只检查可执行文件。

dev 工具走 CLI 或 `rexec`，MCP 工具矩阵保持 19/33。同步 MCP 调用继续受 15 秒和 32 KiB
约束，`rexec` 默认超时为 300 秒。独立 CPython 入口为 `/opt/python/3.11/bin/python3.11`，uv 为 `/usr/local/bin/uv`；
其余 dev CLI 使用 Debian 软件包提供的路径。

## 工具执行和超时

`adt_run_tool` 的同步调用上限为 15 秒，输出预览上限为 32 KiB。返回结果中的超时和截断字段应纳入判定。v3.2 默认入口矩阵为 19 个工具 ID，由 12 个核心 ID 和 7 个分析档 ID 组成。新增的默认 ID 包含 `ropgadget_scan` 和 `ropper_search`。入口级行为以 Step 4 合流验证为准。

| 路径 | 时间预算与输出 |
| --- | --- |
| 同步 MCP | 15 秒，输出预览最多 32 KiB |
| 后台作业 | 提交预算最多 5 秒，返回作业 ID。`ADT_CTF_JOB_TIMEOUT` 默认 900 秒，允许 60–3600 秒 |
| 作业状态与结果 | 状态预算最多 5 秒，输出尾部最多 8 KiB。结果按页读取，每次最多 32 KiB |
| `scripts/rexec.py` | 默认 300 秒，受调用方配置控制 |
| 交互 CLI | 由调用方控制，适用于交互调试和耗时本地分析 |

v3.2 的作业根目录为容器内 `/tmp/adt-ctf-jobs`，按作业 ID 存放状态和输出。`ADT_CTF_JOB_MAX` 默认允许 1 个后台任务，超出并发限额时返回 busy。仅保留最近 5 个作业，含新任务。重启服务后历史作业和输出丢失。核心 Compose 的隔离和能力限制适用于上述路径。

### 作业状态字段

`ctf_job_status` 提供下列字段。Smoke 同时检查进程退出码和捕获的诊断，以识别两者不一致的情况。

| 字段 | 含义 |
| --- | --- |
| `job_id` | 作业 ID |
| `tool_id` | 执行的工具 ID |
| `status` | `running` 表示运行中，`finished` 表示作业已终止 |
| `exit_code` | 运行中为 `null`。结束时为工具进程报告的退出码，`0` 是该进程报告的成功值 |
| `age_s` | 自提交起经过的秒数 |
| `timeout` | 此作业的时间预算，单位为秒 |
| `tail` | 合并输出的最后 8 KiB |

## 覆盖边界

真实 gadget 和 one-gadget 偏移可用于漏洞利用，项目的 smoke 不产出这类输出。Step 6 覆盖无害夹具的作业生命周期、15 秒同步超时语义，以及三个入口对固定纯文本夹具的错误路径。错误路径记录工具的实际诊断，并核对同步退出码或后台失败状态。后台错误路径须在轮询窗口内进入 `finished`。三个入口均校验捕获的真实报错首行和原始退出码。

| 固定纯文本错误路径 | 期望退出码 | 失败证据 |
| --- | ---: | --- |
| `ropgadget_scan` | 1 | 结果中有不支持该二进制格式的报错 |
| `ropper_search` | 0 | 结果有 Ropper 的错误报告提示 |
| `one_gadget` | 1 | 同步结果有非 ELF 输入的报错 |

Ropper 会在部分输入错误下打印诊断并退出 `0`。判定 Ropper 执行结果时应结合捕获的输出和进程退出码。

## Checksec 字段

`checksec` 使用核心镜像的 `readelf` 检查本地 ELF。各字段与[工具清单](ctf-tools-inventory.md)一致。

| 字段 | 判定 |
| --- | --- |
| `pie` | ELF Type 为 DYN 且有 INTERP 段 |
| `shared_object` | ELF Type 为 DYN 且无 INTERP 段，此时 `pie` 为 false |
| `nx` | GNU_STACK 段存在且其 flags 不含 `E`。缺少该段时为 false |
| `relro` | 存在 GNU_RELRO 段 |
| `bind_now` | 动态表含 BIND_NOW，或 FLAGS_1 含 NOW |
| `relro_full` | `relro` 和 `bind_now` 均为 true |
| `canary` | 符号表含 `__stack_chk_fail` |

## 调试器和 radare2

Pwndbg `2026.10.28` 的便携包携带 GNU GDB `18.1`。系统 apt 提供 `gdb-multiarch 16.3`，两者有独立入口和运行时。Pwndbg 的调试会话使用自带 GDB，常规多架构调试使用系统 `gdb-multiarch`。需要 ptrace 的本地调试遵循[核心版调试说明](core-release.md#ide-和调试)。

radare2 `6.1.6–6.2.6` 受 CVE-2026-145173 影响。不受信任的 RPRJ 项目可能触发命令执行。独立档仅限可信本地二进制的交互式静态分析，输入边界排除 RPRJ 项目、外部映射和 URI。默认分析档关闭该层，MCP 入口也排除该层。使用不受信任样本前须核实所用发布版包含修复。[Debian 安全跟踪器](https://security-tracker.debian.org/tracker/CVE-2026-145173) · [上游公告](https://github.com/radareorg/radare2/security/advisories/GHSA-cgg8-43mg-rp6h)

## 镜像体积和复现

### v4 五档体积

Kali VM 列记录本地解压镜像体积，CI 列记录 PR 闸门 run `49296935583` 的压缩镜像体积。两种存储表示
不可混比。体积和增量均在同一口径内比较。 [PR #65 的 layer-sizes 报告](https://github.com/doudou0308/agent-docker-tools/actions/runs/49296935583/job/151685125532)

| 组合 | Kali VM 解压体积（字节） | VM 层数 | CI 压缩体积（字节） | CI 层数 |
| --- | ---: | ---: | ---: | ---: |
| core | 1,566,875,237 | 15 | 878,044,948 | 15 |
| ctf-default | 3,955,128,755 | 31 | 1,664,050,758 | 31 |
| ctf-r2 | 3,999,966,797 | 31 | 1,676,700,893 | 31 |
| ctf-offensive | 4,953,589,120 | 31 | 2,046,143,264 | 31 |
| ctf-dev | 4,791,739,097 | 31 | 1,910,217,288 | 31 |

### v3 历史验证

以下为 2026-12-13 在 Kali VM 通过 `docker image inspect` 读取的本地值。体积为未压缩镜像大小，包含继承的核心层。

| 镜像 | 镜像 ID 前缀 | 字节 | GiB | 层数 |
| --- | --- | ---: | ---: | ---: |
| 核心 | `7f3e605b` | 1,566,875,237 | 1.46 | 15 |
| `adt-ctf:local` 分析档 | `a37fc08d` | 3,773,282,803 | 3.51 | 27 |
| `adt-ctf:r2` 选装档 | `e094aa36` | 3,818,113,375 | 3.56 | 27 |

`09188da5`、`ab07ee3a` 和 `e30b09e1` 是旧分析镜像，历史数据留在 VM 的 `evidence/ctf-build/`。当前 CLI 验证以 `adt-ctf:local` 的现标签为准。完整的复现以对应提交的 CI 干净构建日志、分层大小和镜像检查数据为准。VM 记录中，成功的构建复用了缓存，干净构建曾受下载网络限制。构建输入和安装报告见[固定资产与依赖](../docker/pins/README.md)。选装层的体积需由对应构建结果补录。

## CI 覆盖边界

`ctf-check.yml` 的核心构建使用官方下载源，隔离检查覆盖默认 `off` 和要求 internal
的靶场网络。默认档 Step 7d 在 Kali VM 上验证镜像 `a37fc08d`，包括 CLI、MCP、19 个
工具 ID、三条错误路径、原生退出码、15 秒超时、分页和 EOF。恢复 `off` 后再次核对
19 个工具 ID。验收证据留在 VM 的 `evidence/ctf-step7/step7d-default-*`。

CI 对核心和四个派生档执行构建与验证。五档体积报告比较同一 run 内的核心基线。
手工触发时，`size_metadata` 接收最多五档共享核心的 VM 实测数据，派生镜像均须提供 `base_id`。
CI 实测值标为 `ci-measured`，仅有 VM 实测值的档位标为 `local-measured`。缺少测量数据的档位
显示为 `Unmeasured`。 [PR #65 的 layer-sizes 报告](https://github.com/doudou0308/agent-docker-tools/actions/runs/49296935583/job/151685125532)

## 核心传递依赖显式定版

核心依赖修复提交 `d2dec9c` 在同一条 pip 安装命令中固定 `pydantic==2.11.10` 和 `pydantic-core==2.33.2`，与核心原有的 `mcp==1.28.1` 和 GhidraMCP 7.0.0 wheel 一起安装。这两个版本用于解决官方 PyPI 上解析到不兼容候选时的从零构建失败。核心 CI 直接使用 [Dockerfile](../Dockerfile) 的默认下载源和安装命令。

### 授权单列

核心依赖修复经一次授权，变更仅限这两个传递依赖的显式定版。CTF 镜像的选装开关和运行时
网络权限分别控制。

## 规格变更记录

2026-12-13，inventory 中的 `ADT_CTF_NET=0/1` 判定为 drift，本文依监督裁决 v3 修正为四值，并按 v3.1 更新默认 egress 网段和靶场网络的 internal 条件。清单比对基线为 `76a4ffe`，v3.1 修正见 `40ec2ce`，v3.2 修正见 `e2396f9`。v3.2 进一步冻结默认 19 个工具 ID、作业根目录和保留语义。合流时核对这些条款和靶场网络属性。
