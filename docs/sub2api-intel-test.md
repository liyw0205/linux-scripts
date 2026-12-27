# Sub2API 降智测试页资源

`sub2api-intel-test/` 是 `sub2api.sh intel-test-page` 使用的配套资源，用于给 Sub2API 添加独立的「降智测试」页面。它不嵌入也不重启 Sub2API 主容器，与 `sub2api-model-status` 一样以宿主机独立 systemd Python 服务运行，通过 `custom_menu_items` 添加侧边栏菜单（图标 + 降智测试），并通过 Nginx 与本地 Cloudflare Tunnel ingress 发布 HTTPS 路由。

## 文件职责

- `server.py`：后台 HTTP 服务、管理员身份校验（调用 Sub2API `/api/v1/auth/me`）、SQLite 异步任务队列、历史持久化、人工评级与定时计划调度器。
- `runner.py`：纯标准库直连上游 HTTP 客户端（支持 HTTP CONNECT 与 SOCKS5 代理），支持 `自动`、`/v1/chat/completions`、`/v1/responses`、`/v1/messages`（Message），流式 SSE 与非流式 JSON 解析，内置提示词和启发式结构分析。
- `index.html`、`styles.css`、`app.js`：降智测试前端页面（支持明暗主题、实时生成查看、字符画等宽放大视图、SVG 沙箱动画预览、筛选与 CSV 导出）。
- `nginx_patch.py`：仅在共享 Nginx 配置中维护降智测试专属的带标记路由，不修改 `sub2api-model-status` 的路由。
- `tunnel_patch.py`：维护本地 Cloudflare Tunnel `runtime.yml` 中指向本服务的 `/intel-test`、`/sub2api-intel-test` 与 `/api/enhancements/sub2api-intel-test` 路径 ingress 规则，先运行 `cloudflared ingress validate` 校验再重载对应 Tunnel 连接器服务。
- `refresh_menu.py`：通过 Sub2API 管理员设置接口刷新菜单与 iframe CSP 缓存，无需重启 Sub2API。

## 工作原理与数据存储

- 渠道即 Sub2API 的账号（`accounts` 表）。页面列出全部未删除账号，无论 `status` 是否为 `active`、`schedulable` 是否为真都可以选择测试。
- 请求绕过 Sub2API 流量调度器，直接使用账号自身的 `credentials.base_url`、密钥与代理向上游发起测试；按所选模型名原样发送，**不使用** Sub2API 的 `model_mapping` 模型映射。
- 模型列表优先直连渠道自身的 `/models` 接口（失败或为空时才回退 Sub2API 备用目录并明确提示），不使用 `model_mapping` 键名。界面与渠道选择框一致，支持输入实时筛选、模型系列分组与有效 Sub2API 分组复用筛选、大量模型分批加载（每批 50 个），以及模型接口失败重试与测试失败诊断/一键换接口重试。
- 测试任务提交后立即返回任务 ID 并进入后台 worker 队列（默认 4 个并发，可用 `SUB2API_INTEL_TEST_WORKERS` 调整）。关闭页面后任务仍继续运行，历史保存在 `/root/sub2api-manual/intel-test/data/intel_test.db`，重复部署或执行 `--remove` 均不会删除该数据库。
- 定时计划保存在同一 SQLite 数据库中，由后台调度线程按设定间隔执行；若上一次同一计划仍在运行则跳过本次，避免堆积。

## 内置提示词

1. **字符画「宠物」**：`禁止联网，禁止调用工具，在对话瞬间直接用字符画绘制出两个大字宠物。`
2. **鹈鹕骑自行车 SVG 2D 动画（热门降智题）**：`创建一个HTML，内容是SVG绘制一个鹈鹕骑自行车的2D动画，你不需要任何测试`
3. **Simon Willison 原版**：`Generate an SVG of a pelican riding a bicycle.`
4. **热梗：ciallo**：`ciallo`（接出 `Ciallo～(∠・ω< )⌒☆` 或 `★` 视为命中）。
5. **热梗：叮咚鸡**：`叮咚鸡`（回复包含「大」「狗」「叫」视为命中）。
6. **糖果配对题**：标准答案 `21`，带「不允许调用工具和联网」与「最终只回复数字结果」约束并自动核对数字。
7. 支持完全自定义提示词。

## 客户端身份（User-Agent）

默认 `自动` 按接口匹配官方客户端身份（Responses/Chat 的 OpenAI 渠道默认使用 `codex_cli_rs/<版本>` 及 `originator`、`session_id` 头；Messages 默认使用 `claude-cli` 与 `anthropic-beta`），用于通过部分渠道「仅限官方编程客户端」的 403 校验。Codex 版本号读取 Sub2API 设置中自动同步的最新版本（如 `0.180.0`）。也可手动选 Codex IDE、Claude Code、Gemini CLI、浏览器或自定义 UA，定时计划同样支持。

启发式初判只检查拒答、工具调用、省略语句、SVG 标签闭合/元素数量/动画标记或字符画规模等客观信号，最终以人工评级（满血正常 / 轻微降智 / 严重降智）为准。

## 部署与管理

优先使用脚本旁或 `/usr/local/lib/sub2api/intel-test` 下的资源；都没有时，`sub2api.sh` 会自动从
GitHub Release 下载 `sub2api-intel-test.tar.gz`（仅需 curl/wget，带 SHA256SUMS 校验，无需 git）：

```bash
tmp_dir="$(mktemp -d)" && curl -fsSL https://github.com/liyw0205/linux-scripts/releases/latest/download/sub2api-bundle.tar.gz | tar -xz -C "$tmp_dir" && sudo bash "$tmp_dir/sub2api.sh" deploy && rm -rf "$tmp_dir"
sudo sub2api intel-test-page
```

已克隆完整仓库时直接：

```bash
sudo bash sub2api.sh deploy
sudo sub2api intel-test-page
```

默认菜单地址由 `settings.api_base_url` 推导为 `<origin>/intel-test`，可通过 `SUB2API_PUBLIC_BASE_URL` 或 `SUB2API_INTEL_TEST_MENU_URL` 覆盖。服务默认监听 Docker 网关的 `8163` 端口（`SUB2API_INTEL_TEST_PORT` 可改）。如环境没有使用本地 `runtime.yml` 的 Cloudflare Tunnel，可加 `--skip-tunnel` 仅通过 Nginx 反代。

移除页面和菜单（保留历史数据）：

```bash
sudo sub2api intel-test-page --remove
```
