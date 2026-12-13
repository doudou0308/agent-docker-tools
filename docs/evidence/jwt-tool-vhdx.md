# jwt_tool VHDX 归属证据

提取来源：`F:\DockerBackup\docker_data.vhdx`（读only，未复制整盘）
容器路径：`data/desktop-containerd/daemon/io.containerd.snapshotter.v1.overlayfs/snapshots/133/fs/opt/tools/jwt_tool`

该目录是 Docker 镜像层内的工具目录，不含 `.git`，也缺少版本目录；因此无法直接读取 HEAD 或 packed-refs。归属改以文件内容哈希与上游标签比对。

| 文件 | 字节 | SHA-256 |
| --- | --- | --- |
| jwt_tool.py | 104,967 | `8ca48c1b5b519a583d9eafec37e3933a3c5ffc05b171422bd8ce3b742fbc0e6c` |
| requirements.txt | 53 | `9e29ae09d747c62e0f32feea77f80ba5b518e92a8cb711f7f1d78862d73f78bb` |
| README.md | 11,096 | `e52abeb584a62e8845ea7a0a9b1327dc39e26e9ffa670a9b6b93fba46c809068` |
| common-headers.txt | 23 | `64ce0dac4f9b64cf766f83cbbb71a6bfdb44e6e905cede02db45baec4e32f2d2` |

上游比对（`https://raw.githubusercontent.com/ticarpi/jwt_tool/<ref>/jwt_tool.py`）：

| ref | jwt_tool.py SHA-256 | 结论 |
| --- | --- | --- |
| v2.3.0（`3bc7407cf2222d6a821dcc19c776e5a1b1cb9a9b`） | `8ca48c1b5b519a583d9eafec37e3933a3c5ffc05b171422bd8ce3b742fbc0e6c` | 与 VHDX 一致 |
| v2.2.7 | `51fe34eb26c06582c265b612d1a20b793bd020cefe402136504f547fea7315fd` | 不一致 |
| v2.2.6 | `6eae5503a94af7047c2932e3b7bad53be349c8e35124cca98845232b31e1b876` | 不一致 |
| v2.2.5 | `6ac5c164a754c315855e5d79e368d884b8cbc9f05ec946ce3de01fd7b8d95f6e` | 不一致 |

文件头同样声明 `JWT_Tool version 2.3.0 (01_05_2025)`，`jwttoolvers = "2.3.0"`。部署按 `v2.3.0` 的 tag commit 固定。

提取与比对在 Windows 宿主机执行：7-Zip 26.04 读取 VHDX，Kali 的 p7zip 16.02 不支持该格式。仅小文件经 SSH 传输，原盘未整盘复制。
