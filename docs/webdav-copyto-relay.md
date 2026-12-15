# webdav_copyto_relay.sh

逐文件将 WebDAV 源目录下载到本地临时目录，再上传到目标 WebDAV 目录。每个文件完成后删除本地临时副本；不使用 rclone mount 或 systemd。

## 一键安装

脚本把配置和运行状态保存在自身目录，因此先安装到固定目录：

    script_tmp="$(mktemp)" && curl -fsSL https://raw.githubusercontent.com/liyw0205/linux-scripts/main/webdav_copyto_relay.sh -o "$script_tmp" && sudo install -d /opt/webdav-copyto-relay && sudo install -m 0755 "$script_tmp" /opt/webdav-copyto-relay/webdav_copyto_relay.sh && rm -f "$script_tmp" && sudo /opt/webdav-copyto-relay/webdav_copyto_relay.sh install

install 会安装 rclone 依赖、配置专用 remote 并验证源路径和目标路径。安装前应核对交互配置中的 URL、账号、源路径和目标路径。

## 常用命令

    sudo /opt/webdav-copyto-relay/webdav_copyto_relay.sh start
    sudo /opt/webdav-copyto-relay/webdav_copyto_relay.sh status
    sudo /opt/webdav-copyto-relay/webdav_copyto_relay.sh stop
    sudo /opt/webdav-copyto-relay/webdav_copyto_relay.sh restart
    sudo /opt/webdav-copyto-relay/webdav_copyto_relay.sh reconfig
    sudo /opt/webdav-copyto-relay/webdav_copyto_relay.sh uninstall

脚本不会删除远端源文件。start 会先检查 remote 和路径；同路径、同大小的目标文件会跳过，不同大小则覆盖。可停止任务并查看进度。
