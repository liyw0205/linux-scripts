# scripts/validate.sh

仓库开发检查脚本，不是服务器安装器。它动态查找仓库根目录和两层子目录中的 Bash 脚本，执行 bash -n，并在可用时执行 ShellCheck 与 shfmt 检查。

## 使用

    bash scripts/validate.sh
    bash scripts/validate.sh --strict
    make lint

--strict 或 make lint 会把可选 lint 未安装或检查失败视为失败。普通模式下缺少 shellcheck / shfmt 会跳过对应检查。

不提供 curl 安装命令；在仓库目录中直接运行即可。
