# cf.sh

管理 cloudflared Tunnel、DNS 记录和对应的 systemd 服务。patch 会将脚本安装为 /usr/local/bin/cf 快捷命令。

## 一键安装

    script_tmp="$(mktemp)" && curl -fsSL https://raw.githubusercontent.com/liyw0205/linux-scripts/main/cf.sh -o "$script_tmp" && sudo install -m 0755 "$script_tmp" /usr/local/sbin/cf.sh && sudo /usr/local/sbin/cf.sh install && sudo /usr/local/sbin/cf.sh patch && rm -f "$script_tmp"

需要 systemd、curl 或 wget。首次使用需登录 Cloudflare：

    cf login
    cf list
    cf create myweb http://127.0.0.1:8080
    cf dns myweb example.com
    cf enable myweb

## 命令

- Tunnel：create、delete、rename、list、info、sync
- DNS 与配置：dns、set-url、repair
- 服务：enable、disable、restart、stop、status、logs
- 安装：install 安装 cloudflared；patch 安装 cf 命令

运行 cf --help 查看参数格式。配置和凭据保存在当前用户的 Cloudflare 配置目录中。
