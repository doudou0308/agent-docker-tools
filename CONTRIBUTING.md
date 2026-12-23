# 参与 agent-docker-tools

第一次贡献可以从让 Agent 选对工具、看懂截断提示，或测出第一条有效结果要等多久开始。[返回首页](README.md) · [已有 Issue](https://github.com/doudou0308/agent-docker-tools/issues) · [进行中的 PR](https://github.com/doudou0308/agent-docker-tools/pulls)

## 第一次贡献

先看有没有人在处理相同问题。改一个例子或补一个测试可以直接发 PR。涉及命令参数、报告字段、文件访问范围或网络默认值的改动，建议先在 Issue 里给出输入和期望输出，方便讨论兼容性。

1. [Fork 仓库](https://github.com/doudou0308/agent-docker-tools/fork)，克隆自己的副本。以下示例把 `YOUR_NAME` 换成你的 GitHub 用户名。已有副本时，从与上游 `master` 同步的分支开始。
2. 创建分支，跑一组小测试。建议使用 Python 3.11，与 Windows 主测试环境一致。Linux 上可将 `python` 换成 `python3`。这一步不需要模型、GPU 或 Docker。

```sh
git clone https://github.com/YOUR_NAME/agent-docker-tools.git
cd agent-docker-tools
git switch -c maintenance/tool-input-test
python -m unittest discover -s tests -p test_adt_tools.py
```

3. 参考下面的例子，先看现有行为，再补测试。修改后重跑同一命令，确认看到 `OK`。没有 Linux 环境或 MCP SDK 时部分测试会跳过。文档改动可以直接从空目录按示例操作，记录哪一步和预期不符。

### 让 Agent 选对工具

[核心索引](docker/adt_tools.py)里的 `purpose` 和 `input` 会直接影响 Agent 选哪个工具、传什么参数。先在仓库根目录用 `python docker/adt_tools.py list` 看 JSON。这个命令列出当前环境的索引，容器内的实际可用性要在 Docker 主机上用 `docker compose exec -T agent adt-tools list` 确认。

一个适合入门的改动是补上输入类型检查。在 [test_adt_tools.py](tests/test_adt_tools.py) 中参考 `test_cli_list_preserves_localized_text_with_ascii_stdout`，按 `id` 找到 `file_type` 和 `ghidra_port`，分别断言 `input` 为 `sample` 和 `none`。这样即使工具顺序变化，也能验证 Agent 收到的参数提示。不要把本机的 `available` 值固定到跨平台测试中。

有 Docker 时，再用[首页的图片样例](README.md#让-agent-分析第一个附件)核对实际调用。核心的 `adt_run_tool` 接受 `sample`，而 [CTF 扩展](docker/ctf/ctf_tools.py)的同步入口 `ctf_run_tool` 使用 `args`。现有的[核心容器测试](tests/toolbox_smoke.py)和 [CTF 图片测试](scripts/ctf_smoke.py)可以作为参考。

### 复测输出截断

[DAS6月-xuans 案例](README.md#实战案例)中，`strings` 返回 `exit_code: 0` 和 `truncated: true`。只看退出码会把一段预览误当成全部结果。可以从 [test_output_limit_timeout_and_tool_error](tests/test_adt_tools.py) 入手，用合成文本对比刚好 32 KiB 和多一个字节的输出，分别记录 `exit_code`、`truncated` 和 `timed_out`。在客户端再核对是否能看见截断提示。涉及 Linux 子进程限制的测试要在 Linux 上跑。

### 记录首条结果耗时

同一份公开样例、同一版本的模型和镜像，分别跑原配置与改动后的配置。先确认两轮的文件摘要和识别结果一致，再比较速度。可以用下面的表格附在 PR 中。

| 指标 | 起止点或记录方式 |
| --- | --- |
| 首条有效结果 | 从用户发题到第一个能回答问题的工具成功返回，不把列工具算作文件识别 |
| 工具往返 | 从该次 MCP 调用发出到收到返回值，同时记录错误、超时和截断 |
| 完整回复 | 从发题到 Agent 给出可核对的回答，注明重试和人工追加消息 |
| 运行条件 | 写明模型是否已加载、容器是否已启动、可见工具数、首轮输入 tokens 和缓存命中情况 |

建议重复几轮并列出各轮结果。把[模型首轮读取耗时](docs/dsh-static-benchmark.md#首轮测量)和工具往返时间分开，避免把某个阶段的改善当成整题耗时的变化。

## 其他入门任务

### 去重后代表文件改名

[批量清单](docs/usage.md#批量筛选与去重)会把内容相同的文件合成一行。按文件名排序，排在最前面的文件占用 `name` 字段，其余名字在 `duplicates` 中。如果第一个文件改名，另一份没动过的文件可能变成新的代表。

| 时点 | 目录内同内容的文件 | `--unique` 生成的 `name` | `duplicates` |
| --- | --- | --- | --- |
| 改名前 | `a.txt`、`b.txt` | `a.txt` | `["b.txt"]` |
| `a.txt` 改名为 `z.txt` 后 | `b.txt`、`z.txt` | `b.txt` | `["z.txt"]` |

在 [test_compare_manifests.py](tests/test_compare_manifests.py) 的 `ManifestComparisonTests` 中，参考 `test_compares_real_grouped_and_ungrouped_snapshots` 创建临时目录。两次都用 `--batch --unique` 写清单，再调用 `self.compare("--check")`。预期退出码是 `1`，对照下面的 JSON 核对输出。

```json
{"added": ["z.txt"], "removed": ["a.txt"], "changed": []}
```

`b.txt` 只是从重复项变为代表，内容和名字都没变。如果出现误报，检查 [read_manifest](scripts/compare_manifests.py) 是否把每个重复文件名都映射到了同一个摘要。

### 检查两种目录下的文档链接

[打包脚本](scripts/package_core.py)会把 `docs/core-release.md` 放到 ZIP 根目录并改名为 `README.md`。其中的 `agent-work/README.md` 链接在解压后能打开，在仓库网页中却会指向不存在的 `docs/agent-work/README.md`。

可以从 [test_package_core.py](tests/test_package_core.py) 开始，在临时目录打包，分别以源码文件和包内 README 所在目录为基准解析相对链接。先覆盖工作区说明和许可证这两处。修复时保留解压后离线阅读的能力，检查包内 `SHA256SUMS` 与实际文件一致。用 `python -m unittest discover -s tests -p test_package_core.py` 复测。

## 按改动选择测试

| 方向 | 从这里读代码 | 优先复测 |
| --- | --- | --- |
| 指纹、批量筛选、预览截断 | [sample_info.py](scripts/sample_info.py) | [文件采集](tests/test_sample_info.py) · [批量报告](tests/test_sample_report.py) · [ELF 元数据](tests/test_sample_elf.py) |
| 样本交付、跨系统文件名 | [sample_bundle.py](scripts/sample_bundle.py) | [打包与还原](tests/test_sample_bundle.py) |
| Windows 报告与界面 | [分析入口](scripts/analyze_offline.py) · [界面服务](scripts/offline_ui.py) · [页面](scripts/offline_ui_static/) | [证据与错误](tests/test_offline_analysis.py) · [界面接口](tests/test_offline_ui.py) |
| 模型自检与便携包 | [模型管理](windows-qwen4/model.py) · [打包器](scripts/package_windows_offline.py) | [模型自检](windows-qwen4/test_model.py) · [便携包](tests/test_windows_bundle.py) |
| IDE 能列出工具但读不到文件 | [容器工具箱](docker/adt_tools.py) · [宿主机报告服务](scripts/report_mcp.py) | [工具箱](tests/test_adt_tools.py) · [报告读取](tests/test_report_mcp.py) |

单独复测时，把命令中 `-p` 后的文件名换成对应测试。模型自检用例在 `windows-qwen4`，要把 `-s tests` 换成 `-s windows-qwen4`。若改动影响多个模块，可在仓库根目录跑两组完整测试。

```sh
python -m unittest discover -s tests
python -m unittest discover -s windows-qwen4
```

- 模型测试使用模拟响应。真实模型、浏览器操作和容器运行需要另行验证。加 `-v` 可查具体跳过原因，例如缺少 `file`、MCP SDK 或 Linux 专属能力。
- 要验证真实 MCP stdio 会话，在 Python 3.10+ 的虚拟环境中运行 `python -m pip install mcp==1.28.1`，再复测 `test_report_mcp.py` 和 `test_adt_tools.py`。
- [核心发布检查](.github/workflows/release-check.yml)覆盖 Windows 和 Linux。容器侧还会验证隔离、只读挂载、报告写入和 [Ghidra 自检](docs/usage.md#验证分析能力)。[CTF 检查](.github/workflows/ctf-check.yml)按路径触发，纯文档 PR 通常只触发核心检查。

## 不改代码也能帮忙

[整合实测记录](docs/evidence/windows-client-integration-2026-12-19.md)说明了已验收的范围。下面几种反馈最容易复核。

- **浏览器交互**　按[便携版样例](docs/windows-offline-bundle.md#第一次运行)载入 `transfer.log`。比较页面、剪贴板和下载的 `offline-analysis.md`，核对中文、换行、`71ab` 与 `29ff`。点击“退出”后检查服务是否停止。记录浏览器版本和失败步骤。
- **断网与新机安装**　分别说明是否在全新机器准备、是否关闭外网、是否从模型停止状态启动。按[四类样例](docs/windows-offline-cli.md#复测)记录退出码、证据字段和缺失提示。用合成附件，保留本机回环。
- **性能复测**　记录 CPU、内存、GPU、驱动、运行时、模型量化和上下文参数。把冷启动到 `READY` 的耗时、[五轮短请求基准](docs/windows-offline-bundle.md#保存本机基准)和完整报告耗时分开，注明缓存复用、首字延迟、生成速度及内存和显存峰值。
- **跨主机配置**　说明 IDE、报告服务和 Docker 分别运行在哪台机器。用一份合成文本列出宿主机路径、挂载路径、传入的相对路径和两端摘要，便于复现[连接问题](agent-work/README.md#trae-连接-kali-docker)。

## 提交问题或 PR

[报告问题](https://github.com/doudou0308/agent-docker-tools/issues/new)时，请附上系统和版本、最小样例的生成方法、执行命令、期望结果、实际输出及退出码。样本名、日志和报告可能包含私人信息，请先脱敏。不要上传真实比赛附件、模型权重、密钥或本机配置。

一个 PR 集中处理一个问题。分支名按内容使用 `docs/`、`fix/`、`feature/` 或 `maintenance/` 等前缀。推送前检查 `git status --short`、`git diff --check` 和拟提交的差异，确认只包含相关文件。向上游 `master` 发起 PR 时，写清用户遇到的情况、改动、实际运行的命令和跳过的检查。以下是工具索引测试的描述示例。

> **验证核心工具索引是否正确声明样本参数**
>
> `file_type` 需要附件，`ghidra_port` 无需附件。新增测试按工具 ID 核对两种输入类型，防止客户端收到错误的参数提示。
