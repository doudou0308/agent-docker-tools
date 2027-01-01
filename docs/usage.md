# 命令与配置速查

[返回首页](../README.md) · [样本清单](#样本报告与交付) · [离线镜像](#离线安装) · [Windows 模型](#windows-本地模型) · [IDE 和 DSH](#连接-ide-和-dsh) · [五档对照](#五档对照) · [资源与调试](#主机配置与调试)

以下示例使用 Linux shell，除非另有说明，都在仓库根目录执行。Windows 初读客户端请看[源码用法](windows-offline-cli.md)和[便携版](windows-offline-bundle.md)。

## 准备示例文件

尚未创建 `samples/hello.txt` 时运行。`set -C` 防止覆盖已有的普通文件。首页使用 `warmup.bin` 演示工具调用，这里的清单与离线镜像示例改用一份小文本。

~~~sh
mkdir -p samples ctf-solutions
(set -C; printf 'hello from agent-docker-tools\n' > samples/hello.txt)
python3 scripts/sample_info.py samples/hello.txt
~~~

只需文件名、大小和 SHA-256 时，以上命令只依赖 Python 3。下面的 MIME 识别和 Markdown 格式还需要系统命令 `file`。

## 样本报告与交付

以下命令在宿主机运行，省略 `--output` 时结果写到标准输出。`--output` 可替换已有报告，请为需要保留的结果选用新文件名。

### 生成单文件报告

~~~sh
python3 scripts/sample_info.py --identify --output ctf-solutions/hello.json samples/hello.txt
python3 scripts/sample_info.py --format markdown --output ctf-solutions/hello.md samples/hello.txt
~~~

`--identify` 和 Markdown 报告会调用系统的 `file` 识别 MIME 类型，并记录可识别的 ELF 架构。脚本只读取样本字节。未知类型通常显示为 `application/octet-stream`，Markdown 中未知架构显示为 `Unknown`。

需要 ELF 的位数、字节序或原始机器编号时，可加 `--elf-details`，也可和 `--batch` 一起用。JSON 报告中的细节写在 `elf` 字段里，可以单独使用这项功能，无需安装 `file`。

<details>
<summary>核对示例文本的 SHA-256</summary>

单文件报告支持用 `--expect-sha256` 核对已有的 SHA-256。下例校验本页开头创建的文本文件。校验其他文件时请使用对应的已知摘要。匹配时退出码为 0，摘要不匹配时仍输出实测报告，并在标准错误中给出差异，退出码为 1。使用当前源码构建的离线镜像也支持摘要核对和筛选选项。

~~~sh
python3 scripts/sample_info.py --expect-sha256 f0e4a637f12c6ebd053ec6630409bab54f5409e1a634905c1efe3645aab9f808 samples/hello.txt
~~~

</details>

### 批量筛选与去重

用 `--batch` 检查一个目录，默认只列出顶层文件，按文件名排序输出 JSON Lines 清单。遇到无法读取的条目时，清单保留该条目的 `error` 和其他文件的报告，命令返回 1。通过 `--output` 写文件时，输出位置应在样本目录外。

~~~sh
python3 scripts/sample_info.py --batch --identify --output ctf-solutions/samples.jsonl samples
~~~

加上 `--recursive` 可同时检查子目录。清单按相对路径排序，Windows 和 Linux 均使用 `/` 分隔目录。例如，`left/item.txt` 和 `right/item.txt` 是两个独立条目。遍历时跳过符号链接和 Windows 目录联接点，空目录不产生记录。无法列出某个子目录时，错误记录会标明该目录的相对路径。

加上 `--unique` 可按 SHA-256 合并重复文件。每组以排序后的第一个成功读取的文件为代表，其他文件名列在 `duplicates` 中。递归检查会跨目录去重，`duplicates` 也使用相对路径。每个文件仍会计算哈希。与 `--identify` 一起使用时，同一哈希复用已成功的 MIME 检测结果。读取失败的文件仍保留各自的错误记录。离线容器同样接受 `--batch --unique`。

批量检查时可以按文件名筛选。重复使用 `--include` 可匹配多个模式，`--exclude` 优先排除命中的文件。模式区分大小写，只匹配文件名本身。递归时 `--exclude 'draft-*'` 会排除 `notes/draft-a.txt`，但仍会检查 `draft-notes/a.txt`。用引号包住模式，避免 shell 提前展开。筛选发生在读取文件和按哈希去重之前，未匹配到文件时输出空清单。

~~~sh
python3 scripts/sample_info.py --batch --include '*.json' --include '*.txt' --exclude 'draft-*' samples
~~~

<details>
<summary>查看 PowerShell 筛选与去重示例</summary>

按文件名筛选样本，再按 SHA-256 合并内容相同的文件。重复文件名列在 `duplicates` 中。

![批量清单筛选文本样本、排除草稿，并将同内容文件列入 duplicates](screenshots/batch-filter.png)

</details>

### 比较两次样本清单

先记录当前目录，再在更新样本后记录第二份清单。两次应使用相同的遍历范围和筛选条件。比较时只需两份清单，普通清单和 `--unique` 去重清单可以混用。

~~~sh
python3 scripts/sample_info.py --batch --output ctf-solutions/before.jsonl samples
# 样本更新后再运行以下两行
python3 scripts/sample_info.py --batch --output ctf-solutions/after.jsonl samples
python3 scripts/compare_manifests.py ctf-solutions/before.jsonl ctf-solutions/after.jsonl --output ctf-solutions/changes.json
~~~

JSON 中的 `added` 和 `removed` 列出文件名，`changed` 列出同名文件变更前后的摘要。默认把改名列为一次移除和一次新增。比较成功返回 0，加上 `--check` 后有差异返回 1。清单含错误记录、文件名重复或输入无效时返回 2，并保留原有输出文件。

若需要找出内容相同的改名候选，追加 `--detect-renames`。例如，`a.txt` 和 `b.txt` 内容相同，将 `a.txt` 改为 `z.txt` 后，即使两次都用 `--unique`，比较时也会先匹配仍在原位的 `b.txt`。

~~~sh
python3 scripts/compare_manifests.py ctf-solutions/before.jsonl ctf-solutions/after.jsonl --detect-renames
~~~

此时 JSON 多出按旧文件名排序的 `renamed` 数组。每项包含旧名 `from`、新名 `to` 和共同的 `sha256`。上例只列出 `a.txt` 到 `z.txt`，这两个名字不再计入 `removed` 和 `added`。即使只有改名，`--check` 也会返回 1。

同一摘要必须在移除和新增的文件中各出现一次。若有多个候选，所有相关文件仍分列在移除和新增列表中。同名文件改了内容仍归入 `changed`。两份清单只能证明内容相同，无法区分改名和删除后重新复制。

<details>
<summary>查看 PowerShell 清单比较示例</summary>

比较两份 JSON Lines 清单，列出新增、移除和内容变化的文件。内容变化会显示前后两个摘要。

![样本清单比较结果，显示新增 notes.txt、移除 hello-copy.txt 以及 hello.txt 的摘要变化](screenshots/manifest-comparison.png)

</details>

### 离线复核文件变更

要把变更交给另一位同事复核，可用 `--format html` 生成单个网页。接收方只需用浏览器打开文件，无需安装 Python、启动服务或取得原始样本。

~~~sh
python3 scripts/compare_manifests.py ctf-solutions/before.jsonl ctf-solutions/after.jsonl --detect-renames --format html --output ctf-solutions/review.html
~~~

按变更类型筛选，或输入文件路径、SHA-256 的一部分进行搜索。展开内容变更行可核对前后两个完整摘要。改名候选的旧路径和新路径都可以搜索。

勾选已核对的条目后，选择「保存复核副本」。下载的 HTML 包含全部差异和勾选进度，即使保存时选择了「仅看待复核」，也不会丢掉已复核的条目。下次打开下载的副本即可继续。直接关闭页面会丢失尚未保存的勾选。

报告包含两份清单的文件名、文件总数，以及有差异的文件路径和摘要。分享前请核对这些信息。禁用 JavaScript 时仍可展开摘要，筛选与保存进度需要启用脚本。省略 `--format` 时仍输出 JSON，`--check` 的退出码保持不变。

<details>
<summary>查看复核示例</summary>

![复核报告列出七项变更，其中两项已勾选，第一项展开显示前后两个摘要](screenshots/manifest-review.png)

</details>

### 离线交付和还原样本

发送方把目录中的常规文件、子目录和空目录打成 ZIP，并记录命令输出的一行 SHA-256。通过可信渠道将摘要交给接收方。打包期间应暂停对源目录的写入。

~~~sh
python3 scripts/sample_bundle.py pack samples samples.zip
~~~

同一目录树的名称、结构和文件内容未变时，在 Windows 和 Linux 重新打包会得到相同的 ZIP 和 SHA-256。每层目录按名称的 Unicode 码位排序，ZIP 条目使用固定的元数据。旧版生成的包可能有不同的摘要，校验已有包时请继续使用交付时记录的摘要。

接收方在 shell 中用 `export EXPECTED_SHA256=收到的64位十六进制摘要` 设置可信摘要。在没有原始目录和 Docker 的机器上即可校验包或还原。还原命令自带校验，目标目录必须尚不存在。

~~~sh
python3 scripts/sample_bundle.py verify samples.zip --sha256 "$EXPECTED_SHA256"
python3 scripts/sample_bundle.py restore samples.zip restored-samples --sha256 "$EXPECTED_SHA256"
~~~

还原保留文件名、目录结构和文件字节。脚本使用无压缩 ZIP，只接收此打包方式支持的条目。权限、时间戳和可执行位不随包迁移。链接、设备文件以及 Windows 和 Linux 之间存在歧义的文件名都会导致命令失败。校验失败或条目损坏时不会发布还原目录。打包时最多需同时存放两份包，还原时需容纳包副本和还原文件。

要核对还原前后的文件路径和内容，发送方在打包前用第一条命令生成 `before.jsonl` 并交给接收方。接收方还原样本后再生成 `after.jsonl` 并比较两份清单。两端的根目录名可以不同。

~~~sh
python3 scripts/sample_info.py --batch --recursive --output before.jsonl samples
python3 scripts/sample_info.py --batch --recursive --output after.jsonl restored-samples
python3 scripts/compare_manifests.py before.jsonl after.jsonl --check --detect-renames
~~~

<details>
<summary>查看 PowerShell 打包与还原示例</summary>

将样本目录打成 ZIP，用发送方提供的 SHA-256 校验后，还原文件和子目录。

![打包并核验 ZIP 的 SHA-256，随后列出已还原的文件和子目录中的样本](screenshots/bundle-restore.png)

</details>

### 查看文件时间线

只比较第一份和最后一份清单，可能漏掉中途修改又还原的文件，也看不到只在中间某一版出现的临时文件。把每次用 `--batch` 保存的清单按时间顺序传给 `manifest_history.py`，即可查看这些变化。至少需要两份清单，顺序由命令行参数决定。每次采集应覆盖相同的范围，普通清单与 `--unique` 清单可以混用。

~~~sh
python3 scripts/manifest_history.py v1.jsonl v2.jsonl v3.jsonl --format html --output timeline.html
~~~

用浏览器离线打开 `timeline.html`。每列对应一份清单，每行对应一个路径。字母按该路径下文件内容首次出现的顺序分配，同一行的相同字母代表相同的 SHA-256。展开路径可核对完整摘要。不同路径的字母相互独立，横线表示该次清单没有这个路径。

| 三次记录 | 分类 | 含义 |
| --- | --- | --- |
| A → B → A 或 A → – → A | 恢复原样 | 内容改过或文件缺席过，最后与起点一致 |
| – → A → – | 临时出现 | 仅在中间的清单出现 |
| – → A → B | 新增 | 开始时没有，结束时存在 |
| A → B → – | 移除 | 开始时存在，结束时没有 |
| A → B → C | 内容变更 | 首尾都有文件，摘要不同 |

时间线只跟踪各路径在采集时的状态。两次采集之间发生又撤销的操作无法从清单推断。需要判断改名候选时，可对相邻两份清单使用 [`--detect-renames`](#比较两次样本清单)。

~~~sh
python3 scripts/manifest_history.py v1.jsonl v2.jsonl v3.jsonl --check --output history.json
~~~

默认 JSON 的 `snapshots` 按顺序记录清单文件名和文件数。`unchanged` 是全程未变的路径数。`files` 按路径排序，只列有变化的路径。每项的 `kind` 为 `restored`、`transient`、`added`、`removed` 或 `changed`，顺序对应上表。`states` 逐列记录 SHA-256，缺席时为 `null`。

报告生成成功返回 0。加上 `--check` 后，只要任何相邻两次清单有差异，就会先写出报告再返回 1，即使首尾一致。输入无效或读写失败返回 2，原有输出文件保持不变。

<details>
<summary>查看六份清单的时间线示例</summary>

![六份清单中有八个路径发生变化，其中四个路径在首尾对比时看不出变化](screenshots/manifest-history.png)

</details>

## 离线安装

### 在断网主机导入 v0.4.0 报告镜像

这份 Linux amd64 镜像用于生成样本报告，内含 Python、`file` 和报告程序。需要 Ghidra 和 MCP 的主机可按[核心镜像传输说明](core-release.md#下载源和代理)导入完整核心镜像。

在联网机器上从 [v0.4.0 发布页](https://github.com/doudou0308/agent-docker-tools/releases/tag/v0.4.0) 下载下方归档及同名 `.sha256` 文件。把两者复制到断网机器的同一目录，在该目录校验并导入。

~~~sh
archive=agent-docker-tools-offline-v0.4.0-linux-amd64.tar.gz
sha256sum -c "$archive.sha256" && docker image load -i "$archive"
~~~

导入后，按[断网主机运行示例](core-release.md#在断网机器导入离线镜像)挂载样本目录，生成批量清单。

### 从源码构建报告镜像

首次构建需要访问基础镜像和 Debian 包源。运行时使用 `network_mode: none`，样本和脚本只读。下例使用本页开头的 `hello.txt`，以 Linux 宿主机用户身份写入报告，命令结束后自动移除容器。

~~~sh
docker compose -f docker/compose/offline.yml build offline
docker compose -f docker/compose/offline.yml run --rm -T --user "$(id -u):$(id -g)" offline \
  --identify --output /reports/hello.json /samples/hello.txt
cat ctf-solutions/hello.json
~~~

## Windows 本地模型

**首次准备**　[模型轻量包](https://github.com/doudou0308/agent-docker-tools/releases/tag/qwen4-windows-v1.0.0)和[分析客户端](windows-offline-cli.md)分开提供。按[部署说明](../windows-qwen4/README.md)校验轻量包，在模型目录联网运行一次 `.\model.cmd prepare`。下载约 34 GB，转换时建议预留 85 GB。已有完整模型目录可跳过这一步。

**启动模型**　在模型目录打开 PowerShell，运行 `.\model.cmd verify`，校验通过后运行 `.\model.cmd start` 并保留窗口。另开窗口进入同一目录运行 `.\model.cmd check`，看到 `qwen4-35b-a3b-ud-iq4_xs READY` 后启动客户端。

> 赛前如需验证结构化输出和工具调用，可在当前源码仓库根目录运行 `python windows-qwen4/model.py check-capabilities`。`qwen4-windows-v1.0.0` 标签中的启动脚本只提供基础自检 `check`。

**生成第一份报告**　以下两种入口任选其一。

- **源码版**　在仓库根目录运行 `python scripts/offline_ui.py`。粘贴题面，按需载入目录、勾选最多 8 个附件，点击“开始分析”再“下载 Markdown”。用完点击“退出”。也可用[源码 CLI](windows-offline-cli.md#从源码启动)传入题面、附件和补充线索。
- **便携版**　在客户端目录运行 `.\verify.cmd`，通过后双击 `open-ui.cmd`，或在该目录用 PowerShell 运行随包样例。输出文件名必须尚未使用。

```powershell
.\analyze.cmd --problem .\examples\problem.txt --sample .\examples\transfer.log --output .\first.md
```

**怎么核对报告？** 打开 `first.md`，先看“已观察到的证据”里的 `A1 transfer.log`。

```text
12:05 notes.txt expected=71ab observed=29ff
```

这行日志能确认两个前缀不同。实际提交的附件是 `transfer.log`，原始 `notes.txt` 仍然缺失，差异原因有待核实。再看其余三节，检查题意判断、推断与缺失信息、人工检查建议能否对应到题面或附件。

[本机复测记录](evidence/windows-client-integration-2026-12-19.md)覆盖真实模型和便携包解压。物理断网冷启动和新机安装还需在目标机器上[另行验证](windows-offline-cli.md#复测)。

## 连接 IDE 和 DSH

### 接入 DSH

把下面整段发给能执行终端命令、编辑 DSH 配置的 Agent。Docker 可以在本机，也可以在通过 SSH 连接的 Linux 虚拟机里。

```text
请帮我把 https://github.com/doudou0308/agent-docker-tools 接入 DSH，直接完成配置并验证。
1. 找到我的 DSH 配置和 Docker 主机。优先使用已有的仓库副本，缺少时再克隆。如果需要我提供虚拟机地址或 SSH 别名，先问我。
2. 在 Docker 主机的仓库根目录按 README 的“启动核心容器”一节启动核心服务，等健康检查通过。
3. 参考 agent-work/dsh-registration.yml，把 adt-toolbox 条目合并到 DSH 当前使用的 cordis.patch.yml，保留已有配置，避免重复注册。
   如果 DSH 和 Docker 分属两台机器，按 agent-work/README.md 的 SSH 示例配置。让 DSH 加载配置。如果需要我手动重开会话，请告诉我。
4. 在 Docker 主机的 samples/ 下新建一个未占用文件名的 ASCII 文本。通过 DSH 调用 adt_list_tools，再用 adt_run_tool 的 file_type 检查这个文件。
   请把实际识别结果、退出码和以后放题目附件的目录发给我。如果哪一步没通，告诉我卡在哪一步。
```

**怎样确认连通？** Agent 应能列出 12 个核心工具 ID，并从测试文件得到 `ASCII text` 和 `exit_code: 0`。

**怎样分析自己的附件？** 把附件放进 Agent 返回的 `samples/` 目录。假设文件名为 `challenge.bin`，可以这样提问。

> 请用 adt-toolbox 看一下 `challenge.bin` 是什么文件，算出 SHA-256。如果是 ELF，再告诉我它的架构和字节序，并指出你依据的输出。

[DSH 子 Agent 静态附件复测](dsh-static-benchmark.md)记录了 Windows + Kali 组合中，缩小工具范围前后的首轮输入量、延迟和工具核对结果。

### 直接调用容器工具

从 [DSH 注册示例](../agent-work/dsh-registration.yml) 加载 `adt-toolbox`。Agent 调用 `adt_list_tools` 查用途，再用 `adt_run_tool` 指定工具 ID 和样本相对路径，直接取得原生命令输出。例如，`{"tool_id":"elf_header","sample":"demo.elf"}` 会调用容器里的 `readelf`。工具索引、返回字段及 Windows 连接 Kali 的配置见 [Agent 工作区说明](../agent-work/README.md#按用途调用容器工具)。

`adt_run_tool` 的结构化结果包含合并后的标准输出和错误输出（`output`）、退出码（`exit_code`）、超时（`timed_out`）和截断状态（`truncated`）。单次调用限时 15 秒，输出预览最多 32 KiB。样本路径以 Docker 宿主机的 `samples/` 为起点。

### GhidraMCP（SSE）

工具箱里的 `ghidra_port` 检查容器内 TCP 8766 是否在监听。要确认 MCP 可以完成握手，查看 `docker compose ps` 的健康状态。要检查反编译能力，执行本文的 [ELF 自检](#验证分析能力)。

把 [工作区 MCP 配置](../agent-work/.mcp.json) 加载到支持 MCP 的 IDE。GhidraMCP 连接指向 Docker 宿主机的 `http://127.0.0.1:8766/sse`。容器内的 Ghidra REST 使用 `127.0.0.1:8089`。Chrome DevTools 连接由 IDE 在宿主机通过 `npx` 启动，使用独立的无头浏览器会话。

如果 Docker 在另一台机器或虚拟机上运行，把 `user@docker-host` 换成实际的 SSH 登录地址，在 IDE 所在机器打开本地转发，并在使用 MCP 时保持该会话。

~~~sh
ssh -N -L 127.0.0.1:8766:127.0.0.1:8766 user@docker-host
~~~

使用 IDE 时，可以同时打开 [工作区说明](../agent-work/README.md) 和独立维护的 [ctf-wiki](https://github.com/doudou0308/ctf-wiki)。

### 样本报告 MCP（stdio）

在运行 DSH 或其他 MCP 客户端的机器上，使用 Python 3.10 或更新版本创建虚拟环境并安装 `mcp==1.28.1`。将虚拟环境 Python 的绝对路径设为启动命令，将 `scripts/report_mcp.py` 的绝对路径设为第一个参数。DSH 用户可将示例条目加入 `cordis.patch.yml` 的 `insert` 列表，并替换示例中的两个路径。[DSH 注册示例](../agent-work/dsh-registration.yml)

| 工具 | 返回内容 |
| --- | --- |
| `adt_identify` | `samples/` 中指定文件的大小和 SHA-256。设置 `identify=true` 时，使用本机 `file` 添加 MIME 类型，并报告可识别的 ELF 架构。 |
| `adt_list_reports` | 按名称列出报告目录顶层的可见文本报告，每页最多 100 项。 |
| `adt_get` | 读取 `ctf-solutions/` 中指定文本报告，每次最多 32 KiB。传入 `offset_bytes=0` 开始分页。 |
| `adt_status` | MCP 所在机器上的 Docker 容器状态及健康摘要。本机 Docker 不可用时返回结构化错误。 |
| `adt_capabilities` | 报告预览上限，以及本机是否安装了 Docker CLI 和 `file`。 |

如果报告按案件存放，可以用 `adt_list_reports(directory="case-a")` 查看该目录的文件，并把返回的 `case-a/result.md` 直接传给 `adt_get`。如果需要翻页，同时传入当前的 `directory` 和上一页最后一个路径 `after`。

如果 DSH 跑在 Windows、Docker 跑在 Kali 虚拟机上，SSH 隧道用于 GhidraMCP 的 SSE 连接。运行在 Windows 的 `adt-reports` 读取 Windows 上的样本与报告，通过 SSH 启动的 `adt-toolbox` 读取 Kali 上的样本。容器状态应在 Kali 上查询。目录覆盖和 JSONL 审计参数见[核心版说明](core-release.md#通过-stdio-调用样本报告)。

### 带宿主审计的禁网静态检查

在本地 Docker 所在的机器上，准备项目核心镜像 `agent-docker-tools:local`。扩展的图片、归档签名和 ELF 加固检查使用 `adt-ctf:local`。选择未挂载给容器的审计文件位置，确保其上级目录已存在。以下示例将审计文件放在仓库根目录。

```sh
python3 scripts/report_mcp.py --audit-log ./tool-audit.jsonl --run-static file_type warmup.bin
python3 scripts/report_mcp.py --audit-log ./tool-audit.jsonl --static-tools
```

第二条命令可用作 stdio 启动配置，随后调用 `adt_run_static`，参数为 `{"request":{"tool_id":"file_type","sample":"warmup.bin"}}`。请求只接收工具 ID 和一条样本相对路径。网关拒绝额外字段、目录穿越、符号链接和非普通文件，校验失败时不启动容器。

每次通过网关的检查使用本地 Docker 套接字和一次性容器，启用 `--network=none`、只读根和只读样本挂载。`zsteg_check` 的临时文件使用专用的 16 MiB 内存目录，目录禁止执行，随容器移除。镜像必须事先准备。Linux 接口使用 `/var/run/docker.sock`，Windows 接口使用 Docker Engine 的标准命名管道。直接运行 `adt-tools` 或 `ctf-tools` 时，容器网络由部署配置决定。

宿主 JSONL 以追加方式写入。拒绝事件保存规则编号，允许事件在子进程启动前写入，完成事件保存耗时、退出状态和截断标记。有输出预览时，`captured_output_sha256` 对应返回的 UTF-8 预览。日志字段不含路径、参数值或预览内容。CLI 返回 `2` 表示策略拒绝，`1` 表示运行失败或输出不完整。

## 五档对照

首次使用建议选 `core`。需要检查固件、图片或 Android 字节码时，再看 [CTF 默认分析档](ctf-profile.md#启用默认分析档)。后三行分别是基于 `default` 单独增加一层的测量值。

| 档位 | 工具 ID 数 | Kali VM 解压体积（字节） | CI 压缩体积（字节） |
| --- | ---: | ---: | ---: |
| core | 12 | 1,566,875,237 | 878,044,948 |
| default | 18 | 3,955,128,755 | 1,664,050,758 |
| r2 | 18 | 3,999,966,797 | 1,676,700,893 |
| offensive | 32 | 4,953,589,120 | 2,046,143,264 |
| dev | 18 | 4,791,739,097 | 1,910,217,288 |

工具 ID 数合计核心索引和 CTF 索引，纯 CLI 工具不计入。`adt-tools list` 始终只列核心索引。比较体积请使用同一列。[层数与测量来源](ctf-profile.md#v4-五档体积) · [工具与版本](ctf-tools-inventory.md)

核心服务默认只加入内部网络。安装内容由构建参数决定，改变运行时的环境变量不会向已有镜像安装工具。选装层与网络设置相互独立，默认保持 `ADT_CTF_NET=off`。配置见 [Compose 覆盖文件](../compose.ctf.yml) 与 [CTF Profile](ctf-profile.md)。

<details>
<summary>查看 12 个核心工具 ID 和底层命令</summary>

| 需求 | 工具 ID | 容器命令 |
| --- | --- | --- |
| 文件格式、SHA-256 | `file_type`、`sha256` | `file`、`sha256sum` |
| 前 256 字节、可打印字符串及偏移 | `hex_header`、`strings` | `xxd`、`strings` |
| ELF 架构、节布局、构建标识 | `elf_header`、`elf_sections`、`elf_notes` | `readelf` |
| ELF 装载段、声明的共享库 | `elf_segments`、`elf_dynamic` | `readelf` |
| 归档成员、JSON 顶层结构 | `archive_list`、`json_shape` | `bsdtar`、`jq` |
| 容器自身的 GhidraMCP 端口是否在监听 | `ghidra_port` | `nmap` 检查 `127.0.0.1:8766` |

</details>

## 主机配置与调试

### 小内存主机

约 2 GiB 内存的 Linux 主机可以将以下配置加入 `.env`，从小样本开始。可在联网的 Linux amd64 机器上提前构建镜像，再导入目标主机。

~~~dotenv
ADT_GHIDRA_MEM=768m
ADT_MEM_LIMIT=1500m
~~~

分析较大样本时，可从 4 GiB 主机、`ADT_GHIDRA_MEM=2g` 和 `ADT_MEM_LIMIT=3g` 开始调优。容器内存上限还需给 JVM 非堆内存和 MCP 进程留出空间。

### 配置下载源、代理和资源上限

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

`--wait-timeout` 还要给转发服务留出启动时间。例如使用 [.env.example](../.env.example) 中的 `ADT_READY_TIMEOUT=420` 时，可将 `--wait-timeout` 调至 `480`。

GitHub 直连受限时，可以使用能提供对应原始发行文件的可信内部镜像或转发服务。默认使用官方 URL，构建始终核对 Dockerfile 固定的 SHA-256。镜像配置与整镜像传输步骤见[核心版下载说明](core-release.md#下载源和代理)。

### 以非 root 用户运行

在 Linux 上，先创建 `ctf-solutions/` 并让当前用户可写。使用当前非零 UID 和 GID，使新报告归当前用户所有。样本和脚本还需要允许该用户读取。

~~~sh
mkdir -p ctf-solutions
export ADT_UID="$(id -u)" ADT_GID="$(id -g)"
export COMPOSE_FILE=docker-compose.yml:docker/compose/hardened.yml
docker compose up --build --wait --wait-timeout 240
docker compose exec -T agent file /root/challenges/hello.txt
~~~

启用后，`exec` 默认以指定用户执行，工作目录仍是 `/root`。只读根文件系统只允许持久写入 `/root/ctf-solutions`，临时文件和会话数据写入容器停止时清空的 `/tmp`。需要带入样本时直接放到宿主机 `samples/`。需要写入临时文件时用 `docker compose exec -T agent sh -c 'cat > /tmp/input.bin' < input.bin`，使文件归容器运行用户所有。`rexec.py cp_to` 的 `/root` 默认目标在此模式下只读。需要原有 root 写入行为或 `SYS_PTRACE` 时，取消 `COMPOSE_FILE` 并用对应配置重新创建容器。

### 附加调试器与调用宿主机脚本

需要将调试器附加到核心容器进程时，单独加载调试覆盖文件以增加 `SYS_PTRACE`。

~~~sh
docker compose -f docker-compose.yml -f docker/compose/debug.yml up --wait --wait-timeout 240
~~~

宿主机上导入 `scripts.rexec` 后，`sh(command)` 返回合并后的文本。用 `run(command)` 可分别读取 `stdout`、`stderr` 和 `returncode`。每个输出流预览最多保留 32 KiB 的输入字节。超出时 `truncated` 为 `True`，`output_files` 提供宿主机临时日志路径，CLI 也会打印路径。用完日志后可删除对应文件。

执行超时由容器内计时，对普通命令及其后台子进程所在的进程组发送 TERM，再对剩余进程发送 KILL。主动创建独立会话的进程超出这项回收保证。超时时 `run()` 抛出 `subprocess.TimeoutExpired`，CLI 返回 124。

通过命令行调用 `cp_to` 或 `cp_from` 时，复制失败会向标准错误输出原因并返回非零退出码。Python 接口继续返回文本。

`rexec.py` 支持在宿主机导出 `ADT_CONTAINER`、`ADT_WORK_DIR` 和 `ADT_TIMEOUT`。默认容器名为 `agent-docker-tools`，工作目录和 `cp_to` 的默认目标均为 `/root`。执行超时默认 300 秒，复制默认 30 秒。设置 `ADT_TIMEOUT` 会同时覆盖两者，Python 的 `run(..., timeout=...)` 可按次指定。

### 验证分析能力

核心镜像构建完成后，可以用一次性容器执行自检。它生成一个最小 x86-64 ELF，用 Ghidra 导入、打开并分析，然后验证 `main` 的反编译结果返回 `42`。约 2 GiB 内存的主机可先执行 `docker compose stop`，为自检的 JVM 腾出内存。

~~~sh
docker compose run --rm --no-deps -T --entrypoint python3 agent /root/scripts/analysis_smoke.py
~~~

成功时脚本打印 `Ghidra analysis smoke test passed.`。

### 打包核心版源码

从仓库根目录运行 `python3 scripts/package_core.py dist/agent-docker-tools-core.zip`，生成核心版源码 ZIP 和校验值。解压后可在包内使用 `docker compose`。归档中的 `compose.yml` 与 `docker-compose.yml` 内容一致，用于兼容旧命令。若 Compose 提示找到两份配置，可用 `-f docker-compose.yml` 明确选择。

校验下载的源码包时，把 `CORE_ZIP` 设为实际 ZIP 路径，把 `EXPECTED_SHA256` 设为同批发布的校验值，在仓库根目录执行以下命令。校验失败时命令返回非零退出码。

~~~sh
python3 scripts/package_core.py "$CORE_ZIP" --verify "$EXPECTED_SHA256"
~~~
