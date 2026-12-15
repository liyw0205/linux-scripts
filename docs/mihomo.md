# mihomo.sh

Mihomo 安装与管理脚本，支持 systemd、订阅导入和更新、代理组、HTTP / SOCKS5 端口与认证、管理面板、SOCKS5 多端口组及 Country.mmdb 修复。

## 一键安装

    script_tmp="$(mktemp)" && curl -fsSL https://raw.githubusercontent.com/liyw0205/linux-scripts/main/mihomo.sh -o "$script_tmp" && sudo install -m 0755 "$script_tmp" /usr/local/sbin/mihomo.sh && sudo /usr/local/sbin/mihomo.sh install && rm -f "$script_tmp"

需要 systemd、curl、wget、unzip、tar、gzip 和 file。安装会创建 Mihomo 核心、配置、MetaCubeXD 面板、systemd 服务及 mihomoctl / clash* 快捷命令。

## 常用命令

    sudo mihomoctl status
    sudo mihomoctl sub
    sudo mihomoctl sub update
    sudo mihomoctl groups
    sudo mihomoctl http 7890
    sudo mihomoctl socks 7891
    sudo mihomoctl auth set <用户名>
    sudo mihomoctl auth status
    sudo mihomoctl frontend zashboard
    sudo mihomoctl mmdb

默认配置目录为 /etc/mihomo，HTTP / SOCKS5 端口为 7890 / 7891，管理 API 只绑定 127.0.0.1:9090。订阅链接会保存到权限受限的文件；代理认证密码由交互输入时不会回显。

需要从远程访问管理 API 时优先使用 SSH 隧道。明确需要远程监听时再调整 controller 地址和防火墙。
