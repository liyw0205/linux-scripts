#!/usr/bin/env bash
# Sub2API 管理脚本（单文件备份版）
# 备份: 复制本文件即可
# 部署: bash /root/sub2api.sh deploy
# 或:   /root/sub2api.sh deploy
# 一键（无需 git，资源自动从 GitHub Release 下载）：
#   curl -fsSL https://github.com/liyw0205/linux-scripts/releases/latest/download/sub2api-bundle.tar.gz | tar -xz && sudo bash sub2api.sh deploy

set -euo pipefail

APP_DIR="${SUB2API_APP_DIR:-/root/sub2api-manual}"
COMPOSE_FILE="$APP_DIR/docker-compose.yml"
MAIN_SERVICE="sub2api"
POSTGRES_CONTAINER="sub2api-postgres"
DB_USER="sub2api"
DB_NAME="sub2api"
SUB2API_DATA_DIR="${SUB2API_DATA_DIR:-/app/data}"
SELF="${BASH_SOURCE[0]}"
MODEL_STATUS_MENU_URL="${SUB2API_MODEL_STATUS_MENU_URL:-}"
SUB2API_PUBLIC_BASE_URL="${SUB2API_PUBLIC_BASE_URL:-${SUB2API_BASE_URL:-}}"
MODEL_STATUS_NGINX_CONF="${SUB2API_MODEL_STATUS_NGINX_CONF:-/root/newapi-manual/inject/nginx.conf}"
MODEL_STATUS_PORT="${SUB2API_MODEL_STATUS_PORT:-8162}"
SUB2API_RELEASE_REPO="${SUB2API_RELEASE_REPO:-liyw0205/linux-scripts}"
SUB2API_ASSET_VERSION="${SUB2API_ASSET_VERSION:-}"
SUB2API_NO_AUTO_DOWNLOAD="${SUB2API_NO_AUTO_DOWNLOAD:-0}"
SUB2API_FORCE_ASSET_DOWNLOAD="${SUB2API_FORCE_ASSET_DOWNLOAD:-0}"
MODEL_STATUS_ASSET_FILES=(server.py index.html app.js styles.css nginx_patch.py refresh_menu.py)
INTEL_TEST_ASSET_FILES=(server.py runner.py index.html app.js styles.css nginx_patch.py tunnel_patch.py refresh_menu.py)
INTEL_TEST_MENU_URL="${SUB2API_INTEL_TEST_MENU_URL:-}"
INTEL_TEST_NGINX_CONF="${SUB2API_INTEL_TEST_NGINX_CONF:-$MODEL_STATUS_NGINX_CONF}"
INTEL_TEST_PORT="${SUB2API_INTEL_TEST_PORT:-8163}"
INTEL_TEST_WORKERS="${SUB2API_INTEL_TEST_WORKERS:-4}"

usage() {
  cat <<'EOF'
用法:
  sub2api start                 启动 Sub2API 服务栈
  sub2api stop                  停止 Sub2API 服务栈
  sub2api status                查看容器状态
  sub2api log                   查看日志，可传 -f 持续跟随
  sub2api restart               重启 Sub2API 应用容器
  sub2api update                备份数据库、拉取最新镜像并重建应用容器
  sub2api model-status          查看模型按账号渠道统计的成功率
    --hours N                   统计最近 N 小时，默认 24，范围 1-720
    --model NAME                只看指定模型
    --account ID                只看指定账号 ID
  sub2api model-status-page     部署交互式模型状态页（筛选、渠道详情、时间状态条）
    --remove                    移除页面菜单和反向代理路由，保留部署文件和备份
  sub2api intel-test-page       部署降智测试页（图标+菜单、后台异步测试、历史与定时计划）
    --remove                    移除菜单、Nginx/Tunnel 路由并停止独立服务，保留历史数据
    --skip-tunnel               不修改本地 Cloudflare Tunnel ingress 配置
  sub2api deploy                安装本脚本和配套页面资源到系统目录 (默认 /usr/local/bin/sub2api)

目录: 默认 /root/sub2api-manual，可用 SUB2API_APP_DIR 覆盖

资源获取：model-status-page / intel-test-page / deploy 会优先使用脚本旁的
sub2api-model-status、sub2api-intel-test 目录或 /usr/local/lib/sub2api 下已安装
资源；都没有时自动从 GitHub Release 下载 tar.gz（仅需 curl/wget，无需 git，
带 SHA256SUMS 校验）。相关环境变量：
  SUB2API_RELEASE_REPO          仓库（默认 liyw0205/linux-scripts）
  SUB2API_ASSET_VERSION         指定 Release tag（默认 latest）
  SUB2API_NO_AUTO_DOWNLOAD=1    禁止联网自动下载
  SUB2API_FORCE_ASSET_DOWNLOAD=1 强制重新从 Release 拉取
无 git 环境可直接下载整包：
  curl -fsSL https://github.com/liyw0205/linux-scripts/releases/latest/download/sub2api-bundle.tar.gz | tar -xz
EOF
}

die() {
  echo "sub2api: $*" >&2
  exit 1
}

compose() {
  docker compose --project-directory "$APP_DIR" -f "$COMPOSE_FILE" "$@"
}

require_stack() {
  [ -f "$COMPOSE_FILE" ] || die "compose file not found: $COMPOSE_FILE"
}

backup_database() {
  local ts backup_file
  ts="$(date '+%Y%m%d_%H%M%S')"
  backup_file="$APP_DIR/sub2api_backup_${ts}.sql"

  if docker ps --format '{{.Names}}' | grep -qx "$POSTGRES_CONTAINER"; then
    echo "Creating database backup: $backup_file"
    docker exec "$POSTGRES_CONTAINER" pg_dump -U "$DB_USER" -d "$DB_NAME" > "$backup_file"
  else
    echo "Postgres container is not running; skipping database backup." >&2
  fi
}

status_psql() {
  docker exec -i "$POSTGRES_CONTAINER" psql -X -q -v ON_ERROR_STOP=1 \
    -U "$DB_USER" -d "$DB_NAME" "$@"
}

setting_value() {
  local key="$1"
  docker exec -i "$POSTGRES_CONTAINER" psql -X -q -A -t -v ON_ERROR_STOP=1 \
    -U "$DB_USER" -d "$DB_NAME" -c \
    "SELECT value FROM settings WHERE key = '$key' LIMIT 1" 2>/dev/null | head -n 1
}

asset_dir_complete() {
  local dir="$1"
  shift
  [ -d "$dir" ] || return 1
  local f
  for f in "$@"; do
    [ -f "$dir/$f" ] || return 1
  done
  return 0
}

fetch_release_asset() {
  # $1 = component tarball name (sub2api-intel-test | sub2api-model-status)
  # $2 = install dir; remaining args = required files inside the archive
  local component="$1" install_dir="$2"
  shift 2
  local required=("$@")
  [ "$SUB2API_NO_AUTO_DOWNLOAD" = "1" ] && return 1
  if ! command -v curl >/dev/null 2>&1 && ! command -v wget >/dev/null 2>&1; then
    echo "提示：本机没有 curl 或 wget，无法自动下载 $component 资源；请手动放置到 $install_dir" >&2
    return 1
  fi
  local url
  if [ -n "$SUB2API_ASSET_VERSION" ]; then
    url="https://github.com/$SUB2API_RELEASE_REPO/releases/download/$SUB2API_ASSET_VERSION/$component.tar.gz"
  else
    url="https://github.com/$SUB2API_RELEASE_REPO/releases/latest/download/$component.tar.gz"
  fi
  echo "本地未找到 $component 资源，正在从 GitHub Release 下载：$url" >&2
  local tmp
  tmp="$(mktemp -d "${TMPDIR:-/tmp}/sub2api-asset.XXXXXX")"
  local ok=0
  if command -v curl >/dev/null 2>&1; then
    curl -fL --retry 3 --connect-timeout 15 -o "$tmp/$component.tar.gz" "$url" && ok=1
  else
    wget -q -O "$tmp/$component.tar.gz" "$url" && ok=1
  fi
  if [ "$ok" != "1" ]; then
    echo "下载失败：$url（可设置 SUB2API_ASSET_VERSION 指定版本，或手动放置资源目录）" >&2
    rm -rf -- "$tmp"
    return 1
  fi
  if command -v sha256sum >/dev/null 2>&1; then
    local sums_url="${url%/$component.tar.gz}/SHA256SUMS"
    if command -v curl >/dev/null 2>&1; then
      curl -fsSL --retry 2 --connect-timeout 10 -o "$tmp/SHA256SUMS" "$sums_url" 2>/dev/null || true
    else
      wget -q -O "$tmp/SHA256SUMS" "$sums_url" 2>/dev/null || true
    fi
    if [ -s "$tmp/SHA256SUMS" ] && grep -q "$component.tar.gz" "$tmp/SHA256SUMS"; then
      local want got
      want="$(awk -v f="$component.tar.gz" '$2==f || $2=="*"f {print $1; exit}' "$tmp/SHA256SUMS")"
      got="$(sha256sum "$tmp/$component.tar.gz" | awk '{print $1}')"
      if [ -n "$want" ] && [ "$want" != "$got" ]; then
        echo "SHA256 校验失败：$component，已拒绝使用下载包" >&2
        rm -rf -- "$tmp"
        return 1
      fi
    fi
  fi
  tar -xzf "$tmp/$component.tar.gz" -C "$tmp" || { rm -rf -- "$tmp"; return 1; }
  local src="$tmp/$component"
  [ -d "$src" ] || src="$tmp"
  local f
  for f in "${required[@]}"; do
    if [ ! -f "$src/$f" ]; then
      echo "下载的 $component 包缺少文件：$f" >&2
      rm -rf -- "$tmp"
      return 1
    fi
  done
  install -d -m 0755 "$install_dir"
  ( cd "$src" && tar -cf - . ) | ( cd "$install_dir" && tar -xf - )
  rm -rf -- "$tmp"
  printf '%s\n' "$install_dir"
}

resolve_asset_dir() {
  # $1 = component name; $2 = env override value; $3 = adjacent dir; $4 = installed dir; rest = required files
  local component="$1" env_dir="$2" adjacent="$3" installed="$4"
  shift 4
  local required=("$@")
  if [ -n "$env_dir" ]; then
    printf '%s\n' "$env_dir"
    return 0
  fi
  if [ "$SUB2API_FORCE_ASSET_DOWNLOAD" = "1" ]; then
    fetch_release_asset "$component" "$installed" "${required[@]}"
    return $?
  fi
  if asset_dir_complete "$adjacent" "${required[@]}"; then
    printf '%s\n' "$adjacent"
    return 0
  fi
  if asset_dir_complete "$installed" "${required[@]}"; then
    printf '%s\n' "$installed"
    return 0
  fi
  fetch_release_asset "$component" "$installed" "${required[@]}"
}

normalize_public_base_url() {
  python3 - "$1" <<'PY'
from urllib.parse import urlsplit, urlunsplit
import ipaddress
import sys

raw = sys.argv[1].strip()
try:
    parsed = urlsplit(raw)
    host = parsed.hostname
    # Accessing .port validates malformed ports as well as the URL shape.
    port = parsed.port
except ValueError:
    raise SystemExit(1)
if parsed.scheme not in {"http", "https"} or not parsed.netloc or not host:
    raise SystemExit(1)
if parsed.username is not None or parsed.password is not None or parsed.query or parsed.fragment:
    raise SystemExit(1)
try:
    ipaddress.ip_address(host)
except ValueError:
    if any(ch.isspace() for ch in host) or "/" in host or "\\" in host:
        raise SystemExit(1)
if port is not None and not (1 <= port <= 65535):
    raise SystemExit(1)
print(urlunsplit((parsed.scheme, parsed.netloc, "", "", "")).rstrip("/"))
PY
}

normalize_model_status_menu_url() {
  python3 - "$1" <<'PY'
from urllib.parse import urlsplit, urlunsplit
import ipaddress
import sys

raw = sys.argv[1].strip()
try:
    parsed = urlsplit(raw)
    host = parsed.hostname
    port = parsed.port
except ValueError:
    raise SystemExit(1)
if parsed.scheme not in {"http", "https"} or not parsed.netloc or not host:
    raise SystemExit(1)
if parsed.username is not None or parsed.password is not None or parsed.query or parsed.fragment:
    raise SystemExit(1)
if parsed.path.rstrip("/") not in {"/sub2api-model-status", "/model-status"}:
    raise SystemExit(1)
try:
    ipaddress.ip_address(host)
except ValueError:
    if any(ch.isspace() for ch in host) or "/" in host or "\\" in host:
        raise SystemExit(1)
if port is not None and not (1 <= port <= 65535):
    raise SystemExit(1)
origin = urlunsplit((parsed.scheme, parsed.netloc, "", "", ""))
print(origin.rstrip("/") + "/model-status")
PY
}

model_status_menu_origin() {
  python3 - "$1" <<'PY'
from urllib.parse import urlsplit, urlunsplit
import sys
parsed = urlsplit(sys.argv[1])
print(urlunsplit((parsed.scheme, parsed.netloc, "", "", "")))
PY
}

model_status_menu_host() {
  python3 - "$1" <<'PY'
from urllib.parse import urlsplit
import sys
host = urlsplit(sys.argv[1]).hostname
if not host:
    raise SystemExit(1)
print(f"[{host}]" if ":" in host else host)
PY
}

resolve_model_status_menu_url() {
  local base raw
  if [ -n "$MODEL_STATUS_MENU_URL" ]; then
    MODEL_STATUS_MENU_URL="$(normalize_model_status_menu_url "$MODEL_STATUS_MENU_URL")" \
      || die "SUB2API_MODEL_STATUS_MENU_URL must be an HTTP(S) /model-status URL"
    return
  fi

  base="$SUB2API_PUBLIC_BASE_URL"
  if [ -z "$base" ]; then
    raw="$(setting_value api_base_url || true)"
    # Older deployments may store the setting as a JSON string.
    raw="${raw#\"}"
    raw="${raw%\"}"
    base="$raw"
  fi
  base="$(normalize_public_base_url "$base" 2>/dev/null || true)"
  [ -n "$base" ] || die "无法确定 Sub2API 公共地址，请设置 SUB2API_PUBLIC_BASE_URL 或 SUB2API_MODEL_STATUS_MENU_URL"
  MODEL_STATUS_MENU_URL="$base/model-status"
}

model_status_sql() {
  cat <<'SQL'
BEGIN READ ONLY;
SET LOCAL statement_timeout = '30s';
WITH events AS (
  SELECT id, api_key_id, account_id, created_at, false AS failed,
    CASE WHEN BTRIM(request_id) LIKE 'local:%' THEN 'request:' || SUBSTRING(BTRIM(request_id) FROM 7)
         ELSE COALESCE('request:' || NULLIF(BTRIM(request_id), ''), 'usage:' || id)
    END AS request_key,
    COALESCE(NULLIF(BTRIM(requested_model), ''), NULLIF(BTRIM(model), '')) AS model_name
  FROM usage_logs
  WHERE created_at >= NOW() - make_interval(hours => :'hours'::integer)
    AND created_at < NOW()
  UNION ALL
  SELECT id, api_key_id, account_id, created_at, true AS failed,
    CASE WHEN request_type = 3 THEN 'ws-error:' || id
         WHEN NULLIF(BTRIM(client_request_id), '') IS NOT NULL THEN 'request:client:' || BTRIM(client_request_id)
         ELSE COALESCE('request:' || NULLIF(BTRIM(request_id), ''), 'error:' || id)
    END AS request_key,
    COALESCE(NULLIF(BTRIM(requested_model), ''), NULLIF(BTRIM(model), '')) AS model_name
  FROM ops_error_logs
  WHERE created_at >= NOW() - make_interval(hours => :'hours'::integer)
    AND created_at < NOW()
    AND (COALESCE(status_code, 0) >= 400 OR error_type = 'cyber_policy')
    AND NOT COALESCE(is_count_tokens, false)
), requests AS (
  -- A terminal error takes precedence over a billed usage row for the same request.
  SELECT DISTINCT ON (api_key_id, request_key, model_name)
    account_id, model_name, failed, created_at
  FROM events
  WHERE model_name IS NOT NULL
  ORDER BY api_key_id, request_key, model_name, failed DESC, created_at DESC, id DESC
), totals AS (
  SELECT account_id, model_name,
    COUNT(*)::bigint AS request_count,
    COUNT(*) FILTER (WHERE NOT failed)::bigint AS success_count,
    COUNT(*) FILTER (WHERE failed)::bigint AS error_count,
    MAX(created_at) AS last_request_at
  FROM requests
  WHERE (:'model_filter' = '' OR model_name = :'model_filter')
    AND (:'account_filter' = '' OR account_id = NULLIF(:'account_filter', '')::bigint)
  GROUP BY account_id, model_name
), enriched AS (
  SELECT t.*,
    CASE
      WHEN a.id IS NOT NULL THEN a.name || ' (#' || a.id || ')'
      WHEN t.account_id IS NULL THEN '未归属账号'
      ELSE '已删除账号 (#' || t.account_id || ')'
    END AS account_name,
    COALESCE(a.platform, '-') AS platform,
    CASE
      WHEN t.account_id IS NULL THEN '未知'
      WHEN a.id IS NULL THEN '已删除'
      WHEN a.status <> 'active' THEN a.status
      WHEN a.auto_pause_on_expired AND a.expires_at <= NOW() THEN '已过期'
      WHEN a.rate_limit_reset_at > NOW() THEN '限流中'
      WHEN a.overload_until > NOW() THEN '过载中'
      WHEN a.temp_unschedulable_until > NOW() THEN '临时禁用'
      WHEN NOT COALESCE(a.schedulable, false) THEN '不可调度'
      ELSE '正常'
    END AS account_status,
    ROUND(100.0 * t.success_count / t.request_count, 2) AS success_rate,
    CASE WHEN 100.0 * t.success_count / t.request_count >= 95 THEN '正常'
         WHEN 100.0 * t.success_count / t.request_count >= 80 THEN '不稳定'
         ELSE '故障' END AS model_status
  FROM totals t
  LEFT JOIN accounts a ON a.id = t.account_id AND a.deleted_at IS NULL
)
SQL

  cat <<'SQL'
SELECT model_name AS model, account_name AS account, platform,
  account_status, request_count AS requests, success_count AS success,
  error_count AS errors, success_rate || '%' AS success_rate,
  model_status AS window_status, last_request_at
FROM enriched
ORDER BY model_name, request_count DESC, account_name;
COMMIT;
SQL
}

model_status_menu() {
  local usage_details_url
  resolve_model_status_menu_url
  usage_details_url="${MODEL_STATUS_MENU_URL%/}/usage-details"
  status_psql -v action="$1" -v menu_url="$MODEL_STATUS_MENU_URL" -v details_url="$usage_details_url" <<'SQL'
BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '10s';
LOCK TABLE settings IN SHARE ROW EXCLUSIVE MODE;
SELECT set_config('sub2api.model_status_action', :'action', true);
SELECT set_config('sub2api.model_status_menu_url', :'menu_url', true);
SELECT set_config('sub2api.usage_details_menu_url', :'details_url', true);
DO $$
DECLARE
  items jsonb;
  original text;
  item jsonb;
  action text := current_setting('sub2api.model_status_action');
  menu_url text := current_setting('sub2api.model_status_menu_url');
  details_url text := current_setting('sub2api.usage_details_menu_url');
BEGIN
  SELECT value INTO original FROM settings WHERE key = 'custom_menu_items';
  items := CASE WHEN original IS NULL OR BTRIM(original) = '' THEN '[]'::jsonb ELSE original::jsonb END;
  IF jsonb_typeof(items) IS DISTINCT FROM 'array' THEN
    RAISE EXCEPTION 'custom_menu_items must be an array; existing setting has not been changed';
  END IF;
  FOR item IN SELECT value FROM jsonb_array_elements(items) LOOP
    IF jsonb_typeof(item) IS DISTINCT FROM 'object' THEN
      RAISE EXCEPTION 'custom_menu_items contains a non-object entry';
    END IF;
    IF item->>'id' = 'sub2api-model-status' THEN
      IF item->>'url' IS DISTINCT FROM 'md:sub2api-model-status'
         AND COALESCE(item->>'url', '') !~ '^https?://[^/[:space:]]+/(sub2api-model-status|model-status)/?$' THEN
        RAISE EXCEPTION 'menu ID sub2api-model-status is already used by a different page';
      END IF;
    ELSIF item->>'id' = 'sub2api-usage-details' THEN
      IF COALESCE(item->>'url', '') !~ '^https?://[^/[:space:]]+/(sub2api-model-status|model-status)/usage-details/?$' THEN
        RAISE EXCEPTION 'menu ID sub2api-usage-details is already used by a different page';
      END IF;
    ELSIF item->>'page_slug' = 'sub2api-model-status'
       OR item->>'url' = 'md:sub2api-model-status'
       OR item->>'page_slug' = 'sub2api-usage-details'
       OR item->>'url' = 'md:sub2api-usage-details'
       OR item->>'url' IN (menu_url, details_url) THEN
      RAISE EXCEPTION 'another menu references this slug; resolve the collision before publishing account statistics';
    END IF;
  END LOOP;

  IF action = 'check' THEN
    IF jsonb_array_length(items) - (
      SELECT COUNT(*) FROM jsonb_array_elements(items) e
      WHERE e->>'id' = 'sub2api-model-status'
    ) + 1 > 20 THEN
      RAISE EXCEPTION 'custom_menu_items has no room for the Sub2API model status entry';
    END IF;
    RETURN;
  END IF;

  -- Keep the first original menu for recovery, including whether the setting existed.
  INSERT INTO settings (key, value, updated_at)
    VALUES ('sub2api_model_status_menu_backup',
      jsonb_build_object('existed', original IS NOT NULL, 'value', original)::text, NOW())
    ON CONFLICT (key) DO NOTHING;
  SELECT COALESCE(jsonb_agg(e ORDER BY ord), '[]'::jsonb)
    INTO items FROM jsonb_array_elements(items) WITH ORDINALITY AS entries(e, ord)
    WHERE e->>'id' IS DISTINCT FROM 'sub2api-model-status';

  IF action = 'register' THEN
    IF jsonb_array_length(items) + 1 > 20 THEN
      RAISE EXCEPTION 'custom_menu_items has no room for the Sub2API model status entry';
    END IF;
    items := items || jsonb_build_array(
      jsonb_build_object(
        'id', 'sub2api-model-status', 'label', '模型状态', 'icon_svg',
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M22 12h-4l-3 9L9 3l-3 9H2"/></svg>',
        'url', menu_url,
        'visibility', 'admin', 'sort_order', 999, 'hide_open_button', true)
    );
  ELSIF action <> 'remove' THEN
    RAISE EXCEPTION 'invalid menu action';
  END IF;
  IF original IS NULL OR COALESCE(NULLIF(BTRIM(original), ''), '[]')::jsonb IS DISTINCT FROM items THEN
    INSERT INTO settings (key, value, updated_at) VALUES ('custom_menu_items', items::text, NOW())
      ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = EXCLUDED.updated_at;
  END IF;
END $$;
COMMIT;
SQL
}

model_status_command() {
  local command="$1" hours=24 model_filter="" account_filter=""
  shift
  while [ "$#" -gt 0 ]; do
    case "$1" in
      --hours|--model|--account)
        [ "$#" -ge 2 ] || die "$1 requires a value"
        case "$1" in
          --hours) hours="$2" ;;
          --model) model_filter="$2" ;;
          --account) account_filter="$2" ;;
        esac
        shift 2
        ;;
      -h|--help)
        echo "用法: sub2api $command [--hours 24] [--model NAME] [--account ID]"
        return
        ;;
      *) die "unknown $command option: $1" ;;
    esac
  done

  [[ "$hours" =~ ^0*([1-9][0-9]{0,2})$ ]] || die "--hours must be an integer from 1 to 720"
  hours="${BASH_REMATCH[1]}"
  (( hours <= 720 )) || die "--hours must be an integer from 1 to 720"
  if [ -n "$account_filter" ]; then
    [[ "$account_filter" =~ ^0*([1-9][0-9]{0,18})$ ]] || die "--account must be a positive bigint ID"
    account_filter="${BASH_REMATCH[1]}"
    if [ "${#account_filter}" -eq 19 ] && [[ "$account_filter" > "9223372036854775807" ]]; then
      die "--account exceeds the bigint ID range"
    fi
  fi
  require_stack
  model_status_sql table | status_psql -P pager=off -v hours="$hours" \
    -v model_filter="$model_filter" -v account_filter="$account_filter"
}

model_status_asset_dir() {
  local adjacent="$(cd "$(dirname "$SELF")" && pwd)/sub2api-model-status"
  resolve_asset_dir sub2api-model-status "${SUB2API_MODEL_STATUS_ASSET_DIR:-}" "$adjacent" \
    "${SUB2API_MODEL_STATUS_ASSET_INSTALL_DIR:-/usr/local/lib/sub2api/model-status}" "${MODEL_STATUS_ASSET_FILES[@]}"
}

remove_model_status_ui() {
  local asset_dir gateway
  asset_dir="$(model_status_asset_dir)"
  model_status_menu remove >/dev/null
  python3 "$asset_dir/refresh_menu.py"
  if systemctl list-unit-files --no-legend sub2api-model-status.timer 2>/dev/null | grep -q .; then
    systemctl disable --now sub2api-model-status.timer >/dev/null 2>&1 || true
    systemctl stop sub2api-model-status.service >/dev/null 2>&1 || true
  fi
  systemctl disable --now sub2api-model-status-ui.service >/dev/null 2>&1 || true
  if [ -f "$MODEL_STATUS_NGINX_CONF" ] && [ -f "$asset_dir/nginx_patch.py" ]; then
    python3 "$asset_dir/nginx_patch.py" remove "$MODEL_STATUS_NGINX_CONF"
    if docker inspect new-api-proxy >/dev/null 2>&1; then
      docker exec new-api-proxy nginx -t
      docker exec new-api-proxy nginx -s reload
    fi
  fi
  echo "已移除模型状态菜单和代理路由；服务文件与备份保留。"
}

install_model_status_ui() {
  local asset_dir target gateway file frame_ancestors
  asset_dir="$(model_status_asset_dir)" || die "找不到模型状态资源，且自动下载失败；请在本机放置 sub2api-model-status 目录、设置 SUB2API_MODEL_STATUS_ASSET_DIR，或联网后重试（无需 git，curl 即可）"
  target="$APP_DIR/model-status"
  [ -d "$asset_dir" ] || die "model status assets not found: $asset_dir"
  for file in server.py index.html app.js styles.css nginx_patch.py refresh_menu.py; do
    [ -f "$asset_dir/$file" ] || die "model status asset is missing: $file"
  done
  command -v systemctl >/dev/null || die "systemd is required to run the status service"
  command -v python3 >/dev/null || die "python3 is required"
  resolve_model_status_menu_url
  [[ "$MODEL_STATUS_PORT" =~ ^[0-9]{1,5}$ ]] && (( MODEL_STATUS_PORT > 0 && MODEL_STATUS_PORT <= 65535 )) \
    || die "SUB2API_MODEL_STATUS_PORT must be between 1 and 65535"
  require_stack
  docker inspect sub2api >/dev/null 2>&1 || die "Sub2API container is missing"
  docker inspect new-api-proxy >/dev/null 2>&1 || die "NewAPI proxy container is required to publish the HTTPS page"
  [ -f "$MODEL_STATUS_NGINX_CONF" ] || die "NewAPI Nginx config not found: $MODEL_STATUS_NGINX_CONF"
  docker inspect -f '{{.State.Running}}' sub2api | grep -qx true || die "Sub2API application container is not running"
  docker inspect -f '{{.State.Running}}' new-api-proxy | grep -qx true || die "NewAPI proxy container is not running"
  gateway="$(docker inspect -f '{{range .NetworkSettings.Networks}}{{println .Gateway}}{{end}}' new-api-proxy | awk 'NF {print; exit}')"
  [[ "$gateway" =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}$ ]] || die "cannot determine the NewAPI Docker network gateway"
  model_status_menu check >/dev/null

  # Stop the previous snapshot timer before replacing its menu target.
  systemctl disable --now sub2api-model-status.timer >/dev/null 2>&1 || true
  systemctl stop sub2api-model-status.service >/dev/null 2>&1 || true
  install -d -m 0755 "$target"
  install -m 0644 "$asset_dir/server.py" "$asset_dir/index.html" "$asset_dir/app.js" "$asset_dir/styles.css" "$target/"
  install -m 0644 "$asset_dir/nginx_patch.py" "$asset_dir/refresh_menu.py" "$target/"

  local frame_origin
  frame_origin="$(model_status_menu_origin "$MODEL_STATUS_MENU_URL")"
  local server_name
  server_name="$(model_status_menu_host "$MODEL_STATUS_MENU_URL")" || die "cannot determine Sub2API model status host"
  frame_ancestors="${SUB2API_FRAME_ANCESTORS:-}"
  if [ -z "$frame_ancestors" ] && [ -f /etc/systemd/system/sub2api-model-status-ui.service ]; then
    frame_ancestors="$(sed -n 's/^Environment=SUB2API_FRAME_ANCESTORS=//p' /etc/systemd/system/sub2api-model-status-ui.service | head -n 1)"
  fi
  python3 - "$target" "$gateway" "$MODEL_STATUS_PORT" "$frame_origin" "$frame_ancestors" <<'PY'
import os
import re
import sys
from pathlib import Path

target, gateway, port, frame_origin, raw_ancestors = sys.argv[1:]
ancestors = [item.strip() for item in raw_ancestors.split(',') if item.strip()]
if any(not re.fullmatch(r"https?://(?:\*\.)?[A-Za-z0-9.-]+(?::[0-9]{1,5})?", item) for item in ancestors):
    raise SystemExit('SUB2API_FRAME_ANCESTORS must be comma-separated HTTP(S) origins')
frame_ancestors = ','.join(ancestors)
unit = Path('/etc/systemd/system/sub2api-model-status-ui.service')
content = f"""[Unit]
Description=Sub2API interactive model status page
After=docker.service
Requires=docker.service

[Service]
Type=simple
User=root
WorkingDirectory={target}
Environment=SUB2API_STATUS_DIR={target}
Environment=SUB2API_AUTH_URL=http://127.0.0.1:6780/api/v1/auth/me
Environment=SUB2API_FRAME_ORIGIN={frame_origin}
Environment=SUB2API_FRAME_ANCESTORS={frame_ancestors}
Environment=SUB2API_STATUS_PATH_PREFIX=/model-status
Environment=LISTEN_HOST={gateway}
Environment=LISTEN_PORT={port}
Restart=always
RestartSec=3
UMask=0077
ExecStart=/usr/bin/python3 {target}/server.py

[Install]
WantedBy=multi-user.target
"""
temp = unit.with_suffix('.service.pending')
temp.write_text(content, encoding='utf-8')
os.chmod(temp, 0o644)
os.replace(temp, unit)
PY
  systemctl daemon-reload
  systemctl enable --now sub2api-model-status-ui.service
  systemctl restart sub2api-model-status-ui.service
  systemctl is-active --quiet sub2api-model-status-ui.service || die "model status service failed to start"
  python3 "$target/nginx_patch.py" install "$MODEL_STATUS_NGINX_CONF" --host "$gateway" --port "$MODEL_STATUS_PORT" --server-name "$server_name"
  if ! docker exec new-api-proxy nginx -t; then
    python3 "$target/nginx_patch.py" remove "$MODEL_STATUS_NGINX_CONF"
    docker exec new-api-proxy nginx -t >/dev/null 2>&1 || true
    die "Nginx rejected the model status routes; the managed route block was removed"
  fi
  docker exec new-api-proxy nginx -s reload
  curl -fsS --max-time 5 "http://$gateway:$MODEL_STATUS_PORT/" >/dev/null \
    || die "model status service is not reachable from the host"
  model_status_menu register >/dev/null
  python3 "$target/refresh_menu.py"
  echo "已部署交互式模型状态页: $MODEL_STATUS_MENU_URL"
  echo "Sub2API 应用容器未重启；管理员菜单刷新后即可使用。"
}

model_status_page_command() {
  if [ "${1:-}" = "--remove" ]; then
    [ "$#" -eq 1 ] || die "--remove cannot be combined with other options"
    require_stack
    remove_model_status_ui
    return
  fi
  if [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then
    echo "用法: sub2api model-status-page [--remove]"
    return
  fi
  [ "$#" -eq 0 ] || die "model-status-page no longer accepts snapshot filters; use the page controls"
  install_model_status_ui
}

normalize_intel_test_menu_url() {
  python3 - "$1" <<'PYURL'
from urllib.parse import urlsplit, urlunsplit
import ipaddress
import sys

raw = sys.argv[1].strip()
try:
    parsed = urlsplit(raw)
    host = parsed.hostname
    port = parsed.port
except ValueError:
    raise SystemExit(1)
if parsed.scheme not in {"http", "https"} or not parsed.netloc or not host:
    raise SystemExit(1)
if parsed.username is not None or parsed.password is not None or parsed.query or parsed.fragment:
    raise SystemExit(1)
if parsed.path.rstrip("/") not in {"/intel-test", "/sub2api-intel-test"}:
    raise SystemExit(1)
try:
    ipaddress.ip_address(host)
except ValueError:
    if any(ch.isspace() for ch in host) or "/" in host or "\\" in host:
        raise SystemExit(1)
if port is not None and not (1 <= port <= 65535):
    raise SystemExit(1)
origin = urlunsplit((parsed.scheme, parsed.netloc, "", "", ""))
print(origin.rstrip("/") + "/intel-test")
PYURL
}

resolve_intel_test_menu_url() {
  local base raw
  if [ -n "$INTEL_TEST_MENU_URL" ]; then
    INTEL_TEST_MENU_URL="$(normalize_intel_test_menu_url "$INTEL_TEST_MENU_URL")" \
      || die "SUB2API_INTEL_TEST_MENU_URL must be an HTTP(S) /intel-test URL"
    return
  fi

  base="$SUB2API_PUBLIC_BASE_URL"
  if [ -z "$base" ]; then
    raw="$(setting_value api_base_url || true)"
    raw="${raw#\"}"
    raw="${raw%\"}"
    base="$raw"
  fi
  base="$(normalize_public_base_url "$base" 2>/dev/null || true)"
  [ -n "$base" ] || die "无法确定 Sub2API 公共地址，请设置 SUB2API_PUBLIC_BASE_URL 或 SUB2API_INTEL_TEST_MENU_URL"
  INTEL_TEST_MENU_URL="$base/intel-test"
}

intel_test_menu() {
  local action="$1"
  resolve_intel_test_menu_url
  status_psql -v action="$action" -v menu_url="$INTEL_TEST_MENU_URL" <<'SQLMENU'
BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '10s';
LOCK TABLE settings IN SHARE ROW EXCLUSIVE MODE;
SELECT set_config('sub2api.intel_test_action', :'action', true);
SELECT set_config('sub2api.intel_test_menu_url', :'menu_url', true);
DO $$
DECLARE
  items jsonb;
  original text;
  item jsonb;
  action text := current_setting('sub2api.intel_test_action');
  menu_url text := current_setting('sub2api.intel_test_menu_url');
  icon_svg text := '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 5a3 3 0 1 0-5.997.125 4 4 0 0 0-2.526 5.77 4 4 0 0 0 .556 6.588A4 4 0 1 0 12 18Z"/><path d="M12 5a3 3 0 1 1 5.997.125 4 4 0 0 1 2.526 5.77 4 4 0 0 1-.556 6.588A4 4 0 1 1 12 18Z"/><path d="M15 13a4.5 4.5 0 0 1-3-4 4.5 4.5 0 0 1-3 4"/><path d="M17.599 6.5a3 3 0 0 0 .399-1.375"/><path d="M6.003 5.125A3 3 0 0 0 6.401 6.5"/><path d="M3.477 10.896a4 4 0 0 1 .585-.396"/><path d="M19.938 10.5a4 4 0 0 1 .585.396"/></svg>';
BEGIN
  SELECT value INTO original FROM settings WHERE key = 'custom_menu_items';
  items := CASE WHEN original IS NULL OR BTRIM(original) = '' THEN '[]'::jsonb ELSE original::jsonb END;
  IF jsonb_typeof(items) IS DISTINCT FROM 'array' THEN
    RAISE EXCEPTION 'custom_menu_items must be an array; existing setting has not been changed';
  END IF;
  FOR item IN SELECT value FROM jsonb_array_elements(items) LOOP
    IF jsonb_typeof(item) IS DISTINCT FROM 'object' THEN
      RAISE EXCEPTION 'custom_menu_items contains a non-object entry';
    END IF;
    IF item->>'id' = 'sub2api-intel-test' THEN
      IF item->>'url' IS DISTINCT FROM 'md:sub2api-intel-test'
         AND COALESCE(item->>'url', '') !~ '^https?://[^/[:space:]]+/(sub2api-intel-test|intel-test)/?$' THEN
        RAISE EXCEPTION 'menu ID sub2api-intel-test is already used by a different page';
      END IF;
    ELSIF item->>'page_slug' = 'sub2api-intel-test'
       OR item->>'url' = 'md:sub2api-intel-test'
       OR item->>'url' = menu_url THEN
      RAISE EXCEPTION 'another menu references the intel-test page URL or slug';
    END IF;
  END LOOP;

  IF action = 'check' THEN
    IF jsonb_array_length(items) - (
      SELECT COUNT(*) FROM jsonb_array_elements(items) e WHERE e->>'id' = 'sub2api-intel-test'
    ) + 1 > 20 THEN
      RAISE EXCEPTION 'custom_menu_items already has 20 entries';
    END IF;
    RETURN;
  END IF;

  INSERT INTO settings (key, value, updated_at)
    VALUES ('sub2api_intel_test_menu_backup',
      jsonb_build_object('existed', original IS NOT NULL, 'value', original)::text, NOW())
    ON CONFLICT (key) DO NOTHING;
  SELECT COALESCE(jsonb_agg(e ORDER BY ord), '[]'::jsonb)
    INTO items FROM jsonb_array_elements(items) WITH ORDINALITY AS entries(e, ord)
    WHERE e->>'id' IS DISTINCT FROM 'sub2api-intel-test';

  IF action = 'register' THEN
    IF jsonb_array_length(items) >= 20 THEN
      RAISE EXCEPTION 'custom_menu_items already has 20 entries';
    END IF;
    items := items || jsonb_build_array(jsonb_build_object(
      'id', 'sub2api-intel-test', 'label', '降智测试', 'icon_svg', icon_svg,
      'url', menu_url,
      'visibility', 'admin', 'sort_order', 1000, 'hide_open_button', true));
  ELSIF action <> 'remove' THEN
    RAISE EXCEPTION 'invalid intel-test menu action: %', action;
  END IF;
  IF original IS NULL OR COALESCE(NULLIF(BTRIM(original), ''), '[]')::jsonb IS DISTINCT FROM items THEN
    INSERT INTO settings (key, value, updated_at) VALUES ('custom_menu_items', items::text, NOW())
      ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, updated_at = EXCLUDED.updated_at;
  END IF;
END $$;
COMMIT;
SQLMENU
}

intel_test_asset_dir() {
  local adjacent="$(cd "$(dirname "$SELF")" && pwd)/sub2api-intel-test"
  resolve_asset_dir sub2api-intel-test "${SUB2API_INTEL_TEST_ASSET_DIR:-}" "$adjacent" \
    "${SUB2API_INTEL_TEST_ASSET_INSTALL_DIR:-/usr/local/lib/sub2api/intel-test}" "${INTEL_TEST_ASSET_FILES[@]}"
}

remove_intel_test_ui() {
  local asset_dir host_name="" resolved_menu_url=""
  asset_dir="$(intel_test_asset_dir)"
  # Resolve in a subshell so die/exit inside URL resolution can never abort cleanup.
  resolved_menu_url="$(resolve_intel_test_menu_url >/dev/null 2>&1 && printf '%s' "$INTEL_TEST_MENU_URL")" || resolved_menu_url=""
  if [ -n "$resolved_menu_url" ]; then
    host_name="$(python3 - "$resolved_menu_url" <<'PYRMHOST'
import sys
from urllib.parse import urlsplit
try:
    print(urlsplit(sys.argv[1]).hostname or "")
except ValueError:
    print("")
PYRMHOST
)"
  fi
  if [ -n "$resolved_menu_url" ] && docker inspect "$POSTGRES_CONTAINER" >/dev/null 2>&1; then
    INTEL_TEST_MENU_URL="$resolved_menu_url"
    ( intel_test_menu remove >/dev/null ) || echo "提示：菜单项移除未完成，请检查数据库" >&2
    if [ -f "$asset_dir/refresh_menu.py" ]; then
      python3 "$asset_dir/refresh_menu.py" || echo "提示：Sub2API 设置缓存稍后自动刷新" >&2
    fi
  fi
  systemctl disable --now sub2api-intel-test-ui.service >/dev/null 2>&1 || true
  if [ -f "$INTEL_TEST_NGINX_CONF" ] && [ -f "$asset_dir/nginx_patch.py" ]; then
    python3 "$asset_dir/nginx_patch.py" remove "$INTEL_TEST_NGINX_CONF"
    if docker inspect new-api-proxy >/dev/null 2>&1; then
      docker exec new-api-proxy nginx -t && docker exec new-api-proxy nginx -s reload
    fi
  fi
  if [ -n "$host_name" ] && [ -f "$asset_dir/tunnel_patch.py" ] && [ "${SUB2API_INTEL_SKIP_TUNNEL:-0}" != "1" ]; then
    python3 "$asset_dir/tunnel_patch.py" remove --domain "$host_name" || true
  fi
  echo "已移除降智测试菜单、Nginx/Tunnel 路由并停止独立测试服务；测试历史与备份保留在 $APP_DIR/intel-test/data。"
}

install_intel_test_ui() {
  local skip_tunnel=0
  if [ "${1:-}" = "--skip-tunnel" ]; then
    skip_tunnel=1
    shift
  fi
  [ "$#" -eq 0 ] || die "unknown intel-test-page option: $1"

  local asset_dir target gateway file frame_origin server_name frame_ancestors
  asset_dir="$(intel_test_asset_dir)" || die "找不到降智测试资源，且自动下载失败；请放置 sub2api-intel-test 目录、设置 SUB2API_INTEL_TEST_ASSET_DIR，或联网后重试（无需 git，curl 即可）"
  target="$APP_DIR/intel-test"
  [ -d "$asset_dir" ] || die "intel test assets not found: $asset_dir"
  for file in server.py runner.py index.html app.js styles.css nginx_patch.py tunnel_patch.py refresh_menu.py; do
    [ -f "$asset_dir/$file" ] || die "intel test asset is missing: $file"
  done
  command -v systemctl >/dev/null || die "systemd is required to run the intel test service"
  command -v python3 >/dev/null || die "python3 is required"
  require_stack
  docker inspect sub2api >/dev/null 2>&1 || die "Sub2API container is missing"
  docker inspect new-api-proxy >/dev/null 2>&1 || die "NewAPI proxy container is required to publish HTTPS routes"
  [ -f "$INTEL_TEST_NGINX_CONF" ] || die "NewAPI Nginx config not found: $INTEL_TEST_NGINX_CONF"
  docker inspect -f '{{.State.Running}}' sub2api | grep -qx true || die "Sub2API application container is not running"
  docker inspect -f '{{.State.Running}}' new-api-proxy | grep -qx true || die "NewAPI proxy container is not running"
  [[ "$INTEL_TEST_PORT" =~ ^[0-9]{1,5}$ ]] && (( INTEL_TEST_PORT > 0 && INTEL_TEST_PORT <= 65535 )) \
    || die "SUB2API_INTEL_TEST_PORT must be between 1 and 65535"
  [[ "$INTEL_TEST_WORKERS" =~ ^[0-9]{1,2}$ ]] && (( INTEL_TEST_WORKERS >= 1 && INTEL_TEST_WORKERS <= 16 )) \
    || die "SUB2API_INTEL_TEST_WORKERS must be between 1 and 16"

  gateway="$(docker inspect -f '{{range .NetworkSettings.Networks}}{{println .Gateway}}{{end}}' new-api-proxy | awk 'NF {print; exit}')"
  [[ "$gateway" =~ ^[0-9]{1,3}(\.[0-9]{1,3}){3}$ ]] || die "cannot determine Docker network gateway for new-api-proxy"
  [[ "$target" != *[[:space:]]* ]] || die "APP_DIR must not contain whitespace"

  resolve_intel_test_menu_url
  server_name="$(model_status_menu_host "$INTEL_TEST_MENU_URL")" || die "cannot determine intel test host"
  frame_origin="$(model_status_menu_origin "$INTEL_TEST_MENU_URL")"

  intel_test_menu check >/dev/null

  install -d -m 0755 "$target"
  install -d -m 0700 "$target/data"
  for file in server.py runner.py index.html app.js styles.css nginx_patch.py tunnel_patch.py refresh_menu.py; do
    install -m 0644 "$asset_dir/$file" "$target/$file"
  done

  frame_ancestors="${SUB2API_FRAME_ANCESTORS:-}"
  if [ -z "$frame_ancestors" ] && [ -f /etc/systemd/system/sub2api-model-status-ui.service ]; then
    frame_ancestors="$(sed -n 's/^Environment=SUB2API_FRAME_ANCESTORS=//p' /etc/systemd/system/sub2api-model-status-ui.service | head -n 1)"
  fi
  python3 - "$target" "$gateway" "$INTEL_TEST_PORT" "$frame_origin" "$frame_ancestors" "$INTEL_TEST_WORKERS" <<'PYUNIT'
import os
import re
import sys
from pathlib import Path

target, gateway, port, frame_origin, raw_ancestors, workers = sys.argv[1:]
ancestors = [item.strip() for item in raw_ancestors.split(',') if item.strip()]
if any(not re.fullmatch(r"https?://(?:\*\.)?[A-Za-z0-9.-]+(?::[0-9]{1,5})?", item) for item in ancestors):
    raise SystemExit('SUB2API_FRAME_ANCESTORS must be comma-separated HTTP(S) origins')
frame_ancestors = ','.join(ancestors)
unit = Path('/etc/systemd/system/sub2api-intel-test-ui.service')
content = f"""[Unit]
Description=Sub2API intelligence benchmark page (降智测试)
After=docker.service
Requires=docker.service

[Service]
Type=simple
User=root
WorkingDirectory={target}
Environment=SUB2API_INTEL_DIR={target}
Environment=SUB2API_INTEL_DATA_DIR={target}/data
Environment=SUB2API_INTEL_PUBLIC_PREFIX=/intel-test
Environment=SUB2API_AUTH_URL=http://127.0.0.1:6780/api/v1/auth/me
Environment=SUB2API_INTERNAL_URL=http://127.0.0.1:6780
Environment=SUB2API_FRAME_ORIGIN={frame_origin}
Environment=SUB2API_FRAME_ANCESTORS={frame_ancestors}
Environment=SUB2API_POSTGRES_CONTAINER=sub2api-postgres
Environment=LISTEN_HOST={gateway}
Environment=LISTEN_PORT={port}
Environment=SUB2API_INTEL_WORKERS={workers}
Restart=always
RestartSec=3
UMask=0077
ExecStart=/usr/bin/python3 {target}/server.py

[Install]
WantedBy=multi-user.target
"""
temp = unit.with_suffix('.service.pending')
temp.write_text(content, encoding='utf-8')
os.chmod(temp, 0o644)
os.replace(temp, unit)
PYUNIT

  systemctl daemon-reload
  systemctl enable sub2api-intel-test-ui.service >/dev/null 2>&1 || true
  systemctl restart sub2api-intel-test-ui.service
  local i
  for i in 1 2 3 4 5 6 7 8 9 10; do
    if systemctl is-active --quiet sub2api-intel-test-ui.service && \
       curl -fsS --max-time 3 "http://$gateway:$INTEL_TEST_PORT/healthz" >/dev/null 2>&1; then
      break
    fi
    sleep 1
  done
  systemctl is-active --quiet sub2api-intel-test-ui.service || die "sub2api-intel-test-ui.service failed to start; check: journalctl -u sub2api-intel-test-ui.service -n 50"

  python3 "$target/nginx_patch.py" install "$INTEL_TEST_NGINX_CONF" --host "$gateway" --port "$INTEL_TEST_PORT" --server-name "$server_name"
  if ! docker exec new-api-proxy nginx -t; then
    python3 "$target/nginx_patch.py" remove "$INTEL_TEST_NGINX_CONF"
    docker exec new-api-proxy nginx -t >/dev/null 2>&1 || true
    die "Nginx rejected the intel test routes; the managed block was removed"
  fi
  docker exec new-api-proxy nginx -s reload

  if [ "$skip_tunnel" -eq 0 ] && [ "${SUB2API_INTEL_SKIP_TUNNEL:-0}" != "1" ]; then
    python3 "$target/tunnel_patch.py" install --domain "$server_name" --service "http://$gateway:$INTEL_TEST_PORT"
  fi

  intel_test_menu register >/dev/null
  if ! python3 "$target/refresh_menu.py"; then
    echo "提示：菜单已写入数据库，Sub2API 设置缓存刷新失败，稍等片刻即可。" >&2
  fi

  echo "已部署降智测试页: $INTEL_TEST_MENU_URL"
  echo "侧边栏新增菜单：图标 + 降智测试（紧跟在模型状态下方）"
  echo "Sub2API 主容器未重启（仅重载了独立 Python 服务、Nginx reload 及 Tunnel 连接配置）。"
}

intel_test_page_command() {
  if [ "${1:-}" = "--remove" ]; then
    [ "$#" -eq 1 ] || die "--remove cannot be combined with other options"
    require_stack
    remove_intel_test_ui
    return
  fi
  if [ "${1:-}" = "-h" ] || [ "${1:-}" = "--help" ]; then
    echo "用法: sub2api intel-test-page [--skip-tunnel] | [--remove]"
    return
  fi
  install_intel_test_ui "$@"
}

deploy_sub2api() {
  local install_path="${SUB2API_INSTALL_PATH:-/usr/local/bin/sub2api}"
  local asset_target="${SUB2API_MODEL_STATUS_ASSET_INSTALL_DIR:-/usr/local/lib/sub2api/model-status}"
  local source_path="${SELF}"

  if [[ ! -f "${source_path}" ]]; then
    echo "无法定位脚本自身: ${source_path}" >&2
    return 1
  fi

  local intel_asset_target="${SUB2API_INTEL_TEST_ASSET_INSTALL_DIR:-/usr/local/lib/sub2api/intel-test}"
  install -d "$(dirname "${install_path}")"
  install -m 755 "${source_path}" "${install_path}"
  local base_dir="$(cd "$(dirname "$source_path")" && pwd)"
  local asset_source="$base_dir/sub2api-model-status"
  if asset_dir_complete "$asset_source" "${MODEL_STATUS_ASSET_FILES[@]}"; then
    install -d -m 0755 "$asset_target"
    for file in "${MODEL_STATUS_ASSET_FILES[@]}"; do
      install -m 0644 "$asset_source/$file" "$asset_target/$file"
    done
  elif asset_dir_complete "$asset_target" "${MODEL_STATUS_ASSET_FILES[@]}"; then
    echo "提示：脚本旁没有 sub2api-model-status，沿用已安装的 $asset_target 资源。"
  elif fetched="$(fetch_release_asset sub2api-model-status "$asset_target" "${MODEL_STATUS_ASSET_FILES[@]}")"; then
    echo "已从 GitHub Release 自动下载模型状态资源: $fetched"
  else
    echo "提示：未找到 sub2api-model-status 资源且自动下载失败，跳过模型状态资源安装。"
  fi

  local intel_source="$base_dir/sub2api-intel-test"
  local file
  if asset_dir_complete "$intel_source" "${INTEL_TEST_ASSET_FILES[@]}"; then
    install -d -m 0755 "$intel_asset_target"
    for file in "${INTEL_TEST_ASSET_FILES[@]}"; do
      install -m 0644 "$intel_source/$file" "$intel_asset_target/$file"
    done
  elif asset_dir_complete "$intel_asset_target" "${INTEL_TEST_ASSET_FILES[@]}"; then
    echo "提示：脚本旁没有 sub2api-intel-test，沿用已安装的 $intel_asset_target 资源。"
  elif fetched="$(fetch_release_asset sub2api-intel-test "$intel_asset_target" "${INTEL_TEST_ASSET_FILES[@]}")"; then
    echo "已从 GitHub Release 自动下载降智测试资源: $fetched"
  else
    die "intel test assets not found beside script: $intel_source（且自动下载失败）"
  fi
  echo "已部署到: ${install_path}"
  echo "模型状态页面资源: ${asset_target}（未覆盖已运行服务目录）"
  echo "降智测试页面资源: ${intel_asset_target}"
  echo "启用降智测试页请执行: sub2api intel-test-page"
  echo "可直接使用: sub2api <command>"
}

cmd="${1:-}"
case "$cmd" in
  start|stop|status|log|logs|restart|update)
    require_stack
    ;;
esac

case "$cmd" in
  start)
    compose up -d
    ;;
  stop)
    compose stop
    ;;
  status)
    compose ps
    ;;
  log|logs)
    shift || true
    if [ "$#" -eq 0 ]; then
      compose logs --tail=200 "$MAIN_SERVICE"
    else
      compose logs --tail=200 "$@" "$MAIN_SERVICE"
    fi
    ;;
  restart)
    compose restart "$MAIN_SERVICE"
    ;;
  update)
    backup_database
    compose pull "$MAIN_SERVICE"
    compose up -d "$MAIN_SERVICE"
    compose ps
    ;;
  model-status)
    model_status_command "$@"
    ;;
  model-status-page)
    model_status_page_command "${@:2}"
    ;;
  intel-test-page)
    intel_test_page_command "${@:2}"
    ;;
  deploy|self-install)
    deploy_sub2api
    ;;
  help|-h|--help|"")
    usage
    ;;
  *)
    usage >&2
    die "unknown command: $cmd"
    ;;
esac
