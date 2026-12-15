#!/usr/bin/env bash
# Run with PostgreSQL client/server binaries as an unprivileged user; no Docker or production DB.
set -euo pipefail
ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
for tool in initdb pg_ctl psql flock; do
  command -v "$tool" >/dev/null || { echo "SKIP: $tool is required"; exit 0; }
done
[ "$(id -u)" != 0 ] || { echo "SKIP: initdb requires an unprivileged user"; exit 0; }
STATUS_TEST_DIR="$(mktemp -d "${TMPDIR:-/tmp}/sub2api-status-test.XXXXXX")"
export STATUS_TEST_DIR
cleanup() {
  pg_ctl -D "$STATUS_TEST_DIR/pg" -m immediate stop >/dev/null 2>&1 || true
  rm -rf -- "$STATUS_TEST_DIR"
}
trap cleanup EXIT
initdb -D "$STATUS_TEST_DIR/pg" -A trust -U sub2api --no-locale -E UTF8 >/dev/null
pg_ctl -D "$STATUS_TEST_DIR/pg" -l "$STATUS_TEST_DIR/pg.log" \
  -o "-h '' -k $STATUS_TEST_DIR -p 55477 -F" -w start >/dev/null
export PGHOST="$STATUS_TEST_DIR" PGPORT=55477 PGUSER=sub2api PGDATABASE=postgres
export SUB2API_APP_DIR="$STATUS_TEST_DIR/stack" SUB2API_DATA_DIR="$STATUS_TEST_DIR/app-data"
mkdir -p "$SUB2API_APP_DIR"
touch "$SUB2API_APP_DIR/docker-compose.yml"

# Only replace the Docker transport; all queries run against a real isolated PostgreSQL.
docker() {
  case "$1" in
    compose) printf '%s\n' 'status-test-app' ;;
    cp)
      [ "${STATUS_TEST_FAIL_COPY:-0}" = 0 ] || return 91
      command cp -p -- "$2" "${3#status-test-app:}"
      ;;
    exec)
      shift
      if [ "${1:-}" = -i ]; then shift; fi
      local container="$1"
      shift
      if [ "$container" = sub2api-postgres ]; then
        [ "$1" = psql ] || return 92
        shift
        local args=()
        while [ "$#" -gt 0 ]; do
          case "$1" in -U|-d) shift 2 ;; *) args+=("$1"); shift ;; esac
        done
        command psql "${args[@]}" -At -F '|'
      else
        [ "$container" = status-test-app ] || return 93
        "$@"
      fi
      ;;
    *) return 94 ;;
  esac
}
export -f docker
sql() { psql -X -q -v ON_ERROR_STOP=1 "$@"; }
assert_sql() {
  [ "$(sql -Atc "$1")" = t ] || { echo "FAIL SQL: $1"; exit 1; }
}
assert_contains() {
  [[ "$1" == *"$2"* ]] || { printf 'FAIL: missing %s\n%s\n' "$2" "$1"; exit 1; }
}
expect_failure() {
  if "$@" >"$STATUS_TEST_DIR/failure.log" 2>&1; then
    echo "FAIL: unexpectedly succeeded: $*"
    exit 1
  fi
}
run() { bash "$ROOT_DIR/sub2api.sh" "$@"; }

sql <<'SQL'
CREATE TABLE accounts (
  id bigint PRIMARY KEY, name text, platform text DEFAULT 'openai',
  status text DEFAULT 'active', deleted_at timestamptz,
  schedulable boolean DEFAULT true, auto_pause_on_expired boolean DEFAULT true,
  expires_at timestamptz, rate_limit_reset_at timestamptz,
  overload_until timestamptz, temp_unschedulable_until timestamptz
);
CREATE TABLE usage_logs (
  id bigserial PRIMARY KEY, api_key_id bigint, account_id bigint,
  request_id text, requested_model text, model text,
  upstream_model text, upstream_response_model text, model_mapping_chain text,
  first_token_ms bigint, input_tokens bigint, output_tokens bigint,
  cache_read_tokens bigint, cache_creation_tokens bigint,
  cache_creation_5m_tokens bigint, cache_creation_1h_tokens bigint,
  cache_creation_30m_tokens bigint, cache_creation_12h_tokens bigint,
  duration_ms bigint, stream boolean DEFAULT false,
  created_at timestamptz DEFAULT NOW() - INTERVAL '1 minute'
);
CREATE TABLE ops_error_logs (
  LIKE usage_logs INCLUDING DEFAULTS,
  status_code integer, error_type text, is_count_tokens boolean DEFAULT false,
  client_request_id text, request_type smallint
);
CREATE TABLE settings (
  key text PRIMARY KEY, value text NOT NULL, updated_at timestamptz NOT NULL DEFAULT NOW()
);
INSERT INTO accounts (id, name) SELECT i, 'account-' || i FROM generate_series(1,8) i;
UPDATE accounts SET name = E'<img src=x onerror=alert(1)> & | account\n2', status = 'disabled' WHERE id=2;
UPDATE accounts SET deleted_at=NOW() WHERE id=3;
UPDATE accounts SET expires_at=NOW()-INTERVAL '1 hour' WHERE id=4;
UPDATE accounts SET rate_limit_reset_at=NOW()+INTERVAL '1 hour' WHERE id=5;
UPDATE accounts SET overload_until=NOW()+INTERVAL '1 hour' WHERE id=6;
UPDATE accounts SET temp_unschedulable_until=NOW()+INTERVAL '1 hour' WHERE id=7;
UPDATE accounts SET schedulable=false WHERE id=8;
INSERT INTO usage_logs (api_key_id,account_id,request_id,requested_model,model) VALUES
 (1,1,'ok-1',' gpt-6-luna ','upstream-model'),
 (1,1,'ok-1','gpt-6-luna','upstream-model'),
 (1,1,'ok-2','gpt-6-luna','gpt-6-luna'),
 (1,1,'billed-failure','gpt-6-luna','gpt-6-luna'),
 (2,1,'ok-1','gpt-6-luna','gpt-6-luna'),
 (1,3,'deleted','other','other'),
 (1,4,'s4','states','states'),
 (1,5,'s5','states','states'),
 (1,6,'s6','states','states'),
 (1,7,'s7','states','states'),
 (1,8,'s8','states','states'),
 (1,1,'legacy','   ','legacy-model'),
 (1,2,'escaped',E'<script>alert(1)</script>&|\nmodel','other'),
 (1,1,'no-model','',NULL);
INSERT INTO usage_logs (api_key_id,account_id,request_id,requested_model,model,upstream_model,model_mapping_chain) VALUES
 (1,1,'mapped-ok','mapped-model','mapped-model','mapped-upstream','mapped-model→mapped-upstream');
INSERT INTO ops_error_logs (api_key_id,account_id,request_id,requested_model,model,status_code,error_type,is_count_tokens) VALUES
 (1,2,'ok-1','gpt-6-luna','gpt-6-luna',200,'upstream_error',false),
 (1,2,'billed-failure','gpt-6-luna','gpt-6-luna',502,'upstream_error',false),
 (1,1,'fail','gpt-6-luna','gpt-6-luna',500,'upstream_error',false),
 (1,1,'fail','gpt-6-luna','gpt-6-luna',500,'upstream_error',false),
 (1,1,NULL,'gpt-6-luna','gpt-6-luna',500,'upstream_error',false),
 (1,1,NULL,'gpt-6-luna','gpt-6-luna',500,'upstream_error',false),
 (1,NULL,'unattributed','gpt-6-luna','gpt-6-luna',503,'routing_error',false),
 (1,1,'cyber','gpt-6-luna','gpt-6-luna',200,'cyber_policy',false),
 (1,1,'probe','gpt-6-luna','gpt-6-luna',500,'upstream_error',true),
 (1,1,'recovered-only','gpt-6-luna','gpt-6-luna',200,'upstream_error',false),
 (1,1,'legacy-error',NULL,'legacy-model',500,'upstream_error',false),
 (1,1,'non-sla-200','gpt-6-luna','gpt-6-luna',200,'upstream_error',false);
INSERT INTO ops_error_logs (api_key_id,account_id,request_id,requested_model,model,upstream_model,status_code,error_type,is_count_tokens) VALUES
 (1,1,'mapped-error','mapped-model','mapped-model','mapped-upstream',502,'upstream_error',false);
INSERT INTO usage_logs (api_key_id,account_id,request_id,model,created_at) VALUES
 (1,1,'old','outside-window',NOW()-INTERVAL '25 hours'),
 (1,1,'future','outside-window',NOW()+INTERVAL '1 hour');
INSERT INTO ops_error_logs (api_key_id,account_id,request_id,model,status_code,created_at) VALUES
 (1,1,'old-error','outside-window',500,NOW()-INTERVAL '25 hours'),
 (1,1,'future-error','outside-window',500,NOW()+INTERVAL '1 hour');
INSERT INTO settings (key,value) VALUES
 ('custom_menu_items','[{"id":"keep","label":"Existing","url":"md:existing","visibility":"admin"},{"label":"No ID","url":"https://example.test"}]'),
 ('api_base_url','https://sub.example.test:8443/');
INSERT INTO usage_logs (api_key_id,account_id,request_id,model)
SELECT 1,1,'threshold-95-'||i,'threshold-95' FROM generate_series(1,19) i;
INSERT INTO usage_logs (api_key_id,account_id,request_id,model)
SELECT 1,1,'threshold-80-'||i,'threshold-80' FROM generate_series(1,4) i;
INSERT INTO ops_error_logs (api_key_id,account_id,request_id,model,status_code) VALUES
 (1,1,'threshold-95-error','threshold-95',500), (1,1,'threshold-80-error','threshold-80',500);
INSERT INTO usage_logs (api_key_id,account_id,request_id,model) VALUES
 (1,1,'local:local-id','prefixed-ids'), (1,1,'client:client-id','prefixed-ids');
INSERT INTO ops_error_logs (api_key_id,account_id,request_id,client_request_id,model,status_code) VALUES
 (1,2,'local-id',NULL,'prefixed-ids',502), (1,2,'other-local-id','client-id','prefixed-ids',502);
INSERT INTO ops_error_logs (api_key_id,account_id,request_id,model,status_code,request_type) VALUES
 (1,1,'ws-connection-id','ws-errors',502,3), (1,1,'ws-connection-id','ws-errors',502,3);
SQL

out="$(run model-status --hours 00024 --model gpt-6-luna --account 0001)"
assert_contains "$out" '|7|3|4|42.86%|'
[ "$(printf '%s\n' "$out" | wc -l)" -eq 1 ]
out="$(run model-status --model legacy-model)"
assert_contains "$out" '|2|1|1|50.00%|'
assert_contains "$(run model-status --model threshold-95)" '|20|19|1|95.00%|正常|'
assert_contains "$(run model-status --model threshold-80)" '|5|4|1|80.00%|不稳定|'
assert_contains "$(run model-status --model mapped-model)" '|2|1|1|50.00%|'
assert_contains "$(run model-status --model prefixed-ids)" '|2|0|2|0.00%|'
assert_contains "$(run model-status --model ws-errors)" '|2|0|2|0.00%|'
[ -z "$(run model-status --model "x' OR 1=1 --")" ]
[ -z "$(run model-status --account 9223372036854775807)" ]
out="$(run model-status)"
[[ "$out" != *outside-window* ]]
for args in '--hours 0' '--hours 721' '--hours 9999999999999999999999' \
  '--hours x' '--account 0' '--account -1' '--account 9223372036854775808'; do
  read -r -a invalid <<<"$args"
  expect_failure run model-status "${invalid[@]}"
done
expect_failure run model-status --watch 60
expect_failure run model-status-page --watch 29
expect_failure run model-status-page --watch 99999999999999999999
expect_failure run model-status-page --remove --watch 60
echo 'PASS: request correlation, recovered errors, filters, and numeric boundaries'

menu() { bash -c 'source "$1" help >/dev/null; model_status_menu "$2"' sh "$ROOT_DIR/sub2api.sh" "$1"; }
menu register >/dev/null
assert_sql "SELECT jsonb_array_length(value::jsonb)=3 FROM settings WHERE key='custom_menu_items'"
assert_sql "SELECT value::jsonb->0->>'id'='keep' AND value::jsonb->1->>'label'='No ID' AND value::jsonb->2->>'visibility'='admin' FROM settings WHERE key='custom_menu_items'"
assert_sql "SELECT (value::jsonb->>'existed')::boolean AND jsonb_array_length((value::jsonb->>'value')::jsonb)=2 FROM settings WHERE key='sub2api_model_status_menu_backup'"
assert_sql "SELECT value::jsonb->2->>'url'='https://sub.example.test:8443/model-status' AND NOT (value::jsonb->2 ? 'page_slug') FROM settings WHERE key='custom_menu_items'"
menu register >/dev/null
assert_sql "SELECT jsonb_array_length(value::jsonb)=3 FROM settings WHERE key='custom_menu_items'"
menu remove >/dev/null
assert_sql "SELECT jsonb_array_length(value::jsonb)=2 FROM settings WHERE key='custom_menu_items'"
echo 'PASS: interactive URL menu, admin visibility, backup, idempotency/removal'

sql -c "UPDATE settings SET value='{}' WHERE key='custom_menu_items'"
expect_failure menu check
assert_sql "SELECT value='{}' FROM settings WHERE key='custom_menu_items'"
sql -c "UPDATE settings SET value='[{\"id\":\"public\",\"url\":\"md:sub2api-model-status\",\"visibility\":\"user\"}]' WHERE key='custom_menu_items'"
expect_failure menu check
sql -c "UPDATE settings SET value=(SELECT jsonb_agg(jsonb_build_object('id',i::text))::text FROM generate_series(1,20) i) WHERE key='custom_menu_items'"
expect_failure menu check
assert_sql "SELECT jsonb_array_length(value::jsonb)=20 FROM settings WHERE key='custom_menu_items'"
sql -c "UPDATE settings SET value='[{\"id\":\"sub2api-model-status\",\"url\":\"md:sub2api-model-status\",\"page_slug\":\"sub2api-model-status\"}]' WHERE key='custom_menu_items'"
menu register >/dev/null
assert_sql "SELECT jsonb_array_length(value::jsonb)=1 FROM settings WHERE key='custom_menu_items'"
assert_sql "SELECT NOT (value::jsonb->0 ? 'page_slug') AND value::jsonb->0->>'visibility'='admin' FROM settings WHERE key='custom_menu_items'"
echo 'PASS: malformed/full/public menus are rejected and Markdown menu is migrated'

python3 - "$ROOT_DIR" <<'PY'
import importlib.util
import json
import subprocess
import sys

spec = importlib.util.spec_from_file_location('status', sys.argv[1] + '/sub2api-model-status/server.py')
status = importlib.util.module_from_spec(spec)
spec.loader.exec_module(status)
result = subprocess.run(['psql', '-X', '-q', '-A', '-t', '-v', 'ON_ERROR_STOP=1', '-v', 'hours=24', '-v', 'slot_seconds=1800'],
                        input=status.QUERY, text=True, capture_output=True, check=True)
rows = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
payload = status.build_status(rows, 24)
models = {model['model_name']: model for model in payload['models']}
model = models['gpt-6-luna']
assert (model['total_requests'], model['success_count'], model['error_count'], model['channel_count']) == (9, 3, 6, 3), model
assert sum(slot['total_requests'] for slot in model['slot_data']) == model['total_requests']
assert sum(channel['total_requests'] for channel in model['channels']) == model['total_requests']
assert models['threshold-95']['current_status'] == 'green'
assert models['threshold-80']['current_status'] == 'yellow'
assert models['ws-errors']['error_count'] == 2
mapped = models['mapped-model']
assert mapped['total_requests'] == 2
mapping_totals = {entry['mapping_label']: entry['total_requests'] for entry in mapped['mappings']}
assert mapping_totals == {'mapped-model→mapped-upstream': 2}, mapping_totals
assert mapped['channels'][0]['mappings'][0]['upstream_model'] == 'mapped-upstream'
assert 'outside-window' not in models
states = {channel['account_status'] for model in models.values() for channel in model['channels']}
assert {'已删除', '已过期', '限流中', '过载中', '临时禁用', '不可调度', 'disabled'} <= states
assert len(status.build_status([], 24)['models']) == 0
print('PASS: interactive API totals, channel breakdown, timelines, thresholds, and account status')
PY
echo 'All Sub2API model status regression checks passed.'
