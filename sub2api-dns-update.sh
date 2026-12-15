#!/usr/bin/env bash
set -Eeuo pipefail
umask 077

APP_DIR="/root/sub2api-manual"
COMPOSE_FILE="$APP_DIR/docker-compose.yml"
MAIN_SERVICE="sub2api"
check_only=false
delay=0
candidate=""

log() {
  printf '[%s] %s\n' "$(date '+%F %T %z')" "$*"
}

die() {
  log "ERROR: $*" >&2
  exit 1
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --check)
      check_only=true
      shift
      ;;
    --delay)
      [[ $# -ge 2 && "$2" =~ ^[0-9]+$ ]] || die "--delay requires seconds"
      delay="$2"
      shift 2
      ;;
    *)
      die "Usage: $0 [--check] [--delay SECONDS]"
      ;;
  esac
done

[[ $EUID -eq 0 ]] || die "Run this script as root"
[[ -f "$COMPOSE_FILE" ]] || die "Compose file not found: $COMPOSE_FILE"
for tool in docker python3 flock sub2api; do
  command -v "$tool" >/dev/null || die "Required command not found: $tool"
done
python3 -c 'import yaml' || die "Python PyYAML is required"

exec 9>"$APP_DIR/.sub2api-dns-update.lock"
flock -n 9 || die "Another DNS/update script is running"

if [[ "$check_only" == false && "$delay" != 0 ]]; then
  log "Waiting $delay seconds before changing configuration"
  sleep "$delay"
fi

original_hash="$(sha256sum "$COMPOSE_FILE")"
candidate="$(mktemp "$APP_DIR/.compose-dns.XXXXXX.yml")"
trap '[[ -z "$candidate" ]] || rm -f -- "$candidate"' EXIT

python3 - "$COMPOSE_FILE" "$candidate" "$MAIN_SERVICE" <<'PY'
import os
import stat
import sys
from pathlib import Path

import yaml
from yaml.nodes import MappingNode, ScalarNode, SequenceNode

source, destination, service_name = sys.argv[1:]
text = Path(source).read_bytes().decode("utf-8")
root = yaml.compose(text, Loader=yaml.SafeLoader)


def child(mapping, name):
    if not isinstance(mapping, MappingNode):
        raise SystemExit("Expected a YAML mapping")
    entries = [(key, value) for key, value in mapping.value if key.value == name]
    if len(entries) != 1:
        raise SystemExit(f"Expected exactly one {name!r} entry")
    return entries[0]


_, services = child(root, "services")
service_key, service = child(services, service_name)
if not isinstance(service, MappingNode) or service.flow_style or not service.value:
    raise SystemExit("The target service must be a nonempty block mapping")
if service.start_mark.index < service_key.end_mark.index:
    raise SystemExit("An aliased service cannot be edited safely")

entries = [(key, value) for key, value in service.value if key.value == "dns"]
if len(entries) > 1:
    raise SystemExit("Duplicate dns entries are not supported")

# YAML node positions restrict the edit to this service's DNS block.
lines = text.splitlines(keepends=True)
if entries:
    key, value = entries[0]
    start = key.start_mark.line
    indent = key.start_mark.column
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
replacement = newline.join(
    [prefix + "dns:", prefix + "  - 1.1.1.1", prefix + "  - 1.0.0.1", ""]
)
updated = "".join(lines[:start]) + replacement + "".join(lines[end:])
document = yaml.safe_load(updated)
if document["services"][service_name]["dns"] != ["1.1.1.1", "1.0.0.1"]:
    raise SystemExit("DNS verification failed")
Path(destination).write_bytes(updated.encode("utf-8"))
metadata = os.stat(source)
os.chmod(destination, stat.S_IMODE(metadata.st_mode))
os.chown(destination, metadata.st_uid, metadata.st_gid)
PY

docker compose --project-directory "$APP_DIR" -f "$candidate" config --quiet
log "Compose validation passed; $MAIN_SERVICE DNS: 1.1.1.1, 1.0.0.1"
if [[ "$check_only" == true ]]; then
  log "Check only: live configuration and containers were not changed"
  exit 0
fi

[[ "$(sha256sum "$COMPOSE_FILE")" == "$original_hash" ]] || die "Compose file changed during validation; refusing to overwrite it"
backup_dir="$APP_DIR/.dns-update-backups"
install -d -m 700 "$backup_dir"
stamp="$(date '+%Y%m%d_%H%M%S')_$$"
backup="$backup_dir/docker-compose.$stamp.yml"
cp -p -- "$COMPOSE_FILE" "$backup"
docker inspect --format '{{.Image}}' "$MAIN_SERVICE" > "$backup_dir/image.$stamp.txt"
mv -- "$candidate" "$COMPOSE_FILE"
candidate=""
log "Compose backup: $backup"
log "DNS configuration saved; starting sub2api update"
sub2api update
log "sub2api update completed"
