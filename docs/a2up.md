# a2up.sh

aria2 下载到本地目录，再由手动扫描任务上传至已配置的 rclone remote。扫描成功后会删除对应的本地文件。脚本不创建 remote、不负责 WebDAV 挂载，也不使用定时扫描。

## 一键安装

    script_tmp="$(mktemp)" && curl -fsSL https://raw.githubusercontent.com/liyw0205/linux-scripts/main/a2up.sh -o "$script_tmp" && sudo install -m 0755 "$script_tmp" /usr/local/sbin/a2up.sh && rm -f "$script_tmp" && sudo /usr/local/sbin/a2up.sh install

安装过程会交互配置并启动 aria2。需要 systemd、rclone remote、curl 和 jq；缺少的 aria2、rclone 等依赖由安装流程处理。

## 常用命令

    sudo a2up status
    sudo a2up info
    sudo a2up reconfig
    sudo a2up doctor
    sudo a2up scan-run
    sudo a2up scan-status
    sudo a2up scan-stop
    sudo a2up logs 200
    sudo a2up uninstall

默认安装目录为 /opt/aria2c，下载目录为 /data/aria2-staging，rclone remote 为 webdav_remote，远端目录前缀为 downloads。aria2 RPC 默认只监听 127.0.0.1:6800，并自动保留或生成 RPC 密钥。

scan-run 会异步启动一次上传扫描。aria2 RPC 远程访问建议使用 SSH 隧道；确实需要开放监听时，可设置 RPC_LISTEN_ALL=true 后执行 reconfig。
