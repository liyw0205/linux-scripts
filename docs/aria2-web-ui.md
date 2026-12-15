# aria2 Web 管理页面

aria2.html 是可单独托管的前端页面，支持多个 aria2 RPC 服务配置、任务管理、创建下载、BT 文件选择和修改 aria2 运行配置。服务器地址保存在浏览器 localStorage。

## 下载

    curl -fsSL https://raw.githubusercontent.com/liyw0205/linux-scripts/main/aria2.html -o aria2.html

将 aria2.html 放到 Web 服务器目录，或直接用浏览器打开。页面访问的 RPC 地址必须能从浏览器所在设备连通。

aria2 侧至少需要启用 JSON-RPC，并配置密钥：

    enable-rpc=true
    rpc-listen-all=false
    rpc-secret=自定义密钥

本机示例地址：

    http://127.0.0.1:6800/jsonrpc

跨域托管时需在 aria2 的 RPC 配置中允许页面来源；不建议为了方便将 RPC 端口直接暴露到公网。
