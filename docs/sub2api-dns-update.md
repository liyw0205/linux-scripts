# sub2api-dns-update.sh

将 Sub2API Compose 中主服务的 DNS 设置为 1.1.1.1 和 1.0.0.1，备份 Compose 文件和当前镜像 ID 后，调用 sub2api update。

## 安装

    script_tmp="$(mktemp)" && curl -fsSL https://raw.githubusercontent.com/liyw0205/linux-scripts/main/sub2api-dns-update.sh -o "$script_tmp" && sudo install -m 0755 "$script_tmp" /usr/local/sbin/sub2api-dns-update && rm -f "$script_tmp"

需要 root、Docker Compose、Python PyYAML、flock、curl、已安装的 sub2api 命令和 /root/sub2api-manual/docker-compose.yml。

## 执行

先验证配置，不修改文件或容器：

    sudo /usr/local/sbin/sub2api-dns-update --check

验证通过后运行更新：

    sudo /usr/local/sbin/sub2api-dns-update

可用 --delay 秒数指定更新前等待时间，例如 --delay 15。实际执行会修改 Compose DNS 配置并调用 sub2api update；检查模式不会重建服务。
