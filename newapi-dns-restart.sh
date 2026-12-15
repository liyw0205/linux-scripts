#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

APP_DIR="/root/newapi-manual"
COMPOSE_FILE="$APP_DIR/docker-compose.yml"
MANAGER="/usr/local/bin/newapi"
SERVICE="new-api"
check_only=false
compose_candidate=""
manager_candidate=""

log() {
  printf '[%s] %s\n' "$(date '+%F %T %z')" "$*"
}

die() {
  log "ERROR: $*" >&2
  exit 1
}

case "${1:-}" in
  --check) check_only=true; shift ;;
  "") ;;
  *) die "Usage: $0 [--check]" ;;
esac
[[ $# -eq 0 ]] || die "Usage: $0 [--check]"
[[ $EUID -eq 0 ]] || die "Run this script as root"
[[ -f "$COMPOSE_FILE" && -f "$MANAGER" ]] || die "NewAPI configuration or manager not found"
for tool in docker python3 flock curl; do
  command -v "$tool" >/dev/null || die "Required command not found: $tool"
done

exec 9>"$APP_DIR/.newapi-dns-restart.lock"
flock -n 9 || die "Another DNS/restart script is running"
compose_hash="$(sha256sum "$COMPOSE_FILE")"
manager_hash="$(sha256sum "$MANAGER")"
original_image="$(docker inspect --format '{{.Image}}' "$SERVICE")"
image_ref="$(python3 -c 'import sys,yaml; print(yaml.safe_load(open(sys.argv[1]))["services"][sys.argv[2]]["image"])' "$COMPOSE_FILE" "$SERVICE")"
[[ "$(docker image inspect --format '{{.Id}}' "$image_ref")" == "$original_image" ]] || die "Configured image differs from the running image; refusing an unintended image change"

compose_candidate="$(mktemp "$APP_DIR/.compose-dns.XXXXXX.yml")"
trap '[[ -z "$compose_candidate" ]] || rm -f -- "$compose_candidate"; [[ -z "$manager_candidate" ]] || rm -f -- "$manager_candidate"' EXIT
manager_candidate="$(mktemp /usr/local/bin/.newapi-dns.XXXXXX)"

python3 - "$COMPOSE_FILE" "$compose_candidate" "$MANAGER" "$manager_candidate" <<'PY'
import copy
import os
import stat
import sys
from pathlib import Path

import yaml
from yaml.nodes import MappingNode, ScalarNode, SequenceNode

compose_path, compose_candidate, manager_path, manager_candidate = sys.argv[1:]
dns = ["1.1.1.1", "1.0.0.1"]


def child(mapping, name):
    if not isinstance(mapping, MappingNode):
        raise SystemExit("Expected a YAML mapping")
    entries = [(k, v) for k, v in mapping.value if k.value == name]
    if len(entries) != 1:
        raise SystemExit(f"Expected exactly one {name!r} entry")
    return entries[0]


def save_candidate(source, destination, text):
    Path(destination).write_bytes(text.encode("utf-8"))
    metadata = os.stat(source)
    os.chmod(destination, stat.S_IMODE(metadata.st_mode))
    os.chown(destination, metadata.st_uid, metadata.st_gid)


text = Path(compose_path).read_bytes().decode("utf-8")
root = yaml.compose(text, Loader=yaml.SafeLoader)
_, services = child(root, "services")
service_key, service = child(services, "new-api")
if not isinstance(service, MappingNode) or service.flow_style or not service.value:
    raise SystemExit("Expected a nonempty block mapping for new-api")
if service.start_mark.index < service_key.end_mark.index:
    raise SystemExit("An aliased service cannot be edited safely")
entries = [(k, v) for k, v in service.value if k.value == "dns"]
if len(entries) > 1:
    raise SystemExit("Duplicate DNS entries")
if entries:
    key, value = entries[0]
    start, indent = key.start_mark.line, key.start_mark.column
    if value.start_mark.index < key.end_mark.index:
        end = start + 1
    elif isinstance(value, SequenceNode) and value.value:
        if not all(isinstance(item, ScalarNode) for item in value.value):
            raise SystemExit("DNS entries must be scalar addresses")
        end = value.value[-1].end_mark.line + 1
    elif isinstance(value, (ScalarNode, SequenceNode)):
        end = value.end_mark.line + 1
    else:
        raise SystemExit("Unsupported DNS value")
else:
    first_key = service.value[0][0]
    start = end = first_key.start_mark.line
    indent = first_key.start_mark.column
newline = "\r\n" if "\r\n" in text else "\n"
prefix = " " * indent
replacement = newline.join([prefix + "dns:", *(prefix + "  - " + ip for ip in dns), ""])
lines = text.splitlines(keepends=True)
updated = "".join(lines[:start]) + replacement + "".join(lines[end:])
expected = copy.deepcopy(yaml.safe_load(text))
expected["services"]["new-api"]["dns"] = dns
if yaml.safe_load(updated) != expected:
    raise SystemExit("Compose edit changed settings beyond the target DNS")

# The manager regenerates Compose files on start/update in both injection modes.
manager = Path(manager_path).read_bytes().decode("utf-8")
function_start = manager.index("\nensure_compose_for_inject_mode() {")
function_end = manager.index("\nremove_inject_runtime() {", function_start)
body = manager[function_start:function_end]
old = "    container_name: new-api\n    restart: unless-stopped\n"
new = "    container_name: new-api\n    dns:\n      - 1.1.1.1\n      - 1.0.0.1\n    restart: unless-stopped\n"
if body.count(old) + body.count(new) != 2:
    raise SystemExit("Unexpected NewAPI manager templates; refusing to modify them")
body = body.replace(old, new)
patched_manager = manager[:function_start] + body + manager[function_end:]
save_candidate(compose_path, compose_candidate, updated)
save_candidate(manager_path, manager_candidate, patched_manager)
PY

docker compose --project-directory "$APP_DIR" -f "$compose_candidate" config --quiet
bash -n "$manager_candidate"
log "Compose and manager validation passed; DNS: 1.1.1.1, 1.0.0.1"
if [[ "$check_only" == true ]]; then
  log "Check only: live configuration and containers were not changed"
  exit 0
fi

[[ "$(sha256sum "$COMPOSE_FILE")" == "$compose_hash" ]] || die "Compose changed during validation"
[[ "$(sha256sum "$MANAGER")" == "$manager_hash" ]] || die "Manager changed during validation"
backup_dir="$APP_DIR/.dns-restart-backups/$(date '+%Y%m%d_%H%M%S')_$$"
install -d -m 700 "$backup_dir"
cp -p -- "$COMPOSE_FILE" "$backup_dir/docker-compose.yml"
cp -p -- "$MANAGER" "$backup_dir/newapi"
printf '%s\n' "$original_image" > "$backup_dir/image.txt"
log "Configuration and manager backup: $backup_dir"
mv -- "$manager_candidate" "$MANAGER"
manager_candidate=""
mv -- "$compose_candidate" "$COMPOSE_FILE"
compose_candidate=""

docker compose --project-directory "$APP_DIR" -f "$COMPOSE_FILE" up -d --no-deps --pull never --no-build --force-recreate "$SERVICE"
[[ "$(docker inspect --format '{{.Image}}' "$SERVICE")" == "$original_image" ]] || die "Running image changed unexpectedly"
[[ "$(docker inspect --format '{{json .HostConfig.Dns}}' "$SERVICE")" == '["1.1.1.1","1.0.0.1"]' ]] || die "Container DNS verification failed"

# Static Nginx upstreams must resolve the application's IP again after recreation.
if [[ "$(docker inspect --format '{{.State.Running}}' new-api-proxy 2>/dev/null || true)" == true ]]; then
  docker exec new-api-proxy nginx -t
  docker exec new-api-proxy nginx -s reload
fi
for ((attempt = 1; attempt <= 30; attempt++)); do
  if curl --fail --silent --output /dev/null --max-time 3 http://127.0.0.1:5999/api/status; then
    log "NewAPI is responding; original image retained and container DNS verified"
    "$MANAGER" status
    exit 0
  fi
  sleep 1
done
die "NewAPI readiness check timed out; configuration backup is in $backup_dir"
