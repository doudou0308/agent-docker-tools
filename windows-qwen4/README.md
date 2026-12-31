# Qwen4-35B-A3B · Windows 本地部署

这个包在 Windows x64 上启动 Strata 的 OpenAI 兼容服务。模型 ID 为 `qwen4-35b-a3b-ud-iq4_xs`，默认 API 地址为 `http://127.0.0.1:8080/v1`。服务由用户在前台启动。客户端、Docker、SSH 配置、个人样本和聊天记录均不随包提供。

## 首次准备

从 [GitHub Releases](https://github.com/doudou0308/agent-docker-tools/releases/tag/qwen4-windows-v1.0.0) 下载 `qwen4-windows-setup-v1.0.0.zip` 和同名 `.sha256`，用 PowerShell 的 `Get-FileHash .\qwen4-windows-setup-v1.0.0.zip` 对照校验值。解压到短路径，例如 `D:\Qwen4`。打开该目录的 PowerShell。

- **轻量包**已带 Python。联网运行一次 `.\model.cmd prepare`。首次下载约 34.29 GB，转换期间建议预留 85 GB 可用空间，使用 NTFS 和 SSD。下载中断可重新运行，脚本会尝试续传。若提示下载损坏，请将提示的缓存文件移出后重试。
- **已有完整离线目录**包含 `runtime\SHA256SUMS`，跳过 prepare。复制时保留整个目录结构。成功准备后可以省略 `downloads` 缓存和 `state` 日志目录。
- **使用源码**时进入 `windows-qwen4`，需有 Python 3.8+、Windows 自带的 curl.exe 和 tar.exe。可将 sources.json 列出的 5 个原始文件按原名放在 downloads 下，prepare 校验通过后会直接使用。

## 离线启动与检查

```powershell
.\model.cmd verify
.\model.cmd start
```

保留服务窗口，在同一目录另开 PowerShell，运行以下命令。check 先核对模型列表，再发送一条固定的短对话。回复去除首尾空白后必须只有 READY，忽略大小写。每次响应上限为 1 MiB。命令打印模型 ID 和 READY 并以退出码 0 结束即通过。首次推理才会加载权重，空闲 300 秒后卸载。按 Ctrl+C 结束服务。

```powershell
.\model.cmd check
.\model.cmd check-capabilities
```

`check-capabilities` 先核对模型 ID，再分别请求一个带 JSON Schema 的状态对象和一个固定回显函数调用。输出 `STRUCTURED OUTPUT READY` 和 `TOOL CALL READY` 即通过。探测仅校验返回值，回显函数不会执行。

端口占用时，可在两个窗口分别设置 `$env:QWEN4_PORT='18081'` 再执行 start 和 check。端口取值为 1 至 65535，仅监听 IPv4 回环地址。从同样设置了 `QWEN4_PORT` 的窗口启动项目客户端，分析界面、CLI 与基准会使用该回环端口。校验失败时从可信副本恢复文件，或在新目录重新准备。启动异常请查看 `state\端口号\engine.log`，日志和运行配置仅保留在本机。

启动器以 Strata 的 `--offline` 模式运行，关闭运行时的远程图片读取和外部工具启动。要测服务进程从启动到回环 API 就绪的时间，运行 `.\model.cmd measure-start`。它在系统分配的空闲回环端口启动临时实例，校验该进程的就绪记录和模型列表，然后退出。测量期间模型保持未加载。

已有完成准备的 `runtime` 目录时，可将 `QWEN4_RUNTIME` 设为它的完整路径，再用当前启动器运行 `verify`、`measure-start` 或 `start`。该变量用于复用现有文件。`prepare` 在清除该变量后执行。

## 文件来源和本机验证

- [Qwen4-35B-A3B](https://huggingface.co/Qwen/Qwen4-35B-A3B) 和 [Unsloth GGUF](https://huggingface.co/unsloth/Qwen4-35B-A3B-GGUF/tree/85a51187d937d87d799be9a10fa30732ee31432c) 采用 Apache-2.0。模型在本地由 Strata 拆成 40 层主干、原生 MTP、稠密参数包和分词器。第二片沿用共享的 Q4_K_XL 文件名，提供 IQ4_NL PLE 表。视觉组件为 mmproj-BF16。
- [Strata v0.2.30](https://github.com/Niko1221/Strata/releases/tag/v0.2.30) 提供 Control 0.1.79 和 CUDA 12 引擎 0.1.79。下载 URL、字节数和 SHA-256 见 sources.json。配置参考[六模式部署项目](https://github.com/913688905/Qwen4-8G-32G-Six-Modes)，保留其 MIT 许可。轻量包附带 [CPython 3.14.11 x64](https://www.python.org/downloads/release/python-31411/) 和 python/LICENSE.txt。
- 2026-12-18 在 Windows 11 23H2、i9-14900HX、32 GiB 内存、RTX 4060 Laptop 8 GiB 上，用已转换的本地副本校验了 3,574 个文件。端口 18081 连续两次 check 通过，首次请求约 14.92 秒，热请求约 0.88 秒。两次均为短问答，计时包含客户端启动，不能代表长上下文速度。参数为上下文上限 524288、KV q4_0、KV 常驻 8192、专家内存预算 8 GiB、MTP 2。未验证满上下文。
- 引擎清单标注最低 NVIDIA 驱动 576.02。本机 546.80 通过上述短测，其他机器请按上游要求准备。尚未在全新机器上从头下载转换或物理断网复测。

维护者可将官方 python-3.14.11-embed-amd64.zip 放入仓库的 dist/windows-client-deps，运行 `python windows-qwen4/package_setup.py` 生成轻量包和 SHA-256。打包器只收录明确列出的文件。
