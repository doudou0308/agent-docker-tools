# agent-docker-tools

[![核心发布检查](https://github.com/doudou0308/agent-docker-tools/actions/workflows/release-check.yml/badge.svg)](https://github.com/doudou0308/agent-docker-tools/actions/workflows/release-check.yml) [![CTF 隔离与构建检查](https://github.com/doudou0308/agent-docker-tools/actions/workflows/ctf-check.yml/badge.svg)](https://github.com/doudou0308/agent-docker-tools/actions/workflows/ctf-check.yml)

🧰 **为 CTF 附件分析提供 Docker 工具环境。**

将附件放入 `samples/`，在 IDE 中说明检查目标。Agent 通过 MCP 选用工具，根据返回结果决定下一步。更换附件后，可以沿用同一工具环境。

[实战案例](#实战案例) · [按赛道看工具](#预装工具) · [快速开始](#快速开始) · [接入 DSH](#接入-dsh) · [赛中工作流](#赛中工作流) · [架构与数据流](#架构与数据流) · [参与共建](#参与共建)

<a name="实战案例"></a>

## 测试案例

**DAS6月-xuans · 逆向 · DSH + 本地 Qwen4 + Kali Docker** 🧪

![DAS6月-xuans 题面，已隐去 flag、原始会话与私人路径](docs/screenshots/das6-xuans.png)

题面提供一句提示和一个 ZIP 附件。选手解压后，将无扩展名的 `DAS6月-xuans` 交给 DSH（运行 Agent 的客户端）。本地 Qwen4 通过 `adt-toolbox` 调用 Kali 容器中预装的 `file`、`sha256sum` 和 `strings`。工具输出显示，样本是 64 位 ELF，字符串预览包含文件偏移。

| 实测指标          | 结果      |
| ------------- | ------- |
| 获得文件类型和指纹     | 6.3 秒   |
| 获得字符串预览       | 10.8 秒  |
| 三次 MCP 调用合计耗时 | 124 毫秒  |
| Agent 首次提出待验证的 flag | 12:43:50.184（UTC+8，距发题约 5 分 47 秒） |

三次 MCP 往返耗时分别为 68、29 和 27 毫秒。前 10.8 秒计入模型选工具和两轮调用之间的等待。后续分析包含选手与 Agent 的多轮交互，以及 Agent 经 SSH 在容器内执行的命令。候选用时截至 Agent 在推理中首次提出完整候选值。本地验证和平台判题另计。

<details>
<summary>查看样本指纹与计时依据</summary>

- 2026 年 12 月 17 日的 DSH 会话使用本地模型 `qwen4-35b-a3b-ud-iq4_xs`。解压后的样本大小为 909,912 字节，SHA-256 为 `6481858a735fc405dbec3d8dba575baf24b754f08f70d74c71c8c4cabc9324e2`。
- 以该题消息到达 DSH 的时间 12:38:03.606 为起点。文件类型、摘要、字符串预览分别在 12:38:09.892、12:38:09.921、12:38:14.435 返回。
- 12:43:50.184，Agent 在推理中首次提出待验证的 flag，距发题 5 分 46.578 秒。首个候选与最终通过验证的值不同。
- 13:45:02.194，工具向 Agent 返回后来通过验证的 flag，距发题 66 分 58.588 秒。13:45:12.981，本地正反例验证结果返回。
- 当时模型和容器已经运行。用时包含模型等待和人工交互，未做手工操作对照。期间 GhidraMCP 导入曾报路径错误和超时。这里仅列实际返回的结果，省略题目附件、答案和原始会话。

| 距收到题目 | 实际调用 | 选手拿到的结果 |
| --- | --- | --- |
| 6.3 秒 | `file_type`、`sha256` | 64 位小端 x86-64 ELF，静态链接，已剥离符号。摘要与原附件一致。 |
| 10.8 秒 | `strings` | 返回带偏移的可打印字符串。`truncated: true` 表示只拿到 32 KiB 预览。 |
| 约 67 分 9 秒 | 多轮分析后在容器内做正反例验证 | 样本对候选答案返回 `You are right`，改动候选后返回 `Wrong`。 |

</details>

## 预装工具

先用核心版 `core` 接通 Agent。需要图片、固件或 Android 工具时，再叠加 CTF 默认分析档。下表用「CTF 档」标出需要额外构建的工具。

| 类别 | 主要工具 |
| --- | --- |
| 通用 / 归档 | file、sha256sum、xxd、strings、bsdtar |
| Web / JSON 附件 | jq |
| Pwn / 二进制 | GNU readelf、GDB、gdb-multiarch（CTF 档）、Pwndbg（CTF 档） |
| 逆向 / Android | Ghidra 12.1.4 + GhidraMCP 7.0.0（MCP Server）、JADX（CTF 档） |
| Misc / 图片与多媒体 | CTF 档的 pngcheck、zsteg、ImageMagick、FFmpeg、SoX |
| 固件 / 取证 | CTF 档的 Binwalk、Foremost、Sleuth Kit、Volatility 3 |
| 离线流量 | CTF 档的 TShark、Scapy |

查看 `adt_list_tools` 和 `ctf_list_tools` 中的 `available`，确认 Agent 能直接调用哪些工具。JADX 等工具走容器命令行，GhidraMCP 单独连接。[工具清单](docs/ctf-tools-inventory.md) · [五档与镜像体积](docs/usage.md#五档对照)

## 快速开始

下面用仓库里的一张 PNG 做赛前演练。把它改名为 `warmup.bin`，让 Agent 根据文件内容判断格式和尺寸。请准备完整源码仓库、Linux amd64 上的 Docker Engine 与 Compose，以及支持 MCP 的 Agent。可以沿用现有模型。

### 启动核心容器

在 Docker 主机上运行。首次构建需要联网，建议在赛前完成。已有源码时从仓库根目录执行后四行。

```sh
git clone https://github.com/doudou0308/agent-docker-tools.git
cd agent-docker-tools
mkdir -p samples ctf-solutions
cp -n docs/screenshots/batch-filter.png samples/warmup.bin
docker compose up --build --wait --wait-timeout 240
docker compose exec -T agent adt-tools run file_type warmup.bin
```

看到 `exit_code` 为 `0`，且 `output` 包含 `PNG image data` 和 `1704 x 312`，就说明容器能读到附件。`cp -n` 会保留已有文件，若结果不同先检查是否重名。

赛中已有核心镜像时，用 `docker compose up --no-build --wait --wait-timeout 240` 启动。需要图片结构检查等扩展能力时，赛前按 [CTF 默认分析档](docs/ctf-profile.md#启用默认分析档)构建，并沿用该档的 Compose 配置启动。

### 接入 DSH

**只需选一种接入方式。** 第一次先注册 `adt-toolbox`，无需同时配置报告服务或 Ghidra。

| 使用环境 | 如何接入 |
| --- | --- |
| DSH 与 Docker 在同一台机器 | 将 [DSH 注册示例](agent-work/dsh-registration.yml) 中的 `adt-toolbox-mcp` 条目加入 `cordis.patch.yml` 的 `insert` 列表，重新加载配置。[可复制的配置提示词](docs/usage.md#接入-dsh) |
| Windows 运行 DSH 或 TRAE，Kali 虚拟机运行 Docker | 通过 SSH 连接 [DSH 工具箱](agent-work/README.md#按用途调用容器工具) 或导入 [TRAE 模板](agent-work/README.md#trae-连接-kali-docker)。附件放到 **Kali 仓库** 的 `samples/` |
| 其他支持本地 stdio 的 MCP 客户端 | Docker 在本机时，把下方 `adt-toolbox` 条目合并进现有 `mcpServers` |

```json
{
  "mcpServers": {
    "adt-toolbox": {
      "command": "docker",
      "args": ["exec", "-i", "agent-docker-tools", "adt-tools", "mcp"]
    }
  }
}
```

### 让 Agent 分析第一个附件

在刚接入工具箱的会话中发送下面这段话。

> 用 adt-toolbox 检查 `warmup.bin`。先列出可用工具，再通过文件类型和文件头判断真实格式、宽度和高度。给出对应的工具 ID 和证据，标明超时或截断情况。不要执行附件。

可以用[原图](docs/screenshots/batch-filter.png)核对回答。`file_type` 应识别出 **1704 × 312 的 PNG**，`hex_header` 返回的前八字节应为 `89 50 4e 47 0d 0a 1a 0a`。只列出工具名，说明还没验证样本读取。

换成比赛附件时，`samples/round1/demo.bin` 对应的参数是 `round1/demo.bin`。在 CTF 默认分析档中，还可以让 Agent 用 `pngcheck` 复核上面的图片。注意两个接口接收文件名的方式不同。

| 接口 | 参数示例 |
| --- | --- |
| `adt_run_tool` | `{"tool_id":"file_type","sample":"warmup.bin"}` |
| `ctf_run_tool` | `{"tool_id":"pngcheck","args":["warmup.bin"]}` |

需要为本机静态检查写宿主审计时，可使用 [禁网静态检查入口](docs/usage.md#带宿主审计的禁网静态检查)。

## 赛中工作流

📋 赛前完成步骤 0，每道题重复步骤 1 到 6。用[快速开始](#快速开始)里的 PNG 演练，将图片复制为 `demo.bin`，再按文件内容核对格式和尺寸。在 Linux Docker 主机的仓库根目录执行下文命令。

```mermaid
flowchart TD
    A["赛前构建镜像"] --> B["附件落盘到 samples/"]
    B --> C["指纹初筛"]
    C --> D{"按材料分流"}
    D -->|ELF / Pwn| E["核对 ELF 头与加固属性"]
    D -->|图片 / Misc| F["检查图片结构与文本线索"]
    D -->|固件 / 归档 / 流量| G["核对签名、成员或协议"]
    D -->|Android / 逆向| H["核对类名与函数"]
    E --> I{"工具如何返回结果？"}
    F --> I
    G --> I
    H --> I
    I -->|同步或命令行| J["核对返回字段和输出行"]
    I -->|后台作业| K["查状态并分页读取"]
    K --> J
    J --> L["写回报告到 ctf-solutions/"]
```

### 0x00 赛前构建并核对工具

联网构建核心镜像。确认 `agent` 和 `mcp-relay` 就绪后，查询核心工具索引。

```sh
mkdir -p samples ctf-solutions
docker compose up --build --wait --wait-timeout 240
docker compose ps
docker compose exec -T agent adt-tools list
```

需要扩展工具时，在核心镜像上构建 [CTF 默认分析档](docs/ctf-profile.md#启用默认分析档)。切换镜像后重新连接 MCP。

```sh
ADT_CTF_NET=off docker compose -f docker-compose.yml -f compose.ctf.yml build agent
ADT_CTF_NET=off docker compose -f docker-compose.yml -f compose.ctf.yml up -d --wait
docker compose -f docker-compose.yml -f compose.ctf.yml exec -T agent ctf-tools list
```

核对两份索引。`adt-tools list` 只列 12 个核心 ID。叠加默认分析档后，用 `ctf_list_tools` 或上面的 `ctf-tools list` 查看 6 个扩展 ID，合计 18 个。检查所需条目的 `available` 是否为 `true`。

### 0x01 把附件放进只读目录

将附件复制到 Docker 主机。若 DSH 在 Windows 上运行、Docker 在 Kali 上运行，将附件放入 **Kali 那份仓库的 `samples/`**。容器从挂载目录读取附件，无需执行 `docker cp`。

| 宿主机目录 | 容器内路径 | 权限 |
| --- | --- | --- |
| `samples/` | `/root/challenges` | 只读 |
| `ctf-solutions/` | `/root/ctf-solutions` | 可写 |
| `scripts/` | `/root/scripts` | 只读 |

复制示例图片并比对摘要。换成比赛附件时，把两处原图路径换成自己的文件。`cp -n` 保留已有文件，两个摘要不同就先检查是否重名。

```sh
mkdir -p samples/round1
cp -n docs/screenshots/batch-filter.png samples/round1/demo.bin
sha256sum docs/screenshots/batch-filter.png samples/round1/demo.bin
```

传给工具的路径从 `samples/` 起算。传 `round1/demo.bin`，不要传 `samples/round1/demo.bin`。

### 0x02 核对文件指纹

先让 Agent 核对格式、文件指纹和文件头。复查时，在宿主机逐条执行表中的命令。

> 用 adt-toolbox 只读检查 `round1/demo.bin`。先核对格式、SHA-256 和文件头，再按文件内容选工具。只对归档列目录。给出每个结论对应的工具 ID 和输出行，说明结果是否完整。不要执行附件。

| 工具 ID | 在 Docker 主机执行 | 看什么 |
| --- | --- | --- |
| `file_type` | `docker exec agent-docker-tools adt-tools run file_type round1/demo.bin` | 核对格式。示例虽以 `.bin` 结尾，输出仍应含 `PNG image data` 和 `1704 x 312`。 |
| `sha256` | `docker exec agent-docker-tools adt-tools run sha256 round1/demo.bin` | 对照步骤 1 的摘要，确认容器和宿主机读到同一份文件。 |
| `hex_header` | `docker exec agent-docker-tools adt-tools run hex_header round1/demo.bin` | 读前 256 字节。PNG 签名为 `89 50 4e 47 0d 0a 1a 0a`。 |
| `strings` | `docker exec agent-docker-tools adt-tools run strings round1/demo.bin` | 记录库名、提示语或报错文本及其文件偏移，留意预览是否截断。 |
| `archive_list` | `docker exec agent-docker-tools adt-tools run archive_list round1/demo.bin` | 只对归档运行。记录成员名和层级，先不解包。 |

通过 MCP 调用 `adt_run_tool` 时，传入以下参数。

```json
{"tool_id":"file_type","sample":"round1/demo.bin"}
```

[实战案例](#实战案例)中的 6.3 秒和 10.8 秒都从选手发题算到结果返回，包含模型选工具的等待。单次 MCP 往返时间要从发出该次调用算起。

### 0x03 按材料分流

按步骤 2 确认的文件类型选择检查项。提交后台作业前，查索引确认入口的 `kind` 为 `job`。

| 材料 | 先调什么 | 接着看什么 | 哪些走后台作业 |
| --- | --- | --- | --- |
| ELF / Pwn | `elf_header`、`elf_segments`、`elf_dynamic` | 用 `checksec` 核对 PIE、NX、RELRO、Canary。按需用 `elf_sections` 查节、`elf_notes` 查构建标识。 | 这里的 ELF 检查均为同步入口 |
| 图片 / Misc | PNG 先用 `pngcheck` 检查结构 | 对 PNG 或 BMP 用 `zsteg_check` 复核可疑线索，记录原始输出行。 | 两项均同步 |
| 固件 / 归档 | 固件用 `binwalk_scan`，归档用 `archive_list` | 前者只扫签名，不提取。区分签名命中的偏移和归档实际列出的成员。 | 两项均同步 |
| 离线流量 | 用 TShark 读取已有抓包 | 记下协议和帧号，按需用 Scapy 复核对应字段。 | 走 CLI 或 Python 接口 |
| Android / 逆向 | 用 JADX CLI 核对 Android 类名 | 查看本地原生程序时，通过 `http://127.0.0.1:8766/sse` 连接 GhidraMCP，记录函数名和地址。 | 分别走 CLI 和独立 MCP 服务 |

继续用 PNG 演练。在 CTF 默认分析档运行以下命令，核对输出里的尺寸和结构检查结果。核心版可以直接用步骤 2 的文件头继续核对。

```sh
docker exec agent-docker-tools ctf-tools run pngcheck round1/demo.bin
```

容器默认只有内部网络。确需出网时，调用 [Compose 包装脚本](docker/ctf/ctf-compose.sh) 并显式设置 `ADT_CTF_NET=egress`。只给普通 `docker compose` 设置该变量不会加载出口网络。[网络模式说明](docs/ctf-profile.md#网络模式-v31)

### 0x04 判断是否需要后台作业

同步调用的时限为 **15 秒**，输出预览上限为 **32 KiB**。预计超限时，查 [CTF 工具索引](docker/ctf/ctf_tools.py)。有对应的 `job` 入口时，才提交后台作业。`sync` 入口超时后无法直接转为作业。使用核心版或只做 `pngcheck` 检查时，直接进入步骤 5。

```sh
docker exec agent-docker-tools ctf-tools list
```

| 接口 | 预算 | 如何判断 |
| --- | --- | --- |
| `ctf_job_start` | 提交最多 5 秒 | 保存返回的 `job_id`。收到 `busy` 时，先等当前作业结束。 |
| `ctf_job_status` | 查询最多 5 秒，附最后 8 KiB | 查看 `status`、`age_s` 和 `tail`。`running` 时退出码为空，`finished` 只表示进程已结束。 |
| `ctf_job_result` | 每页最多 32 KiB | 从 `offset=0` 读取，把 `next_offset` 传给下一页。作业结束且 `eof=true` 时才算读完。 |

拿到 `job_id` 后，也可以在宿主机查看状态和第一页输出。

```sh
{
  printf 'job_id > '
  read -r job_id
  docker exec agent-docker-tools ctf-tools job-status "$job_id"
  docker exec agent-docker-tools ctf-tools job-result "$job_id" 0
}
```

按[作业配置说明](docs/ctf-profile.md#工具执行和超时)设置 `ADT_CTF_JOB_TIMEOUT`，默认 900 秒，允许范围 60–3600 秒。`ADT_CTF_JOB_MAX` 默认允许 1 个并发作业。容器只保留最近 5 个作业，重启后历史丢失。先保存需要的输出，再停服务。

### 0x05 核对返回字段和证据行

用下方命令复核示例文件头。读取 JSON 中的 `output` 和三个状态字段，判断工具是否完成及输出是否完整。

```sh
docker exec agent-docker-tools adt-tools run hex_header round1/demo.bin
```

- 查 `exit_code`。非 0 时先读报错首行。Ropper 遇到部分输入错误仍会返回 0，需同时核对输出里的诊断。
- 查 `timed_out`。为 `true` 时标记检查未完成，不能按“没有发现”记录。
- 查 `truncated`。为 `true` 时只引用可见部分。案例中 `strings` 退出码为 0，预览仍被截断。

核心工具返回这三个字段。扩展工具先看 `error`，缺失字段不能当作 `false`。`checksec` 的加固属性在 `result` 中。后台作业从状态接口读退出码和超时标记，从结果接口核对分页是否读完。

每条结论都要指回具体输出行。证据不足就写明缺什么。示例可以这样记录。

> `round1/demo.bin` 是一张 1704 × 312 的 PNG。`hex_header` 首行以 `00000000: 8950 4e47 0d0a 1a0a` 开头，符合 PNG 签名。`file_type` 输出 `PNG image data, 1704 x 312`，给出了宽和高。

### 0x06 写报告复盘

在宿主机用 `scripts/sample_info.py` 生成文件报告。使用 `--identify` 时，宿主机须安装 `file`。下方命令保留同名报告。换题时另选报告名。

```sh
report=ctf-solutions/round1.json
if [ -e "$report" ]; then
  printf '报告已存在，请更换文件名\n'
else
  python3 scripts/sample_info.py --identify --output "$report" samples/round1/demo.bin && cat "$report"
fi
```

核对报告中的 `size_bytes`、`sha256` 和 `mime_type`。示例的 MIME 类型应为 `image/png`，摘要应与步骤 1 一致。脚本只生成文件事实。把工具 ID、证据行、结论和未完成项另存到 `ctf-solutions/`。赛后将脱敏的复盘归档到 [ctf-wiki](https://github.com/doudou0308/ctf-wiki)。

确认宿主机能读到报告后，按启动配置停服务。用过覆盖文件时，保留启动时的全部 `-f` 参数。

- 核心版用 `docker compose down`。
- CTF 默认分析档用 `docker compose -f docker-compose.yml -f compose.ctf.yml down`。

## 架构与数据流

```mermaid
flowchart LR
    U["选手提供题面和相对路径"] --> A["DSH / IDE 中的 Agent"]
    A <-->|MCP stdio| T["adt-toolbox"]
    T --> C["核心工具与 CTF 扩展"]
    A <-->|MCP SSE| R["mcp-relay"]
    R --> G["GhidraMCP"]
    S["Docker 主机 samples/"] -->|只读挂载| C
    S -->|只读挂载| G
```

- **Agent 选择工具。** [核心工具箱](docker/adt_tools.py)用 `adt_list_tools` 和 `adt_run_tool` 两个 MCP 接口提供 12 个工具 ID。Agent 按需查用途和参数，不用为每条命令配置一个服务。
- **容器读附件。** [Compose](docker-compose.yml) 把 `samples/` 只读挂到 `/root/challenges`。核心服务只加入内部网络。[GhidraMCP](agent-work/.mcp.json) 由中继在 `http://127.0.0.1:8766/sse` 提供，跨主机使用[本地转发](docs/usage.md#连接-ide-和-dsh)。
- **选手核对结果。** 核心调用返回 `output`、`exit_code`、`timed_out` 和 `truncated`。每次最多 15 秒、预览最多 32 KiB。工具结果会进入 Agent 会话，离线参赛还需准备好本地模型和客户端。

**工具太多也会拖慢首轮响应。** 在[另一次 DSH 对照测试](docs/dsh-static-benchmark.md)中，精简主 Agent 可见工具并委派附件检查后，首轮输入从 135,723 降至 1,137 tokens，提示词读取耗时从 121.45 秒降至 2.06 秒。两次会话的提示词也有差异，这组数据只衡量主 Agent 首轮请求。

## 参与共建

想先改一小处，可以用 `python -m unittest discover -s tests -p test_adt_tools.py` 跑工具箱测试，再看[如何核对工具索引](CONTRIBUTING.md#让-agent-选对工具)。不用下载模型权重。

| 赛场上会遇到的问题 | 可以从哪里开始 |
| --- | --- |
| 镜像里有工具，Agent 却找不到或传错参数 | 对照[两份索引](CONTRIBUTING.md#让-agent-选对工具)，补一个可重复核对的输入和预期输出 |
| 输出被截断，选手难以判断证据是否完整 | 用合成文本复测 32 KiB 边界，核对[客户端显示](CONTRIBUTING.md#复测输出截断)和工具返回值 |
| 首轮很慢，分不清时间花在模型还是容器 | 记录[从发题到首条有效结果](CONTRIBUTING.md#记录首条结果耗时)的时间，同时核对输出一致性 |
| Windows 能列工具，Kali 读不到附件 | 给[连接指南](agent-work/README.md)补上双机路径示例和可复现的排查记录 |

🤝 [贡献指南](CONTRIBUTING.md) · [提交问题](https://github.com/doudou0308/agent-docker-tools/issues/new) · [查看进行中的 PR](https://github.com/doudou0308/agent-docker-tools/pulls) (•‿•)

## 常见问题

| 现象 | 先检查 |
| --- | --- |
| 工具箱断开或容器一直未就绪 | 运行 `docker compose ps` 和 `docker compose logs --tail=100 agent`，核对[内存和启动超时](docs/usage.md#小内存主机) |
| 只能看到 12 个 ID | `adt_list_tools` 只列核心索引。确认启动了 CTF 档并重新连接 MCP，再调用 `ctf_list_tools` |
| 服务健康，仍不能确认反编译可用 | 健康检查验证 REST 和 SSE 握手。另跑 [ELF 自检](docs/usage.md#验证分析能力)核对实际结果 |
| 比赛结束要停服务 | 核心版运行 `docker compose down`。用过覆盖文件时，保留启动时的 `-f` 参数再执行 `down` |

## 离线安装与其他入口

| 需求 | 环境 | 从此开始 |
| --- | --- | --- |
| 赛前备好完整工具箱 | Linux amd64、Docker | [核心镜像传输](docs/core-release.md#下载源和代理) · [核心源码包](docs/usage.md#打包核心版源码) |
| 用本地模型读题并保存中文报告 | Windows 11 和本地模型 | [模型部署与样例](docs/usage.md#windows-本地模型) · [源码界面与 CLI](docs/windows-offline-cli.md) · [便携客户端](docs/windows-offline-bundle.md) |
| 核对附件、比较清单 | Python 3.8+ | [单文件与批量检查](docs/usage.md#样本报告与交付) · [离线报告镜像](docs/usage.md#离线安装) |
| 在 Agent 里浏览已有报告 | Python 3.10+ 和 MCP SDK | [接入 adt-reports](docs/core-release.md#通过-stdio-调用样本报告) |

[命令与配置速查](docs/usage.md) · [Windows 实测记录](docs/evidence/windows-client-integration-2026-12-19.md) · [环境变量](.env.example) · [第三方许可](docker/licenses/ctf/README.md) · [依赖版本](docker/pins/README.md)

项目源码按 [MIT](LICENSE) 授权。
