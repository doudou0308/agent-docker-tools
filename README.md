# agent-docker-tools

用于本地样本检查的 Docker Compose 环境。可以在终端识别文件、保存分析报告，也可以在 IDE 中连接 GhidraMCP。发布验证面向 Linux amd64。

## 从一个文本样本开始

在仓库根目录执行以下命令。核心镜像包含 Ghidra、GhidraMCP 和 `file`、`gdb` 等本地分析工具。Compose 会构建镜像、启动服务并等待健康检查通过。

~~~sh
mkdir -p samples
printf 'hello from agent-docker-tools\n' > samples/hello.txt
docker compose up --build --wait --wait-timeout 240
docker compose exec -T agent sh -c 'file /root/challenges/hello.txt > /root/ctf-solutions/hello-report.txt'
cat ctf-solutions/hello-report.txt
~~~

已有当前镜像时，可以省略 `--build`。要查看运行状态或诊断启动失败，执行 `docker compose ps` 和 `docker compose logs --tail=100 agent`。容器显示 `healthy` 时，Ghidra 的 REST 请求和 MCP 的 SSE 初始化都已通过。用 `docker compose down` 停止服务。

| 宿主机目录 | 容器路径 | 权限 |
| --- | --- | --- |
| `samples/` | `/root/challenges` | 只读 |
| `scripts/` | `/root/scripts` | 只读 |
| `ctf-solutions/` | `/root/ctf-solutions` | 可写 |

从宿主机编辑脚本，在容器内把报告写入输出目录。样本和报告都排除在镜像构建上下文之外。

在宿主机运行下面的命令可保存文件名、字节数、SHA-256 和 MIME 类型。识别到受支持的 ELF 架构时，报告也会记录架构。未知的 MIME 类型通常记为 `application/octet-stream`，Markdown 会将未知架构标为 `Unknown`。

~~~sh
python3 scripts/sample_info.py --identify --output ctf-solutions/hello.json samples/hello.txt
python3 scripts/sample_info.py --format markdown --output ctf-solutions/hello.md samples/hello.txt
~~~

MIME 识别需要系统提供 `file` 命令，脚本只读取样本字节。只需要文件名、大小和哈希时，运行 `python3 scripts/sample_info.py samples/hello.txt` 即可，依赖仅为 Python 3。省略 `--output` 时报告写入标准输出。

用 `--batch` 检查一个目录，按文件名排序输出 JSON Lines 清单。子目录和符号链接会跳过。遇到无法读取的条目时，清单保留该条目的 `error` 和其他文件的报告，命令返回 1。通过 `--output` 写文件时，输出位置应在样本目录外。

~~~sh
python3 scripts/sample_info.py --batch --identify --output ctf-solutions/samples.jsonl samples
~~~

## 离线检查

离线镜像只安装 Python 和 `file`，首次构建时需要访问基础镜像与 Debian 包源。运行时容器使用独立的无网络模式，样本和脚本目录只读，报告写到 `ctf-solutions/`。下例在 Linux 上以宿主机用户身份写报告，容器在命令结束后由 Compose 清理。

~~~sh
docker compose -f compose.offline.yml build offline
docker compose -f compose.offline.yml run --rm -T --user "$(id -u):$(id -g)" offline \
  --identify --output /reports/hello.json /samples/hello.txt
cat ctf-solutions/hello.json
~~~

断网的 Linux amd64 机器可以直接导入发布页提供的镜像归档，镜像已包含报告程序。校验、导入和批量报告命令见[核心版说明](docs/core-release.md#在断网机器导入离线镜像)。

## 连接 IDE

把 [工作区 MCP 配置](agent-work/.mcp.json)加载到支持 MCP 的 IDE。GhidraMCP 连接指向 Docker 宿主机的 `http://127.0.0.1:8766/sse`。容器内的 Ghidra REST 使用 `127.0.0.1:8089`。Chrome DevTools 连接由 IDE 在宿主机通过 `npx` 启动，使用独立的无头浏览器会话。

如果 Docker 在另一台机器或虚拟机上运行，在 IDE 所在机器打开 SSH 本地转发，并在使用 MCP 时保持该会话。

~~~sh
ssh -N -L 127.0.0.1:8766:127.0.0.1:8766 user@docker-host
~~~

从 Trae 使用时，可以同时打开 [工作区说明](agent-work/CLAUDE.md)和独立维护的 [ctf-wiki](https://github.com/doudou0308/ctf-wiki)。

支持 stdio 的客户端可以直接调用只读样本报告服务。服务在宿主机运行，只读取指定样本目录内的文件。安装方式和客户端启动参数见[核心版说明](docs/core-release.md#通过-stdio-调用样本报告)。

## 按需调试和调用脚本

核心容器只连接内部网络。独立的 `mcp-relay` 服务把 GhidraMCP 转发到宿主机回环地址。两项服务都启用 `no-new-privileges`，并限制内存、CPU 和进程数。核心容器保留 `DAC_OVERRIDE`，以便向宿主机用户拥有的报告目录写入。转发服务移除全部 Linux capabilities。需要将调试器附加到核心容器进程时，加载调试覆盖文件以增加 `SYS_PTRACE`。

~~~sh
docker compose -f docker-compose.yml -f docker-compose.debug.yml up --wait --wait-timeout 240
~~~

宿主机上导入 `scripts.rexec` 后，`sh(command)` 返回合并后的文本。用 `run(command)` 可分别读取 `stdout`、`stderr` 和 `returncode`。每个输出流预览最多保留 32 KiB 的输入字节。超出时 `truncated` 为 `True`，`output_files` 提供宿主机临时日志路径，CLI 也会打印路径。用完日志后可删除对应文件。

执行超时由容器内计时，对普通命令及其后台子进程所在的进程组发送 TERM，再对剩余进程发送 KILL。主动创建独立会话的进程超出这项回收保证。超时时 `run()` 抛出 `subprocess.TimeoutExpired`，CLI 返回 124。

通过命令行调用 `cp_to` 或 `cp_from` 时，复制失败会向标准错误输出原因并返回非零退出码。Python 接口继续返回文本。

### 可选的非 root 模式

在 Linux 上，先创建 `ctf-solutions/` 并让当前用户可写。使用当前非零 UID 和 GID，使新报告归当前用户所有。样本和脚本还需要允许该用户读取。

~~~sh
mkdir -p ctf-solutions
export ADT_UID="$(id -u)" ADT_GID="$(id -g)"
export COMPOSE_FILE=docker-compose.yml:compose.hardened.yml
docker compose up --build --wait --wait-timeout 240
docker compose exec -T agent file /root/challenges/adt-example.txt
~~~

启用后，`exec` 默认以指定用户执行，工作目录仍是 `/root`。只读根文件系统只允许持久写入 `/root/ctf-solutions`，临时文件和会话数据写入容器停止时清空的 `/tmp`。需要带入样本时直接放到宿主机 `samples/`。需要写入临时文件时用 `docker compose exec -T agent sh -c 'cat > /tmp/input.bin' < input.bin`，使文件归容器运行用户所有。`rexec.py cp_to` 的 `/root` 默认目标在此模式下只读。需要原有 root 写入行为或 `SYS_PTRACE` 时，取消 `COMPOSE_FILE` 并用对应配置重新创建容器。

### 检查真实分析能力

定时健康检查验证 REST 和 SSE 握手。分析自检按需启动一个无宿主机端口的临时核心容器，使用镜像已有的 binutils 生成一个 ELF，导入临时 Ghidra 项目，打开程序并执行自动分析，再核对反编译的返回值。核心镜像构建完成后运行以下命令。

~~~sh
docker compose run --rm --no-deps -T --entrypoint python3 agent /root/scripts/analysis_smoke.py
~~~

2 GiB 主机先停止现有核心容器，以免同时运行两个 JVM。发布 CI 单独执行此自检。

## 配置下载源与代理

需要时在仓库根目录的 `.env` 中配置以下变量。代理用于镜像构建。

| 变量 | 用途 |
| --- | --- |
| `ADT_BUILD_HTTP_PROXY`、`ADT_BUILD_HTTPS_PROXY` | 镜像构建时使用的代理 |
| `ADT_PIP_INDEX_URL` | 构建时使用的 Python 软件源，默认为官方 PyPI |
| `ADT_GHIDRA_MEM` | Java 最大堆，默认 `768m`，也接受 `2g` 等值 |
| `ADT_GHIDRA_DOWNLOAD_URL`、`ADT_GHIDRA_MCP_DOWNLOAD_BASE` | 可选的 Ghidra ZIP URL 与 GhidraMCP 7.0.0 发布目录 URL |
| `ADT_READY_TIMEOUT` | Ghidra REST 和 MCP SSE 共用的启动预算，默认 180 秒 |
| `ADT_MEM_LIMIT`、`ADT_CPUS`、`ADT_PIDS_LIMIT` | 核心容器上限，默认为 8 GiB、4 个 CPU、512 个进程 |

代理变量可设为空。Python 软件源为空时使用官方 PyPI。

2 GiB Linux 主机可从 `ADT_GHIDRA_MEM=768m`、`ADT_MEM_LIMIT=1500m` 开始，尽量在另一台机器构建镜像。分析较大样本时可从 4 GiB 主机、`ADT_GHIDRA_MEM=2g` 与 `ADT_MEM_LIMIT=3g` 开始，给 JVM 非堆内存、MCP 进程和宿主机留余量。实际需求随样本变化。调大启动预算时，相应调大 Compose 的 `--wait-timeout`。

GitHub 直连受限时，可以使用能提供对应原始发行文件的可信内部镜像或转发服务。默认使用官方 URL，构建始终核对 Dockerfile 固定的 SHA-256。镜像配置与整镜像传输步骤见[核心版下载说明](docs/core-release.md#下载源和代理)。

`rexec.py` 支持在宿主机导出 `ADT_CONTAINER`、`ADT_WORK_DIR` 和 `ADT_TIMEOUT`。默认容器名为 `agent-docker-tools`，工作目录及 `cp_to` 的默认目标为 `/root`。超时按秒计，默认执行为 300 秒、复制为 30 秒。设置 `ADT_TIMEOUT` 会同时覆盖两者，Python 的 `run(..., timeout=...)` 可以按次指定。

## 许可证和依赖

项目源码按 [MIT](LICENSE) 授权。

镜像使用按内容摘要固定的 [Debian 13 官方基础镜像](https://github.com/debuerreotype/docker-debian-artifacts)、[Ghidra 12.1.4](https://github.com/NationalSecurityAgency/ghidra/releases/tag/Ghidra_12.1.4_build)和 [GhidraMCP 7.0.0](https://github.com/bethington/ghidra-mcp/releases/tag/v7.0.0)。发行包中的许可证和声明随镜像保留，系统包和 Python 包的许可信息随各自安装目录提供。镜像通过 `Dockerfile` 构建，构建上下文的允许文件见 `.dockerignore`。

## 打包核心版源码

运行 `python3 scripts/package_core.py dist/agent-docker-tools-core.zip` 生成核心版源码 ZIP 和校验值。解压后可直接在包内使用 `docker compose`。仓库和新 ZIP 的显式配置名统一为 `docker-compose.yml`，ZIP 同时提供内容一致的 `compose.yml` 兼容旧命令。若 Compose 提示找到两份配置，可用 `-f docker-compose.yml` 明确选择。构建说明和依赖许可清单见 [核心版说明](docs/core-release.md)。
