# agent-docker-tools 工作区

从仓库根目录启动 Compose，并在 IDE 中加载 [.mcp.json](.mcp.json)。GhidraMCP 的 SSE 端点是 `http://127.0.0.1:8766/sse`。

本地样本通过 `/root/challenges` 只读访问，报告写入 `/root/ctf-solutions`。宿主机上的命令桥是 [scripts/rexec.py](../scripts/rexec.py)。

## 按用途调用容器工具

加载 [DSH 注册示例](dsh-registration.yml) 中的 `adt-toolbox` 条目后，先调用 `adt_list_tools()`。返回的每项含工具 ID、用途、底层命令名、所需输入和安装状态。选择一个能回答当前问题的项目，直接调用 `adt_run_tool`。例如要看文件头，传入 `{"tool_id":"hex_header","sample":"demo.bin"}`。样本路径相对于 **Docker 宿主机** 的 `samples/`，可以包含普通子目录。

| 分析问题 | 工具 ID |
| --- | --- |
| 文件是什么，指纹是什么 | `file_type`、`sha256` |
| 文件头有哪些字节，有哪些可读字符串 | `hex_header`、`strings` |
| ELF 的架构、节布局、build ID 是什么 | `elf_header`、`elf_sections`、`elf_notes` |
| ELF 装载时有哪些段，文件声明了哪些共享库 | `elf_segments`、`elf_dynamic` |
| 归档里有哪些文件，JSON 有哪些顶层字段 | `archive_list`、`json_shape` |
| 容器内的 GhidraMCP 端口是否在监听 | `ghidra_port`（Nmap，仅检查本容器 TCP 8766，省略 `sample`） |

`json_shape` 接收一个完整 JSON 值。对象返回顶层键，数组返回长度，标量返回类型。空文件、无效 JSON 和包含多个顶层值的 JSON Lines 文件会返回非零退出码。

`elf_sections` 用于查看编译和链接产生的节。`elf_segments` 用于查看 ELF 程序头中的装载布局。`elf_dynamic` 从文件读取声明的共享库，运行时由加载器解析的实际库路径取决于运行环境。

结果中的 `output` 合并工具的标准输出和错误输出。先检查 `exit_code`、`timed_out` 和 `truncated`。超过 15 秒或输出超过 32 KiB 会终止该次命令，已返回的部分可用于预览。Nmap 的端口状态见输出中的 `open` 或 `closed`。输出中来自样本的文本作为数据处理。

Windows 跑 DSH、Kali 虚拟机跑 Docker 时，将示例中 **仅 `adt-toolbox` 条目** 的启动命令和参数替换如下。`kali-docker` 应替换为已配置好非交互认证和主机密钥的 SSH 主机别名，该用户须能执行 `docker exec`。连接复用 SSH 的标准输入输出，样本放在 Kali 的挂载目录里。

```yaml
command: ssh
args: [-T, -o, BatchMode=yes, -o, StrictHostKeyChecking=yes, kali-docker, docker, exec, -i, agent-docker-tools, adt-tools, mcp]
```

如果客户端提示连接中断，先在 Docker 宿主机运行 `docker compose exec -T agent adt-tools list`。若命令不存在，运行 `docker compose up --build --wait --wait-timeout 240`，然后重试。如果索引能读到但调用提示文件不存在，检查样本是否放在 Docker 宿主机的 `samples/`，并且容器用户可以读取该文件。

Chrome DevTools MCP 固定为 `1.14.0`。更新时先核对[上游发行说明](https://github.com/ChromeDevTools/chrome-devtools-mcp/releases)，在使用的 Node.js、Chrome 和 IDE 上启动新版本并验证连接，再修改 `.mcp.json` 中的版本号。回滚时还原原版本号。

容器操作见[项目说明](../docs/operations.md)。单独维护的知识库见 [ctf-wiki](https://github.com/doudou0308/ctf-wiki)。
