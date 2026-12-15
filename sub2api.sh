#!/usr/bin/env bash
# Sub2API 管理脚本（单文件备份版）
# 备份: 复制本文件即可
# 部署: bash /root/sub2api.sh deploy
# 或:   /root/sub2api.sh deploy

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
  sub2api deploy                将本脚本安装到系统命令 (默认 /usr/local/bin/sub2api)

目录: 默认 /root/sub2api-manual，可用 SUB2API_APP_DIR 覆盖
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
  resolve_model_status_menu_url
  status_psql -v action="$1" -v menu_url="$MODEL_STATUS_MENU_URL" <<'SQL'
BEGIN;
SET LOCAL lock_timeout = '5s';
SET LOCAL statement_timeout = '10s';
LOCK TABLE settings IN SHARE ROW EXCLUSIVE MODE;
SELECT set_config('sub2api.model_status_action', :'action', true);
SELECT set_config('sub2api.model_status_menu_url', :'menu_url', true);
DO $$
DECLARE
  items jsonb;
  original text;
  item jsonb;
  action text := current_setting('sub2api.model_status_action');
  menu_url text := current_setting('sub2api.model_status_menu_url');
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
    ELSIF item->>'page_slug' = 'sub2api-model-status'
       OR item->>'url' = 'md:sub2api-model-status' THEN
      RAISE EXCEPTION 'another menu references this slug; resolve the collision before publishing account statistics';
    END IF;
  END LOOP;

  IF action = 'check' THEN
    IF jsonb_array_length(items) >= 20 AND NOT EXISTS (
      SELECT 1 FROM jsonb_array_elements(items) e WHERE e->>'id' = 'sub2api-model-status'
    ) THEN
      RAISE EXCEPTION 'custom_menu_items already has 20 entries';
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
    IF jsonb_array_length(items) >= 20 THEN
      RAISE EXCEPTION 'custom_menu_items already has 20 entries';
    END IF;
    items := items || jsonb_build_array(jsonb_build_object(
      'id', 'sub2api-model-status', 'label', '模型状态', 'icon_svg', '',
      'url', menu_url,
      'visibility', 'admin', 'sort_order', 999, 'hide_open_button', true));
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
  if [ -n "${SUB2API_MODEL_STATUS_ASSET_DIR:-}" ]; then
    printf '%s\n' "$SUB2API_MODEL_STATUS_ASSET_DIR"
  elif [ -d "$adjacent" ]; then
    printf '%s\n' "$adjacent"
  else
    printf '%s\n' "${SUB2API_MODEL_STATUS_ASSET_INSTALL_DIR:-/usr/local/lib/sub2api/model-status}"
  fi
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
  asset_dir="$(model_status_asset_dir)"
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

deploy_sub2api() {
  local install_path="${SUB2API_INSTALL_PATH:-/usr/local/bin/sub2api}"
  local asset_target="${SUB2API_MODEL_STATUS_ASSET_INSTALL_DIR:-/usr/local/lib/sub2api/model-status}"
  local source_path="${SELF}"

  if [[ ! -f "${source_path}" ]]; then
    echo "无法定位脚本自身: ${source_path}" >&2
    return 1
  fi

  install -m 755 "${source_path}" "${install_path}"
  local asset_source="$(cd "$(dirname "$source_path")" && pwd)/sub2api-model-status"
  [ -d "$asset_source" ] || die "model status assets not found beside script: $asset_source"
  install -d -m 0755 "$asset_target"
  install -m 0644 "$asset_source"/server.py "$asset_source"/index.html \
    "$asset_source"/app.js "$asset_source"/styles.css "$asset_source"/nginx_patch.py "$asset_source"/refresh_menu.py "$asset_target/"
  echo "已部署到: ${install_path}"
  echo "模型状态页面资源: ${asset_target}"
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
