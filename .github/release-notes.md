# Sub2API 管理脚本与页面资源

`sub2api.sh` 的 GitHub Release 打包，供**没有 git 的服务器**直接 `curl` 下载。

## 无 git 环境一键部署（推荐）

```bash
curl -fsSL https://github.com/liyw0205/linux-scripts/releases/latest/download/sub2api-bundle.tar.gz | tar -xz
sudo bash sub2api.sh deploy
sudo sub2api model-status-page   # 模型状态页
sudo sub2api intel-test-page     # 降智测试页
```

## 只装单个页面（脚本已在机器上，缺资源目录）

`sub2api.sh` 在找不到 `sub2api-model-status` / `sub2api-intel-test` 资源目录时，会自动从
GitHub Release 下载对应 tar.gz（仅需 curl/wget，带 SHA256SUMS 校验，无需 git）。
也可手动指定：

```bash
curl -fL -o /usr/local/lib/sub2api/intel-test.tar.gz \
  https://github.com/liyw0205/linux-scripts/releases/latest/download/sub2api-intel-test.tar.gz
```

## 本包内容

| 文件 | 说明 |
| --- | --- |
| `sub2api-bundle.tar.gz` | 完整包：`sub2api.sh` + 模型状态资源 + 降智测试资源 + 文档 |
| `sub2api-intel-test.tar.gz` | 降智测试页资源（server.py、runner.py、前端、nginx/tunnel 补丁脚本） |
| `sub2api-model-status.tar.gz` | 模型状态页资源 |
| `SHA256SUMS` | 以上三个包的 sha256 校验 |

## 相关环境变量

- `SUB2API_RELEASE_REPO`：下载来源仓库（默认 `liyw0205/linux-scripts`）
- `SUB2API_ASSET_VERSION`：固定 Release tag（默认 `latest`）
- `SUB2API_NO_AUTO_DOWNLOAD=1`：禁止自动联网下载
- `SUB2API_FORCE_ASSET_DOWNLOAD=1`：强制从 Release 重新拉取资源

推送 `sub2api-v*` 标签后由 `.github/workflows/sub2api-release.yml` 自动构建并发布本 Release。
