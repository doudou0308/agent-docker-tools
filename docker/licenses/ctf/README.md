# CTF 第三方许可

本目录收录 64 项清单条目与 101 份许可、版权和随附声明原文。

此目录随仓库维护 CTF profile 的直接工具、关键随附组件和选装条款。Debian 声明提取自 Kali VM 验证的 Debian 13 分析镜像 `ab07ee3a`，选装 Debian 包使用发行方版权文件。上游资产的原文保留各自的版权保留和逐文件例外。构建对应版本见[工具清单](../../../docs/ctf-tools-inventory.md)和[固定资产](../../pins/README.md)。

| 工具 | 档位或用途 | 许可摘要 | 全文与来源 |
| --- | --- | --- | --- |
| binwalk | 分析 | Expat（MIT）及 Debian 注明的其他条款 | [debian/binwalk.copyright](debian/binwalk.copyright) · [debian/python3-binwalk.copyright](debian/python3-binwalk.copyright) |
| foremost | 分析 | 公共领域成分及 GPL-2.0-or-later | [debian/foremost.copyright](debian/foremost.copyright) |
| sleuthkit | 分析 | CPL-1.0、IBM-PL-1.0、GPL、Apache-2.0 等逐文件条款 | [debian/sleuthkit.copyright](debian/sleuthkit.copyright) |
| steghide | 分析 | GPL-2.0-or-later，含 LGPL-2.0-or-later 组件 | [debian/steghide.copyright](debian/steghide.copyright) |
| pngcheck | 分析 | 上游 MIT 类条款，另含 Debian 打包的 GPL / CC 条款 | [debian/pngcheck.copyright](debian/pngcheck.copyright) |
| qpdf | 分析 | Apache-2.0，历史文件另见 Artistic-2.0 及逐文件条款 | [debian/qpdf.copyright](debian/qpdf.copyright) |
| tshark | 分析 | GPL-2.0-or-later 及 Wireshark 组件例外 | [debian/tshark.copyright](debian/tshark.copyright) · [debian/wireshark-common.copyright](debian/wireshark-common.copyright) |
| gdb-multiarch | 分析 | GPL-3.0-or-later 及 GDB 组件条款 | [debian/gdb-multiarch.copyright](debian/gdb-multiarch.copyright) · [debian/gdb.copyright](debian/gdb.copyright) |
| build-essential | 分析 | 元包 GPL-2.0-or-later，所列编译器和系统库按各自许可 | [debian/build-essential.copyright](debian/build-essential.copyright) · [debian/gcc.copyright](debian/gcc.copyright) · [debian/g++.copyright](debian/g++.copyright) · [debian/make.copyright](debian/make.copyright) · [debian/libc6-dev.copyright](debian/libc6-dev.copyright) · [debian/dpkg-dev.copyright](debian/dpkg-dev.copyright) |
| cmake | 分析 | BSD-3-Clause 及捆绑组件条款 | [debian/cmake.copyright](debian/cmake.copyright) |
| ruby | 分析 | Ruby License 及双许可条款 | [debian/ruby.copyright](debian/ruby.copyright) |
| ruby-dev | 分析 | Ruby License 及双许可条款 | [debian/ruby-dev.copyright](debian/ruby-dev.copyright) |
| tmux | 分析 | ISC、BSD 及其他逐文件条款 | [debian/tmux.copyright](debian/tmux.copyright) |
| hexedit | 分析 | GPL-2.0-or-later | [debian/hexedit.copyright](debian/hexedit.copyright) |
| unrar | 分析 | UnRAR 自定义许可，Debian non-free | [debian/unrar.copyright](debian/unrar.copyright) |
| 7zip | 分析 | LGPL-2.1-or-later、BSD 及公共领域成分 | [debian/7zip.copyright](debian/7zip.copyright) |
| ffmpeg | 分析 | LGPL / GPL 及 Debian 按组件声明的其他条款 | [debian/ffmpeg.copyright](debian/ffmpeg.copyright) |
| imagemagick | 分析 | ImageMagick License 及组件条款 | [debian/imagemagick.copyright](debian/imagemagick.copyright) |
| sox | 分析 | GPL-2.0-or-later / LGPL-2.1-or-later 及组件条款 | [debian/sox.copyright](debian/sox.copyright) |
| Volatility 3 | 分析 | VSL（Volatility Software License） | [analysis/volatility3/LICENSE.txt](analysis/volatility3/LICENSE.txt) |
| Scapy | 分析 | GPL-2.0-only（wheel 元数据） | [analysis/scapy/LICENSE](analysis/scapy/LICENSE) |
| factordb-pycli | 分析 | MIT | [analysis/factordb_pycli/LICENSE.md](analysis/factordb_pycli/LICENSE.md) |
| Pwntools | 分析 | 主要为 MIT，部分文件为 GPL / BSD | [analysis/pwntools/LICENSE-pwntools.txt](analysis/pwntools/LICENSE-pwntools.txt) |
| ROPgadget | 分析 | BSD（含原始版权与作者名单） | [analysis/ropgadget/AUTHORS](analysis/ropgadget/AUTHORS) · [analysis/ropgadget/LICENSE_BSD.txt](analysis/ropgadget/LICENSE_BSD.txt) |
| Ropper | 分析 | BSD（附原版权声明） | [analysis/ropper/COPYING](analysis/ropper/COPYING) |
| filebytes | 分析 | BSD-3-Clause，Ropper 依赖 | [analysis/filebytes/COPYING](analysis/filebytes/COPYING) |
| JADX | 分析 | Apache-2.0，另附发布包第三方 NOTICE | [analysis/jadx/LICENSE](analysis/jadx/LICENSE) · [analysis/jadx/NOTICE](analysis/jadx/NOTICE) |
| ELF hardening 检查 | 分析 | 复用核心 GNU binutils 提供的 readelf | [GPL-3 全文](common/GPL-3) · [核心许可说明](../../../docs/core-release.md#许可证和依赖来源) |
| z3-solver | 分析 | MIT | [analysis/z3-solver.LICENSE.txt](analysis/z3-solver.LICENSE.txt) · [原始来源](https://github.com/Z3Prover/z3/blob/z3-4.16.0/LICENSE.txt) |
| zsteg | 分析 | MIT（gem 元数据） | [MIT 通用全文](common/MIT) · [RubyGems 0.2.14](https://rubygems.org/gems/zsteg/versions/0.2.14) |
| one_gadget | 分析 | MIT | [analysis/one_gadget.LICENSE](analysis/one_gadget.LICENSE) · [原始来源](https://github.com/david942j/one_gadget/blob/v1.10.0/LICENSE) |
| Python httpx | 传递依赖 | BSD-3-Clause | [analysis/python-httpx.LICENSE.md](analysis/python-httpx.LICENSE.md) · [原始来源](https://github.com/encode/httpx/blob/0.28.1/LICENSE.md) |
| Pwndbg + GNU GDB 18.1 | 分析 | Pwndbg 自身为 MIT，便携包的 GNU GDB 18.1 为 GPL-3.0-or-later | [analysis/pwndbg.LICENSE.md](analysis/pwndbg.LICENSE.md) · [原始来源](https://github.com/pwndbg/pwndbg/blob/cdbcd885cd801a7e10abcfcc6f763ab287cfd000/LICENSE.md) · [GNU GPL-3 全文](common/GPL-3) |
| radare2 | 独立选装 | 核心 LGPL-3，部分组件另有 GPL 或其他条款 | [opt-in/radare2.COPYING.md](opt-in/radare2.COPYING.md) · [原始来源](https://github.com/radareorg/radare2/blob/6.2.6/COPYING.md) · [GNU LGPL-3 全文](common/LGPL-3) · [GNU GPL-3 全文](common/GPL-3) |
| NetExec | 选装 | BSD-2-Clause | [opt-in/netexec.LICENSE](opt-in/netexec.LICENSE) · [原始来源](https://github.com/Pennyw0rth/NetExec/blob/c7dc286ba65daf10402cdc470e531b84e6d3d911/LICENSE) |
| impacket | 选装 | 上游修改的 Apache Software License | [opt-in/impacket.LICENSE](opt-in/impacket.LICENSE) · [原始来源](https://github.com/fortra/impacket/blob/impacket_0_13_1/LICENSE) |
| pypykatz | 选装 | MIT | [opt-in/pypykatz.LICENSE](opt-in/pypykatz.LICENSE) · [原始来源](https://github.com/skelsec/pypykatz/blob/0.6.13/LICENSE) |
| lsassy | 选装 | MIT | [opt-in/lsassy.LICENSE](opt-in/lsassy.LICENSE) · [原始来源](https://github.com/login-securite/lsassy/blob/v3.1.16/LICENSE) |
| masky | 选装 | MIT | [opt-in/masky.LICENSE](opt-in/masky.LICENSE) · [原始来源](https://pypi.org/project/masky/0.2.1/#files) |
| aardwolf | 选装 | MIT | [opt-in/aardwolf.LICENSE](opt-in/aardwolf.LICENSE) · [原始来源](https://github.com/skelsec/aardwolf/blob/0.2.17/LICENSE) |
| clairvoyance | 选装 | Apache-2.0 | [opt-in/clairvoyance.LICENSE](opt-in/clairvoyance.LICENSE) · [原始来源](https://github.com/nikitastupin/clairvoyance/blob/v2.5.5/LICENSE) |
| jwt_tool | 选装 | GPL-3.0 | [opt-in/jwt_tool.LICENSE](opt-in/jwt_tool.LICENSE) · [原始来源](https://github.com/ticarpi/jwt_tool/blob/3bc7407cf2222d6a821dcc19c776e5a1b1cb9a9b/LICENSE) |
| chisel | 选装 | MIT | [opt-in/chisel.LICENSE](opt-in/chisel.LICENSE) · [原始来源](https://github.com/jpillora/chisel/blob/fe4f4fe7e6a849b4aa6d1b8ee47037e16033f42a/LICENSE) |
| hashcat | 选装 | Hashcat 自身为 MIT，另含第三方组件条款 | [opt-in/hashcat.copyright](opt-in/hashcat.copyright) · [原始来源](https://metadata.ftp-master.debian.org/changelogs/main/h/hashcat/hashcat_6.2.6+ds2-1_copyright) |
| john | 选装 | Debian 包含 GPL / 逐文件许可，以版权声明为准 | [opt-in/john.copyright](opt-in/john.copyright) · [原始来源](https://metadata.ftp-master.debian.org/changelogs/main/j/john/john_1.9.0-2_copyright) · [GNU GPL-2 全文](common/GPL-2) |
| fcrackzip | 选装 | GPL，以 Debian 版权声明为准 | [opt-in/fcrackzip.copyright](opt-in/fcrackzip.copyright) · [原始来源](https://metadata.ftp-master.debian.org/changelogs/main/f/fcrackzip/fcrackzip_1.0-12_copyright) |
| XSStrike | 选装 | GPL-3.0 | [opt-in/xsstrike.LICENSE](opt-in/xsstrike.LICENSE) · [原始来源](https://github.com/s0md3v/XSStrike/blob/65dd68ae9051ce7cecf3be23fbda6e329d8580af/LICENSE) |
| Gopherus | 选装 | MIT | [opt-in/gopherus.LICENSE](opt-in/gopherus.LICENSE) · [原始来源](https://github.com/tarunkant/Gopherus/blob/90a2fd5799342bbd493966ed95ed2489068ea568/LICENSE) |
| tplmap | 选装 | GPL-3.0 | [opt-in/tplmap.LICENSE.md](opt-in/tplmap.LICENSE.md) · [原始来源](https://github.com/epinna/tplmap/blob/93205469a736f6f6cc2af7b4caf571d30c249c17/LICENSE.md) |
| phpggc | 选装 | Apache-2.0 | [opt-in/phpggc.LICENSE](opt-in/phpggc.LICENSE) · [原始来源](https://github.com/ambionics/phpggc/blob/f8aebde3a1abb88b02042fd12a71b4c61d6cfe2c/LICENSE) |
| ysoserial | 选装 | MIT | [opt-in/ysoserial.LICENSE.txt](opt-in/ysoserial.LICENSE.txt) · [原始来源](https://github.com/frohoff/ysoserial/blob/51110f9b71dcf945336576400d2d0e2fbc3fc753/LICENSE.txt) |
| evil-winrm | 选装 | LGPL-3.0 | [opt-in/evil-winrm.LICENSE](opt-in/evil-winrm.LICENSE) · [原始来源](https://github.com/Hackplayers/evil-winrm/blob/v4.1/LICENSE) |
| ProjectDiscovery httpx | 选装 | MIT | [opt-in/pd-httpx.LICENSE.md](opt-in/pd-httpx.LICENSE.md) · [原始来源](https://github.com/projectdiscovery/httpx/blob/ac49362e697d1fee1da9f800d5506ff9b4ce159b/LICENSE.md) |
| ProjectDiscovery katana | 选装 | MIT | [opt-in/pd-katana.LICENSE.md](opt-in/pd-katana.LICENSE.md) · [原始来源](https://github.com/projectdiscovery/katana/blob/886ef331c50a312f4494e4835aa5acf3614986c4/LICENSE.md) |
| bulk-extractor | 分析 | 美国政府公有领域、GPL-3.0-or-later 及随附组件许可 | [上游声明](analysis/bulk-extractor/LICENSE.md) · [GPL-3 全文](common/GPL-3) · [随附原文](analysis/bulk-extractor/vendored/) |
| RsaCtfTool | 分析候选 | MIT（上游当前许可，部署定版待补） | [上游许可](analysis/rsactftool.LICENSE.txt) |
| dsinternals | 选装候选 | MIT（原文由 Debian 源码镜像核对，部署定版待补） | [许可全文](opt-in/dsinternals.LICENSE) |
| Node.js | dev | MIT（Debian Expat）及逐文件条款 | [Debian 版权原文](dev/nodejs.copyright) |
| npm | dev | Artistic-2.0，随附组件按 Debian 声明 | [Debian 版权原文](dev/npm.copyright) |
| Yarn | dev | BSD-2-Clause、MIT 及逐文件条款 | [Debian 版权原文](dev/yarnpkg.copyright) |
| PostgreSQL 17 | dev | PostgreSQL，Debian 管理脚本 GPL-2.0-or-later | [数据库原文](dev/postgresql-17.copyright) · [管理脚本原文](dev/postgresql-common.copyright) · [客户端管理原文](dev/postgresql-client-common.copyright) |
| CPython 3.11 | dev | PSF 及随附组件条款 | [3.11.18 发布包原文](dev/cpython-3.11.LICENSE) |
| uv | dev | Apache-2.0 OR MIT | [Apache-2.0](dev/uv.LICENSE-APACHE) · [MIT](dev/uv.LICENSE-MIT) |
| Git | dev | GPL-2.0-only 为主，含逐文件例外 | [Debian 版权原文](dev/git.copyright) |

## 通用许可全文

[common/Apache-2.0](common/Apache-2.0) · [common/Artistic](common/Artistic) · [common/CC0-1.0](common/CC0-1.0) · [common/GFDL-1.3](common/GFDL-1.3) · [common/GPL](common/GPL) · [common/GPL-1](common/GPL-1) · [common/GPL-2](common/GPL-2) · [common/GPL-2.](common/GPL-2.) · [common/GPL-3](common/GPL-3) · [common/GPL-3.](common/GPL-3.) · [common/LGPL-2](common/LGPL-2) · [common/LGPL-2.1](common/LGPL-2.1) · [common/LGPL-2.1.](common/LGPL-2.1.) · [common/LGPL-3](common/LGPL-3) · [common/LGPL-3.](common/LGPL-3.)

Node.js、Yarn、PostgreSQL 为清单列举的 Dev 档工具。核心镜像的第三方许可见[核心版说明](../../../docs/core-release.md#许可证和依赖来源)。

## 发行包许可核验

- zsteg 0.2.14 的 RubyGems 包 SHA-256 为 `761ee35a8512630606946187ed1a3150c6ab30dd5e32cefe48ebb2b874190f6f`，与冻结清单一致。已解包检查全部 53 个文件和源码版权头，未发现独立许可或版权通知。包元数据声明 MIT，全文见 [MIT](common/MIT)。
