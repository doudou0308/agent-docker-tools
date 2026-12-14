# CTF 工具清单

基线为 PR #66 合并后的 `master`（`3591ba1b`），构建目标为 Debian 13（trixie）amd64。2026-12-13 核对了 Kali VM 中的 `evidence/` 和发行方索引。表中的固定版本为已合并入档的定版构建值（Step 9，PR #65/#66）。备份实际安装版本另列，用于追溯来源。

## 分析档

| 工具 | 档位 | Debian 13 安装方式 | 固定版本 | 对应 MCP 入口名 | 超时类别 | 网络需求 | VHDX 证据 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| binwalk | 分析 | apt，trixie/main | `2.4.3+dfsg1-2+deb13u1` | `binwalk_scan`（候选，仅识别签名，提取走 CLI） | 同步 15 秒，预览 32 KiB | 离线 | dpkg `2.4.3+dfsg1-2` |
| foremost | 分析 | apt，trixie/main | `1.5.7-11+b2` | CLI | CLI，由调用方控制 | 离线 | dpkg `1.5.7-11+b2` |
| sleuthkit | 分析 | apt，trixie/main | `4.12.1+dfsg-3` | CLI | CLI，由调用方控制 | 离线 | dpkg `4.14.0+dfsg-0kali1` |
| steghide | 分析 | apt，trixie/main | `0.5.1-15` | CLI（提取写入指定输出目录） | CLI，由调用方控制 | 离线 | dpkg `0.5.1-15` |
| pngcheck | 分析 | apt，trixie/main | `3.0.3-3` | `pngcheck`（候选） | 同步 15 秒，预览 32 KiB | 离线 | dpkg `4.0.1-1` |
| qpdf | 分析 | apt，trixie/main | `12.2.0-1` | CLI | CLI，由调用方控制 | 离线 | dpkg `12.3.2-1+b1` |
| tshark | 分析 | apt，trixie/main | `4.4.19-0+deb13u1` | CLI（读取已有抓包） | CLI，由调用方控制 | 离线 | dpkg `4.6.6-1` |
| gdb-multiarch | 分析 | apt，trixie/main | `16.3-1` | CLI（交互调试） | CLI，由调用方控制 | 离线 | dpkg `17.2-1` |
| build-essential | 分析 | apt，trixie/main | `12.12` | — | 无运行入口 | 本地构建无需网络 | dpkg `12.12` |
| cmake | 分析 | apt，trixie/main | `3.31.6-2` | — | 无运行入口 | 本地构建无需网络 | dpkg `4.3.2-1` |
| ruby | 分析 | apt，trixie/main | `1:3.3+b1` | — | 无运行入口 | 本地运行无需网络 | dpkg `1:3.3+b1` |
| ruby-dev | 分析 | apt，trixie/main | `1:3.3+b1` | — | 无运行入口 | 本地构建无需网络 | dpkg `1:3.3+b1` |
| tmux | 分析 | apt，trixie/main | `3.5a-3` | CLI | CLI，由调用方控制 | 离线 | dpkg `3.6b-1` |
| hexedit | 分析 | apt，trixie/main | `1.6-2` | CLI | CLI，由调用方控制 | 离线 | dpkg `1.6-2` |
| unrar | 分析 | apt，trixie/non-free | `1:7.1.8-1` | CLI | CLI，由调用方控制 | 离线 | dpkg `1:7.2.6-1` |
| 7zip | 分析 | apt，trixie/main | `25.01+dfsg-1~deb13u2` | CLI | CLI，由调用方控制 | 离线 | dpkg `26.01+dfsg-2` |
| ffmpeg | 分析 | apt，trixie-security/main | `7:7.1.6-0+deb13u1` | CLI / rexec | rexec 默认 300 秒 | 离线 | dpkg `7:8.1.1-3` |
| imagemagick | 分析 | apt，trixie-security/main | `8:7.1.1.43+dfsg1-1+deb13u15` | CLI / rexec | rexec 默认 300 秒 | 离线 | dpkg `8:7.1.2.21+dfsg1-1+b1` |
| sox | 分析 | apt，trixie/main | `14.4.2+git20190427-5+b3` | CLI / rexec | rexec 默认 300 秒 | 离线 | dpkg `14.7.1.2+ds1-1` |
| volatility3 | 分析 | PyPI wheel，独立 Python venv | `2.28.0` | rexec（分析本地内存镜像） | rexec 默认 300 秒 | 离线，需预备匹配的本地符号表 | 快照 131 的 dist-info `2.28.0` |
| z3-solver | 分析 | PyPI wheel，独立 Python venv | `4.16.0.0` | CLI / Python API | CLI，由调用方控制 | 离线 | 快照 131 的 dist-info `4.16.0.0` |
| Scapy | 分析 | PyPI wheel，独立 Python venv | `2.7.0` | CLI / Python API（离线抓包解析） | CLI，由调用方控制 | 离线 | 快照 131 的 dist-info `2.7.0` |
| factordb-pycli | 分析 | PyPI 源码包，独立 Python venv | `1.3.0` | CLI（查询依赖外部服务） | CLI，由调用方控制 | 查询需外网，依赖 FactorDB 服务 | 快照 131 的 dist-info `1.3.0` |
| zsteg | 分析 | RubyGems，校验并安装 gem | `0.2.14` | `zsteg_check`（候选） | 同步 15 秒，预览 32 KiB | 离线 | 快照 52、123 的 gemspec `0.2.14` |
| JADX | 分析 | 官方跨平台 Release ZIP，复用核心镜像的 Java | `v1.5.7` | CLI / rexec（列类和反编译） | rexec 默认 300 秒 | 离线 | 快照 146 的 JAR 文件名为 `jadx-1.5.5-all.jar`，manifest 确认入口类 |
| ELF hardening 检查 | 分析 | 复用核心镜像的 readelf | 由核心镜像固定 | `checksec`（候选） | 同步 15 秒，预览 32 KiB | 离线 | 基线已有 ELF program header 和 dynamic 信息读取 |
| Python httpx | 传递依赖 | 由 pip 依赖解析和锁定 | `0.28.1`（备份版，作为解析比对值） | — | 沿用调用方 | 沿用调用方的网络权限 | 快照 55、126、131 的同名 CLI 启动脚本及 dist-info |

Debian 候选版本取自 [trixie](https://deb.debian.org/debian/dists/trixie/)、[trixie-updates](https://deb.debian.org/debian/dists/trixie-updates/) 和 [trixie-security](https://deb.debian.org/debian-security/dists/trixie-security/) 的 amd64 包索引。精确包名、版本和 SHA-256 记录在 VM 的 `evidence/analysis-package-sources.txt`。构建阶段需用同一组经过签名校验的索引锁定直接和传递依赖。`unrar` 需要额外启用 Debian 官方 `non-free` 组件，其许可在交付清单中单独核对。

### 上游资产校验值

| 工具 | 文件 | SHA-256 | 来源 |
| --- | --- | --- | --- |
| radare2（独立档候选） | `radare2_6.2.6_amd64.deb` | `0dddf90e217e38a6a658881b9ec7e217198487c75b7f82a332b3cbd30834636f` | [官方 6.2.6 Release](https://github.com/radareorg/radare2/releases/tag/6.2.6) |
| JADX | `jadx-1.5.7.zip` | `1755e4242ade71a077438723689f404079592ec7764a3a0572f98fef94ebcbf3` | [官方 v1.5.7 Release](https://github.com/skylot/jadx/releases/tag/v1.5.7) |
| zsteg | `zsteg-0.2.14.gem` | `761ee35a8512630606946187ed1a3150c6ab30dd5e32cefe48ebb2b874190f6f` | [RubyGems 0.2.14](https://rubygems.org/gems/zsteg/versions/0.2.14) |
| volatility3 | `volatility3-2.28.0-py3-none-any.whl` | `68ea2257d25d2ab6160bb29203ce9bf3e91a8a852a420cb819ebb4c4115eaa68` | [PyPI 2.28.0](https://pypi.org/project/volatility3/2.28.0/#files) |
| z3-solver | `z3_solver-4.16.0.0-py3-none-manylinux_2_27_x86_64.whl` | `afae2551f795670f0522cfce82132d129c408a2694adff71eb01ba0f2ece44f9` | [PyPI 4.16.0.0](https://pypi.org/project/z3-solver/4.16.0.0/#files) |
| Scapy | `scapy-2.7.0-py3-none-any.whl` | `eb22786da92be6fd8e5c694ae5595e4f5b9ac1f4364c9c45986844f3e3063561` | [PyPI 2.7.0](https://pypi.org/project/scapy/2.7.0/#files) |
| Python httpx | `httpx-0.28.1-py3-none-any.whl` | `d909fcccc110f8c7faf814ca82a9a4d816bc5a6dbfea25d6591d6985b8ba59ad` | [PyPI 0.28.1](https://pypi.org/project/httpx/0.28.1/#files) |
| factordb-pycli | `factordb-pycli-1.3.0.tar.gz` | `43cf2a672fc49c389f9dd9a7656890973aaa65f9bd2d87165ca4e7a996f7da6b` | [PyPI 1.3.0](https://pypi.org/pypi/factordb-pycli/1.3.0/json) |

Release 校验值取自 GitHub Releases 资产元数据。Python venv 与 gem 的传递依赖须在镜像实现阶段解析并锁定。候选同步工具 ID 供现有 `adt_run_tool` 分派使用，限时 15 秒，输出预览最多 32 KiB。交互、批量与耗时分析经 CLI 或 `scripts/rexec.py`，后者默认限时 300 秒。网络需求列描述容器运行时。构建期获取依赖按 Debian 和上游资产的固定来源处理。默认 Compose 使用内部隔离网络，软件安装开关与运行时网络权限分别审查。FactorDB 的外部查询在默认隔离配置下不可用。Volatility 的分析使用事先准备的本地符号表。[Volatility 3 符号表文档](https://volatility3.readthedocs.io/en/v2.28.0/volatility3.framework.symbols.windows.pdbutil.html)

`checksec` 复用核心镜像的 `readelf`，字段口径如下：

| 字段 | 判定 |
| --- | --- |
| `pie` | `readelf -hW` 的 Type 含 DYN，且 `-lW` 含 INTERP |
| `shared_object` | Type 为 DYN 但没有 INTERP（共享库），此时 `pie=false` |
| `nx` | `-lW` 中 GNU_STACK 行的 flags token（`-W` 下倒数第二列）不含 `E`；无 GNU_STACK 段记 false |
| `relro` | `-lW` 含 GNU_RELRO |
| `bind_now` | `-dW` 含 BIND_NOW，或 FLAGS_1 含 NOW |
| `relro_full` | `relro` 且 `bind_now` |
| `canary` | 符号表含 `__stack_chk_fail` |

`binwalk_scan` 只做签名扫描，提取另走 CLI。

## radare2 独立 opt-in

| 工具 | 档位 | Debian 13 安装方式 | 固定版本 | 对应 MCP 入口名 | 超时类别 | 网络需求 | VHDX 证据 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| radare2 | 独立 opt-in | 核验上游 amd64 deb 后用 apt 解析依赖 | `6.2.6`（受影响，待独立探针） | 仅 CLI，可信本地二进制 | CLI，由调用方控制 | 离线 | dpkg `6.0.4+dfsg-1` |

截至 2026-12-13，上游最新 Release 为 `6.2.6`。[CVE-2026-145173](https://security-tracker.debian.org/tracker/CVE-2026-145173) 影响 `6.1.6–6.2.6`。打开含不受信任的 `r2pipe://` 映射的 RPRJ 项目时，radare2 可能以当前进程的权限执行系统命令。Debian 安全跟踪器列出了上游源码修复，尚无包含该修复的上游 Release。[上游公告](https://github.com/radareorg/radare2/security/advisories/GHSA-cgg8-43mg-rp6h) · [上游最新 Release](https://github.com/radareorg/radare2/releases/latest)

默认分析档移除 radare2 和 `r2_info` 候选。独立构建开关 `ADT_CTF_R2` 的默认值为 `0`，显式设为 `1` 才选入。独立档仅面向可信本地二进制的交互式静态分析，排除 RPRJ 项目、外部映射和 URI 输入。处理不受信任样本时须使用经核实包含修复的发布版。

trixie 的包索引无候选包，沿用上游 amd64 deb 路线。Step 2 先用同一 Debian 13 核心镜像建立独立探针层，核验资产 SHA-256 和 apt 依赖可解性。探针失败就暂停 Step 2 并汇报，备选为采用经验证的固定上游 tag 进行源码构建，或暂缓入档。探针通过后才能继续叠加工具层。

## 分析候选（Step 1 补全）

五个分析候选都取上游稳定发行版，并以 wheel、sdist 或 gem 的 SHA-256 固定；安装进独立 venv 或独立 Ruby gem 目录，不改变核心镜像的 Python 基线；pwndbg 使用 Debian 13 的 gdb 与 python3。分析候选不参与核心 12 个工具 ID 的分派。

| 工具 | 档位 | Debian 13 安装方式 | 固定版本 | 资产 SHA-256 | MCP 映射 | 超时定案 | 网络接入 | VHDX 证据 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Pwntools | 分析候选 | PyPI wheel，独立 venv | `4.15.0` | `pwntools-4.15.0-py2.py3-none-any.whl` `f5508729b310ef1e959ad324306a0964cb6f2b04a34247484e446f0343eefc5c`；sdist `d99a917298c1ca7241b51bba9ad2212f2af441ef66488059b2426508e9a2a776` | 仅 rexec（pwn 脚本） | rexec 300 秒 | 离线，本地二进制 | 快照 131 的 dist-info `4.15.0`；上游最新 `4.15.1` 未采用，保持与证据同版 |
| ROPgadget | 分析（默认） | PyPI wheel（py3） | `7.7` | `ropgadget-7.7-py3-none-any.whl` `f54c3d5d0be20a1c2b70fc1e9455304a2f8d9c8e63b9f37a1bac13ab03e254a7`；sdist `8aa7db0ce48ae6b09707fecc40bdd88ee5f76afd64249885ef3c9feab5bd9cfb` | 后台 `ropgadget_scan`，统一查询入口 | 后台默认 900 秒 | 离线 | 快照 131 的 dist-info `7.7`；快照 139 的 uv 缓存 `7.6` 为旧副本 |
| Ropper | 分析（默认） | PyPI wheel（py3） | `1.13.13` | `ropper-1.13.13-py3-none-any.whl` `35b3dffa3490ddbb467cafb71f29d7fcb6620d946b7b401a54fa0614f63c0996`；sdist `56c0975c245ec6df8497e63ca60a5c1b7d56f514da214e0fd807ec3ea3293424` | 后台 `ropper_search`，统一查询入口 | 后台默认 900 秒 | 离线 | 快照 131 的 dist-info `1.13.13` |
| one_gadget | 分析候选 | RubyGems gem | `1.10.0` | `one_gadget-1.10.0.gem` `4bc784a6023f69c24b7b3d78ca2460bbaaea0d2cbb3f67f3c7615cc7f785107c` | 同步 `one_gadget` | 同步 15 秒，32 KiB | 离线 | 快照 142 的 gemspec `1.10.0`；上游最新 `2.1.1` 未采用，按本轮基准固定 |
| pwndbg | 分析候选 | GitHub Release 的 amd64 deb（`apt install ./pwndbg_2026.10.28_amd64.deb`） | `2026.10.28`（tag `cdbcd885cd801a7e10abcfcc6f763ab287cfd000`） | `pwndbg_2026.10.28_amd64.deb` `9606564b819777af7517c1e9f9ddd0f02257e5ebc99b13c39a1ebe740c361285`（177,829,482 字节） | 仅 CLI（gdb 交互） | CLI，由调用方控制 | 离线 | 快照 139 的 Git 工作树引用 `2f97f8c31a56aea6c9c08564138895aa72b69c13`；该 commit 早于官方 release，部署改用 release 资产。官方 deb 自带 GDB 18.1 与独立 Python 环境，入口为 `pwndbg` 命令；系统调试仍用核心镜像的 `gdb`/`gdb-multiarch` 16.3，两者并存、职责不同 |

## 进攻档（Step 1 补全，默认关闭）

进攻档默认 `ADT_CTF_OFFENSIVE=0`，仅当显式设为 `1` 才构建与安装。所有条目按发行版资产、gem 或固定 commit 锁定；git 类条目同时记录解包资产的 SHA-256。进攻类的网络权限与安装开关互相独立。

| 工具 | 档位 | Debian 13 安装方式 | 固定版本 | 资产 SHA-256 | MCP 映射 | 超时定案 | 网络接入 | VHDX 证据 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| NetExec | 进攻 | pipx 从 Git commit 安装（无 PyPI 发行） | `v1.5.1`（`c7dc286ba65daf10402cdc470e531b84e6d3d911`） | 定版源码 tarball `e6b19598554792dffb32ae9da888439e77d9af7824c3b2bd97f8182cd73b13c7` | 后台 `nxc_run`，统一查询入口 | 后台默认 900 秒 | opt-in：`ADT_CTF_NET=1` 且目标可达 | dpkg 只有 CrackMapExec `5.4.0-0kali7`，无 NetExec；以 NetExec 替代已归档的 CrackMapExec。构建时对源码 tarball 做 sha256 校验（`e6b19598…`，commit `c7dc286`）；`git init` + tag 仅为满足 dunamai 版本探测，不改源码；`certipy-ad` 由 git 依赖改为 PyPI `5.1.0` wheel（`0ff0d0b7…`，构建时 sha256 校验），`impacket` 改用 venv 内 `0.13.1`（删除其 git 依赖行） |
| impacket | 进攻 | PyPI wheel，独立 venv | `0.13.1` | `impacket-0.13.1-py3-none-any.whl` `3e5349c1209cdd3b90bff6f8b61c0d89aea0f3dbba6ad02ad254b9d3ef2301d0`；sdist `ed91c802b6beff6546afd2262942bc1a188b4671fb91ec751d46a1d66d28c2cf` | 仅 rexec（examples 脚本） | rexec 300 秒 | 本地协议编解码离线；远端功能需 opt-in | dpkg `python3-impacket` 与 `impacket-scripts` |
| pypykatz | 进攻 | PyPI wheel，独立 venv | `0.6.13` | `pypykatz-0.6.13-py3-none-any.whl` `c715fc22af49b893dc15e4e376ff167107ad602e1f91a5a2320c3aa7a7e41e3c`；sdist `f93d44fc393839c5daf2f061b29b81ffc576dd3391b175deb59a72956db94893` | 后台 `pypykatz_parse`，统一查询入口 | 后台默认 900 秒 | 本地转储离线；远端获取转储需 opt-in | dpkg `python3-pypykatz` 与对应 dist-info |
| lsassy | 进攻 | PyPI wheel，独立 venv | `3.1.16` | `lsassy-3.1.16-py3-none-any.whl` `e2672e193815db96ddb3078c6bda1c3e96d425a1072690bf8b8fc17b417c8c2e`；sdist `6948360f396c4c704643faadeff5fa5d18336ccc446806ad24e7937e531c57a3` | 后台 `lsassy_dump`，统一查询入口 | 后台默认 900 秒 | opt-in | dpkg `python3-lsassy` 与对应 dist-info |
| masky | 进攻 | PyPI wheel，独立 venv | `0.2.1` | `masky-0.2.1-py3-none-any.whl` `bcf545f5e2b762fc49df2f29aa934498bb5dd37ba0a28e0c1683acee2e5ef14b`；sdist `973615bebbd9455a1c2a81a6cec626a2032ec2209f242e3e69a6226e4b60b6fc` | 后台 `masky_run`，统一查询入口 | 后台默认 900 秒 | opt-in | dpkg `python3-masky` |
| aardwolf | 进攻 | PyPI manylinux wheel（cp311-abi3，x86_64） | `0.2.17` | `aardwolf-0.2.17-cp311-abi3-manylinux_2_28_x86_64.whl` `8a2fc66cb4c32ff5ede8f9a157e4b7f6f62ca34ca86a2b8443879ac963f34642`；sdist `42ee9e8d457e11b2bb8dc1400268c39c5898cc7b1fa9c3735a43ee2ee28505e0` | 后台 `aardwolf_run`，统一查询入口 | 后台默认 900 秒 | opt-in | dpkg `python3-aardwolf` |
| clairvoyance | 进攻 | PyPI wheel，独立 venv | `2.5.5` | `clairvoyance-2.5.5-py3-none-any.whl` `ddd05b15f7ad909de9711542c4f7be806fa9c42074165b2e8fb76d3877158b42`；sdist `5d47d60adf5f43c5d7e99234637b8fa56c45dcb4373081a79b2e093daf707aee` | 后台 `clairvoyance_run`，统一查询入口 | 后台默认 900 秒 | opt-in（GraphQL introspection 需目标可达） | 快照 131 的 dist-info |
| jwt_tool | 进攻 | 固定 tag 源码解包到 `/opt/tools/jwt_tool`，依赖走独立 venv | `v2.3.0`（`3bc7407cf2222d6a821dcc19c776e5a1b1cb9a9b`） | `jwt_tool.py` `8ca48c1b5b519a583d9eafec37e3933a3c5ffc05b171422bd8ce3b742fbc0e6c`；`requirements.txt` `9e29ae09d747c62e0f32feea77f80ba5b518e92a8cb711f7f1d78862d73f78bb` | 后台 `jwt_tool_run`，统一查询入口 | 后台默认 900 秒 | 本地解析离线；在线模式需 opt-in | 快照 133 的 `/opt/tools/jwt_tool` 工作树无 `.git`；`jwt_tool.py` 哈希与上游 `v2.3.0` 标签一致，据此归属版本 |
| chisel | 进攻 | GitHub Release 的 gz 解包到 `/usr/local/bin` | `v1.12.0`（`fe4f4fe7e6a849b4aa6d1b8ee47037e16033f42a`） | `chisel_1.12.0_linux_amd64.gz` `f3f180f1d93aa72cce4e6386f98cc06569a0146fbd65eb4423cf83e6434bcfe6` | 仅 CLI（长驻隧道进程） | CLI，由调用方控制 | opt-in（隧道需出站） | dpkg 与 `/usr/bin/chisel` |
| hashcat | 进攻 | apt，trixie/main | `6.2.6+ds2-1` | `hashcat_6.2.6+ds2-1_amd64.deb` `1a5a6a691cd6e42bbe2cb582589c05f3eba2f5dfd0a68f80d21e2431acaf14dc` | 后台 `hashcat_run`，统一查询入口 | 后台默认 900 秒 | 离线 | dpkg `7.1.2+ds1-4`（Kali 版更新，Debian 13 固定为 6.2.6）；apt 依赖 `pocl-opencl-icd`，会带入 CPU OpenCL 与 LLVM，镜像增量较大 |
| john | 进攻 | apt，trixie/main | `1.9.0-2`（core，不含 jumbo 补丁） | `john_1.9.0-2_amd64.deb` `dfc88bab0716087bc4a5c3263b3d0e8c470b9f9da8957ff872c3cbd8151412b8` | 后台 `john_run`，统一查询入口 | 后台默认 900 秒 | 离线 | dpkg 为 Kali 的 Jumbo 包，格式支持更多；Debian 13 固定版为 core |
| fcrackzip | 进攻 | apt，trixie/main | `1.0-12` | `fcrackzip_1.0-12_amd64.deb` `7bce62092c68d9dc9029c94849bc98bef623148500e97f0a5aafc0df094da528` | 后台 `fcrackzip_run`，统一查询入口 | 后台默认 900 秒 | 离线 | dpkg `1.0-12` |
| XSStrike | 进攻 | 固定 tag 源码解包到 `/opt/tools/XSStrike` | `3.1.6`（`65dd68ae9051ce7cecf3be23fbda6e329d8580af`） | 定版 tarball `df7445809d2bd484f532539b65e2d88737646c9fb56dab696cd86041a410cb81` | 后台 `xsstrike_run`，统一查询入口 | 后台默认 900 秒 | opt-in（在线模式需目标可达）；本地解析离线 | 快照 135 的 `/opt/tools/XSStrike` 工作目录 |
| Gopherus | 进攻 | 固定 commit 源码解包到 `/opt/tools/Gopherus` | `90a2fd5799342bbd493966ed95ed2489068ea568`（无 tag 与 release，HEAD 2022-07-11） | 定版 tarball `76736e556b3c6ab4d1e0b0db3dc92f9f0c512cfa567c3fc31bdd7203903f883d` | 仅 CLI（交互式） | CLI，由调用方控制 | 离线 | 快照 136 的 `/opt/tools/Gopherus` 工作目录 |
| tplmap | 进攻 | 固定 tag 源码解包到 `/opt/tools/tplmap` | `v0.5`（`93205469a736f6f6cc2af7b4caf571d30c249c17`） | 定版 tarball `7942738021b5b6255a2860a0251467ec2ad85de910f647645fd06cf069f27b01` | 后台 `tplmap_run`，统一查询入口 | 后台默认 900 秒 | opt-in | 快照 134 的 `/opt/tools/tplmap` 工作目录 |
| phpggc | 进攻 | 固定 commit 源码解包到 `/opt/tools/phpggc` | `f8aebde3a1abb88b02042fd12a71b4c61d6cfe2c`（master HEAD 2025-09-29，无 tag） | 定版 tarball `566d9f270585de42effc5e407070c0c815fefc30bb8842595e7367b37cc1eeba` | 仅 CLI | CLI，由调用方控制 | 离线 | 快照 137 的 `/opt/tools/phpggc` 工作目录 |
| ysoserial | 进攻 | GitHub Release 的 jar，放入 `/opt/tools` | `v0.0.6`（`51110f9b71dcf945336576400d2d0e2fbc3fc753`） | `ysoserial-all.jar` `2c9bddd6a1a4ec66c1078ea97dacb61eb66d1c41aec7b6d21e3c72214ce170f1`（59,525,376 字节） | 仅 CLI | CLI，由调用方控制 | 离线 | 快照 145 的 JAR，包内 Maven 元数据 `v0.0.6`，与本行 release 一致 |
| evil-winrm | 进攻 | RubyGems gem | `4.1`（`3.9` 为 VHDX 版本，gem `24dfb387a9bbccdac23baea7e58eb753bd1212b5da2fed97384ff47b9fe11048`） | `evil-winrm-4.1.gem` `0bfa3080129c664de4a70f01477742dddf7907ade5c502afae38269e28c4f991` | 仅 CLI（交互 shell） | CLI，由调用方控制 | opt-in | dpkg `3.9-0kali2` 与 RubyGems 集成目录 `3.9` gemspec；部署取更新稳定版 `4.1` |
| ProjectDiscovery httpx | 进攻 | GitHub Release 的 linux_amd64 zip | `v1.13.1`（`ac49362e697d1fee1da9f800d5506ff9b4ce159b`） | `httpx_1.13.1_linux_amd64.zip` `04c90929d8b20afec1ba859036beb86277cefa91e48adeff770137c9b37a9866` | 后台 `httpx_scan`，统一查询入口 | 后台默认 900 秒 | opt-in | 快照 147 的 ELF `3c7012a0acba4ea9bfa8947e2c4799f750aba0b0ae8ecc7bc090a1be26af2ce7`，Go 模块为 `(devel)`，与 release 资产不是同一构建 |
| ProjectDiscovery katana | 进攻 | GitHub Release 的 linux_amd64 zip | `v1.9.0`（`886ef331c50a312f4494e4835aa5acf3614986c4`） | `katana_1.9.0_linux_amd64.zip` `143281b738bfc745469447930529c085ac84122cf5c94ed25ed54542f1a8f59f` | 后台 `katana_scan`，统一查询入口 | 后台默认 900 秒 | opt-in | 快照 147 的 ELF `0827ac620fcf8c507062465c14b16435377e6d53d2c4dcebac3fbee1115bd61e`，Go 模块为 `(devel)`，与 release 资产不是同一构建 |

### 网络接入与开关

默认与核心保持一致：`compose.ctf.yml` 只加入内部隔离网络（`internal: true`），无默认网关与 DNS，容器不能到达宿主、局域网或互联网。任何出站需求都必须显式开启，安装开关与网络开关互相独立。

| 开关 | 默认 | 作用 |
| --- | --- | --- |
| `ADT_CTF_OFFENSIVE` | `0` | 是否安装进攻档 |
| `ADT_CTF_R2` | `0` | 是否安装 radare2 独立档 |
| `ADT_CTF_NET` | `off` | 四值枚举 `off`/`egress`/`target`/`both`。`egress` 追加出站 bridge，`target` 追加 external 靶场网络，`both` 同时追加；非法值（含旧语义的 `0`/`1`）在渲染前 fail-fast（`docker/ctf/ctf-compose.sh` 校验后退出码 2） |
| `ADT_CTF_EGRESS_SUBNET` | `172.31.77.0/24` | `adt-ctf-egress` 的固定网段（v3.1 冻结），与核心 `isolated`（`172.19.0.0/16`）、`default`（`172.20.0.0/16`）及 `bridge`（`172.17.0.0/16`）无重叠 |
| `ADT_CTF_TARGET_NET` | 未设置 | 外部靶场网络的名称，仅在显式指定时挂接 |

边界约定：

- `adt-ctf-egress` 为普通 bridge，仅提供出站路由，不发布端口、不做端口映射、不接入宿主 LAN。
- `adt-ctf-target` 声明为 `external: true`，只挂接运维事先创建的靶场网络；不自动挂接 `host` 网络，也不挂载 Docker socket。
- 不使用 `network_mode: host`、`cap_add: NET_ADMIN` 或 `privileged`。chisel 与 evil-winrm 只需要普通出站 socket。
- 运行时网络权限与安装开关分离：`ADT_CTF_OFFENSIVE=1` 不会自动打开网络，仍需把 `ADT_CTF_NET` 设为 `egress`/`target`/`both` 之一。
- 进攻档只在授权的 CTF 或靶场中使用。开启网络即由操作者声明目标边界与授权范围；本项目不附带目标清单、扫描列表或利用步骤。

可离线运行、默认隔离网络即可使用的条目：hashcat、john、fcrackzip、pypykatz（本地转储）、Gopherus、phpggc、ysoserial、jwt_tool（本地解析）、Pwntools、ROPgadget、Ropper、one_gadget、pwndbg。`ADT_CTF_NET` 非 `off` 时只对确实需要访问远端目标的条目生效（NetExec、lsassy、masky、aardwolf、clairvoyance、XSStrike 在线模式、tplmap、httpx、katana、chisel、evil-winrm）。

### MCP 映射与超时

- 同步入口：沿用核心的 15 秒硬超时与 32 KiB 预览上限。超时或截断均返回明确状态，不伪装成成功。新增同步入口共五个：`binwalk_scan`、`checksec`、`pngcheck`、`zsteg_check`、`one_gadget`。
- 后台入口：提交后立即返回 `job_id`（不超过 5 秒），执行上限由 `ADT_CTF_JOB_TIMEOUT` 控制，默认 900 秒（允许 60–3600）。输出写入容器内 `/tmp/adt-ctf-jobs/<job_id>/`，通过 `ctf_job_status`（不超过 5 秒，返回状态与尾部 8 KiB）和 `ctf_job_result`（分页读取，单次 32 KiB）查询。任务目录最多保留最近 5 个（清理后保留最近 5 个，含新提交的任务）；位于容器 `/tmp/adt-ctf-jobs`，容器重启即失。

`ctf_job_status` 字段：

| 字段 | 说明 |
| --- | --- |
| `status` | `running` 或 `finished` |
| `exit_code` | 任务退出码；超时为 124/137；跨进程遗留且未知时为 `null` |
| `finished_at` | 结束时间戳（epoch 秒），未知为 `null` |
| `timed_out` | 退出码 124/137（`timeout` 包装）时为 true |
| `legacy` | 进程已不在但退出码未知（容器重启前的遗留任务） |
| `tail` | 尾部 8 KiB 输出 |
| `age_s` / `timeout` | 已运行秒数与提交时设定的超时 |

#### 退出码语义

`ctf_job_status.exit_code` 保真记录工具的原生退出码，不做任何修饰；是否成功由调用方结合输出判断。

| 入口 | 无效输入时的退出码 | 说明 |
| --- | --- | --- |
| `ropgadget_scan` | 1 | ROPgadget 对无法解析的输入返回 1 |
| `one_gadget` | 1 | 无效 ELF 或无匹配时返回 1 |
| `ropper_search` | 0 | 上游 ropper（sashs/ropper）对无效输入仍返回 0；调用方必须结合输出判定成败 |

ropper 的原生交叉验证见 `evidence/ctf-step6-rerun/step6c-ropper-native-error.log`（`native_exit_code=0`，首行为上游报错提示）。


- 仅 rexec：沿用 `scripts/rexec.py` 默认 300 秒。
- 仅 CLI：`docker exec -it` 交互使用，超时由调用方控制。长驻进程（chisel、evil-winrm）与交互调试（pwndbg、Gopherus、phpggc、ysoserial）不注册为工具入口，避免伪造同步语义。
- 新增入口只在 CTF profile 注册，核心 12 个工具 ID 与 `adt_list_tools`/`adt_run_tool` 的分派逻辑不变。

资产校验值的完整清单同步写入 `docker/pins/ctf-asset-digests.tsv`，供构建阶段与 CI 逐项比对；VM 上的原件保留在 `evidence/`。

## Dev 档（早期清单）

> 下表保留早期仅列举阶段的记录。现行范围见 Step 9 全量入档。 [PR #65](https://github.com/doudou0308/agent-docker-tools/pull/65)

| 工具 | 档位 | Debian 13 安装方式 | 固定版本 | 对应 MCP 入口名 | 超时类别 | 网络需求 | VHDX 证据 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Node.js | dev | 仅列举 | — | — | — | 本档未规划 | 快照 198 的 `/usr/local/bin/node` |
| Yarn | dev | 仅列举 | — | — | — | 本档未规划 | 快照 199 的 `/opt/yarn-v1.22.22` |
| PostgreSQL | dev | 仅列举 | — | — | — | 本档未规划 | dpkg `postgresql 18+290`、`postgresql-18 18.4-1` |

## 未入档候选裁决（2026-12-13，历史记录）

> 本节保留当时的排除依据，已被 Step 9 全量入档取代（PR #65，master 40b2ca43）。 [PR #65](https://github.com/doudou0308/agent-docker-tools/pull/65)

- **bulk-extractor** · 排除本轮，列后续评估。trixie 候选包核对时 `packages.debian.org` 返回 403，核对未完成。已核对的发行版打包证据为 Kali non-free Git 快照 `2.1.1+git20260109.898db1-0kali3`，构建依赖包括 `libboost1.90-dev`、`libewf-dev`、`libexiv2-dev`、`libre2-dev` 和 `libsqlite3-dev`。同版上游 v2.1.1 仅提供源码资产。v2.2.0 有 Snap 和 Windows 二进制，但本轮尚未验证适用于 Debian 13 镜像的安装路径，因此未达到“发行版包或官方资产 + SHA-256 固定”的入档口径。[Kali 包版本记录](https://repo.kali.org/upstream-watch/report.html) · [v2.1.1 上游资产](https://github.com/simsong/bulk_extractor/releases/expanded_assets/v2.1.1) · [v2.2.0 上游资产](https://github.com/simsong/bulk_extractor/releases/expanded_assets/v2.2.0)
- **RsaCtfTool** · 排除本轮，列后续评估。PyPI 的 `rsactftool` 1.1（2020-11-08）要求 Python `>=3.8,<3.9`，与 Debian 13 的 Python 3.13 不兼容。Git 路线涉及 `libgmp3-dev` 和 `libmpc-dev`，SageMath 为可选依赖。部分分析功能依赖外部服务，与默认网络隔离不兼容。[PyPI 发布元数据](https://pypi.org/project/rsactftool/1.1/#history)

两项候选此前在本项目仅见于 VHDX dpkg 证据。本节补录排除裁决，后续评估以 issue 跟踪，创建 issue 待用户放行。

## 证据索引

- dpkg 状态来自快照 36、49、120、139。快照 3 的 `os-release` 标识 Kali Rolling。混有其他基础层的 VHDX 通过具体的快照路径归属证据。
- `evidence/binary-provenance.tsv` 记录两类 httpx 及 katana 的原始路径、大小、SHA-256 和静态来源。Go 模块字段 `(devel)` 只表示备份原件未标记发布版。
- `evidence/jadx.manifest`、`evidence/ysoserial.manifest` 和 `evidence/ysoserial.pom.properties` 由 Windows 从原 JAR 中提取。VM 只接收这些小文件，原 JAR 留在宿主机。
- `docker/pins/ctf-asset-digests.tsv` 汇总固定版本、资产 SHA-256 与来源 URL，现有 36 条数据记录，构建阶段与 CI 逐项比对；VM 原件位于 `evidence/ctf-asset-digests.tsv`。
- 快照 133 的 `/opt/tools/jwt_tool` 工作树不含 `.git`，镜像层已移除版本目录。`jwt_tool.py` 的 SHA-256 与上游 `v2.3.0` 标签文件一致，版本归属据此确定；比对记录见 `docs/evidence/jwt-tool-vhdx.md`（VM 原件在 `evidence/jwt-tool-vhdx.md`）。
- ProjectDiscovery 的 httpx 与 katana 在快照 147 中是 `(devel)` Go 构建，与 `v1.13.1`/`v1.9.0` release 资产不是同一构建，部署以 release 资产为准。

## Step 9 全量入档（2026-12-14）

> 本节最初为候选草案。草案状态已被 Step 9 全量入档取代（PR #65，master 40b2ca43），以下保留定版与可行性验证过程。 [PR #65](https://github.com/doudou0308/agent-docker-tools/pull/65)

以下为 Step 9 全量档候选清单与定版取证，草案阶段仅记录清单与可行性验证，当时尚未落地构建。三项工具与 dev 六项均不新增 MCP 入口：仅以 CLI / rexec 使用，核心 12 个 ID 与 CTF 7 个 ID 保持不变。

### 分析档增补（三项）

| 工具 | 档位 | 安装路线 | 定版 | 资产 SHA-256 | MCP 映射 | 网络需求 | 许可标识 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| bulk-extractor | 分析 | 官方 release 源码 tarball，`./configure --prefix=/opt/bulk_extractor && make install` | `v2.2.0` | `bulk_extractor-2.2.0.tar.gz` `b9e15d40d711aa43590e1bf1a25d30943e3bad8371281d7c80d3803a6f34c268`（14,655,863 B） | 仅 CLI / rexec，0 新入口 | 离线 | GPL-3.0-or-later（NPS 原创部分为美国政府公有领域，第三方位见 `licenses/`） |
| RsaCtfTool | 分析 | 定版 commit 源码解包到 `/opt/tools/RsaCtfTool`，依赖进独立 venv（Python 3.13） | `6b414d6cf70853b4c769e65a72e33366cd176e4c`（2026-12-13 master HEAD，无 tag；VM 实测，上游取证表留 UNVERIFIED） | 定版 tarball `d28ca65feac127c726ab2fab4f0a25e664b9f8f6cd4f9ec9cee8cdb3e2c462e6`（4,688,406 B，VM 实测） | 仅 CLI / rexec，0 新入口 | 本地解析离线；FactorDB 等外部查询默认禁用（隔离网络） | MIT |
| dsinternals | 分析 | PyPI wheel，独立 venv | `1.2.5`（VM 实测，上游取证表留 UNVERIFIED） | `dsinternals-1.2.5-py3-none-any.whl` `25c544558381a86644fc6ef3b131f2a7450675b35e324553cb414b696d86d7bd`（200,448 B，VM 实测） | 仅 CLI / rexec，0 新入口 | 离线（本地 ntds.dit 等解析） | MIT |

### Dev 档定版（六项）

| 工具 | 档位 | 安装路线 | 定版 | 资产 SHA-256 | MCP 映射 | 网络需求 | 许可标识 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| Node.js | dev | apt，trixie/main | `20.19.2+dfsg-1+deb13u3` | `nodejs_20.19.2+dfsg-1+deb13u3_amd64.deb` `2f30b056911388a3abf27d015eda858bf5b76abfeb7f43b82c3cc35231f1c8bc` | — | 离线 | MIT |
| npm | dev | apt，trixie/main | `9.2.0~ds1-3` | `npm_9.2.0~ds1-3_all.deb` `1dda3b5d8ebcd9c88de0a697f2c7b3d893fd130d9bd2bafb7f237ce46aec9271` | — | 离线 | Artistic-2.0 |
| Yarn | dev | apt，trixie/main（`yarnpkg`） | `4.1.0+dfsg-1` | `yarnpkg_4.1.0+dfsg-1_all.deb` `76532a1431fe01bb36dbfd483cc296e2d47a311944214ac678c15dd519524e2f` | — | 离线 | BSD-2-Clause |
| PostgreSQL | dev | apt，trixie/main | `17+278+deb13u1`（服务包 `postgresql-17 17.12-0+deb13u1`） | meta `36564098f72d51564632276324d4dae7f8c75474eebed4ad54ad6f18cadaaf12`；`postgresql-17` `72443dcedfa0bdfa79dafdf414c18498b89929eeee1555e987c87154f3082fea` | — | 离线 | PostgreSQL |
| Git | dev | apt，trixie/main | `1:2.47.3-0+deb13u1` | `git_2.47.3-0+deb13u1_amd64.deb` `3e35662fd5c46add561703e54031a1d8ad9df45811927689f0a51122b13be722` | — | 离线 | GPL-2.0-only |
| Python 3.11 | dev | python.org 源码 tarball，独立前缀构建 | `3.11.18` | `Python-3.11.18.tgz` `5f62711b12470fd435f83f1451c1b1ef4a179aebc715c716874b0967567d814e`（26,617,062 B） | — | 离线 | PSF-2.0 |

dev 配套：uv 官方 GitHub release `0.13.15`，`uv-x86_64-unknown-linux-gnu.tar.gz`（17,665,243 B），SHA-256 `0bfe1e1319fcf977189b2cae1e39de6525f9412714a580b5c6d209d03e7dceab`（官方 `.sha256` 资产），许可 Apache-2.0 OR MIT；用于 Python 3.11 的获取与锁定。

偏差（详见 `evidence/ctf-step9/step9a-feasibility.md`）：PostgreSQL 17（VHDX 原盘 18+290 / postgresql-18 18.4-1）、Yarn 4.1.0（原盘 `/opt/yarn-v1.22.22`）、Node.js 原盘版本未记录、bulk-extractor 2.1.1+git20260109 → v2.2.0、RsaCtfTool 由"排除"改为 HEAD 源码入档。
### 构建注记（Step 9b）

- **bulk-extractor / multi-stage**：新增 `bulk-extractor-builder` 阶段，`FROM debian:13-slim@sha256:8aa5a7bf…`（与核心镜像同一 debian 索引 digest）；构建依赖（build-essential、zlib/expat/ewf/ssl/re2/sqlite3 的 -dev、pkg-config、flex）只存在于该阶段。最终镜像仅 `COPY --from` stripped 二进制（21.7 MB）并 apt 安装运行时五库 `libewf2 libexpat1 libssl3t64 libre2-11 libsqlite3-0`；层内 `ldd` 缺失即失败。
- **`-Wno-error` 固定**：Debian 13 的 libexpat 2.9 将 `XML_GetCurrentLineNumber` 标为 deprecated，上游 configure 强制 `-Werror`；构建命令固定为 `make CXXFLAGS="-O2 -O3 -g -Wno-error=deprecated-declarations"`，不改上游源码。
- **RsaCtfTool 定版**：commit `6b414d6c…` 的 codeload tarball（sha256 `d28ca65f…` 校验）解包到 `/opt/tools/RsaCtfTool`；独立 venv 按 `requirements.txt` 安装，`pip freeze` 写入 `/opt/pins/rsactftool-freeze.txt` 作为传递依赖锁定。
- **dsinternals**：PyPI wheel `1.2.5`（sha256 `25c54455…`）装入 offensive venv。
- **dev 门控**：`ARG ADT_CTF_DEV=0`（compose 透传同名变量，`ctf-compose.sh` 对 0/1 以外取值 exit 2）；默认 0 时该层只 echo 并 `exit 0`，零增量。为 1 时 apt 定版 nodejs/npm/yarnpkg/postgresql-17/git，源码构建 Python 3.11.18（`--without-ensurepip`，未启用 `--enable-optimizations`，以控制构建时长）与 uv 0.13.15（官方 sha256）。
- **四偏差**：PostgreSQL 17（原盘 18）、Yarn 4.1.0（原盘 1.22.22）、Node.js 原盘版本未记录、bulk-extractor 2.1.1 → 2.2.0；详见 `evidence/ctf-step9/step9a-feasibility.md`。
- **pins**：`docker/pins/ctf-asset-digests.tsv` 已补 3 个上游资产 + 5 个 Debian 包（共新增 10 行，含 RsaCtfTool/dsinternals 的 VM 实测值）。