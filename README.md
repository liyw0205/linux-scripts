# linux-scripts

自用 Linux 运维脚本集合，覆盖 aria2、rclone/WebDAV、cloudflared、Mihomo、AstrBot、NapCat、New API、Sub2API，以及一个单文件 aria2 Web 管理页面。

脚本以 Debian / Ubuntu 为主要使用环境，部分脚本兼容 dnf / yum / pacman。涉及服务管理的脚本通常依赖 `systemd`，并需要 `root` 或 `sudo` 权限。

## 文件概览

| 文件 | 用途 |
| --- | --- |
| `aria2.html` | 单文件 aria2 RPC Web 管理页面 |
| `a2up.sh` | aria2 本地下载 + rclone 手动扫描上传 |
| `mount_webdav.sh` | 使用 `rclone mount` 挂载 WebDAV |
| `webdav_copyto_relay.sh` | WebDAV 源路径到目标路径的逐文件中转复制 |
| `cf.sh` | cloudflared Tunnel 创建、DNS、服务管理 |
| `mihomo.sh` | Mihomo 一体化安装、订阅、面板、端口和服务管理 |
| `astr.sh` | AstrBot 安装、更新、screen 守护和日志管理 |
| `napcat.sh` | NapCat 安装、启动器补丁、QQ 号和 screen 守护管理 |
| `newapi.sh` | New API Docker Compose 服务栈管理和数据备份更新 |
| `sub2api.sh` | Sub2API Docker Compose 服务栈管理和数据库备份更新 |

## 通用约定

- 直接运行脚本时使用 `bash <脚本> <命令>`。
- `deploy` / `patch` 类命令会把脚本安装到 `/usr/local/bin` 下的快捷命令。
- 多数脚本支持通过环境变量覆盖默认路径、端口或服务名。
- 执行 `install` 前建议先阅读脚本顶部默认配置。

## aria2.html

纯前端 aria2 RPC 管理页面，可直接用浏览器打开，也可以放到任意 Web 服务器中访问。

主要功能：

- 多服务器配置，本地 `localStorage` 保存。
- aria2 RPC 连接测试和服务器状态展示。
- 活动、等待、停止任务汇总。
- 批量暂停、恢复、删除任务。
- 新建 URL 下载和上传 Torrent 创建任务。
- BT 文件树浏览、筛选、排序和 `select-file` 保存。
- 修改 aria2 当前运行配置。

aria2 RPC 示例配置：

```ini
enable-rpc=true
rpc-listen-all=false
rpc-allow-origin-all=true
rpc-secret=自动生成或自定义密钥
```

浏览器中填写 RPC 地址，例如：

```text
http://127.0.0.1:6800/jsonrpc
```

## a2up.sh

aria2 + rclone 上传辅助脚本。默认把 aria2 下载到本地目录，完成后由手动扫描任务上传到 rclone remote，并删除已上传的本地文件。

当前版本：

```text
2026.04.20-lite-r2
```

默认值：

- 安装目录：`/opt/aria2c`
- 下载目录：`/data/aria2-staging`
- aria2 服务：`aria2c.service`
- 扫描服务：`a2up-scan.service`
- rclone remote：`webdav_remote`
- 远端目录前缀：`downloads`
- aria2 RPC：默认仅监听本机 `127.0.0.1:6800`
- aria2 RPC 密钥：`install` / `reconfig` 时保留并同步已有安全密钥，缺失或不安全则自动修复
- 快捷安装目标：`/usr/local/bin/a2up`

常用命令：

```bash
bash a2up.sh install
bash a2up.sh patch
bash a2up.sh start
bash a2up.sh stop
bash a2up.sh restart
bash a2up.sh status
bash a2up.sh logs 200
bash a2up.sh info
bash a2up.sh reconfig
bash a2up.sh doctor
bash a2up.sh uninstall
```

remote 检查：

```bash
bash a2up.sh remote-check
bash a2up.sh remote-info
```

手动扫描上传：

```bash
bash a2up.sh scan-run
bash a2up.sh scan-stop
bash a2up.sh scan-pause
bash a2up.sh scan-status
```

说明：

- 不创建 rclone remote，需要提前配置好。
- 不负责 WebDAV 挂载。
- `install` 会顺带把脚本部署到 `/usr/local/bin/a2up`。
- 不再使用定时扫描，上传由 `scan-run` 手动触发。
- 扫描脚本使用 `flock` 防止重复运行。
- 出于安全考虑，aria2 RPC 默认不对局域网开放；远程 Web UI 建议通过 SSH 隧道访问本机 `127.0.0.1:6800`，或显式设置 `RPC_LISTEN_ALL=true` 后重配置。

## mount_webdav.sh

基于 `rclone mount` 的 WebDAV 挂载脚本，会生成并管理 systemd 服务。

默认值：

- remote 名称：`webdav_remote`
- 挂载目录：`/mnt/webdav`
- 缓存目录：`/var/cache/rclone-webdav`
- 服务名：`rclone-webdav.service`

常用命令：

```bash
bash mount_webdav.sh install
bash mount_webdav.sh reconfig
bash mount_webdav.sh start
bash mount_webdav.sh stop
bash mount_webdav.sh restart
bash mount_webdav.sh status
bash mount_webdav.sh logs 100
bash mount_webdav.sh tip
bash mount_webdav.sh uninstall
```

`install` 会确保 `rclone` 和 `fuse3` / `fusermount` 可用、交互配置 WebDAV remote、写入 systemd 服务并启动挂载。

## webdav_copyto_relay.sh

WebDAV 逐文件中转复制脚本。流程是源 WebDAV 路径下载到本地临时目录，再上传到目标 WebDAV 路径，处理完单个文件后删除本地临时文件。

适用场景：

- 不想使用 `rclone mount`。
- 需要把同一 WebDAV remote 内的一个目录复制到另一个目录。
- 需要可停止、可查看进度的后台任务。

默认值：

- WebDAV URL：`http://127.0.0.1:5244/dav`
- WebDAV 用户名 / 密码：`admin` / `root`
- remote 名称：`webdav_relay_remote`
- 源路径：`gy/Hentai`
- 目标路径：`downloads`
- 临时目录：`/tmp/webdav_copyto_relay`
- 配置文件：`webdav_copyto_relay.conf`
- 状态目录：`.webdav_copyto_relay/`

常用命令：

```bash
bash webdav_copyto_relay.sh install
bash webdav_copyto_relay.sh start
bash webdav_copyto_relay.sh stop
bash webdav_copyto_relay.sh restart
bash webdav_copyto_relay.sh status
bash webdav_copyto_relay.sh reconfig
bash webdav_copyto_relay.sh uninstall
```

说明：

- 脚本只删除本地临时文件，不会删除远端源文件。
- `install` 和 `reconfig` 会先用临时 remote 验证连接和源/目标路径，再创建或更新同名 rclone remote，建议使用默认的专用 remote 名称。
- `start` 只做 remote 可用性和路径存在性检查，不会重建 rclone remote。

## cf.sh

cloudflared Tunnel 管理脚本，支持安装 cloudflared、登录 Cloudflare、创建隧道、写入配置、生成 systemd 服务、绑定 DNS、启停服务和同步远端 Tunnel。

基础命令：

```bash
bash cf.sh install
bash cf.sh patch
bash cf.sh login
bash cf.sh list
bash cf.sh info <隧道名>
bash cf.sh sync
```

隧道管理：

```bash
bash cf.sh create <隧道名> [穿透地址]
bash cf.sh delete <隧道名1> [隧道名2 ...]
bash cf.sh rename <旧隧道名> <新隧道名>
bash cf.sh dns <隧道名> <域名>
bash cf.sh set-url <隧道名> <穿透地址>
bash cf.sh repair <隧道名>
```

服务管理：

```bash
bash cf.sh enable <隧道名>
bash cf.sh disable <隧道名>
bash cf.sh restart <隧道名>
bash cf.sh stop <隧道名>
bash cf.sh status <隧道名>
bash cf.sh logs <隧道名> [行数]
```

安装快捷命令：

```bash
bash cf.sh patch
cf login
cf create myweb http://127.0.0.1:8080
cf enable myweb
```

说明：

- `install` 会先下载并验证候选 `cloudflared`，再通过目标目录临时文件发布；发布失败会保留旧二进制。
- 隧道 yml 和 systemd service 采用成组写入，失败时回滚旧文件。

## mihomo.sh

Mihomo Linux 一体化管理脚本。支持核心安装、systemd 服务、订阅导入与更新、自动代理组、前端切换、端口修改、HTTP / SOCKS5 共用代理认证、SOCKS5 多端口组和 `Country.mmdb` 修复。

默认值：

- Mihomo 版本：`v1.19.12`
- 配置目录：`/etc/mihomo`
- 核心目录：`/opt/mihomo`
- 配置文件：`/etc/mihomo/config.yaml`
- 订阅文件：`/etc/mihomo/subscription.yaml`
- 订阅链接文件：`/etc/mihomo/subscription.url`
- 服务文件：`/etc/systemd/system/mihomo.service`
- 默认 HTTP 端口：`7890`
- 默认 SOCKS5 端口：`7891`
- 默认管理端口：`127.0.0.1:9090`
- 默认管理密钥：首次生成配置时自动创建 `secret`
- 默认前端：`MetaCubeXD`

安装和服务：

```bash
sudo bash mihomo.sh install
sudo bash mihomo.sh uninstall
sudo bash mihomo.sh start
sudo bash mihomo.sh stop
sudo bash mihomo.sh restart
sudo bash mihomo.sh status
sudo bash mihomo.sh logs
sudo bash mihomo.sh test
```

订阅和代理组：

```bash
sudo bash mihomo.sh sub
sudo bash mihomo.sh sub <订阅链接>
sudo bash mihomo.sh sub update
sudo bash mihomo.sh sub status
sudo bash mihomo.sh update-sub
sudo bash mihomo.sh groups
```

端口和前端：

```bash
sudo bash mihomo.sh port 8899
sudo bash mihomo.sh http 7890
sudo bash mihomo.sh socks 7891
sudo bash mihomo.sh auth set <用户名>
sudo bash mihomo.sh auth <用户名> <密码>
sudo bash mihomo.sh auth status
sudo bash mihomo.sh auth off
sudo bash mihomo.sh frontend metacubexd
sudo bash mihomo.sh frontend zashboard
sudo bash mihomo.sh frontend-info
```

SOCKS5 多端口组：

```bash
sudo bash mihomo.sh socks-group on 10
sudo bash mihomo.sh socks-group status
sudo bash mihomo.sh socks-group off
```

安装后会创建快捷命令：

```bash
mihomoctl status
mihomoctl sub <订阅链接>
mihomoctl sub update
mihomoctl sub status
mihomoctl port 8899
mihomoctl auth status
mihomoctl auth set <用户名>
mihomoctl frontend zashboard
```

同时兼容：

```bash
clashon
clashoff
clashstatus
clashlog
clashrestart
clashfrontend
clashuninstall
```

说明：

- 出于安全考虑，Web 管理 API 默认只绑定 `127.0.0.1`，远程访问建议使用 SSH 隧道。
- 如确需开放到局域网或公网，需要显式执行 `sudo bash mihomo.sh port 0.0.0.0:9090`，并在 Web 面板中填写 `/etc/mihomo/config.yaml` 的 `secret`。
- `sudo bash mihomo.sh sub` 会隐藏输入订阅链接；导入成功后链接保存到 `/etc/mihomo/subscription.url`，权限为 `600`，后续可执行 `sudo bash mihomo.sh sub update` 更新订阅。
- `sudo bash mihomo.sh auth set <用户名>` 会隐藏输入密码；HTTP 和 SOCKS5 共用同一组顶层 `authentication` 代理认证，`status` 不输出明文密码。
- 默认配置包含 `allow-lan: true`，HTTP / SOCKS 代理端口和 DNS 监听面需要结合防火墙确认；SOCKS5 多端口组启用后会监听 `0.0.0.0`。

## astr.sh

AstrBot 单文件管理脚本，默认管理 `/root/AstrBot` 项目和 `/root/myenv` 虚拟环境，使用 `screen` 启动守护进程，异常退出后自动重启，并带日志截断。

默认值：

- 应用目录：`/root/AstrBot`
- 虚拟环境：`/root/myenv`
- 日志文件：`/root/AstrBot/astr.log`
- screen 会话：`AstrBot`
- 快捷命令：`/usr/local/bin/astr`

常用命令：

```bash
bash astr.sh deploy
astr install
astr update
astr patch
astr start
astr stop
astr restart
astr status
astr log
```

也可以不部署，直接运行：

```bash
bash astr.sh install
bash astr.sh update
bash astr.sh start
```

说明：

- 新安装会先在临时目录完成 git clone、venv 创建和依赖安装，全部成功后再发布到最终目录。
- 项目虚拟环境固定为 Python 3.13；已有的 3.11/3.12 环境会被识别为不可用，`astr install` 会在暂存后重建，`astr update`/`patch` 不会拿旧环境冒充新环境。
- `update` 会 `fetch` upstream 后将已跟踪文件重置到远端版本，保留不冲突的未跟踪文件，然后进入现有虚拟环境刷新依赖；依赖安装失败时会回退本次代码更新。
- `patch` 保留为更严格的 staging 更新路径：只接受干净工作区和 fast-forward 更新，并先构建新 venv；依赖安装失败时保留旧代码和旧 venv。

## napcat.sh

NapCat 单文件管理脚本，支持下载安装 NapCat、安装 LinuxQQ、下载并编译 Linux 启动器补丁、设置启动 QQ 号、使用 `screen` 守护运行、异常退出自动重启、日志截断和状态查看。

默认值：

- 基础目录：`/root`
- NapCat 目录：`/root/napcat`
- 启动器补丁：`/root/libnapcat_launcher.so`
- 配置目录：`/root/.config/napcat-cli`
- 状态目录：`/root/.local/state/napcat-cli`
- screen 会话：`napcat`
- 快捷命令：`/usr/local/bin/napcat`

常用命令：

```bash
bash napcat.sh deploy
napcat install
napcat install-qq
napcat patch
napcat start
napcat stop
napcat restart
napcat status
napcat log
```

设置或清空启动 QQ 号：

```bash
napcat -q 3834455831
napcat -q 3834455831 start
napcat -q
```

说明：

- `install` 会把 installer 下载到临时目录，非空和 `bash -n` 校验通过后执行；执行成功后才发布到 `napcat-install.sh`，并确保 LinuxQQ 可执行文件可用。
- `install-qq` 默认下载 NapCat 兼容包 `linuxqq 3.2.23-44343`（第三方备份源；官方 dldir1 链已 404）。
- 可用 `NAPCAT_QQ_PACKAGE_URL` 覆盖包地址；`napcat install-qq --force` 强制重装/降级。
- 注意：过新的 LinuxQQ（如 `3.2.31-51102`）可能不在 PacketBackend 支持表内，表现为扫码可登录、重启后快速登录失效。
- `stop`/`restart` 会先通知 `_run` 并等待短时落盘，再 TERM/KILL，降低登录态被硬杀截断的概率。
- `patch` 会临时下载和编译 launcher，下载、编译或 chmod 失败时保留旧 `.so`。
- 启动依赖：`napcat` 目录、`libnapcat_launcher.so`、`qq`、`Xvfb`。
## newapi.sh

New API Docker Compose 管理脚本，默认管理已存在的 `/root/newapi-manual/docker-compose.yml` 服务栈，提供启动、停止、日志、状态、应用容器重启和镜像更新。

默认值：

- 应用目录：`/root/newapi-manual`
- Compose 文件：`/root/newapi-manual/docker-compose.yml`
- 主服务：`new-api`
- 数据目录：`/root/newapi-manual/data`
- 备份目录：`/root/newapi-manual/backups`
- 快捷命令：`/usr/local/bin/newapi`

常用命令：

```bash
bash newapi.sh deploy
newapi start
newapi stop
newapi status
newapi log
newapi log -f
newapi restart
newapi update
```

说明：

- 脚本不生成 `docker-compose.yml`，需要先准备好 `/root/newapi-manual/docker-compose.yml`。
- `update` 会在 `data` 目录存在时先把 `data` 和 `logs` 打包到 `backups/`，再拉取并重建 `new-api` 应用容器。
- `deploy` 只安装快捷命令，不要求 Compose 文件已存在；可用 `NEWAPI_INSTALL_PATH` 覆盖安装路径。

## sub2api.sh

Sub2API Docker Compose 管理脚本，默认管理已存在的 `/root/sub2api-manual/docker-compose.yml` 服务栈，提供启动、停止、日志、状态、应用容器重启和镜像更新。

默认值：

- 应用目录：`/root/sub2api-manual`
- Compose 文件：`/root/sub2api-manual/docker-compose.yml`
- 主服务：`sub2api`
- PostgreSQL 容器：`sub2api-postgres`
- 数据库用户：`sub2api`
- 数据库名：`sub2api`
- 快捷命令：`/usr/local/bin/sub2api`

常用命令：

```bash
bash sub2api.sh deploy
sub2api start
sub2api stop
sub2api status
sub2api log
sub2api log -f
sub2api restart
sub2api update
sub2api model-status --hours 24
sub2api model-status-page
sub2api model-status --model gpt-6-luna --account 12
sub2api model-status-page --remove
```

说明：

- 脚本不生成 `docker-compose.yml`，需要先准备好 `/root/sub2api-manual/docker-compose.yml`。
- `update` 会在 `sub2api-postgres` 容器运行时先执行 `pg_dump` 到应用目录，再拉取并重建 `sub2api` 应用容器。
- `model-status` 按请求模型和账号汇总请求数、成功数、错误数、成功率。优先使用 `requested_model`，历史记录回退到 `model`；支持 `--hours 1-720`、`--model NAME`、`--account ID`。
- 统计口径：按 API Key、请求 ID 和请求模型去重，兼容用量记录的 `local:` / `client:` 前缀；同一请求同时出现用量和最终错误记录时优先计为错误，并归到最后的错误账号。缺少请求 ID 的日志逐条统计。WebSocket 错误按日志逐条统计，避免同一连接的不同轮次被合并；现有日志不能可靠关联每个 WS 错误与已计费用量，也无法关联某些旧版本使用上游 ID 的记录。失败采用 Sub2API 请求错误口径（`status_code >= 400` 或 `cyber_policy`），排除 `count_tokens` 探测；重试后恢复的 2xx 上游错误不会重复计入。窗口内无模型名称的日志不展示；未落库、被监控规则过滤和非 SLA 的 2xx 带内错误无法从该口径还原。
- `model-status-page` 部署交互式模型状态页，提供模型搜索、1 小时至 30 天时间范围、渠道筛选、刷新、成功率状态条和按模型展开的渠道详情。页面按窗口内去重后的请求统计，成功率至少 95% 为正常、80% 至不足 95% 为不稳定、低于 80% 为故障；账号当前调度状态单独显示。页面读取 `upstream_model`、`upstream_response_model` 和 `model_mapping_chain`，会在请求模型下汇总直连及实际重定向链路，不会把重定向目标拆成独立请求模型。
- 状态页由只读查询服务提供，接口每次请求都会用 Sub2API 的 `/api/v1/auth/me` 校验管理员身份；统计接口仅开放给管理员。服务使用 Docker 网络网关监听，不映射公网端口。菜单地址默认从数据库 `settings.api_base_url` 读取并拼接 `/sub2api-model-status`，不再写死域名；也可用 `SUB2API_PUBLIC_BASE_URL` 或 `SUB2API_MODEL_STATUS_MENU_URL` 覆盖。页面通过该地址所在的反向代理或 Tunnel 发布，NewAPI Nginx 路由仍会按原配置维护，不重启 Sub2API。
- 页面资源部署到 `/root/sub2api-manual/model-status`，服务由 `sub2api-model-status-ui.service` 管理。首次菜单备份保存在 `settings.sub2api_model_status_menu_backup`；Nginx 配置备份为 `nginx.conf.before-sub2api-model-status`。部署时会停用旧的 Markdown 快照定时器。重复执行保持幂等；`--remove` 会移除本功能菜单和 Nginx 路由，并停止状态服务，保留资源和备份。
- `deploy` 会安装 `sub2api.sh` 及相邻 `sub2api-model-status/` 资源。`model-status-page` 默认从 `settings.api_base_url` 生成页面地址；可用 `SUB2API_PUBLIC_BASE_URL` 指定公共基地址，或用 `SUB2API_MODEL_STATUS_MENU_URL` 指定完整的 `/sub2api-model-status` 地址（支持域名、IPv4/IPv6 和端口）。`SUB2API_MODEL_STATUS_NGINX_CONF` 覆盖 NewAPI Nginx 配置路径，`SUB2API_MODEL_STATUS_PORT` 覆盖状态服务监听端口。部署要求服务器上有运行中的 `sub2api`、`new-api-proxy`、Docker 和 systemd。
- `deploy` 只安装快捷命令，不要求 Compose 文件已存在；可用 `SUB2API_INSTALL_PATH` 覆盖安装路径。

## 常见组合

aria2 直接下载到 WebDAV 挂载目录：

```bash
bash mount_webdav.sh install
bash mount_webdav.sh tip
```

aria2 本地下载，完成后手动上传远端：

```bash
bash a2up.sh install
bash a2up.sh scan-run
bash a2up.sh scan-status
```

WebDAV 路径之间中转搬运：

```bash
bash webdav_copyto_relay.sh install
bash webdav_copyto_relay.sh start
bash webdav_copyto_relay.sh status
```

暴露本地服务：

```bash
bash cf.sh install
bash cf.sh login
bash cf.sh create myweb http://127.0.0.1:8080
bash cf.sh enable myweb
```

部署代理服务和 Web 面板：

```bash
sudo bash mihomo.sh install
sudo bash mihomo.sh sub <订阅链接>
sudo bash mihomo.sh status
```

部署机器人守护：

```bash
bash astr.sh deploy
astr install
astr update
astr start

bash napcat.sh deploy
napcat install
napcat patch
napcat -q <QQ号> start
```

管理 Docker Compose 应用：

```bash
bash newapi.sh deploy
newapi status
newapi update

bash sub2api.sh deploy
sub2api status
sub2api update
```

## 依赖速查

| 脚本 | 主要依赖 |
| --- | --- |
| `a2up.sh` | `systemd`, `aria2`, `rclone`, `curl`, `jq` |
| `mount_webdav.sh` | `systemd`, `rclone`, `fuse3` |
| `webdav_copyto_relay.sh` | `rclone`, `bash`, `sudo/root` |
| `cf.sh` | `systemd`, `cloudflared`, `curl` 或 `wget` |
| `mihomo.sh` | `systemd`, `curl`, `wget`, `unzip`, `tar`, `gzip`, `file` |
| `astr.sh` | `git`, `python3`（Python 3.13）, `python3-venv`, `pip`, `screen` |
| `napcat.sh` | `curl`, `git`, `node/npm`, `make/gcc`, `xvfb`, `screen`, `qq` |
| `newapi.sh` | `docker`, Docker Compose plugin, `tar` |
| `sub2api.sh` | `docker`, Docker Compose plugin, `pg_dump` inside PostgreSQL container |

## 开发与校验

本仓库按阶段迭代优化。每个阶段结束前需要运行本地校验、更新阶段文档，并通过 Git 提交固定结果。

常用开发命令：

```bash
make validate
make test
make lint
make format
```

说明：

- `make validate` 会动态发现仓库内的 `.sh` 文件并执行 `bash -n`，随后运行回归测试。
- 如果本机安装了 `shellcheck` 和 `shfmt`，`make validate` 会自动执行可选 lint；缺失时会跳过。
- `make test` 会运行回归测试；如果安装了 `bats` / `bats-core`，会优先复用 bats 包装，否则使用 Bash fallback。
- `make lint` 等同严格模式，存在可选 lint 问题时返回失败。
- `make format` 复用成熟工具 `shfmt` 格式化脚本，不手写格式化器，并覆盖根目录、`scripts/`、`tests/` 下的 `.sh` 文件。
- 可以安装 `pre-commit` 后执行 `pre-commit install`，提交前会复用 `make validate`。
- 需要 YAML 结构化修改时优先复用 `yq`，缺失时保留脚本内 fallback。

## 备注

- `astrbot_install.sh` 已移除，当前 AstrBot 管理由 `astr.sh` 负责。
- `README.md` 按当前项目脚本重新整理，命令以脚本内 `usage` 为准。
