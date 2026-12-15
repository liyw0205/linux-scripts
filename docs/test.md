# scripts/test.sh

仓库回归测试入口，会运行 WebDAV、cloudflared、Mihomo、a2up、NapCat、AstrBot 和 Sub2API 状态页的回归脚本。

## 使用

    bash scripts/test.sh
    make test
    make validate

安装了 bats 时优先运行 Bats 测试；未安装时使用仓库内的 Bash fallback。make validate 还会先执行 scripts/validate.sh。

不提供 curl 安装命令；这是仅供本地开发使用的测试脚本。
