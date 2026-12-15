# Sub2API 模型状态页资源

sub2api-model-status/ 是 sub2api.sh model-status-page 使用的配套资源，不是可单独运行或单文件 curl 安装的应用。通过完整仓库执行 sub2api.sh deploy 时，脚本会把这些资源安装到 /usr/local/lib/sub2api/model-status；部署入口和一键命令见 [sub2api.sh 说明](sub2api.md)。

## 文件职责

- server.py：只读状态服务、Sub2API 管理员身份校验和统计接口。
- index.html、app.js、styles.css：模型状态页界面和交互。
- nginx_patch.py：在共享 NewAPI Nginx 配置中维护 Sub2API 域名对应的页面与 API 路由。
- refresh_menu.py：刷新 Sub2API 管理菜单缓存。

页面部署通过 sub2api model-status-page 完成，要求 Sub2API、new-api-proxy、Docker 和 systemd 已运行。默认页面路径为 /model-status；--remove 会撤除菜单和代理路由，并停止状态页服务。
