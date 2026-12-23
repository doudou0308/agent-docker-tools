# agent-docker-tools

[![核心发布检查](https://github.com/doudou0308/agent-docker-tools/actions/workflows/release-check.yml/badge.svg)](https://github.com/doudou0308/agent-docker-tools/actions/workflows/release-check.yml) [![CTF 隔离与构建检查](https://github.com/doudou0308/agent-docker-tools/actions/workflows/ctf-check.yml/badge.svg)](https://github.com/doudou0308/agent-docker-tools/actions/workflows/ctf-check.yml)

**赛前把工具装进 Docker，赛中让 Agent 直接分析 CTF 附件。**

把附件放进 `samples/`，在 DSH 或 IDE 里说清想查什么。Agent 通过 MCP 选择容器里已装好的工具，读回结果，再决定下一步。换一道题只需换附件，省去临时装依赖、切换终端和反复粘贴输出的时间。

[实战案例](#实战案例) · [按赛道看工具](#预装工具) · [快速开始](#快速开始) · [接入 DSH](#接入-dsh) · [架构与数据流](#架构与数据流) · [参与共建](#参与共建)

## 实战案例

**DAS6月-xuans · 逆向 · DSH + 本地 Qwen4 + Kali Docker**

选手把没有扩展名的 `DAS6月-xuans` 交给 DSH。本地模型通过 `adt-toolbox` 调用容器里的 `file`、`sha256sum` 和 `strings`，**约 6.3 秒拿到文件类型和指纹**。经过后续多轮分析，DSH 找到了通过本地验证的候选 flag。

| 距收到题目 | 实际调用 | 选手拿到的结果 |
| --- | --- | --- |
| 6.3 秒 | `file_type`、`sha256` | 64 位小端 x86-64 ELF，静态链接，已剥离符号。摘要与原附件一致。 |
| 10.8 秒 | `strings` | 返回带偏移的可打印字符串。`truncated: true` 表示只拿到 32 KiB 预览。 |
| 约 67 分 9 秒 | 多轮分析后在容器内做正反例验证 | 样本对候选答案返回 `You are right`，改动候选后返回 `Wrong`。 |

**时间花在哪儿？** DSH 记录的三次 MCP 调用从发出到返回分别用了 68、29 和 27 毫秒，合计 **124 毫秒**。前 10.8 秒还包含模型选工具和两轮调用之间的等待。后续分析中，选手继续与 Agent 交互，Agent 还通过 SSH 在容器内执行了命令。会话只记录了本地验证结果，没有平台判题记录。

<details>
<summary>查看样本指纹与计时依据</summary>

- 2026 年 12 月 17 日的 DSH 会话使用本地模型 `qwen4-35b-a3b-ud-iq4_xs`。附件大小为 909,912 字节，SHA-256 为 `6481858a735fc405dbec3d8dba575baf24b754f08f70d74c71c8c4cabc9324e2`。
- 以该题消息到达 DSH 的时间 12:38:03.606 为起点。文件类型、摘要、字符串预览分别在 12:38:09.892、12:38:09.921、12:38:14.435 返回。正反例输出于 13:45:12.981 返回。
- 当时模型和容器已经运行。用时包含模型等待和人工交互，未做手工操作对照。期间 GhidraMCP 导入曾报路径错误和超时。这里仅列实际返回的结果，省略题目附件、答案和原始会话。

</details>

## 预装工具

**核心版 `core`** 适合先接通 Agent，提供 12 个核心工具 ID 和独立的 GhidraMCP 服务。**CTF 默认分析档** 继承核心版，另有 7 个 CTF 工具 ID。两份索引合计 19 个 ID，镜像中还装有只提供命令行或库接口的工具。

| 赛道或材料 | 镜像内的代表工具 | Agent 能直接调用什么 |
| --- | --- | --- |
| 通用附件、压缩包 | `file`、`sha256sum`、`xxd`、`strings`、`bsdtar` | 核心版 `file_type`、`sha256`、`hex_header`、`strings`、`archive_list` |
| Web 题的 JSON 附件 | `jq` | 核心版 `json_shape` 查看顶层键、数组长度或值类型 |
| Pwn / 二进制格式 | GNU `readelf` | 核心版 `elf_header`、`elf_sections`、`elf_segments`、`elf_dynamic`、`elf_notes` |
| 逆向 / Android | Ghidra 12.1.4、GhidraMCP 7.0.0，CTF 档另含 JADX | Ghidra 通过独立的 SSE 服务接入。JADX 走容器命令行 |
| Misc / 图片与多媒体 | `pngcheck`、`zsteg`、ImageMagick、FFmpeg、SoX | CTF 档 `pngcheck`、`zsteg_check`，其余走命令行 |
| 固件与取证 | Binwalk、Foremost、Sleuth Kit、Volatility 3 | CTF 档 `binwalk_scan` 识别文件签名，其余单独调用 |
| 离线流量包 | TShark、Scapy | CTF 档提供命令行或 Python 接口 |

表中按常见材料列举部分工具。用 `adt_list_tools` 查核心索引，用 `ctf_list_tools` 查扩展索引。先看 `available`，确认当前镜像里哪些工具可用。[工具清单](docs/ctf-tools-inventory.md) · [五档与镜像体积](docs/usage.md#五档对照)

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

- **Agent 选工具。** [核心工具箱](docker/adt_tools.py)用 `adt_list_tools` 和 `adt_run_tool` 两个 MCP 接口提供 12 个工具 ID。Agent 按需查用途和参数，不用为每条命令配置一个服务。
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

[贡献指南](CONTRIBUTING.md) · [提交问题](https://github.com/doudou0308/agent-docker-tools/issues/new) · [查看进行中的 PR](https://github.com/doudou0308/agent-docker-tools/pulls)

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
