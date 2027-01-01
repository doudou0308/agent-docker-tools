# agent-docker-tools 核心版

在 Linux amd64 上运行的本地文件分析环境，包含 Ghidra、GhidraMCP、`file`、`gdb` 和常用二进制检查工具。需要 Docker Engine 和 Docker Compose。

## 构建和运行

每个 PR 以及推送到 `master` 的最新版本都会执行发布检查。若短时间内连续合并，较早的 `master` 检查会取消，让最新的合并版本完成验证。生成可下载资产仍需手动运行 Release checks，并填写 `release_version`。

维护者可以在源码仓库用 `bash tests/test_offline.sh <解包目录>` 对单独解包的核心版做离线验收。脚本会构建离线镜像，使用当前用户身份生成样本报告，并检查按哈希分组及单个条目失败后的输出。

从发布页取得 ZIP 时，可先用同批发布的 `.sha256` 校验 ZIP。解包后，在归档根目录运行 `sha256sum --strict -c SHA256SUMS`，核对源文件和目录占位文件。这个清单适合在复制解包后的目录后再次核对内容。

解压后进入 `agent-docker-tools-core` 目录。在其中运行以下命令，检查一个文本样本并将报告写回宿主机。

~~~sh
printf 'agent-docker-tools example\n' > samples/adt-example.txt
docker compose up --build --wait --wait-timeout 240
docker compose exec -T agent sh -c 'file /root/challenges/adt-example.txt > /root/ctf-solutions/adt-example.txt'
cat ctf-solutions/adt-example.txt
~~~

| 宿主机目录 | 容器目录 | 权限 |
| --- | --- | --- |
| `samples/` | `/root/challenges` | 只读 |
| `scripts/` | `/root/scripts` | 只读 |
| `ctf-solutions/` | `/root/ctf-solutions` | 可写 |

使用 `docker compose ps` 查看健康状态，通过 `docker compose logs agent` 查看日志。使用 `docker compose down` 停止服务。

在宿主机可用 `python3 scripts/rexec.py sh 'file /root/challenges/adt-example.txt'` 调用容器中的命令。
命令超时时由容器内回收同一进程组，主动另建会话的进程除外。每个输出流预览最多 32 KiB，超出会打印宿主机完整日志路径。

仓库和 ZIP 的显式配置名都是 `docker-compose.yml`。新版 ZIP 同时保留内容一致的 `compose.yml`。Compose 可能提示找到两份配置，可以用 `-f docker-compose.yml` 明确选择。旧版 ZIP 若只有 `compose.yml`，继续使用旧路径或直接运行 `docker compose`。

## 文件报告和离线检查

用宿主机上的 Python 与 `file` 生成 JSON 或 Markdown 报告。报告包括大小、SHA-256、MIME 类型，以及可识别的 ELF 架构。运行时只读取样本。

~~~sh
python3 scripts/sample_info.py --identify samples/adt-example.txt
python3 scripts/sample_info.py --format markdown --output ctf-solutions/adt-example.md samples/adt-example.txt
~~~

已有两份批量清单时，在宿主机运行 `python3 scripts/compare_manifests.py before.jsonl after.jsonl` 可输出新增、移除和内容变化的文件。加上 `--check` 后，有差异返回 1，清单读取或校验失败返回 2。

追加 `--detect-renames` 可把 SHA-256 相同、在移除和新增列表中各出现一次的文件配成改名候选。结果写入 `renamed`，每项包含 `from`、`to` 和 `sha256`。有多个候选时保留原有的新增和移除记录。只有改名时，`--check` 也会返回 1。

要逐项复核差异，可生成单个 HTML 文件，在浏览器中离线搜索路径或摘要，勾选已核对的条目。关闭前选择「保存复核副本」，下次打开下载的副本继续。副本保留全部差异和勾选进度，分享前请核对文件路径和摘要。

~~~sh
python3 scripts/compare_manifests.py before.jsonl after.jsonl --detect-renames --format html --output review.html
~~~

需要连同样本文件一起交付时，运行 `python3 scripts/sample_bundle.py pack samples samples.zip` 并保存输出的 SHA-256。接收方取得可信摘要后，运行 `python3 scripts/sample_bundle.py restore samples.zip restored-samples --sha256 "$EXPECTED_SHA256"` 可在新目录还原文件和空目录。两端都只需要 Python 标准库。

批量模式默认只列出顶层文件，按文件名排序输出 JSON Lines 清单。若要核对样本包中的多层目录，在打包前和还原后都加上 `--recursive`。清单按相对路径排序，Windows 和 Linux 均用 `/` 分隔目录。遍历时跳过符号链接和 Windows 目录联接点，空目录不产生记录。读取文件或列出子目录失败时，输出含 `error` 的记录，继续检查其余文件，并在结束时返回 1。将清单写到样本目录之外。

~~~sh
python3 scripts/sample_info.py --batch --identify --output ctf-solutions/samples.jsonl samples
python3 scripts/sample_info.py --batch --recursive --unique --output ctf-solutions/tree.jsonl samples
~~~

要按 SHA-256 合并重复样本，将 `--unique` 和 `--batch` 一起使用。每组记录包含按文件名排序的代表文件及其 `duplicates` 列表，读取失败的条目各自保留。

如需查找中途修改又还原、或只在某个版本出现的文件，把至少两份清单按采集顺序传入时间线工具。每次应使用相同的采集范围。离线 HTML 的每一行对应一个路径，同一行的相同字母表示内容相同，横线表示该次缺席。省略 `--format html` 时输出 JSON。加上 `--check` 后，任意相邻两份清单有差异就返回 1，即使首尾一致。

~~~sh
python3 scripts/manifest_history.py v1.jsonl v2.jsonl v3.jsonl --format html --output timeline.html
~~~

要在无网络的容器里检查同一个文件，先构建独立的离线镜像。构建会下载 Python、`file` 和 Debian 基础镜像。运行命令把样本和脚本挂载为只读，并在退出时移除容器。

~~~sh
docker compose -f docker/compose/offline.yml build offline
docker compose -f docker/compose/offline.yml run --rm -T --user "$(id -u):$(id -g)" offline \
  --identify --output /reports/adt-example.json /samples/adt-example.txt
cat ctf-solutions/adt-example.json
~~~

### 在断网机器导入离线镜像

在联网机器上从[发行页](https://github.com/doudou0308/agent-docker-tools/releases)下载 Linux amd64 的离线镜像归档及其 `.sha256` 文件。将两个文件一起拷到已安装 Docker Engine 的断网机器。下面以 `v0.4.0` 为例，`version` 应与下载的文件版本一致。

~~~sh
version=v0.4.0
archive="agent-docker-tools-offline-${version}-linux-amd64.tar.gz"
sha256sum -c "$archive.sha256" && docker image load -i "$archive"
~~~

运行前在当前目录的 `samples/` 中放入要检查的文件。容器挂载样本为只读，并将清单写到 `ctf-solutions/`。

~~~sh
mkdir -p samples ctf-solutions
docker run --rm --pull=never --network none --read-only \
  --cap-drop ALL --security-opt no-new-privileges --user "$(id -u):$(id -g)" \
  --mount "type=bind,src=$PWD/samples,dst=/samples,readonly" \
  --mount "type=bind,src=$PWD/ctf-solutions,dst=/reports" \
  "agent-docker-tools-offline:$version" \
  --batch --identify /samples --output /reports/samples.jsonl
~~~

## IDE 和调试

核心镜像内置 `adt-tools`。用 `docker compose exec -T agent adt-tools list` 查看可调用的原生工具，用 `docker compose exec -T agent adt-tools run file_type adt-example.txt` 获取实际输出。DSH 可使用 `adt-toolbox` 的 stdio 注册条目，按同一份索引调用。DSH 示例覆盖本机 Docker 和通过 SSH 连接 Kali。Windows 上的 TRAE 也可使用包内模板接入 Kali。[Agent 工具索引](agent-work/README.md#按用途调用容器工具) · [TRAE 接入步骤](agent-work/README.md#trae-连接-kali-docker)

将 [MCP 配置](agent-work/.mcp.json)载入 IDE。ZIP 包含 [IDE 工作区说明](agent-work/README.md)与其链接的[项目操作说明](docs/operations.md)。GhidraMCP 的 SSE 地址为 `http://127.0.0.1:8766/sse`，只在 Docker 宿主机回环地址发布。若 IDE 与 Docker 不在同一台机器，可在 IDE 所在机器建立 SSH 转发。

~~~sh
ssh -N -L 127.0.0.1:8766:127.0.0.1:8766 user@docker-host
~~~

本地进程需要调试时，使用覆盖文件增加 `SYS_PTRACE`。

~~~sh
docker compose -f docker-compose.yml -f docker/compose/debug.yml up --wait --wait-timeout 240
~~~

### 以非 root 用户运行

Linux 上用非零 UID 和有权读样本及脚本、写报告的 GID 启动。已有报告目录可以保留原权限，只需确保选定用户能写入。

~~~sh
mkdir -p ctf-solutions
export ADT_UID="$(id -u)" ADT_GID="$(id -g)"
export COMPOSE_FILE=docker-compose.yml:docker/compose/hardened.yml
docker compose up --build --wait --wait-timeout 240
~~~

此配置保留三个挂载路径和 `exec` 的 `/root` 工作目录。根文件系统为只读，`/tmp` 是临时工作区，`/root/ctf-solutions` 是唯一可持久写入的挂载目录。从宿主机 `samples/` 目录传入只读样本。要传入临时文件，可用 `docker compose exec -T agent sh -c 'cat > /tmp/input.bin' < input.bin`。`rexec.py cp_to` 的 `/root` 默认目标在此模式下只读。恢复原行为时取消 `COMPOSE_FILE` 并重新创建服务。调试覆盖文件单独使用。

### 验证分析能力

先构建核心镜像，再运行一次性自检。脚本创建临时项目、分析自生成的 x86-64 ELF，并断言反编译结果为返回 42。可在定时握手检查用于监控的同时，把此命令用于发布后或部署后的验收。2 GiB 主机先停止现有核心容器。

~~~sh
docker compose run --rm --no-deps -T --entrypoint python3 agent /root/scripts/analysis_smoke.py
~~~

### 通过 stdio 调用样本报告

在运行客户端的机器上，用 Python 3.10 或更新版本创建虚拟环境并安装 `mcp==1.28.1`。把虚拟环境 Python 的绝对路径设为启动命令，第一个参数使用 `scripts/report_mcp.py` 的绝对路径。从仓库或解压目录启动时也可继续使用 `-m scripts.report_mcp`。

- `adt_identify` 接受 `samples/` 内的相对路径，返回字节数和 SHA-256。设置 `identify=true` 时，使用宿主机的 `file` 添加 MIME 类型和可识别的 ELF 架构。
- `adt_list_reports` 按名称列出报告目录顶层的可见 JSON、JSONL、Markdown 和文本报告。若结果包含 `truncated: true`，将当前页最后一个文件名作为下一次调用的 `after`。
- `adt_get` 读取指定报告的前 32 KiB。需要读取全部内容时，传入 `offset_bytes=0` 开始。续读时把返回的 `next_offset_bytes` 作为 `offset_bytes`，并传回同页给出的 `revision`。偏移为 `null` 时表示到达结尾。若报告已更新，服务会提示从偏移 0 重新读取。
- `adt_status` 查询本机 Docker 中指定容器的运行状态和健康摘要。Docker 不可用时返回结构化错误。
- `adt_capabilities` 返回预览字节数和列表条数的限制，以及本机是否有 Docker CLI 和 `file`。

需要缩小单次工具结果时，给 `adt_list_reports` 传入 `limit`，给 `adt_get` 传入 `max_bytes`。报告预览的单页预算至少为 4 字节，足以读取一个完整的 UTF-8 字符。列表和报告都继续使用各自的分页参数。

用 `--samples-dir`、`--reports-dir` 和 `--container` 覆盖默认值。样本和报告目录应由宿主机操作员控制。用 `--audit-log` 指定这两个目录之外的可写 JSONL 路径，可记录工具名、UTC 时间、耗时和成败。样本名和报告内容属于工具结果。

DSH 用户可在 `cordis.patch.yml` 的 `insert` 列表中加入示例条目，并替换 Python 和脚本路径。Windows 上的 DSH 使用 Windows 文件路径。若 Docker 在独立 Kali 虚拟机上，Windows 客户端能读取本机目录，容器状态查询需要在拥有 Docker CLI 的那一侧运行。已有 Ghidra SSE 地址仍应在支持 SSE 的 IDE 中配置。[DSH 注册示例](agent-work/dsh-registration.yml)

## 下载源和代理

可在解压目录的 `.env` 中指定 `ADT_BUILD_HTTP_PROXY`、`ADT_BUILD_HTTPS_PROXY` 和 `ADT_PIP_INDEX_URL`。置空代理变量可以显式禁用构建代理。

核心容器只连接内部网络，并保留 `DAC_OVERRIDE` 来写入宿主机用户拥有的报告目录。宿主机通过 `mcp-relay` 在回环地址访问 GhidraMCP。核心容器的内存、CPU 和进程数上限分别为 8 GiB、4 和 512。可通过 `ADT_MEM_LIMIT`、`ADT_CPUS`、`ADT_PIDS_LIMIT` 调整。Ghidra REST 与 MCP SSE 共用 180 秒启动预算。用 `ADT_READY_TIMEOUT` 调整预算时，同时更新 Compose 的 `--wait-timeout`。

小内存 Linux 主机可从 `ADT_GHIDRA_MEM=768m`、`ADT_MEM_LIMIT=1500m` 开始。建议在 2 GiB 主机上先分析小样本，并在其他机器构建镜像。对于较大样本，可从 4 GiB 主机、2 GiB Java 堆和 3 GiB 容器上限开始调优。

GitHub 无法直连时，可将固定版本的原始资产放到可信内网镜像，或使用能返回原始文件的可信 GitHub 下载转发服务。在解压目录的 `.env` 填写实际可访问的 URL。下面的域名是占位符。

~~~dotenv
ADT_GHIDRA_DOWNLOAD_URL=https://mirror.example/ghidra/ghidra_12.1.4_PUBLIC_20260921.zip
ADT_GHIDRA_MCP_DOWNLOAD_BASE=https://mirror.example/ghidra-mcp/v7.0.0
~~~

第二个 URL 是目录，须提供 `GhidraMCP-7.0.0.zip` 和 `ghidra_mcp_bridge-7.0.0-py3-none-any.whl`。构建会检查三个文件的固定 SHA-256。删除配置值即可恢复官方地址。基础镜像、Debian 软件包和 Python 依赖仍须能从各自的下载源获取。

如果构建机连这些源也不可达，可在能联网的 Linux amd64 机器用同一份源码执行 `docker compose build agent`，再用 `docker image save -o agent-docker-tools-core-linux-amd64.tar agent-docker-tools:local` 导出。将归档和在构建机生成的 SHA-256 校验值一并复制到目标机器，校验后执行 `docker image load -i agent-docker-tools-core-linux-amd64.tar`，再运行 `docker compose up --no-build --wait --wait-timeout 240`。

## 许可证和依赖来源

本项目源码按 [MIT](LICENSE) 授权。这个 ZIP 提供构建源码。构建过程中另行安装以下依赖。

| 组件 | 来源和许可信息 |
| --- | --- |
| Debian 13、OpenJDK 和系统工具 | 基础镜像的摘要与安装包名见 [Dockerfile](Dockerfile)。系统包随镜像保留 `/usr/share/doc` 下的版权文件。 [Debian 官方镜像源码](https://github.com/debuerreotype/docker-debian-artifacts) |
| Ghidra 12.1.4 | 发行包里的 `LICENSE` 和 `licenses/` 随安装目录保留。 [官方发行页](https://github.com/NationalSecurityAgency/ghidra/releases/tag/Ghidra_12.1.4_build) |
| GhidraMCP 7.0.0 | Apache 2.0。源包附有对应版本的 [LICENSE](docker/licenses/ghidra-mcp.LICENSE) 和 [NOTICE](docker/licenses/ghidra-mcp.NOTICE)，构建时放入镜像。 [官方发行页](https://github.com/bethington/ghidra-mcp/releases/tag/v7.0.0) |
| MCP Python SDK 和传递依赖 | SDK 版本固定为 `1.28.1`。包安装元数据和随包提供的许可文件保留在虚拟环境中。 [SDK 源码](https://github.com/modelcontextprotocol/python-sdk) |
