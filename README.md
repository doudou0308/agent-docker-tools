# agent-docker-tools

[![核心发布检查](https://github.com/doudou0308/agent-docker-tools/actions/workflows/release-check.yml/badge.svg)](https://github.com/doudou0308/agent-docker-tools/actions/workflows/release-check.yml) [![CTF 隔离与构建检查](https://github.com/doudou0308/agent-docker-tools/actions/workflows/ctf-check.yml/badge.svg)](https://github.com/doudou0308/agent-docker-tools/actions/workflows/ctf-check.yml)

agent-docker-tools 是面向 CTF 与网络安全分析的 Linux amd64 Docker 工具集，让 DSH 或 IDE 里的 Agent 通过 MCP 检查本地文件、ELF 和归档，或用 Ghidra 查看函数伪代码。

[快速开始](#快速开始) · [接入 DSH](#接入-dsh) · [接入 TRAE](agent-work/README.md#trae-连接-kali-docker) · [五档对照](#五档对照) · [镜像体积](#镜像体积) · [离线安装](#离线安装) · [文档索引](#文档索引)

## Windows 本地模型

[Qwen4-35B-A3B 部署说明](windows-qwen4/README.md) · [下载 Windows x64 轻量包](https://github.com/doudou0308/agent-docker-tools/releases/tag/qwen4-windows-v1.0.0)

首次联网准备 Strata 和 UD-IQ4_XS 权重，校验后即可在本机离线启动。模型服务独立运行，默认地址为 `http://127.0.0.1:8080/v1`。

模型就绪后，可用 [Windows 离线客户端](docs/windows-offline-cli.md) 提交题面、线索和最多 8 份附件，保存中文 Markdown 报告。已有便携目录时，按[校验与启动说明](docs/windows-offline-bundle.md)运行。可选的本机 Kali 复核默认关闭。

## 五档对照

先用 **core** 验证一个文本文件。需要分析固件、图片或 Android 字节码时，选择 **default**。r2、offensive 和 dev 的数据分别对应在 default 上单独选装一层的结果。

| 档位 | 构建配置 | 入口数 | 包含内容 |
| --- | --- | ---: | --- |
| core | 核心 Compose | 12 | 基础 Linux 工具、Ghidra 和 GhidraMCP |
| default | CTF profile，三个构建开关均为 `0` | 19 | 样本分析工具，包括 `bulk_extractor` 2.2.0 和 RsaCtfTool |
| r2 | 独立选装 `ADT_CTF_R2=1` | 19 | radare2，仅 CLI，用于可信本地二进制 |
| offensive | 独立选装 `ADT_CTF_OFFENSIVE=1` | 33 | 包含 dsinternals，默认不安装 |
| dev | 独立选装 `ADT_CTF_DEV=1` | 19 | Node.js 20、npm、yarnpkg 4.1、PostgreSQL 17（含 psql）、Python 3.11.18、uv 和 Git，新增 MCP 入口为 0 |

**入口数是两份索引中的工具 ID 总数。** `adt-tools list` 列出 12 个核心 ID，CTF 索引在 default 档有 7 个，在 offensive 档有 21 个。仅提供 CLI 的工具不计入总数。

<details>
<summary>查看 12 个核心工具 ID 和底层命令</summary>

| 需求 | 工具 ID | 容器命令 |
| --- | --- | --- |
| 文件格式、SHA-256 | `file_type`、`sha256` | `file`、`sha256sum` |
| 前 256 字节、可打印字符串及偏移 | `hex_header`、`strings` | `xxd`、`strings` |
| ELF 架构、节布局、构建标识 | `elf_header`、`elf_sections`、`elf_notes` | `readelf` |
| ELF 装载段、声明的共享库 | `elf_segments`、`elf_dynamic` | `readelf` |
| 归档成员、JSON 顶层结构 | `archive_list`、`json_shape` | `bsdtar`、`jq` |
| 容器自身的 GhidraMCP 端口是否在监听 | `ghidra_port` | `nmap` 检查 `127.0.0.1:8766` |

</details>

## 快速开始

使用 DSH 可以直接复制[配置提示词](#接入-dsh)。Windows 上的 TRAE 可以[通过 SSH 接入 Kali 的工具箱](agent-work/README.md#trae-连接-kali-docker)。手动验证需要一台装有 Docker Engine 和 Docker Compose 的 Linux amd64 主机。以下命令都在仓库根目录执行。约 2 GiB 内存的主机可先看[小内存配置](#小内存主机)。

### 识别第一个文件

先确认仓库下尚无 `samples/hello.txt`，避免覆盖已有样本。Compose 会构建核心镜像并等待服务就绪。

~~~sh
mkdir -p samples ctf-solutions
printf 'hello from agent-docker-tools\n' > samples/hello.txt
docker compose up --build --wait --wait-timeout 240
docker compose exec -T agent adt-tools run file_type hello.txt
~~~

成功时，返回的 JSON 中 `output` 包含 `ASCII text`，`exit_code` 为 `0`。换成自己的样本时，把它放在 `samples/` 下，传入相对于这个目录的路径。

| 需要做什么 | 命令 |
| --- | --- |
| 列出核心工具 | `docker compose exec -T agent adt-tools list` |
| 查看服务健康状态 | `docker compose ps` |
| 排查启动失败 | `docker compose logs --tail=100 agent` |
| 停止并移除服务容器 | `docker compose down` |

已有当前镜像时可以省略 `--build`。`agent` 显示 `healthy` 表示 Ghidra REST 检查和 MCP SSE 握手均已通过。要验证实际反编译结果，运行 [ELF 自检](#验证分析能力)。

### 接入 DSH

已有 DSH 连接时，可直接使用[离线 CTF 附件分析与 flag 验证派发提示词](agent-work/dsh-static-review-prompt.md)。

把下面整段发给能执行终端命令、编辑 DSH 配置的 Agent。Docker 可以在本机，也可以在通过 SSH 连接的 Linux 虚拟机里。

```text
请帮我把 https://github.com/doudou0308/agent-docker-tools 接入 DSH，直接完成配置并验证。
1. 找到我的 DSH 配置和 Docker 主机。复用已有的仓库检出，没有就克隆；如果需要我提供虚拟机地址或 SSH 别名，先问我。
2. 在 Docker 主机的仓库根目录按 README 的快速开始启动核心服务，等健康检查通过。
3. 参考 agent-work/dsh-registration.yml，把 adt-toolbox 条目合并到 DSH 当前使用的 cordis.patch.yml，保留已有配置，避免重复注册。
   如果 DSH 和 Docker 分属两台机器，按 agent-work/README.md 的 SSH 示例配置。让 DSH 加载配置；如果需要我手动重开会话，请告诉我。
4. 在 Docker 主机的 samples/ 下新建一个未占用文件名的 ASCII 文本。通过 DSH 调用 adt_list_tools，再用 adt_run_tool 的 file_type 检查这个文件。
   请把实际识别结果、退出码和以后放题目附件的目录发给我。如果哪一步没通，告诉我卡在哪一步。
```

**怎样确认连通？** Agent 应能列出 12 个核心工具 ID，并从测试文件得到 `ASCII text` 和 `exit_code: 0`。

**怎样分析自己的附件？** 把附件放进 Agent 返回的 `samples/` 目录。假设文件名为 `challenge.bin`，可以这样提问。

> 请用 adt-toolbox 看一下 `challenge.bin` 是什么文件，算出 SHA-256。如果是 ELF，再告诉我它的架构和字节序，并指出你依据的输出。

[DSH 子 Agent 静态附件复测](docs/dsh-static-benchmark.md)记录了 Windows + Kali 组合中，缩小工具范围前后的首轮输入量、延迟和工具核对结果。

### 选择 CTF 档位

默认分析档复用核心镜像。首次构建顺序和启动命令见 [CTF Profile 的默认分析档](docs/ctf-profile.md#启用默认分析档)。

[五档表](#五档对照)中的三个安装开关均默认关闭。`Dockerfile.ctf` 读取构建参数决定安装内容。当前 `compose.ctf.yml` 仅在 `environment` 中声明这三个开关，修改运行时变量不会改变镜像中已安装的工具。

| 设置 | 默认值 | 取值规则 |
| --- | --- | --- |
| `ADT_CTF_R2`、`ADT_CTF_OFFENSIVE` | `0` | 构建时仅值为 `1` 才安装对应层，其他值跳过且不报错。 |
| `ADT_CTF_DEV` | `0` | `0` 关闭，`1` 启用。包装脚本遇到非法值以退出码 `2` 结束。 |
| `ADT_CTF_NET` | `off` | 有效值为 `off`、`egress`、`target`、`both`。包装脚本遇到非法值以退出码 `2` 结束。 |

## 网络与安全默认值

核心服务 `agent` 只加入内部网络 `isolated`（`internal: true`）。CTF 默认沿用 `isolated.internal=true`。安装开关与网络选择相互独立。[Compose 包装脚本](docker/ctf/ctf-compose.sh)先校验环境变量，再选择网络配置。

| `ADT_CTF_NET` | 在内部隔离网络之外连接的网络 |
| --- | --- |
| `off` | 无，默认仅保留内部隔离网络 |
| `egress` | 专用出口网络 |
| `target` | 预先创建的内部靶场网络 |
| `both` | 出口网络和内部靶场网络 |

`mcp-relay` 只在宿主机回环地址 `127.0.0.1:8766` 发布 GhidraMCP。两项服务都启用 `no-new-privileges`，并限制内存、CPU 和进程数。`agent` 保留 `DAC_OVERRIDE` 以写入宿主机用户拥有的报告目录，`mcp-relay` 移除全部 Linux capabilities。

| 宿主机目录 | 容器路径 | 权限 |
| --- | --- | --- |
| `samples/` | `/root/challenges` | 只读 |
| `scripts/` | `/root/scripts` | 只读 |
| `ctf-solutions/` | `/root/ctf-solutions` | 可写 |

从宿主机编辑脚本，在容器内把报告写入输出目录。样本和报告都排除在镜像构建上下文之外。

## 镜像体积

**体积只在同一列内可比。** 估算本地占用看 VM 解压列，比较 CI 压缩体积看 CI 列。计算增量时，两项取自同一列。

| 档位 | Kali VM 解压（字节） | CI 压缩（字节） | 层数 |
| --- | ---: | ---: | ---: |
| core | 1,566,875,237 | 878,044,948 | 15 |
| default | 3,955,128,755 | 1,664,050,758 | 31 |
| r2 | 3,999,966,797 | 1,676,700,893 | 31 |
| offensive | 4,953,589,120 | 2,046,143,264 | 31 |
| dev | 4,791,739,097 | 1,910,217,288 | 31 |

VM 列来自 Kali 本地解压镜像。CI 列的五个数值均来自 PR #65 的同一次运行，层数在两种口径下相同。[五档原始记录](docs/ctf-profile.md#v4-五档体积) · [CI 体积报告（run 49296935583）](https://github.com/doudou0308/agent-docker-tools/actions/runs/49296935583/job/151685125532)

## 离线安装

### 在断网主机导入 v0.4.0 报告镜像

这份 Linux amd64 镜像用于生成样本报告，内含 Python、`file` 和报告程序。需要 Ghidra 和 MCP 的主机可按[核心镜像传输说明](docs/core-release.md#下载源和代理)导入完整核心镜像。

在联网机器上从 [v0.4.0 发布页](https://github.com/doudou0308/agent-docker-tools/releases/tag/v0.4.0) 下载下方归档及同名 `.sha256` 文件。把两者复制到断网机器的同一目录，在该目录校验并导入。

~~~sh
archive=agent-docker-tools-offline-v0.4.0-linux-amd64.tar.gz
sha256sum -c "$archive.sha256" && docker image load -i "$archive"
~~~

导入后的单文件和批量报告示例见[在断网机器导入离线镜像](docs/core-release.md#在断网机器导入离线镜像)。

### 从源码构建报告镜像

首次构建需要访问基础镜像和 Debian 包源。运行时使用 `network_mode: none`，样本和脚本只读。下例使用快速开始的 `hello.txt`，以 Linux 宿主机用户身份写入报告，命令结束后自动移除容器。

~~~sh
docker compose -f compose.offline.yml build offline
docker compose -f compose.offline.yml run --rm -T --user "$(id -u):$(id -g)" offline \
  --identify --output /reports/hello.json /samples/hello.txt
cat ctf-solutions/hello.json
~~~

## 样本报告与交付

以下脚本在宿主机运行。只需要文件名、字节数和 SHA-256 时，使用 `python3 scripts/sample_info.py samples/hello.txt`，只依赖 Python 3。省略 `--output` 时报告写到标准输出。

### 生成单文件报告

~~~sh
python3 scripts/sample_info.py --identify --output ctf-solutions/hello.json samples/hello.txt
python3 scripts/sample_info.py --format markdown --output ctf-solutions/hello.md samples/hello.txt
~~~

`--identify` 和 Markdown 报告会调用系统的 `file` 识别 MIME 类型，并记录可识别的 ELF 架构。脚本只读取样本字节。未知类型通常显示为 `application/octet-stream`，Markdown 中未知架构显示为 `Unknown`。

需要 ELF 的位数、字节序或原始机器编号时，可加 `--elf-details`，也可和 `--batch` 一起用。JSON 报告中的细节写在 `elf` 字段里，可以单独使用这项功能，无需安装 `file`。

<details>
<summary>核对快速开始文本的 SHA-256</summary>

单文件报告支持用 `--expect-sha256` 核对已有的 SHA-256。下例校验快速开始创建的文本文件。校验其他文件时请使用对应的已知摘要。匹配时退出码为 0，摘要不匹配时仍输出实测报告，并在标准错误中给出差异，退出码为 1。该选项和筛选选项都可用于离线镜像。

~~~sh
python3 scripts/sample_info.py --expect-sha256 f0e4a637f12c6ebd053ec6630409bab54f5409e1a634905c1efe3645aab9f808 samples/hello.txt
~~~

</details>

### 批量筛选与去重

用 `--batch` 检查一个目录，按文件名排序输出 JSON Lines 清单。子目录和符号链接会跳过。遇到无法读取的条目时，清单保留该条目的 `error` 和其他文件的报告，命令返回 1。通过 `--output` 写文件时，输出位置应在样本目录外。

~~~sh
python3 scripts/sample_info.py --batch --identify --output ctf-solutions/samples.jsonl samples
~~~

加上 `--unique` 可按 SHA-256 合并重复文件。每组以排序后的第一个成功读取的文件为代表，其他文件名列在 `duplicates` 中。每个文件仍会计算哈希。与 `--identify` 一起使用时，同一哈希复用已成功的 MIME 检测结果。读取失败的文件仍保留各自的错误记录。离线容器同样接受 `--batch --unique`。

批量检查时可以按文件名筛选。重复使用 `--include` 可匹配多个模式，`--exclude` 优先排除命中的文件。模式区分大小写，仅匹配顶层文件名。用引号包住模式，避免 shell 提前展开。筛选发生在读取文件和按哈希去重之前，未匹配到文件时输出空清单。

~~~sh
python3 scripts/sample_info.py --batch --include '*.json' --include '*.txt' --exclude 'draft-*' samples
~~~

<details>
<summary>查看 PowerShell 筛选与去重示例</summary>

按文件名筛选样本，再按 SHA-256 合并内容相同的文件。重复文件名列在 `duplicates` 中。

![批量清单筛选文本样本、排除草稿，并将同内容文件列入 duplicates](docs/screenshots/batch-filter.png)

</details>

### 比较两次样本清单

在更新样本前后分别运行 `sample_info.py --batch` 并分别保存为 `ctf-solutions/before.jsonl` 和 `ctf-solutions/after.jsonl`，使用相同的筛选条件。在宿主机运行下面的命令即可按文件名和 SHA-256 比较，只需两份清单。普通清单和 `--unique` 去重清单可以混用。

~~~sh
python3 scripts/compare_manifests.py ctf-solutions/before.jsonl ctf-solutions/after.jsonl --output ctf-solutions/changes.json
~~~

JSON 中的 `added` 和 `removed` 列出文件名，`changed` 列出同名文件变更前后的摘要。重命名会显示为一次移除和一次新增。默认比较成功返回 0，加上 `--check` 后有差异返回 1。清单含错误记录、文件名重复或输入无效时返回 2，并保留原有输出文件。

<details>
<summary>查看 PowerShell 清单比较示例</summary>

比较两份 JSON Lines 清单，列出新增、移除和内容变化的文件。内容变化会显示前后两个摘要。

![样本清单比较结果，显示新增 notes.txt、移除 hello-copy.txt 以及 hello.txt 的摘要变化](docs/screenshots/manifest-comparison.png)

</details>

### 离线交付和还原样本

在宿主机从仓库根目录运行。发送方把目录中的常规文件、子目录和空目录打成 ZIP，并记录命令输出的一行 SHA-256。通过可信渠道将摘要交给接收方。打包期间应暂停对源目录的写入。

~~~sh
python3 scripts/sample_bundle.py pack samples samples.zip
~~~

接收方将 `EXPECTED_SHA256` 设为收到的摘要。在没有原始目录和 Docker 的机器上即可校验包或还原。还原命令自带校验，目标目录必须尚不存在。

~~~sh
python3 scripts/sample_bundle.py verify samples.zip --sha256 "$EXPECTED_SHA256"
python3 scripts/sample_bundle.py restore samples.zip restored-samples --sha256 "$EXPECTED_SHA256"
~~~

还原保留文件名、目录结构和文件字节。脚本使用无压缩 ZIP，只接收此打包方式支持的条目。权限、时间戳和可执行位不随包迁移。链接、设备文件以及 Windows 和 Linux 之间存在歧义的文件名都会导致命令失败。校验失败或条目损坏时不会发布还原目录。打包时最多需同时存放两份包，还原时需容纳包副本和还原文件。

<details>
<summary>查看 PowerShell 打包与还原示例</summary>

将样本目录打成 ZIP，用发送方提供的 SHA-256 校验后，还原文件和子目录。

![打包并核验 ZIP 的 SHA-256，随后列出已还原的文件和子目录中的样本](docs/screenshots/bundle-restore.png)

</details>

## 连接 IDE 和 DSH

### 直接调用容器工具

从 [DSH 注册示例](agent-work/dsh-registration.yml) 加载 `adt-toolbox`。Agent 调用 `adt_list_tools` 查用途，再用 `adt_run_tool` 指定工具 ID 和样本相对路径，直接取得原生命令输出。例如，`{"tool_id":"elf_header","sample":"demo.elf"}` 会调用容器里的 `readelf`。工具索引、返回字段及 Windows 连接 Kali 的配置见 [Agent 工作区说明](agent-work/README.md#按用途调用容器工具)。

`adt_run_tool` 的结构化结果包含合并后的标准输出和错误输出（`output`）、退出码（`exit_code`）、超时（`timed_out`）和截断状态（`truncated`）。单次调用限时 15 秒，输出预览最多 32 KiB。样本路径以 Docker 宿主机的 `samples/` 为起点。

### GhidraMCP（SSE）

工具箱里的 `ghidra_port` 检查容器内 TCP 8766 是否在监听。要确认 MCP 可以完成握手，查看 `docker compose ps` 的健康状态。要检查反编译能力，执行本文的 [ELF 自检](#验证分析能力)。

把 [工作区 MCP 配置](agent-work/.mcp.json) 加载到支持 MCP 的 IDE。GhidraMCP 连接指向 Docker 宿主机的 `http://127.0.0.1:8766/sse`。容器内的 Ghidra REST 使用 `127.0.0.1:8089`。Chrome DevTools 连接由 IDE 在宿主机通过 `npx` 启动，使用独立的无头浏览器会话。

如果 Docker 在另一台机器或虚拟机上运行，把 `user@docker-host` 换成实际的 SSH 登录地址，在 IDE 所在机器打开本地转发，并在使用 MCP 时保持该会话。

~~~sh
ssh -N -L 127.0.0.1:8766:127.0.0.1:8766 user@docker-host
~~~

使用 IDE 时，可以同时打开 [工作区说明](agent-work/README.md) 和独立维护的 [ctf-wiki](https://github.com/doudou0308/ctf-wiki)。

### 样本报告 MCP（stdio）

在运行 DSH 或其他 MCP 客户端的机器上，使用 Python 3.10 或更新版本创建虚拟环境并安装 `mcp==1.28.1`。将虚拟环境 Python 的绝对路径设为启动命令，将 `scripts/report_mcp.py` 的绝对路径设为第一个参数。DSH 用户可将示例条目加入 `cordis.patch.yml` 的 `insert` 列表，并替换示例中的两个路径。[DSH 注册示例](agent-work/dsh-registration.yml)

| 工具 | 返回内容 |
| --- | --- |
| `adt_identify` | `samples/` 中指定文件的大小和 SHA-256。设置 `identify=true` 时，使用本机 `file` 添加 MIME 类型，并报告可识别的 ELF 架构。 |
| `adt_list_reports` | 按名称列出报告目录顶层的可见文本报告，每页最多 100 项。 |
| `adt_get` | 读取 `ctf-solutions/` 中指定文本报告，每次最多 32 KiB。传入 `offset_bytes=0` 开始分页。 |
| `adt_status` | MCP 所在机器上的 Docker 容器状态及健康摘要。本机 Docker 不可用时返回结构化错误。 |
| `adt_capabilities` | 报告预览上限，以及本机是否安装了 Docker CLI 和 `file`。 |

如果报告按案件存放，可以用 `adt_list_reports(directory="case-a")` 查看该目录的文件，并把返回的 `case-a/result.md` 直接传给 `adt_get`。如果需要翻页，同时传入当前的 `directory` 和上一页最后一个路径 `after`。

如果 DSH 跑在 Windows、Docker 跑在 Kali 虚拟机上，SSH 隧道用于 GhidraMCP 的 SSE 连接。stdio 服务读取 Windows 上的样本与报告，容器状态应在 Kali 上查询。目录覆盖和 JSONL 审计参数见[核心版说明](docs/core-release.md#通过-stdio-调用样本报告)。

## 主机配置与调试

### 小内存主机

约 2 GiB 内存的 Linux 主机可以将以下配置加入 `.env`，从小样本开始。可在联网的 Linux amd64 机器上提前构建镜像，再导入目标主机。

~~~dotenv
ADT_GHIDRA_MEM=768m
ADT_MEM_LIMIT=1500m
~~~

分析较大样本时，可从 4 GiB 主机、`ADT_GHIDRA_MEM=2g` 和 `ADT_MEM_LIMIT=3g` 开始调优。容器内存上限还需给 JVM 非堆内存和 MCP 进程留出空间。

<details>
<summary>配置下载源、代理和资源上限</summary>

需要时在仓库根目录的 `.env` 中配置以下变量。代理用于镜像构建。

| 变量 | 用途 |
| --- | --- |
| `ADT_BUILD_HTTP_PROXY`、`ADT_BUILD_HTTPS_PROXY` | 镜像构建时使用的代理 |
| `ADT_PIP_INDEX_URL` | 构建时使用的 Python 软件源，默认为官方 PyPI |
| `ADT_GHIDRA_MEM` | Java 最大堆，默认 `768m`，也接受 `2g` 等值 |
| `ADT_GHIDRA_DOWNLOAD_URL`、`ADT_GHIDRA_MCP_DOWNLOAD_BASE` | 可选的 Ghidra ZIP URL 与 GhidraMCP 7.0.0 发布目录 URL |
| `ADT_READY_TIMEOUT` | Ghidra REST 和 MCP SSE 共用的启动预算，默认 180 秒 |
| `ADT_MEM_LIMIT`、`ADT_CPUS`、`ADT_PIDS_LIMIT` | 核心容器上限，默认为 8 GiB、4 个 CPU、512 个进程 |

代理变量可设为空。Python 软件源为空时使用官方 PyPI。

调大 `ADT_READY_TIMEOUT` 时，相应调大 Compose 的 `--wait-timeout`。

GitHub 直连受限时，可以使用能提供对应原始发行文件的可信内部镜像或转发服务。默认使用官方 URL，构建始终核对 Dockerfile 固定的 SHA-256。镜像配置与整镜像传输步骤见[核心版下载说明](docs/core-release.md#下载源和代理)。

</details>

<details>
<summary>以非 root 用户运行</summary>

在 Linux 上，先创建 `ctf-solutions/` 并让当前用户可写。使用当前非零 UID 和 GID，使新报告归当前用户所有。样本和脚本还需要允许该用户读取。

~~~sh
mkdir -p ctf-solutions
export ADT_UID="$(id -u)" ADT_GID="$(id -g)"
export COMPOSE_FILE=docker-compose.yml:compose.hardened.yml
docker compose up --build --wait --wait-timeout 240
docker compose exec -T agent file /root/challenges/hello.txt
~~~

启用后，`exec` 默认以指定用户执行，工作目录仍是 `/root`。只读根文件系统只允许持久写入 `/root/ctf-solutions`，临时文件和会话数据写入容器停止时清空的 `/tmp`。需要带入样本时直接放到宿主机 `samples/`。需要写入临时文件时用 `docker compose exec -T agent sh -c 'cat > /tmp/input.bin' < input.bin`，使文件归容器运行用户所有。`rexec.py cp_to` 的 `/root` 默认目标在此模式下只读。需要原有 root 写入行为或 `SYS_PTRACE` 时，取消 `COMPOSE_FILE` 并用对应配置重新创建容器。

</details>

<details>
<summary>附加调试器与调用宿主机脚本</summary>

需要将调试器附加到核心容器进程时，单独加载调试覆盖文件以增加 `SYS_PTRACE`。

~~~sh
docker compose -f docker-compose.yml -f docker-compose.debug.yml up --wait --wait-timeout 240
~~~

宿主机上导入 `scripts.rexec` 后，`sh(command)` 返回合并后的文本。用 `run(command)` 可分别读取 `stdout`、`stderr` 和 `returncode`。每个输出流预览最多保留 32 KiB 的输入字节。超出时 `truncated` 为 `True`，`output_files` 提供宿主机临时日志路径，CLI 也会打印路径。用完日志后可删除对应文件。

执行超时由容器内计时，对普通命令及其后台子进程所在的进程组发送 TERM，再对剩余进程发送 KILL。主动创建独立会话的进程超出这项回收保证。超时时 `run()` 抛出 `subprocess.TimeoutExpired`，CLI 返回 124。

通过命令行调用 `cp_to` 或 `cp_from` 时，复制失败会向标准错误输出原因并返回非零退出码。Python 接口继续返回文本。

`rexec.py` 支持在宿主机导出 `ADT_CONTAINER`、`ADT_WORK_DIR` 和 `ADT_TIMEOUT`。默认容器名为 `agent-docker-tools`，工作目录和 `cp_to` 的默认目标均为 `/root`。执行超时默认 300 秒，复制默认 30 秒。设置 `ADT_TIMEOUT` 会同时覆盖两者，Python 的 `run(..., timeout=...)` 可按次指定。

</details>

### 验证分析能力

核心镜像构建完成后，可以用一次性容器执行自检。它生成一个最小 x86-64 ELF，用 Ghidra 导入、打开并分析，然后验证 `main` 的反编译结果返回 `42`。约 2 GiB 内存的主机可先执行 `docker compose stop`，为自检的 JVM 腾出内存。

~~~sh
docker compose run --rm --no-deps -T --entrypoint python3 agent /root/scripts/analysis_smoke.py
~~~

成功时脚本打印 `Ghidra analysis smoke test passed.`。

### 打包核心版源码

从仓库根目录运行 `python3 scripts/package_core.py dist/agent-docker-tools-core.zip`，生成核心版源码 ZIP 和校验值。解压后可在包内使用 `docker compose`。归档中的 `compose.yml` 与 `docker-compose.yml` 内容一致，用于兼容旧命令。若 Compose 提示找到两份配置，可用 `-f docker-compose.yml` 明确选择。

校验下载的源码包时，把 `CORE_ZIP` 设为实际 ZIP 路径，把 `EXPECTED_SHA256` 设为同批发布的校验值，在仓库根目录执行以下命令。校验失败时命令返回非零退出码。

~~~sh
python3 scripts/package_core.py "$CORE_ZIP" --verify "$EXPECTED_SHA256"
~~~

## 文档索引

| 我想做什么 | 从哪里开始 |
| --- | --- |
| 构建核心版、传输镜像、排查启动问题 | [核心版说明](docs/core-release.md) · [日常操作](docs/operations.md) |
| 配置 DSH、IDE 或远程 Docker 主机 | [Agent 工作区](agent-work/README.md) · [DSH 注册示例](agent-work/dsh-registration.yml) · [IDE 配置](agent-work/.mcp.json) |
| 查看 Windows 本机测试结果 | [Windows 离线客户端验证记录](docs/evidence/windows-offline-validation-2026-12-17.md) |
| 查工具版本、入口和执行限制 | [CTF 工具清单](docs/ctf-tools-inventory.md) · [CTF Profile 说明](docs/ctf-profile.md) |
| 核对构建环境与隔离设置 | [核心 Compose](docker-compose.yml) · [CTF 覆盖文件](compose.ctf.yml) · [环境变量示例](.env.example) |

<details>
<summary>查阅近期更新与合并记录</summary>

- Step 9 全量工具已入档。默认分析档补齐 `bulk_extractor` 和 RsaCtfTool，开发工具可独立选装。 [PR #65](https://github.com/doudou0308/agent-docker-tools/pull/65) · [PR #66](https://github.com/doudou0308/agent-docker-tools/pull/66) · [PR #67](https://github.com/doudou0308/agent-docker-tools/pull/67)
- 离线交付样本目录。`sample_bundle.py` 可打包文件和子目录，用 SHA-256 核验 ZIP，再还原到新目录。 [PR #61](https://github.com/doudou0308/agent-docker-tools/pull/61)
- 比较两次样本清单。`compare_manifests.py` 列出新增、移除和内容变更，支持普通清单和去重清单。 [PR #60](https://github.com/doudou0308/agent-docker-tools/pull/60)
- 批量报告可用 `--include` 和 `--exclude` 按文件名筛选，单文件报告可用 `--expect-sha256` 校验摘要。 [PR #59](https://github.com/doudou0308/agent-docker-tools/pull/59)
- 便携报告可选记录 ELF 位数、字节序和机器编号，改善了旧终端的 Markdown 输出。 [PR #45](https://github.com/doudou0308/agent-docker-tools/pull/45) · [PR #57](https://github.com/doudou0308/agent-docker-tools/pull/57)

</details>

## 许可证与依赖固定

项目源码按 [MIT](LICENSE) 授权。

镜像使用按内容摘要固定的 [Debian 13 官方基础镜像](https://github.com/debuerreotype/docker-debian-artifacts)、[Ghidra 12.1.4](https://github.com/NationalSecurityAgency/ghidra/releases/tag/Ghidra_12.1.4_build) 和 [GhidraMCP 7.0.0](https://github.com/bethington/ghidra-mcp/releases/tag/v7.0.0)。发行包中的许可证和声明随镜像保留，系统包和 Python 包的许可信息随各自安装目录提供。镜像通过 [Dockerfile](Dockerfile) 构建，构建上下文的允许文件见 [.dockerignore](.dockerignore)。

核心镜像固定 Debian 的 Linux amd64 manifest。[CTF 构建阶段](Dockerfile.ctf)固定 OCI index，其中的 Linux amd64 manifest 与核心使用同一快照。

| 核对内容 | 仓库记录 |
| --- | --- |
| 第三方许可与声明 | [CTF 许可清单](docker/licenses/ctf/README.md)，64 项、101 份原文 |
| 下载资产的版本与 SHA-256 | [固定清单说明](docker/pins/README.md) · [资产 TSV](docker/pins/ctf-asset-digests.tsv)，36 条数据记录 |
| RsaCtfTool 的 Python 依赖 | [依赖冻结清单](docker/pins/rsactftool-freeze.txt)，15 行 |

## CI 状态

页首徽章链接到工作流。下表列出已通过的运行记录。仅修改 README 时，CTF 工作流的路径过滤规则不会触发构建。

| 工作流 | 验证范围 | 通过记录 |
| --- | --- | --- |
| [核心发布检查](.github/workflows/release-check.yml) | 通过 MCP stdio 逐项核对核心工具输出，验证 ELF 反编译、网络隔离、回环端口、非 root 写报告、离线报告和超时回收 | [49328123452](https://github.com/doudou0308/agent-docker-tools/actions/runs/49328123452) |
| [CTF 隔离与构建检查](.github/workflows/ctf-check.yml) | 10 个 job 覆盖五档构建、样本自检、隔离和分层体积 | [49316565394](https://github.com/doudou0308/agent-docker-tools/actions/runs/49316565394) |

Windows CI 用 Python 3.11 验证宿主机脚本、真实 MCP stdio 会话、路径处理和报告分页，并用模拟响应测试模型自检，无需下载权重。Python 3.12 另跑样本打包与还原测试，覆盖 Windows 文件时间戳差异。Linux CI 验证容器和镜像。CTF 工作流将一次构建的核心镜像保存为 `adt-core-image`，供派生档复用。镜像构建使用 `--provenance=false --sbom=false`。
