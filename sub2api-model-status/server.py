#!/usr/bin/env python3
"""Read-only model status page and API for Sub2API."""

from __future__ import annotations

import json
import mimetypes
import os
import re
import subprocess
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse, urlsplit, urlunsplit

ROOT = Path(os.environ.get("SUB2API_STATUS_DIR", "/root/sub2api-manual/model-status"))
LISTEN_HOST = os.environ.get("LISTEN_HOST", "127.0.0.1")
LISTEN_PORT = int(os.environ.get("LISTEN_PORT", "8162"))
AUTH_URL = os.environ.get("SUB2API_AUTH_URL", "http://127.0.0.1:6780/api/v1/auth/me")
FRAME_ORIGIN = os.environ.get("SUB2API_FRAME_ORIGIN", "https://sub.0402051.xyz")
STATUS_PATH_PREFIX = os.environ.get("SUB2API_STATUS_PATH_PREFIX", "/sub2api-model-status").rstrip("/") or "/sub2api-model-status"
POSTGRES_CONTAINER = os.environ.get("SUB2API_POSTGRES_CONTAINER", "sub2api-postgres")
HOURS_OPTIONS = {1, 6, 24, 168, 720}
CACHE: dict[int, tuple[float, dict]] = {}
CACHE_LOCK = threading.Lock()

QUERY = r"""
BEGIN READ ONLY;
SET LOCAL statement_timeout = '30s';
WITH events AS (
  SELECT u.id, u.api_key_id, u.account_id, u.created_at, false AS failed,
    CASE WHEN BTRIM(u.request_id) LIKE 'local:%' THEN 'request:' || SUBSTRING(BTRIM(u.request_id) FROM 7)
         ELSE COALESCE('request:' || NULLIF(BTRIM(u.request_id), ''), 'usage:' || u.id)
    END AS request_key,
    COALESCE(NULLIF(BTRIM(u.requested_model), ''), NULLIF(BTRIM(u.model), '')) AS model_name,
    COALESCE(NULLIF(BTRIM(to_jsonb(u)->>'upstream_model'), ''),
             NULLIF(BTRIM(to_jsonb(u)->>'upstream_response_model'), '')) AS upstream_model,
    NULLIF(BTRIM(to_jsonb(u)->>'model_mapping_chain'), '') AS mapping_chain
  FROM usage_logs AS u
  WHERE u.created_at >= NOW() - make_interval(hours => :'hours'::integer)
    AND u.created_at < NOW()
  UNION ALL
  SELECT o.id, o.api_key_id, o.account_id, o.created_at, true AS failed,
    CASE WHEN o.request_type = 3 THEN 'ws-error:' || o.id
         WHEN NULLIF(BTRIM(o.client_request_id), '') IS NOT NULL THEN 'request:client:' || BTRIM(o.client_request_id)
         ELSE COALESCE('request:' || NULLIF(BTRIM(o.request_id), ''), 'error:' || o.id)
    END AS request_key,
    COALESCE(NULLIF(BTRIM(o.requested_model), ''), NULLIF(BTRIM(o.model), '')) AS model_name,
    COALESCE(NULLIF(BTRIM(to_jsonb(o)->>'upstream_model'), ''),
             NULLIF(BTRIM(to_jsonb(o)->>'upstream_response_model'), '')) AS upstream_model,
    NULLIF(BTRIM(to_jsonb(o)->>'model_mapping_chain'), '') AS mapping_chain
  FROM ops_error_logs AS o
  WHERE o.created_at >= NOW() - make_interval(hours => :'hours'::integer)
    AND o.created_at < NOW()
    AND (COALESCE(o.status_code, 0) >= 400 OR o.error_type = 'cyber_policy')
    AND NOT COALESCE(o.is_count_tokens, false)
), requests AS (
  SELECT DISTINCT ON (api_key_id, request_key, model_name)
    account_id, model_name, upstream_model, mapping_chain, failed, created_at
  FROM events
  WHERE model_name IS NOT NULL
  ORDER BY api_key_id, request_key, model_name, failed DESC, created_at DESC, id DESC
), bucketed AS (
  SELECT r.*,
    (FLOOR(EXTRACT(EPOCH FROM created_at) / (:'slot_seconds'::integer)) * :'slot_seconds'::integer)::bigint AS bucket_epoch
  FROM requests r
), grouped AS (
  SELECT account_id, model_name, upstream_model, mapping_chain, bucket_epoch,
    COUNT(*)::bigint AS request_count,
    COUNT(*) FILTER (WHERE NOT failed)::bigint AS success_count,
    COUNT(*) FILTER (WHERE failed)::bigint AS error_count,
    MAX(created_at) AS last_request_at
  FROM bucketed
  GROUP BY account_id, model_name, upstream_model, mapping_chain, bucket_epoch
), enriched AS (
  SELECT g.*,
    CASE
      WHEN a.id IS NOT NULL THEN a.name || ' (#' || a.id || ')'
      WHEN g.account_id IS NULL THEN '未归属账号'
      ELSE '已删除账号 (#' || g.account_id || ')'
    END AS account_name,
    COALESCE(a.platform, '-') AS platform,
    CASE
      WHEN g.account_id IS NULL THEN '未知'
      WHEN a.id IS NULL THEN '已删除'
      WHEN a.status <> 'active' THEN a.status
      WHEN a.auto_pause_on_expired AND a.expires_at <= NOW() THEN '已过期'
      WHEN a.rate_limit_reset_at > NOW() THEN '限流中'
      WHEN a.overload_until > NOW() THEN '过载中'
      WHEN a.temp_unschedulable_until > NOW() THEN '临时禁用'
      WHEN NOT COALESCE(a.schedulable, false) THEN '不可调度'
      ELSE '正常'
    END AS account_status
  FROM grouped g
  LEFT JOIN accounts a ON a.id = g.account_id AND a.deleted_at IS NULL
)
SELECT row_to_json(result)::text
FROM (
  SELECT model_name, account_id, account_name, platform, account_status,
    upstream_model, mapping_chain,
    bucket_epoch, request_count, success_count, error_count,
    EXTRACT(EPOCH FROM last_request_at)::bigint AS last_request_epoch
  FROM enriched
) result
ORDER BY model_name, account_name, bucket_epoch;
COMMIT;
"""


def send_json(handler: BaseHTTPRequestHandler, status: int, value: dict) -> None:
    payload = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(payload)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(payload)


def frame_ancestors(query: str) -> str:
    """Allow the parent origin supplied by Sub2API's embedded-page wrapper."""
    origins = {"'self'", FRAME_ORIGIN}
    params = parse_qs(query)
    for key in ("src_host", "src_url"):
        raw = params.get(key, [""])[0].strip()
        if not raw:
            continue
        try:
            parsed = urlsplit(raw)
            if (
                parsed.scheme not in {"http", "https"}
                or not parsed.hostname
                or parsed.username is not None
                or parsed.password is not None
            ):
                continue
            # Only the origin is relevant to frame-ancestors; discard path/query data.
            origins.add(urlunsplit((parsed.scheme, parsed.netloc, "", "", "")))
        except ValueError:
            continue
    return " ".join(sorted(origins))


def is_admin(token: str) -> bool:
    request = urllib.request.Request(
        AUTH_URL,
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=5) as response:
            payload = json.load(response)
            user = payload.get("data", {})
            return response.status == 200 and user.get("role") == "admin" and user.get("status") == "active"
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ValueError, AttributeError):
        return False


def load_rows(hours: int, slot_seconds: int) -> list[dict]:
    result = subprocess.run(
        [
            "docker", "exec", "-i", POSTGRES_CONTAINER,
            "psql", "-X", "-q", "-A", "-t", "-v", "ON_ERROR_STOP=1",
            "-U", "sub2api", "-d", "sub2api",
            "-v", f"hours={hours}", "-v", f"slot_seconds={slot_seconds}",
        ],
        input=QUERY,
        text=True,
        capture_output=True,
        timeout=40,
        check=False,
    )
    if result.returncode:
        detail = (result.stderr or "database query failed").strip().splitlines()[-1]
        raise RuntimeError(detail[:400])
    return [json.loads(line) for line in result.stdout.splitlines() if line.strip()]


def percentage(successes: int, requests: int) -> float:
    return round(successes * 100.0 / requests, 2) if requests else 100.0


def status_for(rate: float, requests: int) -> str:
    if requests == 0 or rate >= 95:
        return "green"
    if rate >= 80:
        return "yellow"
    return "red"


def text_value(value: object) -> str:
    return str(value).strip() if value is not None else ""


def mapping_for(row: dict, model_name: str) -> tuple[str, str, str | None]:
    """Return a stable aggregation key, display label, and upstream target."""
    upstream = text_value(row.get("upstream_model"))
    chain = text_value(row.get("mapping_chain"))
    if chain and chain.casefold() != model_name.casefold():
        parts = [part.strip() for part in re.split(r"(?:→|->)", chain)]
        if len(parts) == 2 and parts[0].casefold() == model_name.casefold():
            target = upstream or parts[1]
            if target and parts[1].casefold() == target.casefold():
                return "target:" + target.casefold(), f"{model_name}→{target}", target
        # Keep the recorded chain so multi-hop redirects remain visible.
        return "chain:" + chain, chain, upstream or None
    if upstream and upstream.casefold() != model_name.casefold():
        label = f"{model_name}→{upstream}"
        return "target:" + upstream.casefold(), label, upstream
    return "direct", "直连", None


def new_mapping(label: str, upstream: str | None) -> dict:
    return {
        "mapping_label": label,
        "upstream_model": upstream,
        "total_requests": 0,
        "success_count": 0,
        "error_count": 0,
        "timeline_slots": {},
    }


def add_counts(target: dict, counts: list[int], bucket: int) -> None:
    target["total_requests"] += counts[0]
    target["success_count"] += counts[1]
    target["error_count"] += counts[2]
    current = target["timeline_slots"].setdefault(bucket, [0, 0, 0])
    for index, value in enumerate(counts):
        current[index] += value


def finish_mapping(mapping: dict, now_epoch: int, slot_seconds: int, slot_count: int) -> None:
    mapping["success_rate"] = percentage(mapping["success_count"], mapping["total_requests"])
    mapping["current_status"] = status_for(mapping["success_rate"], mapping["total_requests"])
    mapping["slot_data"] = series_for(mapping.pop("timeline_slots"), now_epoch, slot_seconds, slot_count)


def series_for(slot_map: dict[int, list[int]], now_epoch: int, slot_seconds: int, slot_count: int) -> list[dict]:
    last_bucket = now_epoch // slot_seconds * slot_seconds
    first_bucket = last_bucket - (slot_count - 1) * slot_seconds
    series = []
    for index in range(slot_count):
        bucket = first_bucket + index * slot_seconds
        values = slot_map.get(bucket, [0, 0, 0])
        requests, successes, errors = values
        rate = percentage(successes, requests)
        series.append({
            "start_time": bucket,
            "end_time": bucket + slot_seconds,
            "total_requests": requests,
            "success_count": successes,
            "error_count": errors,
            "success_rate": rate,
            "status": status_for(rate, requests),
        })
    return series


def build_status(rows: list[dict], hours: int) -> dict:
    now_epoch = int(time.time())
    slot_seconds = max(300, ((hours * 3600 + 47) // 48 + 59) // 60 * 60)
    slot_count = (hours * 3600 + slot_seconds - 1) // slot_seconds + 1
    models: dict[str, dict] = {}
    for row in rows:
        model_name = row["model_name"]
        model = models.setdefault(model_name, {
            "model_name": model_name,
            "display_name": model_name,
            "total_requests": 0,
            "success_count": 0,
            "error_count": 0,
            "channels": {},
            "mappings": {},
            "timeline_slots": {},
            "last_request_epoch": 0,
        })
        account_id = row["account_id"]
        channel_key = str(account_id) if account_id is not None else "unattributed"
        channel = model["channels"].setdefault(channel_key, {
            "channel_id": account_id,
            "channel_name": row["account_name"],
            "platform": row["platform"],
            "account_status": row["account_status"],
            "total_requests": 0,
            "success_count": 0,
            "error_count": 0,
            "mappings": {},
            "timeline_slots": {},
            "last_request_epoch": 0,
        })
        counts = [int(row["request_count"]), int(row["success_count"]), int(row["error_count"])]
        mapping_key, mapping_label, upstream_model = mapping_for(row, model_name)
        model_mapping = model["mappings"].setdefault(mapping_key, new_mapping(mapping_label, upstream_model))
        channel_mapping = channel["mappings"].setdefault(mapping_key, new_mapping(mapping_label, upstream_model))
        model["total_requests"] += counts[0]
        model["success_count"] += counts[1]
        model["error_count"] += counts[2]
        channel["total_requests"] += counts[0]
        channel["success_count"] += counts[1]
        channel["error_count"] += counts[2]
        bucket = int(row["bucket_epoch"])
        add_counts(model_mapping, counts, bucket)
        add_counts(channel_mapping, counts, bucket)
        for target in (model["timeline_slots"], channel["timeline_slots"]):
            current = target.setdefault(bucket, [0, 0, 0])
            for i, value in enumerate(counts):
                current[i] += value
        last_request = int(row["last_request_epoch"] or 0)
        model["last_request_epoch"] = max(model["last_request_epoch"], last_request)
        channel["last_request_epoch"] = max(channel["last_request_epoch"], last_request)

    output = []
    for model in models.values():
        model["success_rate"] = percentage(model["success_count"], model["total_requests"])
        model["current_status"] = status_for(model["success_rate"], model["total_requests"])
        model["channel_count"] = len(model["channels"])
        model["last_request_at"] = model.pop("last_request_epoch")
        model["slot_data"] = series_for(model.pop("timeline_slots"), now_epoch, slot_seconds, slot_count)
        mappings = []
        for mapping in model.pop("mappings").values():
            finish_mapping(mapping, now_epoch, slot_seconds, slot_count)
            mappings.append(mapping)
        model["mappings"] = sorted(mappings, key=lambda entry: (-entry["total_requests"], entry["mapping_label"].casefold()))
        channels = []
        for channel in model.pop("channels").values():
            channel["success_rate"] = percentage(channel["success_count"], channel["total_requests"])
            channel["current_status"] = status_for(channel["success_rate"], channel["total_requests"])
            channel["last_request_at"] = channel.pop("last_request_epoch")
            channel["slot_data"] = series_for(channel.pop("timeline_slots"), now_epoch, slot_seconds, slot_count)
            mappings = []
            for mapping in channel.pop("mappings").values():
                finish_mapping(mapping, now_epoch, slot_seconds, slot_count)
                mappings.append(mapping)
            channel["mappings"] = sorted(mappings, key=lambda entry: (-entry["total_requests"], entry["mapping_label"].casefold()))
            channels.append(channel)
        model["channels"] = sorted(channels, key=lambda entry: (-entry["total_requests"], entry["channel_name"]))
        output.append(model)
    output.sort(key=lambda entry: (-entry["total_requests"], entry["model_name"].casefold()))
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "hours": hours,
        "slot_seconds": slot_seconds,
        "models": output,
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "Sub2APIModelStatus/1.0"

    def log_message(self, _format: str, *_args: object) -> None:
        # Embedded URLs carry an administrator JWT; never write request URLs to logs.
        return

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/api/enhancements/sub2api-model-status/status":
            self.get_status(parsed.query)
            return
        if path == STATUS_PATH_PREFIX:
            path = "/"
        elif path.startswith(STATUS_PATH_PREFIX + "/"):
            path = path[len(STATUS_PATH_PREFIX):] or "/"
        asset = "index.html" if path in {"/", "/index.html"} else path.lstrip("/")
        if asset not in {"index.html", "app.js", "styles.css"}:
            send_json(self, 404, {"message": "not found"})
            return
        try:
            payload = (ROOT / asset).read_bytes()
        except OSError:
            send_json(self, 500, {"message": "status page asset unavailable"})
            return
        content_type = mimetypes.guess_type(asset)[0] or "application/octet-stream"
        self.send_response(200)
        self.send_header("Content-Type", f"{content_type}; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors " + frame_ancestors(parsed.query))
        self.end_headers()
        self.wfile.write(payload)

    def get_status(self, query: str) -> None:
        auth = self.headers.get("Authorization", "")
        token = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
        if not token or len(token) > 8192 or not is_admin(token):
            send_json(self, 401, {"message": "administrator authentication required"})
            return
        params = parse_qs(query)
        raw_hours = params.get("hours", ["24"])[0]
        try:
            hours = int(raw_hours)
        except ValueError:
            send_json(self, 400, {"message": "invalid time window"})
            return
        if hours not in HOURS_OPTIONS:
            send_json(self, 400, {"message": "invalid time window"})
            return
        slot_seconds = max(300, ((hours * 3600 + 47) // 48 + 59) // 60 * 60)
        try:
            with CACHE_LOCK:
                cached = CACHE.get(hours)
                if cached and cached[0] > time.monotonic():
                    value = cached[1]
                else:
                    value = build_status(load_rows(hours, slot_seconds), hours)
                    CACHE[hours] = (time.monotonic() + 30, value)
        except (RuntimeError, subprocess.TimeoutExpired, json.JSONDecodeError) as exc:
            print(f"model status query failed: {exc}", flush=True)
            send_json(self, 502, {"message": "model status data is temporarily unavailable"})
            return
        send_json(self, 200, {"data": value})


if __name__ == "__main__":
    ThreadingHTTPServer((LISTEN_HOST, LISTEN_PORT), Handler).serve_forever()
