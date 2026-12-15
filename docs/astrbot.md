# astr.sh

AstrBot 安装和进程管理脚本。使用 screen 守护进程，异常退出后自动重启，并管理日志大小。

## 一键安装

    script_tmp="$(mktemp)" && curl -fsSL https://raw.githubusercontent.com/liyw0205/linux-scripts/main/astr.sh -o "$script_tmp" && sudo install -m 0755 "$script_tmp" /usr/local/sbin/astr.sh && sudo /usr/local/sbin/astr.sh deploy && sudo /usr/local/bin/astr install && rm -f "$script_tmp"

需要 git、Python 3.13、venv、pip 和 screen。默认项目目录为 /root/AstrBot，虚拟环境为 /root/myenv。

## 常用命令

    sudo astr status
    sudo astr start
    sudo astr stop
    sudo astr restart
    sudo astr log
    sudo astr update
    sudo astr patch

deploy 只安装 astr 管理命令；install 才会克隆项目并安装依赖。update 会更新已跟踪代码并刷新依赖，建议先阅读脚本说明并保留重要的本地修改。
