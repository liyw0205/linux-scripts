# newapi-dns-restart.sh

为 New API 的 Compose 服务配置 1.1.1.1 和 1.0.0.1，验证 Compose 与管理脚本后，重建 new-api 容器并确认仍使用原镜像。它也会更新 /usr/local/bin/newapi 的 Compose 模板，避免后续生成配置时丢失 DNS 设置。

## 安装

    script_tmp="$(mktemp)" && curl -fsSL https://raw.githubusercontent.com/liyw0205/linux-scripts/main/newapi-dns-restart.sh -o "$script_tmp" && sudo install -m 0755 "$script_tmp" /usr/local/sbin/newapi-dns-restart && rm -f "$script_tmp"

此脚本需要 root、Docker Compose、Python PyYAML、flock、curl，以及已部署的 /usr/local/bin/newapi 和 /root/newapi-manual/docker-compose.yml。

## 执行

先只验证，不改配置或容器：

    sudo /usr/local/sbin/newapi-dns-restart --check

验证通过后，执行配置备份、Compose 更新和容器重建：

    sudo /usr/local/sbin/newapi-dns-restart

执行前会确认 Compose 配置的镜像与当前运行镜像一致。脚本会备份 Compose 文件与管理器，重建期间不会拉取或编译新镜像。
