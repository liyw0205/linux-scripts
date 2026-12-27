# linux-scripts

Linux 运维脚本集合，主要面向 Debian / Ubuntu；部分脚本兼容其他发行版。需要 systemd 或 root 权限的脚本会在各自说明中注明。

完整文档索引见 [docs/README.md](docs/README.md)。

## 脚本索引

### 下载与 WebDAV

| 文件 | 用途 | 说明 |
| --- | --- | --- |
| aria2.html | aria2 RPC Web 管理页面 | [docs/aria2-web-ui.md](docs/aria2-web-ui.md) |
| a2up.sh | aria2 本地下载后手动扫描上传到 rclone | [docs/a2up.md](docs/a2up.md) |
| mount_webdav.sh | 使用 rclone mount 挂载 WebDAV 并管理 systemd 服务 | [docs/mount-webdav.md](docs/mount-webdav.md) |
| webdav_copyto_relay.sh | WebDAV 目录逐文件中转复制，不使用 mount | [docs/webdav-copyto-relay.md](docs/webdav-copyto-relay.md) |

### 网络与代理

| 文件 | 用途 | 说明 |
| --- | --- | --- |
| cf.sh | cloudflared Tunnel、DNS 和服务管理 | [docs/cloudflared.md](docs/cloudflared.md) |
| mihomo.sh | Mihomo 核心、订阅、代理端口和面板管理 | [docs/mihomo.md](docs/mihomo.md) |
| newapi-dns-restart.sh | 校验并更新 NewAPI 容器 DNS，然后重建应用容器 | [docs/newapi-dns-restart.md](docs/newapi-dns-restart.md) |
| sub2api-dns-update.sh | 校验并更新 Sub2API 容器 DNS，然后执行 Sub2API 更新 | [docs/sub2api-dns-update.md](docs/sub2api-dns-update.md) |

### 应用与机器人

| 文件 | 用途 | 说明 |
| --- | --- | --- |
| astr.sh | AstrBot 安装、更新和 screen 守护 | [docs/astrbot.md](docs/astrbot.md) |
| napcat.sh | NapCat / LinuxQQ 安装和 screen 守护 | [docs/napcat.md](docs/napcat.md) |
| newapi.sh | New API Docker Compose 服务栈管理 | [docs/newapi.md](docs/newapi.md) |
| sub2api.sh | Sub2API Docker Compose、统计命令、模型状态页和降智测试页管理 | [docs/sub2api.md](docs/sub2api.md) |
| sub2api-model-status/ | Sub2API 模型状态页的服务端、前端和部署辅助文件 | [docs/sub2api-model-status.md](docs/sub2api-model-status.md) |
| sub2api-intel-test/ | Sub2API 降智测试页（异步任务、历史、定时计划、沙箱预览） | [docs/sub2api-intel-test.md](docs/sub2api-intel-test.md) |

### 仓库维护

| 文件 | 用途 | 说明 |
| --- | --- | --- |
| scripts/validate.sh | Bash 语法检查和可选 ShellCheck / shfmt | [docs/validate.md](docs/validate.md) |
| scripts/test.sh | 仓库回归测试入口 | [docs/test.md](docs/test.md) |
| tests/ | 各功能的回归用例，由 scripts/test.sh 统一调用 | [docs/test.md](docs/test.md) |

## 一键命令

各脚本说明页提供对应的一键下载或部署命令。命令从 GitHub 的 main 分支读取；本地新增文件需要先推送到仓库，raw 文件地址才会生效。需要同目录资源的脚本会通过完整仓库安装，或通过 GitHub Release 发布资源包后自动下载。

sub2api.sh 附带模型状态页和降智测试页两组资源，推荐直接下载 Release 整包（无需 git）：

    tmp_dir="$(mktemp -d)" && curl -fsSL https://github.com/liyw0205/linux-scripts/releases/latest/download/sub2api-bundle.tar.gz | tar -xz -C "$tmp_dir" && sudo bash "$tmp_dir/sub2api.sh" deploy && rm -rf "$tmp_dir"

详见 [docs/sub2api.md](docs/sub2api.md)。

需要自部署或同目录资源的脚本会先下载到临时文件或克隆完整仓库，再执行；这样脚本能定位自身和配套资源。运行远程脚本前，先确认目标文件和命令参数。大多数服务管理脚本支持直接查看 help。

## 开发

    make validate
    make test
    make lint
    make format

make validate 运行 Bash 语法检查和回归测试；本机装有 shellcheck、shfmt 时也会检查。make lint 会将可选 lint 问题视为失败，make format 需要 shfmt。

项目维护记录见 [docs/development-progress.md](docs/development-progress.md) 和 [docs/session-handoff.md](docs/session-handoff.md)。
