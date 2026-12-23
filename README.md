# agent-docker-tools

[![核心发布检查](https://github.com/doudou0308/agent-docker-tools/actions/workflows/release-check.yml/badge.svg)](https://github.com/doudou0308/agent-docker-tools/actions/workflows/release-check.yml) [![CTF 隔离与构建检查](https://github.com/doudou0308/agent-docker-tools/actions/workflows/ctf-check.yml/badge.svg)](https://github.com/doudou0308/agent-docker-tools/actions/workflows/ctf-check.yml)

**给 CTF 选手的本地文件检查与读题工具。** 计算附件的 SHA-256、核对 ELF 架构，或把题面和文件证据整理成一份中文报告。Python 脚本、Windows 客户端和 Docker 工具箱可以独立使用。

| 我想做什么 | 需要准备 | 从这里开始 |
| --- | --- | --- |
| 核对文件大小和 SHA-256，找出哪份附件变了 | Python 3.8+ | [检查第一个文件](#快速开始) · [比较两次清单](docs/usage.md#比较两次样本清单) |
| 读题、核对日志、保存中文 Markdown | Windows x64 和本机模型 | [Windows 本地模型](#windows-本地模型) · [已有便携目录](docs/windows-offline-bundle.md) |
| 看 ELF 架构、归档目录或函数伪代码 | Linux amd64、Docker Engine 和 Compose | [启动核心容器](#启动核心容器) |
| 从 IDE 或 DSH 调用工具、读取报告 | 支持 MCP 的客户端 | [选择连接方式](#接入-dsh) · [TRAE 连接 Kali](agent-work/README.md#trae-连接-kali-docker) |

[架构与数据流](#架构与数据流) · [离线安装](#离线安装) · [常见问题](#常见问题) · [参与共建](#参与共建) · [命令速查](docs/usage.md)

## 快速开始

先用仓库自带的 `LICENSE` 验证文件读取。只用 Python 标准库，无需 Docker、模型或测试附件。已有源码时从仓库根目录执行最后一行。Linux 上可将 `python` 换成 `python3`。

```sh
git clone https://github.com/doudou0308/agent-docker-tools.git
cd agent-docker-tools
python scripts/sample_info.py LICENSE
```

终端会输出一行 JSON。`name` 应为 `LICENSE`，`size_bytes` 是本地文件的字节数。用 PowerShell 的 `Get-FileHash .\LICENSE` 或 Linux 的 `sha256sum LICENSE` 核对 `sha256`。Git 检出时可能转换换行符，请比较同一份文件。

要保存结果，运行 `python scripts/sample_info.py --output ctf-solutions/license.json LICENSE`。换成自己的文件时替换最后一个参数。处理整个目录可用[批量筛选与去重](docs/usage.md#批量筛选与去重)。

## 架构与数据流

```mermaid
flowchart LR
    F["本机文件"] --> S["sample_info.py"]
    S --> R["文件报告或批量清单"]
    S -->|静态证据| W["Windows 界面 / CLI"]
    P["题面和线索"] --> W
    W <-->|回环 HTTP| M["本机 Qwen4"]
    W --> A["中文初读报告"]
    I["IDE / DSH"] -->|stdio| H["report_mcp.py"]
    H --> HR["本机样本与报告"]
    I -->|stdio| T["容器 adt-tools"]
    T -->|只读| D["Docker 主机 samples/"]
    I -->|SSE| L["mcp-relay"]
    L --> G["容器 GhidraMCP"]
```

- **文件事实从哪里来？** [采集脚本](scripts/sample_info.py)只读文件，计算完整摘要。[Windows 客户端](scripts/analyze_offline.py)复用它采集文件头、文本节选或 ZIP 目录等证据，直接写入报告。模型负责概括题意、提出推断和建议，附件内容不会被执行。
- **文件放在哪台机器？** [报告服务](scripts/report_mcp.py)读取启动它的机器上的文件。[容器工具箱](docker/adt_tools.py)读取 Docker 主机的 `samples/`。Windows 和虚拟机各有自己的文件系统，同名目录不会自动同步。
- **数据会发到哪里？** Windows 模型请求只走本机回环。显式启用 [Kali 复核](docs/windows-offline-bundle.md#可选的-kali-复核)才会把所选附件经 SSH 发往本机虚拟机。使用其他 IDE 或 DSH 时，工具结果会返回给该客户端，请另行确认其模型和数据设置。

## Windows 本地模型

**首次准备**　[模型轻量包](https://github.com/doudou0308/agent-docker-tools/releases/tag/qwen4-windows-v1.0.0)和[分析客户端](docs/windows-offline-cli.md)分开提供。按[部署说明](windows-qwen4/README.md)校验轻量包，在模型目录联网运行一次 `.\model.cmd prepare`。下载约 34 GB，转换时建议预留 85 GB。已有完整模型目录可跳过这一步。

**启动模型**　在模型目录打开 PowerShell，运行 `.\model.cmd verify`，校验通过后运行 `.\model.cmd start` 并保留窗口。另开窗口进入同一目录运行 `.\model.cmd check`，看到 `qwen4-35b-a3b-ud-iq4_xs READY` 后启动客户端。

> 赛前如需验证结构化输出和工具调用，可在当前源码仓库根目录运行 `python windows-qwen4/model.py check-capabilities`。`qwen4-windows-v1.0.0` 标签中的启动脚本只提供基础自检 `check`。

**生成第一份报告**　以下两种入口任选其一。

- **源码版**　在仓库根目录运行 `python scripts/offline_ui.py`。粘贴题面，按需载入目录、勾选最多 8 个附件，点击“开始分析”再“下载 Markdown”。用完点击“退出”。也可用[源码 CLI](docs/windows-offline-cli.md#从源码启动)传入题面、附件和补充线索。
- **便携版**　在客户端目录运行 `.\verify.cmd`，通过后双击 `open-ui.cmd`，或在该目录用 PowerShell 运行随包样例。输出文件名必须尚未使用。

```powershell
.\analyze.cmd --problem .\examples\problem.txt --sample .\examples\transfer.log --output .\first.md
```

**怎么核对报告？** 打开 `first.md`，先看“已观察到的证据”里的 `A1 transfer.log`。

```text
12:05 notes.txt expected=71ab observed=29ff
```

这行日志能确认两个前缀不同。实际提交的附件是 `transfer.log`，原始 `notes.txt` 仍然缺失，差异原因有待核实。再看其余三节，检查题意判断、推断与缺失信息、人工检查建议能否对应到题面或附件。

## 启动核心容器

在 Linux amd64 的仓库根目录执行。首次构建需要联网，已有镜像可省略 `--build`。以下命令用一个新文本文件验证容器能否读到宿主机的样本。

```sh
mkdir -p samples ctf-solutions
(set -C; printf 'hello from agent-docker-tools\n' > samples/hello.txt)
docker compose up --build --wait --wait-timeout 240
docker compose exec -T agent adt-tools run file_type hello.txt
```

`output` 应包含 `ASCII text`，`exit_code` 应为 `0`。如果 `hello.txt` 已存在，创建命令会拒绝覆盖，请换一个文件名。换成自己的样本时，`samples/case/demo.bin` 对应的参数是 `case/demo.bin`。

[核心 Compose](docker-compose.yml) 将 `samples/` 和 `scripts/` 只读挂载到 `/root/challenges` 和 `/root/scripts`，将 `ctf-solutions/` 挂载到可写的 `/root/ctf-solutions`。核心服务只加入内部网络，`mcp-relay` 只在宿主机回环地址发布 GhidraMCP。

用 `docker compose exec -T agent adt-tools list` 查看核心工具。接入 DSH 时保持容器运行，结束后用 `docker compose down` 停止服务。

## 接入 DSH

同一台机器可以配置多个 MCP 服务，按需注册即可。如果 Docker 运行在虚拟机里，先看[跨主机配置](agent-work/README.md#按用途调用容器工具)。

| 需要的能力 | 连接方式 | 如何验证 |
| --- | --- | --- |
| 调用容器命令 | 把 [DSH 示例](agent-work/dsh-registration.yml) 中的 `adt-toolbox` 条目加入 `cordis.patch.yml` 的 `insert` 列表，重新加载配置 | 调用 `adt_list_tools` 应看到 12 个核心 ID，再用下方示例验证文件读取 |
| 查看已有报告 | 按[报告服务说明](docs/core-release.md#通过-stdio-调用样本报告)配置 `adt-reports`，需 Python 3.10+ 和 `mcp==1.28.1` | 先用 `adt_list_reports` 列目录，再用 `adt_get` 读报告 |
| 使用 Ghidra | 复制 [IDE 配置](agent-work/.mcp.json)中的 `ghidra-mcp` 条目，连接 `http://127.0.0.1:8766/sse` | `docker compose ps` 查看握手状态，再用 [ELF 自检](docs/usage.md#验证分析能力)验证反编译结果 |

> 请用 `adt_run_tool` 检查 `{"tool_id":"file_type","sample":"hello.txt"}`，返回 `output`、`exit_code`、`timed_out` 和 `truncated`。

[DSH 配置提示词](docs/usage.md#接入-dsh) · [工具 ID 与输出限制](agent-work/README.md#按用途调用容器工具) · [Ghidra 端口转发](docs/usage.md#连接-ide-和-dsh)

## 离线安装

| 断网后需要什么 | 联网时准备什么 |
| --- | --- |
| Windows 中文报告 | [准备模型目录](windows-qwen4/README.md)和[组装便携客户端](docs/windows-offline-cli.md#组装与复制)，完整复制后分别校验 |
| Linux 文件报告 | 下载[独立报告镜像及校验值](docs/usage.md#离线安装)，运行时禁网，内含 Python 和 `file` |
| Linux 工具箱与 Ghidra | [构建并传输完整核心镜像](docs/core-release.md#下载源和代理)，保留 Compose 配置和脚本 |

[Windows 实测记录](docs/evidence/windows-client-integration-2026-12-19.md)覆盖了真实模型和便携包解压复测。**物理断网后从停止状态启动、全新机器安装仍待验证。** 赛前请在目标机跑一遍[四类材料验收](docs/windows-offline-cli.md#复测)。

## 常见问题

| 现象 | 先检查 |
| --- | --- |
| Windows 分析退出码为 `3` | 已生成部分报告。查看缺失项，核对附件路径、ZIP 目录或 Kali 状态，换新输出名重试。[退出码表](docs/windows-offline-bundle.md#结果与排查) |
| 模型自检成功，客户端连不上 | 默认地址是 `http://127.0.0.1:8080/v1`。如果改过端口，请在模型和客户端窗口设置相同的 `QWEN4_PORT`。 |
| 能列工具，却找不到文件 | 用 Docker 主机的 `samples/` 核对相对路径和大小写。只在 Windows 放了文件时，Kali 容器无法直接读取。 |
| 容器一直未就绪 | 先看 `docker compose ps` 和 `docker compose logs --tail=100 agent`，再核对[内存与启动超时](docs/usage.md#小内存主机)。 |

## 参与共建

**只装 Python 就能开始。** 想补一个清单测试，可以在仓库根目录运行 `python -m unittest discover -s tests -p test_compare_manifests.py`，再按[首个用例](CONTRIBUTING.md#去重后代表文件改名)补一个断言。

| 现在的痛点 | 可以提交的第一份改动 |
| --- | --- |
| 清单按哈希合并后，代表文件改名容易让人误读差异 | 给[清单比较测试](tests/test_compare_manifests.py)补一个例子，验证同组未改名的文件不会被误报 |
| 核心版说明打包后会换目录，部分链接只在 ZIP 中有效 | 为[源码与解压目录](CONTRIBUTING.md#检查两种目录下的文档链接)补链接检查，确保两边都能打开使用说明 |
| Windows 与 Kali 两端都可能有 `samples/`，工具能连上却读不到文件 | 给[连接指南](agent-work/README.md)补一个双机目录示例，用同一文本核对两侧摘要 |
| 界面接口有自动测试，复制和下载仍缺浏览器实测 | 用便携样例复测复制、下载、退出，记录浏览器版本并核对下载内容 |
| 真实断网冷启动缺少可复现记录 | 按[复测表](docs/windows-offline-cli.md#复测)跑四类材料，分开记录冷启动和热请求 |

[贡献指南](CONTRIBUTING.md)包含首个测试用例、源码与测试对照、复现记录和 PR 示例。也可以先[提交问题](https://github.com/doudou0308/agent-docker-tools/issues/new)，请用合成样例替换私人附件。

## 文档索引

- **文件工作流**　[筛选与去重](docs/usage.md#批量筛选与去重) · [清单比较](docs/usage.md#比较两次样本清单) · [离线打包与还原](docs/usage.md#离线交付和还原样本)
- **镜像选型**　[五档对照与体积](docs/usage.md#五档对照) · [CTF Profile](docs/ctf-profile.md) · [工具清单](docs/ctf-tools-inventory.md)
- **部署维护**　[命令与配置速查](docs/usage.md) · [环境变量](.env.example) · [核心源码包](docs/usage.md#打包核心版源码) · [DSH 复测](docs/dsh-static-benchmark.md)

项目源码按 [MIT](LICENSE) 授权。镜像依赖的许可与版本见[核心版声明](docs/core-release.md#许可证和依赖来源)、[第三方许可清单](docker/licenses/ctf/README.md)和[固定资产与依赖](docker/pins/README.md)。
