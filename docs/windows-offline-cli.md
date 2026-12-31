# Windows 离线客户端

使用本机 Qwen4 服务整理题面和只读附件。界面和命令行共用同一套证据采集和报告逻辑。首次使用先按 [Windows 模型部署说明](../windows-qwen4/README.md)准备模型。已拿到便携包时直接看[复制与启动](windows-offline-bundle.md)。

## 从源码启动

在仓库根目录使用 Python 3.8 或更高版本。客户端只依赖标准库。首次运行先用模型目录的 `model.cmd check` 核对模型，题面和线索保存为 UTF-8。以下命令会在新目录保存一份报告。

```powershell
New-Item -ItemType Directory -Force .\ctf-solutions | Out-Null
python scripts/analyze_offline.py --problem .\problem.txt --sample .\samples\transfer.log --evidence .\notes.txt --output .\ctf-solutions\analysis.md
python scripts/offline_ui.py --workspace .\samples
```

可以省略线索、样本和输出路径。使用 `--sample` 多次追加附件。仅当已准备好本机虚拟机时，才使用 `--kali`。该选项通过禁网容器核对文件指纹和 MIME。同次分析中，大小和 SHA-256 相同的附件可复用首次成功的结果，`kali.reused_from` 标出来源编号。核对失败的附件保留 Windows 侧证据并标记缺失。详见[本机 Kali 复核说明](windows-offline-bundle.md#可选的-kali-复核)。

## 组装与复制

联网准备时将官方 `python-3.14.11-embed-amd64.zip` 放到 `dist/windows-client-deps/`。打包器先校验固定摘要，目标目录必须尚不存在。无需在目标机安装 Python 或复制源码工作区。

```powershell
python scripts/package_windows_offline.py .\dist\windows-offline-client
.\dist\windows-offline-client\verify.cmd
Set-Location .\dist\windows-offline-client
.\analyze.cmd --problem .\examples\problem.txt --sample .\examples\transfer.log --output .\first.md
.\open-ui.cmd
```

复制整个目录，再在目标位置运行 `verify.cmd`。程序目录中不应加入其他脚本。题面、样本和报告请放在程序目录之外或便携目录下单独的工作区中。保留随包样例原文以便重新校验。

便携包还可以生成文件清单、比较两个版本并查看多版时间线。随包演示可直接运行，无需启动模型服务。见[离线复核文件变化](windows-offline-bundle.md#离线复核文件变化)。

## 报告约定

- `P1` 表示题面，`E1` 表示补充线索，`A1` 至 `A8` 按选择顺序对应附件。证据部分由客户端直接写入，待验证推断和检查建议由模型给出。每条模型判断包含形如 `P1.text` 的证据字段引用，客户端会校验这些字段。指定 `--output` 时会先保存同名的 `.evidence.json`。
- 本机服务默认使用 `http://127.0.0.1:8080/v1/chat/completions`，模型为 `qwen4-35b-a3b-ud-iq4_xs`。改用其他端口时，在模型和客户端窗口中设置同一个 `QWEN4_PORT`。每次请求最多生成 960 tokens，默认套接字超时 120 秒，单次响应上限 1 MiB。只有服务明确返回 `structured_output_failed` 的 HTTP 502 时才重试一次，客户端同样校验第二次的 JSON 字段和类型。
- 输入太长会标出截断。附件缺失、可选复核失败或模型分析失败时保存部分报告，退出码为 3。输入或报告写入失败时退出码为 1。请保留原始附件，人工核对摘要、引用与推断。
- 服务列出模型时，权重可能还没加载。若 Strata 的 HTTP 503 响应明确给出可用显存和最低加载要求，界面、分析命令和基准命令会显示两项数值及显存缺口。减少显存占用后手动重试。其他 503 错误请结合服务日志排查。

使用 `python scripts/analyze_offline.py --check` 可用固定题面预检客户端所需的结构化输出。

## 复测

回到仓库根目录。自动测试使用合成材料，并在回环模拟服务上运行便携 CLI 的四种输入用例。基准命令需要已运行的模型服务，发送一组固定的短文本，只连接本机模型。建议关闭其他高负载程序并保留输出中的缓存命中计数。

```powershell
python -m unittest discover -s tests
python -m unittest discover -s windows-qwen4
python scripts/benchmark_offline.py --runs 5 --output .\ctf-solutions\benchmark.json
```

基准先预热一次，然后报告可见首字和总耗时中位数。使用 `--output` 将模型回复、请求参数和指标保存为 UTF-8 JSON，请每次使用新的文件名。服务返回生成速度时一并记录。Windows 内存和 GPU 0 显存为整机采样峰值，包含其他进程，采样间隔至少半秒。缺少 `nvidia-smi` 时省略显存。使用 `--structured` 可额外测量正式分析并记录初始模型状态、连续两次请求和暖机流式探针。服务进程启动用 `model.cmd measure-start` 单独计时。

断网验收时先完成复制和校验，再由使用者关闭外网连接并从停止状态启动模型。保持回环可用，启用 Kali 时还需保留本机虚拟网络。分别运行下表中的四例，每次使用新的输出路径。

| 输入 | 检查项 |
| --- | --- |
| 纯题面 | 退出码为 0，报告有四个分析章节，材料清单仅含 `P1`。 |
| 题面与文本附件 | `A1` 的文本与原文件一致，超限时标明节选。 |
| 题面与二进制附件 | `A1` 的大小和 SHA-256 与 `Get-Item` 和 `Get-FileHash -Algorithm SHA256` 的结果一致。 |
| 题面与缺失附件 | 退出码为 3，已保存的报告标明该附件未能读取。 |

保存基准 JSON 时，同时记录模型服务和量化版本、上下文长度、启动到模型就绪的耗时，以及本轮使用的附件与分析命令。

### 单独复测 Kali 复核

已配置 `kali-docker` 和本机核心镜像时，可在仓库根目录运行下面的测试。它会实际连接虚拟机，只发送自动创建的文本和全零二进制数据，无需模型。默认单元测试不会连接虚拟机。

```powershell
python -m unittest discover -s tests -p kali_evidence_smoke.py -v
```

每轮检查 8 个附件，每个 64 KiB，两种内容各出现 4 次。预期每轮只调用 2 次 SSH，标准输入合计 128 KiB。三轮计时包含本机读取、SSH 和容器启动，不含模型推理。耗时随设备负载变化。

[Windows 与 Kali 整合实测记录](evidence/windows-client-integration-2026-12-19.md)
