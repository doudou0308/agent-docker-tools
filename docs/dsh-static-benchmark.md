# DSH 子 Agent 静态附件复测

2026-12-17 在 Windows 笔记本上用同一个 `reverse_3.exe`，比较 DSH 桌面会话与隔离工具范围后的本地推理。两次均由主 Agent 委派，子 Agent 通过 SSH 调用 Kali Docker 的 `adt-toolbox`。

## 测试环境

| 项目 | 配置 |
| --- | --- |
| Windows 主机 | Windows 11 23H2 x64，Core i9-14900HX，约 32 GiB 内存，RTX 4060 Laptop GPU 8 GiB |
| 本地推理 | Strata 0.1.79，`qwen4-35b-a3b-ud-iq4_xs`，单槽，配置上下文 524,288 tokens |
| Agent | DSH 0.2.1-rc.3。基线使用桌面会话，复测使用独立的 Headless 配置 |
| 样本 | Kali 的 `samples/reverse_3.exe`，两次 SHA-256 一致 |

隔离配置中，主 Agent 只暴露 `subagent` 和 `send_message`。子 Agent 只暴露 `adt_list_tools`、`adt_run_tool` 和用于回传结果的 `send_message`。这次复测的 `adt_run_tool` 限定为对指定样本调用 `file_type`、`sha256` 和 `hex_header`。

## 首轮测量

| 主 Agent 首个请求 | 原桌面会话 | 隔离 Headless |
| --- | ---: | ---: |
| 模型可见工具数 | 404 | 2 |
| 输入 tokens | 135,723 | 1,137 |
| 复用的缓存 tokens | 0 | 0 |
| 提示词读取耗时（prefill） | 121.45 秒 | 2.06 秒 |
| 首个流式 token 延迟 | 未单独记录 | 2.11 秒 |

隔离后主 Agent 的首轮输入减少 **99.2%**。子 Agent 首个请求为 **1,501 tokens**，缓存复用为 **0**，首个流式 token 延迟为 **9.92 秒**。

输入量、缓存复用和 prefill 时间取自本机推理服务。复测在系统消息开头加入每次运行唯一的标记，并用回环 HTTP 转发器从发出推理请求计时，直到收到首个非空的推理、文本或工具调用片段。该延迟可能包含等待推理槽位的时间。完整报告在后续轮次生成。两次均使用已运行的模型服务，未测量模型冷启动。

## 工具结果核对

- `file_type` 识别为 32 位 x86 Windows 控制台 PE（PE32），含 9 个节。
- `sha256` 确认两次读取的是同一份样本。
- `hex_header` 显示文件头以 `4D 5A`（`MZ`）开头。

三个调用均返回 `exit_code: 0`，输出与基线一致。主 Agent 在最终汇总中引用了三个工具的结果。此次记录来自同一台机器和单个样本，桌面与 Headless 的提示词组成也有差异，因此记录反映两套配置的实际耗时。

## 同类样本复测

按 [DSH 接入说明](../README.md#接入-dsh)连通工具箱，将已知结果的样本放入 Kali 的 `samples/`。让主 Agent 委派给一个子 Agent，只做文件格式、SHA-256 和文件头检查。在 DSH 会话记录中核对两级 Agent 的工具列表、三个工具的退出码以及报告引用，再从本机服务记录首个请求的输入量、缓存复用和 prefill 时间。若同时记录首个流式 token，使用同一计时口径比较两轮。
