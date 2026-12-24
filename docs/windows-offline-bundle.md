# Windows 离线初读客户端

便携目录包含 Windows x64 版 Python、界面、命令行程序和样例。请完整复制到本地可写目录。模型服务和权重单独准备，基本流程不需要 Docker、SSH 或外网。

## 第一次运行

1. 在客户端目录打开 PowerShell，运行 `.\verify.cmd`。校验失败时从可信副本恢复整个目录。清单用于核对文件完整性，首次接收压缩包时应另行比对可信渠道提供的 SHA-256。
2. 在模型服务自己的目录中运行 `.\model.cmd start`，保留窗口。另开窗口在同一目录运行 `.\model.cmd check`，确认输出包含 `qwen4-35b-a3b-ud-iq4_xs READY`。已有服务在运行时只做检查。赛前可再运行 `model.cmd check-capabilities` 核对结构化输出和工具调用。客户端默认使用 `http://127.0.0.1:8080/v1`。改用其他端口时，在启动服务和客户端的窗口中设置相同的 `QWEN4_PORT`。
3. 双击客户端的 `open-ui.cmd`。在题面框填写“哪条记录的预期校验前缀与观察值不一致？”，勾选 `transfer.log`，点击“开始分析”。查看报告后点击“下载 Markdown”。退出时点击“退出”，单独关闭浏览器标签页不会停止界面服务。
4. 核对样例。第 2 行提到的 `notes.txt` 预期前缀为 `71ab`，观察前缀为 `29ff`。这是日志描述的对象，实际附件为 `transfer.log`。附件摘要应与 `Get-FileHash .\examples\transfer.log` 一致。

## 命令行

在客户端目录运行，输出文件名必须尚未使用。

```powershell
.\analyze.cmd --problem .\examples\problem.txt --sample .\examples\transfer.log --output .\example-report.md
```

仅提供题面也可以运行。使用 `--evidence` 指定补充线索文件，用重复的 `--sample` 提交最多 8 个普通文件。省略 `--output` 时报告写到标准输出。题面和线索分别保留前 4096 字节 UTF-8 文本。附件计算完整 SHA-256，展示前 32 字节的十六进制和可识别的文件签名、ELF 头或 ZIP 目录。可读文本预览最多 256 字节。ZIP 仅读取目录，元数据预算 512 KiB，最多展示 12 个成员名，每个最多 96 个字符。

## 保存本机基准

在已启动模型服务后，从新组装的便携目录运行下列命令。结果包括可见首字时间、总耗时、可用的服务端生成速度及采样峰值。每次使用新文件名。

```powershell
.\benchmark.cmd --runs 5 --output .\benchmark.json
```

## 可选的 Kali 复核

默认关闭。仅当 Windows OpenSSH 别名 `kali-docker` 已指向自己的本机 Kali 虚拟机，主机指纹已核对、支持非交互登录且该账号可运行 Docker 时启用。Kali 须事先备有 `agent-docker-tools:local` 核心镜像。运行下列命令可确认镜像存在。

```powershell
ssh -T -o BatchMode=yes -o StrictHostKeyChecking=yes kali-docker docker image inspect --format '{{.Id}}' agent-docker-tools:local
```

勾选“Kali 复核”或追加 `--kali` 会将所选附件内容通过 SSH 标准输入发送到该虚拟机。每个附件上限 16 MiB，使用独立、只读、非 root、禁网容器计算 SHA-256 和 MIME。容器无需挂载样本目录，运行后自动移除。只有两端摘要相同时才采用 MIME。题面、线索和模型回复不发送到虚拟机。关闭外网后需保留本机与虚拟机之间的连接。

## 结果与排查

| 情况 | 处理方法 |
| --- | --- |
| 退出码 0 | 已生成报告。先核对证据字段，再复查模型推断和建议。 |
| 退出码 3 | 已生成部分报告。检查附件路径、读取权限、ZIP 目录或 Kali 复核状态，换新输出文件名重试。 |
| 退出码 2 | 参数不正确，运行 `.\analyze.cmd --help`。 |
| 退出码 1 | 检查文件编码、输出路径和模型服务。结构化输出失败时客户端仅对指定错误自动重试一次。超时后先确认服务空闲。 |
| HTTP 503，显存不足 | 核对提示中的可用显存、加载门槛和缺口。减少其他程序的显存占用，再运行 `model.cmd check` 确认模型能加载。若没有显存提示，请查看模型服务窗口中的具体错误。 |
| 文件格式未知 | 保留大小、摘要和文件头，人工核对原文件来源及格式。 |
| 界面未自动打开 | 运行 `.\open-ui.cmd --no-browser`，在本机浏览器打开窗口打印的完整地址。不要分享该地址。 |

报告分为题意与题型判断、已观察到的证据、待验证的推断与缺失信息、优先进行的人工静态检查。附件只读，不执行其内容。保留的文本节选和文件名会出现在本机报告中，分享前请检查。
