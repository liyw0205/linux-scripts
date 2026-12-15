# newapi.sh

New API 的 Docker Compose 服务栈管理脚本。它管理已有服务，不会生成 docker-compose.yml，也不会单独安装 New API 应用。

## 一键安装管理命令

    script_tmp="$(mktemp)" && curl -fsSL https://raw.githubusercontent.com/liyw0205/linux-scripts/main/newapi.sh -o "$script_tmp" && sudo install -m 0755 "$script_tmp" /usr/local/sbin/newapi.sh && sudo /usr/local/sbin/newapi.sh deploy && rm -f "$script_tmp"

默认管理目录为 /root/newapi-manual，Compose 文件为 /root/newapi-manual/docker-compose.yml。start、stop、status 等命令要求该文件已存在。

## 常用命令

    sudo newapi status
    sudo newapi start
    sudo newapi stop
    sudo newapi log
    sudo newapi log -f
    sudo newapi restart
    sudo newapi update

deploy 只安装 /usr/local/bin/newapi 管理命令。update 会先备份 data 和 logs，再拉取镜像并重建 new-api 服务。
