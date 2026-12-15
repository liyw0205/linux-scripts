# napcat.sh

安装和管理 NapCat / LinuxQQ，支持启动器补丁、设置 QQ 号、screen 守护、异常重启、日志和状态查看。

## 一键安装

    script_tmp="$(mktemp)" && curl -fsSL https://raw.githubusercontent.com/liyw0205/linux-scripts/main/napcat.sh -o "$script_tmp" && sudo install -m 0755 "$script_tmp" /usr/local/sbin/napcat.sh && sudo /usr/local/sbin/napcat.sh deploy && sudo /usr/local/bin/napcat install && rm -f "$script_tmp"

安装需要 curl、git、Node.js / npm、make、gcc、Xvfb、screen 和 LinuxQQ。默认目录为 /root/napcat，快捷命令为 /usr/local/bin/napcat。

## 常用命令

    sudo napcat status
    sudo napcat -q <QQ号>
    sudo napcat start
    sudo napcat stop
    sudo napcat restart
    sudo napcat log
    sudo napcat patch
    sudo napcat install-qq

install 会下载并安装 NapCat，同时确保 LinuxQQ 可用。install-qq --force 用于强制重装或降级 LinuxQQ。启动前设置 QQ 号；清空号码可执行 napcat -q。
