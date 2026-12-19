# Windows 离线功能审计与 Kali 容器回归

2026 年 12 月 19 日，以 [主分支提交 ef6bcd9](https://github.com/doudou0308/agent-docker-tools/commit/ef6bcd9b1f2031cb8d5dc6256bfd150bc0bd7e49) 为基线，对修复版 `5db86bc` 进行复测。两个影响离线使用的问题已解决。模型自检能拒绝否定回复，Windows 上正常编辑过的文件也能稳定打包。Linux 核心容器通过全部 70 项主套件测试，核心、离线和重新加载镜像后的三份样本报告逐字节相同。

## 发现与修复

| 影响范围 | 基线表现 | 修复后的验证结果 |
| --- | --- | --- |
| 模型就绪检查 | `NOT READY` 和 `ALREADY` 都会被判定为成功。部分异常响应和无效端口会打印 Python 回溯。 | 去掉首尾空白后只接受完整的 `READY`，忽略大小写。模拟回环服务返回 `READY` 时退出码为 0，否定回复、错误类型和无效端口均为 1。另测拒绝超过 1 MiB 的响应。 |
| Windows 样本打包 | Python 3.12.14 下，路径和打开句柄返回的 `ctime` 含义不同。同一组样本打包 12 次，8 次误报复制期间有改动。 | 只在同一文件句柄上比较复制前后的 `ctime`，保留文件身份、大小和修改时间检查。复测 12 次全部成功。复制过程中改写文件仍会中止打包，且不生成目标 ZIP。 |
| 清单比较 | 重复的 `name` 或 `sha256` 字段，以及非标准数值可能让 `--check` 误报一致并覆盖已有报告。 | 重复字段、`NaN`、`Infinity`、`-Infinity` 共 5 个子用例均返回 2，错误包含行号，原报告保持不变。 |
| 中文文件名 | ASCII 管道可能替换或丢弃中文。中文名 ZIP 生成后，打印校验值仍可能失败。 | Markdown 在受限编码下用数字字符引用保留文件名。ZIP 校验输出采用 UTF-8 和 LF，中文名归档的生成和校验均通过。 |
| Python 兼容性 | Python 3.8.10 无法解析工具索引中的部分类型注解，导致测试发现失败。 | 改用兼容的类型注解后可以运行基础测试。真实 MCP 会话在 Python 3.12 和 Linux 核心镜像中验证。 |
| 持续集成 | Windows 任务仅发现 `tests` 下的用例，遗漏模型目录和 Python 3.12 文件时间戳差异。 | 保留 Python 3.11 主套件，增加模型自检单测和 Python 3.12 样本打包测试。见[发布检查工作流](../../.github/workflows/release-check.yml)。 |

## 测试结果

| 环境 | 主套件通过 / 跳过 | 模型套件通过 / 跳过 | 失败 |
| --- | --- | --- | --- |
| Windows x64，Python 3.12.14，MCP 1.28.1 | 66 / 4 | 10 / 0 | 0 |
| Windows x64，Python 3.8.10，无 MCP SDK | 64 / 6 | 10 / 0 | 0 |
| Kali 宿主机，Python 3.13.12，无 MCP SDK | 68 / 2 | 未运行 | 0 |
| Linux amd64 核心容器，镜像内 MCP 环境 | 70 / 0 | 未运行 | 0 |

各环境重复执行同一主套件，计数不累加。Windows 跳过 Linux 子进程限制、Linux 文件描述符、POSIX FIFO 和需要符号链接权限的用例。缺少 MCP SDK 的环境另跳过两项标准输入输出会话测试。Windows 使用 Git for Windows 附带的 `file` 5.47。

### Windows 模型和打包

- 核对现有模型运行目录的 3,574 条校验记录，耗时 105.72 秒。使用嵌入式 Python 3.14.11 构建轻量包，ZIP 校验值正确，44 个成员通过 CRC 检查。
- 解压轻量包后连续运行两次 `model.cmd check`。已运行的本机回环服务返回预期模型 ID `qwen4-35b-a3b-ud-iq4_xs` 和 `READY`，退出码均为 0。两次命令耗时 16.82 秒和 1.06 秒，包含客户端启动时间。
- 核心源码连续打包两次，输出字节完全一致。核对包内 30 条 SHA-256 记录均通过。另用 7 个合成样本验证中文、表情符号、空文件、重复内容、大小、摘要和归档还原，去重后得到 6 项。

### Kali 虚拟机

使用 Docker 28.5.2+dfsg4 和 Compose 2.40.3-3。在独立目录核对传输归档和核心 ZIP 后，使用独立的 Compose 项目、镜像名和随机回环端口。核心容器限制为 2 个 CPU、1050 MiB 内存，Java 堆上限为 512 MiB。

1. **核心服务。** 核心容器和中继均健康，内部网络没有默认路由，中继仅在宿主机回环地址发布端口。普通模式与非 root 只读模式均通过 MCP 工具样例。只读挂载、报告写入、超时回收、输出截断、合成 ELF 分析和正常停止均通过。
2. **离线报告。** [离线测试](../../tests/test_offline.sh) 覆盖文本、合成 ELF、损坏文件、Markdown、批量去重和 FIFO 部分失败。容器仅有回环网卡，根文件系统、样本和脚本为只读，报告目录可写。容器内工具和样本脚本的摘要均与修复版对应文件一致。
3. **导出与重载。** 导出离线镜像、删除临时标签并重新加载，镜像 ID 保持一致。使用 `--pull never --network none --read-only` 再次生成报告。三份 JSON 均将 44 字节的 `sample.txt` 识别为 `text/plain`，样本 SHA-256 为 `a77da37b489437ccbf861c3b69e2e0e61708e9c4898f72854407aea2b6cff7c8`。

## 复测入口与限制

在仓库根目录执行以下命令。Windows 模型单测使用模拟响应，无需下载权重。真实推理自检见 [Windows 部署说明](../../windows-qwen4/README.md)。Linux 容器步骤见[发布检查工作流](../../.github/workflows/release-check.yml)中的 `offline-smoke` 和 `core-smoke`。

```powershell
python -m unittest discover -s tests -v
python -m unittest discover -s windows-qwen4 -v
python -m unittest discover -s tests -p test_sample_bundle.py -v
```

本次核心构建复用了 Kali 的依赖缓存。默认 Debian 源连接失败，离线镜像构建仅在临时副本中切换到清华 Debian 镜像源，并保留 APT 签名校验。镜像重载使用同一 Docker 守护进程。调试配置仅通过 Compose 解析。全新环境无缓存构建、物理断网冷启动和完整题面到中文报告的流程仍待验证。两次模型自检耗时不能用于估计首字延迟、吞吐量或峰值资源占用。
