# sub2api.sh

Sub2API 的 Docker Compose 服务栈管理、日志统计命令、交互式模型状态页和降智测试页部署工具。deploy 会复制相邻的 sub2api-intel-test 资源目录（存在 sub2api-model-status 时也会一并复制）。

## 一键部署

推荐方式（无需 git，直接下载 GitHub Release 整包，安装管理命令并部署两个页面）：

    tmp_dir="$(mktemp -d)" && curl -fsSL https://github.com/liyw0205/linux-scripts/releases/latest/download/sub2api-bundle.tar.gz | tar -xz -C "$tmp_dir" && sudo bash "$tmp_dir/sub2api.sh" deploy && rm -rf "$tmp_dir" && sudo sub2api model-status-page && sudo sub2api intel-test-page

有 git 的机器也可以克隆完整仓库：

    repo_dir="$(mktemp -d)" && git clone --depth 1 https://github.com/liyw0205/linux-scripts.git "$repo_dir" && sudo bash "$repo_dir/sub2api.sh" deploy && rm -rf "$repo_dir" && sudo sub2api model-status-page && sudo sub2api intel-test-page

也可以像其他脚本一样只下载单文件；deploy 会自动从 Release 拉取两个页面的资源目录：

    script_tmp="$(mktemp)" && curl -fsSL https://raw.githubusercontent.com/liyw0205/linux-scripts/main/sub2api.sh -o "$script_tmp" && sudo install -m 0755 "$script_tmp" /usr/local/sbin/sub2api.sh && rm -f "$script_tmp" && sudo /usr/local/sbin/sub2api.sh deploy && sudo sub2api model-status-page && sudo sub2api intel-test-page

如果只需安装管理命令和资源，可省略最后的页面部署命令；两个页面命令各自幂等，可单独重复执行。页面部署要求 Sub2API、new-api-proxy、Docker 和 systemd 正在运行；即使机器上没有 /usr/local/lib/sub2api 资源目录，页面命令也会自动从 GitHub Release 下载所需资源（仅需 curl/wget，带 SHA256SUMS 校验）。

默认目录为 /root/sub2api-manual，Compose 文件为 /root/sub2api-manual/docker-compose.yml，PostgreSQL 容器为 sub2api-postgres。

## 常用命令

    sudo sub2api status
    sudo sub2api start
    sudo sub2api stop
    sudo sub2api log
    sudo sub2api restart
    sudo sub2api update
    sudo sub2api model-status --hours 24
    sudo sub2api model-status --model gpt-6-luna --account 12
    sudo sub2api model-status-page
    sudo sub2api model-status-page --remove
    sudo sub2api intel-test-page
    sudo sub2api intel-test-page --remove

update 会在 PostgreSQL 容器运行时先执行 pg_dump，再拉取并重建 Sub2API 应用容器。model-status 支持 1 至 720 小时，可按模型和账号筛选。

## 模型状态统计口径

状态统计优先采用 requested_model，旧记录回退到 model。按 API Key、请求 ID 和请求模型去重；同一请求同时有用量和最终错误记录时计为错误，并归属最后的错误账号。缺少请求 ID 的日志逐条计算，WebSocket 错误也按日志逐条计算。

失败口径为 status_code >= 400 或 cyber_policy，并排除 count_tokens 探测。重试后恢复的 2xx 上游错误不重复计入。未落库、被监控规则过滤和非 SLA 的 2xx 带内错误无法从此统计还原。

状态页支持 1 小时至 30 天范围、模型搜索、渠道筛选、状态时间条和渠道详情。它使用 /model-status 页面及 /api/enhancements/model-status/embed/{config,status/all} 接口；页面从请求模型归集直连和实际重定向链路，不把重定向目标拆成新请求模型。首字延迟取 first_token_ms，输出速度根据 output_tokens 和 duration_ms 计算。

只读服务会用 Sub2API 的 /api/v1/auth/me 校验管理员身份；统计接口仅对管理员开放。服务监听 Docker 网络网关，不映射公网端口。菜单地址默认由 settings.api_base_url 生成，也可通过 SUB2API_PUBLIC_BASE_URL 或 SUB2API_MODEL_STATUS_MENU_URL 覆盖。

部署资源位于 /root/sub2api-manual/model-status，服务名为 sub2api-model-status-ui.service。重复部署保持幂等；--remove 会移除菜单和 Nginx 路由并停止服务，保留资源和备份。

## 降智测试页

`sub2api intel-test-page` 部署独立的「降智测试」菜单和后台异步服务：支持任意渠道（含未启用/不可调度账号）、渠道模型或自定义模型、`自动/Chat Completions/Responses/Message` 接口、字符画宠物与鹈鹕骑车 SVG 动画内置提示词，后台执行测试、保存历史并支持按渠道定时测试。全程不重启 Sub2API 主容器。详见 [sub2api-intel-test.md](sub2api-intel-test.md)。

## 无 git 环境 / Release 下载

本仓库通过 GitHub Release 发布打包（tag 形如 `sub2api-v1.0.0`），提供
`sub2api-bundle.tar.gz`（完整包）、`sub2api-intel-test.tar.gz`、`sub2api-model-status.tar.gz` 和 `SHA256SUMS`。
单独跑 `model-status-page` 或 `intel-test-page` 时，如果脚本旁和 /usr/local/lib/sub2api 下都
没有对应资源目录，脚本会自动从 Release 下载 `sub2api-intel-test.tar.gz` / `sub2api-model-status.tar.gz`
（仅需 curl 或 wget，带 SHA256SUMS 校验）。可用 `SUB2API_RELEASE_REPO`、`SUB2API_ASSET_VERSION`
锁定来源与版本，`SUB2API_NO_AUTO_DOWNLOAD=1` 禁用自动下载，`SUB2API_FORCE_ASSET_DOWNLOAD=1` 强制刷新。
推送 `sub2api-v*` 标签后由 `.github/workflows/sub2api-release.yml` 自动构建发布；也可手动执行
`bash scripts/package_sub2api_release.sh <tag>` 生成同样的产物上传。
