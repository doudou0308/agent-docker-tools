# agent-docker-tools 工作区

从仓库根目录启动 Compose，并在 IDE 中加载 [.mcp.json](.mcp.json)。GhidraMCP 的 SSE 端点是 `http://127.0.0.1:8766/sse`。

本地样本通过 `/root/challenges` 只读访问，报告写入 `/root/ctf-solutions`。宿主机上的命令桥是 [scripts/rexec.py](../scripts/rexec.py)。

Chrome DevTools MCP 固定为 `1.14.0`。更新时先核对[上游发行说明](https://github.com/ChromeDevTools/chrome-devtools-mcp/releases)，在使用的 Node.js、Chrome 和 IDE 上启动新版本并验证连接，再修改 `.mcp.json` 中的版本号。回滚时还原原版本号。

容器操作见[项目说明](../.claude/CLAUDE.md)。单独维护的知识库见 [ctf-wiki](https://github.com/doudou0308/ctf-wiki)。
