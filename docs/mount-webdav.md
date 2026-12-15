# mount_webdav.sh

用 rclone mount 挂载 WebDAV，并生成 systemd 服务。install 会检查或安装 rclone 与 FUSE，交互配置 remote，创建服务并启动挂载。

## 一键安装

    script_tmp="$(mktemp)" && curl -fsSL https://raw.githubusercontent.com/liyw0205/linux-scripts/main/mount_webdav.sh -o "$script_tmp" && sudo install -m 0755 "$script_tmp" /usr/local/sbin/mount_webdav.sh && rm -f "$script_tmp" && sudo /usr/local/sbin/mount_webdav.sh install

需要 systemd、rclone 和 fuse3 或 fusermount。默认 remote 为 webdav_remote，挂载点为 /mnt/webdav，缓存目录为 /var/cache/rclone-webdav，服务名为 rclone-webdav.service。

## 常用命令

    sudo mount_webdav.sh status
    sudo mount_webdav.sh tip
    sudo mount_webdav.sh reconfig
    sudo mount_webdav.sh restart
    sudo mount_webdav.sh logs 100
    sudo mount_webdav.sh stop
    sudo mount_webdav.sh uninstall

卸载服务会保留 remote 配置和缓存。若要让 aria2 直接保存到挂载目录，可使用 tip 查看建议路径。
