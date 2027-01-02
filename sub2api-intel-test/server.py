#!/usr/bin/env python3
"""Async model intelligence test sidecar for Sub2API (降智测试).

Runs as its own systemd service. Talks to Sub2API Postgres via read-only queries on
accounts/proxies and never modifies or restarts the Sub2API application container.
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import hmac
import json
import mimetypes
import os
import re
import secrets
import sqlite3
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import uuid
from collections import deque
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit, urlunsplit

from runner import (
    API_TYPES,
    PRESETS,
    TestCancelled,
    UpstreamFailure,
    _open_url,
    analyze_result,
    preview_document,
    run_upstream_test,
    UA_PRESETS,
)

ROOT = Path(os.environ.get("SUB2API_INTEL_DIR", "/root/sub2api-manual/intel-test"))
DATA_DIR = Path(os.environ.get("SUB2API_INTEL_DATA_DIR", str(ROOT / "data")))
DB_PATH = Path(os.environ.get("SUB2API_INTEL_DB", str(DATA_DIR / "intel_test.db")))
LISTEN_HOST = os.environ.get("LISTEN_HOST", "127.0.0.1")
LISTEN_PORT = int(os.environ.get("LISTEN_PORT", "8163"))
AUTH_URL = os.environ.get("SUB2API_AUTH_URL", "http://127.0.0.1:6780/api/v1/auth/me")
SUB2API_INTERNAL = os.environ.get("SUB2API_INTERNAL_URL", "http://127.0.0.1:6780").rstrip("/")
FRAME_ORIGIN = os.environ.get("SUB2API_FRAME_ORIGIN", "https://sub.0402051.xyz")
FRAME_ANCESTORS = tuple(filter(None, (p.strip() for p in os.environ.get("SUB2API_FRAME_ANCESTORS", "").split(","))))
PUBLIC_PREFIX = os.environ.get("SUB2API_INTEL_PUBLIC_PREFIX", "/intel-test").rstrip("/") or "/intel-test"
POSTGRES_CONTAINER = os.environ.get("SUB2API_POSTGRES_CONTAINER", "sub2api-postgres")
DB_USER = os.environ.get("SUB2API_DB_USER", "sub2api")
DB_NAME = os.environ.get("SUB2API_DB_NAME", "sub2api")
WORKERS = max(1, min(16, int(os.environ.get("SUB2API_INTEL_WORKERS", "4"))))
KEEP_COMPLETED = max(100, int(os.environ.get("SUB2API_INTEL_KEEP", "5000")))
KEEP_PER_MODEL = max(20, int(os.environ.get("SUB2API_INTEL_KEEP_PER_MODEL", "400")))
KEEP_DAYS = max(1, int(os.environ.get("SUB2API_INTEL_KEEP_DAYS", "3")))

PATH_PREFIXES = (
    "/api/enhancements/sub2api-intel-test",
    "/api/enhancements/intel-test",
    "/sub2api-intel-test",
    "/intel-test",
)
API_PATH_PREFIXES = (
    "/api/enhancements/sub2api-intel-test/api",
    "/api/enhancements/intel-test/api",
    "/intel-test/api",
    "/sub2api-intel-test/api",
)

DB_LOCK = threading.RLock()
QUEUE_COND = threading.Condition()
QUEUE: deque[str] = deque()
CANCEL_EVENTS: dict[str, threading.Event] = {}
LIVE: dict[str, dict] = {}
AUTH_CACHE: dict[str, tuple[float, dict]] = {}
MODEL_CACHE: dict[int, tuple[float, dict]] = {}
CACHE_LOCK = threading.Lock()
SECRET_PATH = DATA_DIR / ".preview_secret"
SECRET_KEY = b""

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    channel_id INTEGER NOT NULL,
    channel_name TEXT NOT NULL,
    platform TEXT NOT NULL DEFAULT '',
    account_status TEXT NOT NULL DEFAULT '',
    schedulable INTEGER NOT NULL DEFAULT 0,
    requested_model TEXT NOT NULL,
    upstream_model TEXT NOT NULL DEFAULT '',
    api_type TEXT NOT NULL,
    resolved_api_type TEXT NOT NULL DEFAULT '',
    prompt_preset TEXT NOT NULL,
    prompt_kind TEXT NOT NULL DEFAULT 'custom',
    prompt TEXT NOT NULL,
    max_tokens INTEGER NOT NULL DEFAULT 8192,
    apply_mapping INTEGER NOT NULL DEFAULT 0,
    source TEXT NOT NULL DEFAULT 'manual',
    schedule_id INTEGER,
    status TEXT NOT NULL,
    output TEXT NOT NULL DEFAULT '',
    reasoning TEXT NOT NULL DEFAULT '',
    error TEXT NOT NULL DEFAULT '',
    http_status INTEGER,
    ttft_ms INTEGER,
    duration_ms INTEGER,
    usage_json TEXT NOT NULL DEFAULT '{}',
    verdict_json TEXT NOT NULL DEFAULT '{}',
    tool_called INTEGER NOT NULL DEFAULT 0,
    manual_rating TEXT NOT NULL DEFAULT '',
    manual_note TEXT NOT NULL DEFAULT '',
    retry_count INTEGER NOT NULL DEFAULT 0,
    retry_scheduled_at REAL,
    created_at REAL NOT NULL,
    started_at REAL,
    finished_at REAL
);
CREATE INDEX IF NOT EXISTS idx_jobs_status_created ON jobs(status, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_jobs_finished ON jobs(finished_at DESC);
CREATE INDEX IF NOT EXISTS idx_jobs_model_finished ON jobs(requested_model, finished_at);
CREATE INDEX IF NOT EXISTS idx_jobs_channel_finished ON jobs(channel_id, finished_at);

CREATE TABLE IF NOT EXISTS schedules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    channel_id INTEGER NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 1,
    interval_minutes INTEGER NOT NULL DEFAULT 60,
    model TEXT NOT NULL,
    api_type TEXT NOT NULL DEFAULT 'auto',
    prompt_preset TEXT NOT NULL DEFAULT 'pelican_svg',
    custom_prompt TEXT NOT NULL DEFAULT '',
    max_tokens INTEGER NOT NULL DEFAULT 8192,
    last_run_at REAL,
    next_run_at REAL NOT NULL,
    last_job_id TEXT NOT NULL DEFAULT '',
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);
"""


def init_storage() -> None:
    global SECRET_KEY
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(DATA_DIR, 0o700)
    if not SECRET_PATH.exists():
        SECRET_PATH.write_bytes(secrets.token_bytes(32))
        os.chmod(SECRET_PATH, 0o600)
    SECRET_KEY = SECRET_PATH.read_bytes()
    with DB_LOCK:
        conn = _connect()
        try:
            conn.executescript(SCHEMA)
            def ensure_cols(table: str, specs: list[tuple[str, str]]) -> None:
                existing = {row[1] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
                for col_name, col_def in specs:
                    if col_name not in existing:
                        conn.execute(f"ALTER TABLE {table} ADD COLUMN {col_name} {col_def}")
            ensure_cols("jobs", [
                ("retry_count", "INTEGER NOT NULL DEFAULT 0"),
                ("retry_scheduled_at", "REAL"),
                ("ua_preset", "TEXT NOT NULL DEFAULT 'auto'"),
                ("ua_custom", "TEXT NOT NULL DEFAULT ''"),
                ("resolved_ua", "TEXT NOT NULL DEFAULT ''"),
            ])
            ensure_cols("schedules", [
                ("ua_preset", "TEXT NOT NULL DEFAULT 'auto'"),
                ("ua_custom", "TEXT NOT NULL DEFAULT ''"),
                ("channel_ids", "TEXT NOT NULL DEFAULT '[]'"),
            ])
            # Recover jobs interrupted by a service restart.
            now = time.time()
            stale = conn.execute(
                "SELECT id, channel_id, requested_model, upstream_model, api_type, prompt, prompt_kind "
                "FROM jobs WHERE status='running'"
            ).fetchall()
            for row in stale:
                verdict = analyze_result(row[6] or "custom", "", "", {"status": "failed", "error": "服务重启导致运行中断"})
                conn.execute(
                    "UPDATE jobs SET status='failed', error=?, finished_at=?, verdict_json=? WHERE id=?",
                    ("服务重启导致运行中断（测试未丢失，可重新发起）", now, json.dumps(verdict, ensure_ascii=False), row[0]),
                )
            queued_ids = [r[0] for r in conn.execute("SELECT id FROM jobs WHERE status='queued' ORDER BY created_at ASC").fetchall()]
            conn.commit()
            for jid in queued_ids:
                CANCEL_EVENTS[jid] = threading.Event()
                QUEUE.append(jid)
        finally:
            conn.close()


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH), timeout=30, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


def db_query(sql: str, params: tuple = ()) -> list[sqlite3.Row]:
    with DB_LOCK:
        conn = _connect()
        try:
            return conn.execute(sql, params).fetchall()
        finally:
            conn.close()


def db_execute(sql: str, params: tuple = ()) -> int:
    with DB_LOCK:
        conn = _connect()
        try:
            cur = conn.execute(sql, params)
            conn.commit()
            return cur.rowcount
        finally:
            conn.close()


def row_to_job(row: sqlite3.Row, include_output: bool = False) -> dict:
    d = dict(row)
    try:
        verdict = json.loads(d.pop("verdict_json", "") or "{}")
    except ValueError:
        verdict = {}
    try:
        usage = json.loads(d.pop("usage_json", "") or "{}")
    except ValueError:
        usage = {}
    prompt = d.get("prompt", "")
    d.pop("prompt", None)
    out = d.pop("output", "") or ""
    reasoning = d.pop("reasoning", "") or ""
    d["verdict"] = verdict
    d["usage"] = usage
    d["prompt_preview"] = prompt[:80] + ("…" if len(prompt) > 80 else "")
    d["prompt_chars"] = len(prompt)
    d["output_chars"] = len(out)
    if include_output:
        d["output"] = out
        d["reasoning"] = reasoning
        d["prompt"] = prompt
        live = LIVE.get(d["id"])
        if live:
            d["output"] = live.get("output", out)
            d["reasoning"] = live.get("reasoning", reasoning)
            d["output_chars"] = len(d["output"])
            live_meta = live.get("meta") or {}
            if live_meta.get("ttft_ms") is not None:
                d["ttft_ms"] = live_meta["ttft_ms"]
            if live_meta.get("resolved_api_type"):
                d["resolved_api_type"] = live_meta["resolved_api_type"]
            if live_meta.get("resolved_ua"):
                d["resolved_ua"] = live_meta["resolved_ua"]
            d["tool_called"] = bool(live_meta.get("tool_called")) or d["tool_called"]
    else:
        d["output_excerpt"] = out[:280]
    return d


def list_jobs(statuses: tuple[str, ...] | None = None, channel_id: int | None = None, limit: int = 80) -> list[dict]:
    clauses, params = [], []
    if statuses:
        placeholders = ",".join("?" for _ in statuses)
        clauses.append(f"status IN ({placeholders})")
        params.extend(statuses)
    if channel_id:
        clauses.append("channel_id=?")
        params.append(int(channel_id))
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    order = "ORDER BY COALESCE(finished_at, created_at) DESC LIMIT ?"
    params.append(max(1, min(500, int(limit))))
    rows = db_query(f"SELECT * FROM jobs{where} {order}", tuple(params))
    return [row_to_job(r, include_output=False) for r in rows]


def get_job(job_id: str, include_output: bool = True) -> dict | None:
    rows = db_query("SELECT * FROM jobs WHERE id=?", (job_id,))
    if not rows:
        return None
    return row_to_job(rows[0], include_output=include_output)


# ---------------------------------------------------------------------------
# Postgres access (read-only) and account helpers
# ---------------------------------------------------------------------------

ACCOUNT_COLS_SQL = """
a.id, a.name, a.platform, a.type, a.status, a.schedulable, a.error_message,
a.expires_at, a.rate_limit_reset_at, a.overload_until, a.temp_unschedulable_until,
a.credentials, a.extra, a.proxy_id,
p.protocol AS proxy_protocol, p.host AS proxy_host, p.port AS proxy_port,
p.username AS proxy_username, p.password AS proxy_password, p.status AS proxy_status
"""


def pg_json_rows(sql_body: str, timeout: int = 20) -> list[dict]:
    sql = f"BEGIN READ ONLY;\nSET LOCAL statement_timeout='12s';\n{sql_body.rstrip().rstrip(';')};\nCOMMIT;"
    result = subprocess.run(
        ["docker", "exec", "-i", POSTGRES_CONTAINER, "psql", "-X", "-q", "-A", "-t",
         "-v", "ON_ERROR_STOP=1", "-U", DB_USER, "-d", DB_NAME],
        input=sql, text=True, capture_output=True, timeout=timeout, check=False,
    )
    if result.returncode:
        lines = [ln for ln in (result.stderr or "").splitlines() if ln.strip()]
        err_line = next((ln for ln in lines if "ERROR:" in ln), lines[0] if lines else "database query failed")
        raise RuntimeError(err_line[:300])
    rows = []
    for line in result.stdout.splitlines():
        line = line.strip()
        if line.startswith("{") or line.startswith("["):
            rows.append(json.loads(line))
    return rows


ACCOUNTS_CACHE: list = []



CODEX_VERSION_CACHE: list = [0.0, "0.180.0"]


def get_codex_version() -> str:
    now = time.monotonic()
    with CACHE_LOCK:
        if CODEX_VERSION_CACHE[0] > now:
            return CODEX_VERSION_CACHE[1]
    ver = "0.180.0"
    try:
        rows = pg_json_rows(
            "SELECT row_to_json(t)::text FROM (SELECT key, value FROM settings WHERE key IN "
            "('openai_codex_client_version', 'openai_codex_client_version_synced')) t"
        )
        vals = {r["key"]: str(r["value"]).strip().strip('"') for r in rows}
        cand = vals.get("openai_codex_client_version") or vals.get("openai_codex_client_version_synced") or ""
        if re.fullmatch(r"\d+\.\d+\.\d+", cand):
            ver = cand
    except Exception:
        pass
    with CACHE_LOCK:
        CODEX_VERSION_CACHE[:] = [now + 300, ver]
    return ver


def fetch_accounts_raw() -> list[dict]:
    # Short single-flight cache so concurrent browser polling does not spawn many psql clients.
    now = time.monotonic()
    with CACHE_LOCK:
        if ACCOUNTS_CACHE and ACCOUNTS_CACHE[0] > now:
            return ACCOUNTS_CACHE[1]
    rows = pg_json_rows(
        f"SELECT row_to_json(t)::text FROM (SELECT {ACCOUNT_COLS_SQL} FROM accounts a "
        "LEFT JOIN proxies p ON p.id = a.proxy_id WHERE a.deleted_at IS NULL ORDER BY a.id DESC) t"
    )
    with CACHE_LOCK:
        ACCOUNTS_CACHE[:] = [now + 3.0, rows]
    return rows


def fetch_account_raw(account_id: int) -> dict | None:
    rows = pg_json_rows(
        f"SELECT row_to_json(t)::text FROM (SELECT {ACCOUNT_COLS_SQL} FROM accounts a "
        f"LEFT JOIN proxies p ON p.id = a.proxy_id WHERE a.id = {int(account_id)} AND a.deleted_at IS NULL) t"
    )
    return rows[0] if rows else None


def account_status_label(acc: dict) -> tuple[str, str]:
    status = str(acc.get("status") or "")
    sched = bool(acc.get("schedulable"))
    now_s = time.time()
    reset_at = acc.get("rate_limit_reset_at")
    if status == "disabled":
        return "已禁用", "disabled"
    if status == "error":
        return "异常", "error"
    if status != "active":
        return (status or "未知"), "disabled"
    if reset_at:
        try:
            from datetime import datetime
            ts = datetime.fromisoformat(str(reset_at).replace("Z", "+00:00")).timestamp()
            if ts > now_s:
                return "限流中", "warn"
        except ValueError:
            pass
    if not sched:
        return "不可调度", "muted"
    return "正常启用", "ok"


def public_channel(acc: dict) -> dict:
    label, tone = account_status_label(acc)
    creds = acc.get("credentials") if isinstance(acc.get("credentials"), dict) else {}
    mapping = creds.get("model_mapping") if isinstance(creds.get("model_mapping"), dict) else {}
    enabled = str(acc.get("status")) == "active" and bool(acc.get("schedulable"))
    return {
        "id": int(acc["id"]),
        "name": str(acc.get("name") or f"#{acc['id']}"),
        "platform": str(acc.get("platform") or ""),
        "type": str(acc.get("type") or ""),
        "status": str(acc.get("status") or ""),
        "schedulable": bool(acc.get("schedulable")),
        "enabled": enabled,
        "status_label": label,
        "status_tone": tone,
        "base_url": str(creds.get("base_url") or ""),
        "proxy_id": acc.get("proxy_id"),
        "has_proxy": bool(acc.get("proxy_id")),
        "has_api_key": bool(creds.get("api_key") or creds.get("access_token")),
    }


# ---------------------------------------------------------------------------
# Job queue, workers and scheduler
# ---------------------------------------------------------------------------

def enqueue_job(
    account: dict,
    model: str,
    api_type: str,
    prompt_preset: str,
    prompt: str,
    max_tokens: int,
    apply_mapping: bool,
    source: str = "manual",
    schedule_id: int | None = None,
    ua_preset: str = "auto",
    ua_custom: str = "",
) -> dict:
    job_id = uuid.uuid4().hex[:12]
    now = time.time()
    preset = PRESETS.get(prompt_preset, PRESETS["custom"])
    with DB_LOCK:
        conn = _connect()
        try:
            up = ua_preset if ua_preset in UA_PRESETS else "auto"
            conn.execute(
                "INSERT INTO jobs (id, channel_id, channel_name, platform, account_status, schedulable, "
                "requested_model, api_type, prompt_preset, prompt_kind, prompt, max_tokens, apply_mapping, "
                "source, schedule_id, status, created_at, ua_preset, ua_custom) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,'queued',?,?,?)",
                (
                    job_id, int(account["id"]), str(account.get("name") or ""), str(account.get("platform") or ""),
                    str(account.get("status") or ""), 1 if account.get("schedulable") else 0,
                    model, api_type, prompt_preset if prompt_preset in PRESETS else "custom", preset["kind"],
                    prompt, max_tokens, 0, source, schedule_id, now, up, (ua_custom or "")[:512],
                ),
            )
            conn.commit()
        finally:
            conn.close()
    CANCEL_EVENTS[job_id] = threading.Event()
    with QUEUE_COND:
        QUEUE.append(job_id)
        QUEUE_COND.notify()
    return get_job(job_id, include_output=False)


def _run_worker_job(job_id: str) -> None:
    rows = db_query("SELECT * FROM jobs WHERE id=?", (job_id,))
    if not rows or rows[0]["status"] != "queued":
        CANCEL_EVENTS.pop(job_id, None)
        return
    cancel_event = CANCEL_EVENTS.get(job_id) or threading.Event()
    CANCEL_EVENTS[job_id] = cancel_event
    now = time.time()
    db_execute("UPDATE jobs SET status='running', started_at=? WHERE id=? AND status='queued'", (now, job_id))
    fresh = db_query("SELECT status FROM jobs WHERE id=?", (job_id,))
    if not fresh or fresh[0]["status"] != "running":
        CANCEL_EVENTS.pop(job_id, None)
        return

    row = rows[0]
    account = fetch_account_raw(int(row["channel_id"]))
    if account:
        account["_codex_version"] = get_codex_version()
    if not account:
        err = "该渠道（账号）已不存在或已被删除"
        db_execute("UPDATE jobs SET status='failed', error=?, finished_at=? WHERE id=?", (err, time.time(), job_id))
        CANCEL_EVENTS.pop(job_id, None)
        return

    last_db_flush = [0.0]

    def on_progress(text: str, reasoning: str, meta: dict) -> None:
        LIVE[job_id] = {"output": text, "reasoning": reasoning, "meta": meta, "ts": time.time()}
        now_m = time.monotonic()
        if now_m - last_db_flush[0] >= 1.5:
            last_db_flush[0] = now_m
            db_execute(
                "UPDATE jobs SET output=?, reasoning=?, ttft_ms=COALESCE(?, ttft_ms), resolved_api_type=?, resolved_ua=COALESCE(NULLIF(?, ''), resolved_ua) WHERE id=?",
                (text, reasoning[:50000], meta.get("ttft_ms"), meta.get("resolved_api_type") or "", meta.get("resolved_ua") or "", job_id),
            )

    LIVE[job_id] = {"output": "", "reasoning": "", "meta": {}, "ts": time.time()}
    try:
        result = run_upstream_test(
            account=account,
            model=row["requested_model"],
            api_type=row["api_type"],
            prompt=row["prompt"],
            max_tokens=int(row["max_tokens"]),
            cancel_event=cancel_event,
            on_progress=on_progress,
            timeout_seconds=int(os.environ.get("SUB2API_INTEL_TIMEOUT", "600")),
            idle_timeout_seconds=45,
            ua_preset=row["ua_preset"] or "auto",
            ua_custom=row["ua_custom"] or "",
        )
        meta = {
            "status": "completed",
            "tool_called": result.get("tool_called", False),
            "truncated": result.get("truncated", False),
            "prompt": row["prompt"],
        }
        verdict = analyze_result(row["prompt_kind"], result["output"], result["reasoning"], meta)
        db_execute(
            "UPDATE jobs SET status='completed', output=?, reasoning=?, http_status=?, ttft_ms=?, duration_ms=?, "
            "usage_json=?, verdict_json=?, tool_called=?, upstream_model=?, resolved_api_type=?, resolved_ua=?, finished_at=? WHERE id=?",
            (
                result["output"], result["reasoning"][:100000], result["http_status"], result["ttft_ms"],
                result["duration_ms"], json.dumps(result["usage"]), json.dumps(verdict, ensure_ascii=False),
                1 if result.get("tool_called") else 0, result["upstream_model"],
                result["resolved_api_type"], result.get("resolved_ua", ""), time.time(), job_id,
            ),
        )
    except TestCancelled:
        live = LIVE.get(job_id, {})
        out = live.get("output", "")
        verdict = analyze_result(row["prompt_kind"], out, live.get("reasoning", ""), {"status": "cancelled", "prompt": row["prompt"]})
        db_execute(
            "UPDATE jobs SET status='cancelled', output=?, reasoning=?, finished_at=?, verdict_json=? WHERE id=?",
            (out, live.get("reasoning", "")[:50000], time.time(), json.dumps(verdict, ensure_ascii=False), job_id),
        )
    except UpstreamFailure as exc:
        live = LIVE.get(job_id, {})
        out = live.get("output", "")
        verdict = analyze_result(row["prompt_kind"], out, live.get("reasoning", ""), {"status": "failed", "error": str(exc), "prompt": row["prompt"]})
        if schedule_retry(job_id, row, getattr(exc, "status", None), str(exc)):
            LIVE.pop(job_id, None)
            CANCEL_EVENTS.pop(job_id, None)
            return
        db_execute(
            "UPDATE jobs SET status='failed', error=?, output=?, http_status=?, duration_ms=?, finished_at=?, verdict_json=? WHERE id=?",
            (str(exc)[:4000], out, getattr(exc, "status", None), int((time.time() - (row["created_at"] or time.time())) * 1000),
             time.time(), json.dumps(verdict, ensure_ascii=False), job_id),
        )
    except Exception as exc:  # noqa: BLE001
        err = f"{type(exc).__name__}: {exc}"
        verdict = analyze_result(row["prompt_kind"], "", "", {"status": "failed", "error": err, "prompt": row["prompt"]})
        if schedule_retry(job_id, row, None, err):
            LIVE.pop(job_id, None)
            CANCEL_EVENTS.pop(job_id, None)
            return
        db_execute(
            "UPDATE jobs SET status='failed', error=?, finished_at=?, verdict_json=? WHERE id=?",
            (err[:1000], time.time(), json.dumps(verdict, ensure_ascii=False), job_id),
        )
    finally:
        LIVE.pop(job_id, None)
        CANCEL_EVENTS.pop(job_id, None)
        if row["schedule_id"]:
            last = db_query("SELECT id, status, verdict_json FROM jobs WHERE id=?", (job_id,))
            db_execute("UPDATE schedules SET last_job_id=? WHERE id=?", (job_id, int(row["schedule_id"])))
        prune_history()


MAX_AUTO_RETRIES = max(0, min(3, int(os.environ.get("SUB2API_INTEL_MAX_RETRIES", "2"))))


def is_transient_failure(status, error_text: str) -> bool:
    """Only retry failures that are likely temporary: 5xx, timeouts, network, 429."""
    if status in (401, 403, 404, 400):
        return False
    if status == 429:
        return True
    if status is not None and status >= 500:
        return True
    low = (error_text or "").lower()
    if any(k in low for k in ("timeout", "timed out", "超时", "connection", "dial tcp", "network", "socket", "temporarily", "overloaded", "503", "502", "500")):
        return True
    return False


def schedule_retry(job_id: str, row, status, error_text: str) -> bool:
    """Put a failed job back into the queue with backoff if retries remain."""
    tries = int(row["retry_count"] or 0)
    if tries >= MAX_AUTO_RETRIES or not is_transient_failure(status, error_text):
        return False
    delay = 5 * (2 ** tries)  # 5s, 10s, 20s
    if status == 429:
        delay = 20
    db_execute(
        "UPDATE jobs SET status='queued', retry_count=?, retry_scheduled_at=?, error=?, started_at=NULL, finished_at=NULL WHERE id=?",
        (tries + 1, time.time() + delay, f"第 {tries + 1} 次失败，{delay}s 后自动重试：{str(error_text)[:300]}", job_id),
    )
    CANCEL_EVENTS[job_id] = threading.Event()

    def requeue():
        time.sleep(delay)
        if CANCEL_EVENTS.get(job_id) and CANCEL_EVENTS[job_id].is_set():
            return
        with QUEUE_COND:
            QUEUE.append(job_id)
            QUEUE_COND.notify()

    threading.Thread(target=requeue, name=f"retry-{job_id}", daemon=True).start()
    return True


def worker_loop() -> None:
    while True:
        with QUEUE_COND:
            while not QUEUE:
                QUEUE_COND.wait(timeout=5)
            job_id = QUEUE.popleft()
        try:
            _run_worker_job(job_id)
        except Exception as exc:  # noqa: BLE001
            print(f"worker error: {type(exc).__name__}: {exc}", flush=True)


def prune_history() -> None:
    cutoff = int(time.time()) - KEEP_DAYS * 86400
    db_execute(
        "DELETE FROM jobs WHERE status IN ('completed','failed','cancelled') "
        "AND COALESCE(finished_at, created_at) < ?",
        (cutoff,),
    )
    db_execute(
        "DELETE FROM jobs WHERE status IN ('completed','failed','cancelled') AND id NOT IN "
        "(SELECT id FROM jobs WHERE status IN ('completed','failed','cancelled') "
        "ORDER BY COALESCE(finished_at, created_at) DESC LIMIT ?)",
        (KEEP_COMPLETED,),
    )
    # Keep the newest N jobs per model so busy models cannot evict others entirely.
    db_execute(
        "DELETE FROM jobs WHERE status IN ('completed','failed','cancelled') AND id IN ("
        "  SELECT id FROM ("
        "    SELECT id, ROW_NUMBER() OVER (PARTITION BY requested_model ORDER BY COALESCE(finished_at, created_at) DESC) AS rn "
        "    FROM jobs WHERE status IN ('completed','failed','cancelled')"
        "  ) WHERE rn > ?"
        ")",
        (KEEP_PER_MODEL,),
    )


def compute_prompt_for(preset_id: str, custom_prompt: str = "") -> tuple[str, str, str]:
    preset = PRESETS.get(preset_id, PRESETS["custom"])
    if preset_id == "custom":
        return (custom_prompt or "").strip(), "custom", "custom"
    text = (custom_prompt or "").strip() or preset["prompt"]
    return text, preset_id, preset["kind"]


def schedule_channel_ids(sched) -> list[int]:
    """Resolve the channel list of a schedule; falls back to the legacy single channel_id."""
    if not isinstance(sched, dict):
        sched = dict(sched)  # sqlite3.Row has no .get()
    raw = sched.get("channel_ids")
    ids: list[int] = []
    try:
        parsed = json.loads(raw or "[]")
        if isinstance(parsed, list):
            ids = [int(i) for i in parsed if str(i).isdigit() and int(i) > 0]
    except (ValueError, TypeError):
        ids = []
    if not ids and sched.get("channel_id"):
        ids = [int(sched["channel_id"])]
    seen: set[int] = set()
    out = []
    for i in ids:
        if i not in seen:
            seen.add(i)
            out.append(i)
    return out


def scheduler_loop() -> None:
    ticks = 0
    while True:
        try:
            now = time.time()
            due = db_query("SELECT * FROM schedules WHERE enabled=1 AND next_run_at <= ? ORDER BY next_run_at LIMIT 20", (now,))
            for sched in due:
                # Advance next_run_at first to prevent duplicate fires if enqueue is slow.
                interval_s = int(sched["interval_minutes"]) * 60
                db_execute(
                    "UPDATE schedules SET last_run_at=?, next_run_at=?, updated_at=? WHERE id=?",
                    (now, now + interval_s, now, int(sched["id"])),
                )
                running_for_sched = db_query(
                    "SELECT 1 FROM jobs WHERE schedule_id=? AND status IN ('queued','running') LIMIT 1",
                    (int(sched["id"]),),
                )
                if running_for_sched:
                    continue
                prompt, preset_id, _ = compute_prompt_for(sched["prompt_preset"], sched["custom_prompt"])
                if not prompt:
                    continue
                last_job_id = str(sched["last_job_id"] or "")
                for cid in schedule_channel_ids(sched):
                    account = fetch_account_raw(cid)
                    if not account:
                        continue
                    job = enqueue_job(
                        account=account, model=sched["model"], api_type=sched["api_type"],
                        prompt_preset=preset_id, prompt=prompt, max_tokens=int(sched["max_tokens"]),
                        apply_mapping=False, source="schedule", schedule_id=int(sched["id"]),
                        ua_preset=(sched["ua_preset"] if "ua_preset" in sched.keys() else "auto") or "auto",
                        ua_custom=(sched["ua_custom"] if "ua_custom" in sched.keys() else "") or "",
                    )
                    last_job_id = job["id"]
                db_execute("UPDATE schedules SET last_job_id=? WHERE id=?", (last_job_id, int(sched["id"])))
        except Exception as exc:  # noqa: BLE001
            print(f"scheduler error: {type(exc).__name__}: {exc}", flush=True)
        ticks += 1
        if ticks % 360 == 0:
            try:
                prune_history()
            except Exception:
                pass
        time.sleep(10)


# ---------------------------------------------------------------------------
# Model listing & token/preview signing helpers
# ---------------------------------------------------------------------------

def _brief_http_error(status: int, raw: str) -> str:
    raw = (raw or "").strip()
    msg = ""
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            err = parsed.get("error")
            if isinstance(err, dict):
                msg = str(err.get("message") or "")
            elif isinstance(err, str):
                msg = err
            if not msg:
                msg = str(parsed.get("message") or parsed.get("msg") or "")
    except ValueError:
        pass
    if not msg:
        msg = re.sub(r"<[^>]+>", " ", raw)
        msg = re.sub(r"\s+", " ", msg).strip()
    return (f"HTTP {status}" + (f"：{msg[:140]}" if msg else ""))[:220]


def fetch_groups_for_channel(channel_id: int) -> list[dict]:
    """Reuse Sub2API groups (分组) bound to this channel to organize/filter large model lists."""
    try:
        rows = pg_json_rows(
            "SELECT row_to_json(t)::text FROM (SELECT g.id, g.name, g.platform, g.model_allowlist, g.supported_model_scopes "
            "FROM account_groups ag JOIN groups g ON g.id = ag.group_id "
            f"WHERE ag.account_id = {int(channel_id)} AND g.deleted_at IS NULL AND g.status = 'active' "
            "ORDER BY g.id) t"
        )
    except Exception:
        return []
    groups = []
    for row in rows:
        allow = row.get("model_allowlist")
        if isinstance(allow, str):
            try:
                allow = json.loads(allow)
            except ValueError:
                allow = {}
        if isinstance(allow, list):
            allow = {"models": allow}
        allow = allow if isinstance(allow, dict) else {}
        gmodels = [str(m).strip() for m in (allow.get("models") or []) if isinstance(m, str) and m.strip() and "*" not in m]
        scopes = row.get("supported_model_scopes")
        if isinstance(scopes, str):
            try:
                scopes = json.loads(scopes)
            except ValueError:
                scopes = []
        scopes = [str(s) for s in (scopes or [])] if isinstance(scopes, list) else []
        if gmodels or scopes:
            groups.append({
                "id": int(row["id"]),
                "name": str(row.get("name") or f"分组{row['id']}"),
                "platform": str(row.get("platform") or ""),
                "models": gmodels,
                "scopes": scopes,
            })
    return groups


def fetch_channel_models(channel_id: int, auth_header: str, force: bool = False) -> dict:
    """Load channel models from the channel's own /models interface (no Sub2API mapping keys mixed in).

    Reuse Sub2API groups for filtering. Only if direct model interface fails or is empty, fall back to
    Sub2API's admin model catalog and surface an explicit warning explaining the source.
    """
    now_mono = time.monotonic()
    if not force:
        with CACHE_LOCK:
            cached = MODEL_CACHE.get(channel_id)
            if cached and cached[0] > now_mono:
                return cached[1]

    account = fetch_account_raw(channel_id)
    if not account:
        raise RuntimeError("渠道不存在或已删除")

    creds = account.get("credentials") if isinstance(account.get("credentials"), dict) else {}
    base_url = str(creds.get("base_url") or "").strip().rstrip("/")
    token = str(creds.get("api_key") or creds.get("access_token") or "").strip()
    models: list[str] = []
    seen: set[str] = set()
    warnings: list[str] = []
    source_label = ""

    proxy = None
    if account.get("proxy_protocol") and account.get("proxy_host") and account.get("proxy_port"):
        proxy = {
            "protocol": account.get("proxy_protocol"), "host": account.get("proxy_host"),
            "port": account.get("proxy_port"), "username": account.get("proxy_username"),
            "password": account.get("proxy_password"),
        }

    def add_model(mid) -> None:
        if isinstance(mid, dict):
            mid = mid.get("id") or mid.get("name") or ""
        if isinstance(mid, str):
            mid = mid.strip()
            if mid and "*" not in mid and len(mid) <= 200 and mid not in seen:
                seen.add(mid)
                models.append(mid)

    direct_err = ""
    if base_url and token:
        models_url = (base_url if base_url.endswith("/models") else base_url + ("/models" if base_url.endswith("/v1") else "/v1/models"))
        try:
            h = _open_url(models_url, "GET", {"Accept": "application/json", "Authorization": f"Bearer {token}"}, None, proxy, 6)
            try:
                raw = h.resp.read(12 * 1024 * 1024).decode("utf-8", "replace")
                if h.resp.status != 200:
                    direct_err = _brief_http_error(h.resp.status, raw)
                else:
                    try:
                        body = json.loads(raw)
                    except ValueError:
                        raise RuntimeError("渠道模型接口返回的不是 JSON")
                    items = []
                    if isinstance(body, list):
                        items = body
                    elif isinstance(body, dict):
                        items = body.get("data") or body.get("models") or []
                    for item in items:
                        add_model(item)
                    source_label = "渠道模型接口（直连）"
                    if not models:
                        warnings.append("渠道模型接口返回了 0 个模型")
            finally:
                h.resp.close()
                h.conn.close()
        except Exception as exc:  # noqa: BLE001
            direct_err = str(exc) if not isinstance(exc, (TimeoutError,)) else "连接渠道模型接口超时"
            if len(direct_err) > 220:
                direct_err = direct_err[:220]
    else:
        direct_err = "账号未配置可用的 base_url 或密钥"

    # Fallback to Sub2API catalog ONLY when channel's own model interface failed or returned nothing.
    if not models:
        fallback_models: list[str] = []
        fb_err = ""
        try:
            req = urllib.request.Request(
                f"{SUB2API_INTERNAL}/api/v1/admin/accounts/{channel_id}/models",
                headers={"Authorization": auth_header, "Accept": "application/json"},
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                payload = json.load(resp)
                data = payload.get("data") if isinstance(payload, dict) else None
                if isinstance(data, list):
                    fb_seen = set()
                    for item in data:
                        mid = item.get("id") if isinstance(item, dict) else str(item)
                        if isinstance(mid, str) and mid.strip() and "*" not in mid and mid.strip() not in fb_seen:
                            fb_seen.add(mid.strip())
                            fallback_models.append(mid.strip())
        except Exception as exc:  # noqa: BLE001
            fb_err = str(exc)[:120]
        if direct_err:
            warnings.append(f"渠道模型接口加载失败：{direct_err}")
        if fallback_models:
            models = fallback_models
            source_label = "备用来源：Sub2API 模型目录"
            warnings.append("当前列表来自备用目录而非渠道直连模型接口，如与实际不符请直接在输入框输入自定义模型名后测试")
        else:
            source_label = "未能自动获取（可手动输入自定义模型）"
            if fb_err:
                warnings.append(f"备用模型目录也加载失败：{fb_err}")

    groups = fetch_groups_for_channel(channel_id)
    sorted_models = sorted(models, key=lambda s: (0 if not re.search(r"image|dall-e|tts|whisper|embedding|moderation", s, re.I) else 1, s.lower()))
    value = {
        "models": sorted_models,
        "groups": groups,
        "source_label": source_label,
        "warnings": warnings,
        "direct_ok": bool(source_label.startswith("渠道模型接口") and models),
    }
    ttl = 180 if (models and not warnings) else (60 if models else 15)
    with CACHE_LOCK:
        MODEL_CACHE[channel_id] = (time.monotonic() + ttl, value)
    return value


DEG_CACHE: dict[int, tuple[float, dict]] = {}
DEG_INSUFFICIENT_SAMPLES = 5


def _effective_class(row) -> str:
    """Map a job row to good/warn/bad/failed/neutral for degradation-rate stats.

    Manual rating wins over the heuristic verdict; request failures are tracked
    separately so a broken channel never inflates the degradation rate.
    """
    status = row["status"]
    if status == "failed":
        return "failed"
    if status == "cancelled":
        return "neutral"
    manual = (row["manual_rating"] or "").strip()
    if manual == "good":
        return "good"
    if manual == "slight":
        return "warn"
    if manual == "severe":
        return "bad"
    try:
        verdict = json.loads(row["verdict_json"] or "{}")
    except ValueError:
        verdict = {}
    level = str(verdict.get("level") or "")
    if level == "good":
        return "good"
    if level == "warn":
        return "warn"
    if level == "bad":
        return "bad"
    if level == "error":
        return "failed"
    return "neutral"


def _degraded_rate(good: int, warn: int, bad: int):
    scored = good + warn + bad
    if scored <= 0:
        return None
    return round(100.0 * bad / scored, 1)


KIND_CATEGORIES = {
    "candy": "decision", "ciallo": "decision", "dingdong": "decision",
    "ascii": "structural", "svg": "structural", "html3d": "structural",
    "custom": "custom",
}
CATEGORY_LABELS = {
    "decision": "判定题（candy/ciallo/叮咚鸡）",
    "structural": "结构题（字符画/鹈鹕/3D）",
    "custom": "自定义题",
}


def _category_for(prompt_kind: str) -> str:
    return KIND_CATEGORIES.get(prompt_kind or "custom", "custom")


def _empty_counter() -> dict:
    return {"total": 0, "good": 0, "warn": 0, "bad": 0, "failed": 0, "neutral": 0, "buckets": {}}


def _add_to_counter(counter: dict, cls: str, bucket: int, first_bucket: int, last_bucket: int) -> None:
    counter["total"] += 1
    if cls == "neutral":
        counter["neutral"] += 1
    else:
        counter[cls] += 1
    if first_bucket <= bucket <= last_bucket:
        b = counter["buckets"].setdefault(bucket, {"t": bucket, "total": 0, "good": 0, "warn": 0, "bad": 0, "failed": 0})
        b["total"] += 1
        if cls != "neutral":
            b[cls] += 1


def build_degradation_stats(rows, hours: int, now_epoch: int) -> dict:
    if hours <= 6:
        bucket_seconds = 300
    elif hours <= 48:
        bucket_seconds = 1800
    elif hours <= 168:
        bucket_seconds = 7200
    else:
        bucket_seconds = 86400
    bucket_count = min(96, max(8, (hours * 3600 + bucket_seconds - 1) // bucket_seconds))
    last_bucket = now_epoch // bucket_seconds * bucket_seconds
    first_bucket = last_bucket - (bucket_count - 1) * bucket_seconds

    models: dict[str, dict] = {}
    for row in rows:
        finished = int(row["finished_at"] or row["created_at"] or 0)
        if finished < first_bucket:
            continue
        model_name = row["requested_model"] or "?"
        model = models.setdefault(model_name, {
            "model": model_name, "total": 0, "good": 0, "warn": 0, "bad": 0, "failed": 0,
            "neutral": 0, "channels": {}, "buckets": {}, "cats": {},
        })
        cid = row["channel_id"]
        ckey = str(cid) if cid is not None else "un"
        chan = model["channels"].setdefault(ckey, {
            "channel_id": cid, "channel_name": row["channel_name"] or f"#{cid}",
            "total": 0, "good": 0, "warn": 0, "bad": 0, "failed": 0, "neutral": 0, "buckets": {}, "cats": {},
        })
        cls = _effective_class(row)
        cat = _category_for(row["prompt_kind"] if "prompt_kind" in row.keys() else "custom")
        bucket = finished // bucket_seconds * bucket_seconds
        for target in (model, chan):
            _add_to_counter(target, cls, bucket, first_bucket, last_bucket)
            cc = target["cats"].setdefault(cat, _empty_counter())
            _add_to_counter(cc, cls, bucket, first_bucket, last_bucket)

    def finish_counter(target: dict) -> None:
        target["degraded_rate"] = _degraded_rate(target["good"], target["warn"], target["bad"])
        target["scored"] = target["good"] + target["warn"] + target["bad"]
        target["insufficient"] = 0 < target["scored"] < DEG_INSUFFICIENT_SAMPLES
        series = []
        for idx in range(bucket_count):
            t = first_bucket + idx * bucket_seconds
            b = target["buckets"].get(t)
            if b:
                b["rate"] = _degraded_rate(b["good"], b["warn"], b["bad"])
                series.append(b)
            else:
                series.append({"t": t, "total": 0, "good": 0, "warn": 0, "bad": 0, "failed": 0, "rate": None})
        target["buckets"] = series

    def finish_target(target: dict) -> None:
        # Per-category breakdown; primary metric prefers deterministic decision questions.
        by_kind = []
        for cat in ("decision", "structural", "custom"):
            cc = target["cats"].get(cat)
            if not cc or cc["total"] == 0:
                continue
            finish_counter(cc)
            cc["category"] = cat
            cc["label"] = CATEGORY_LABELS[cat]
            by_kind.append(cc)
        target["by_kind"] = by_kind
        primary = None
        for cat in ("decision", "structural", "custom"):
            cc = target["cats"].get(cat)
            if cc and cc["scored"] > 0:
                primary = (cat, cc)
                break
        if primary is None:
            # only failures / neutral samples
            primary = ("decision", None)
        target["primary_category"] = primary[0]
        target["primary_label"] = CATEGORY_LABELS.get(primary[0], "")
        src = primary[1]
        if src:
            for key in ("total", "good", "warn", "bad", "failed", "neutral", "buckets", "degraded_rate", "scored", "insufficient"):
                target[key] = src[key]
        else:
            finish_counter(target)
        target.pop("cats", None)

    out_models = []
    for model in models.values():
        finish_target(model)
        channels = list(model["channels"].values())
        for chan in channels:
            finish_target(chan)
        channels.sort(key=lambda c: (
            c["degraded_rate"] is None, -(c["degraded_rate"] or 0), -c["bad"], c["channel_name"].casefold()
        ))
        model["channels"] = channels
        out_models.append(model)
    out_models.sort(key=lambda m: (m["degraded_rate"] is None, -(m["degraded_rate"] or 0), -m["bad"], m["model"].casefold()))
    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "hours": hours,
        "bucket_seconds": bucket_seconds,
        "insufficient_samples": DEG_INSUFFICIENT_SAMPLES,
        "category_labels": CATEGORY_LABELS,
        "models": out_models,
    }


def make_preview_ticket(job_id: str, ttl: int = 900) -> str:
    exp = int(time.time()) + ttl
    msg = f"{job_id}.{exp}".encode("ascii")
    sig = base64.urlsafe_b64encode(hmac.new(SECRET_KEY, msg, hashlib.sha256).digest()[:16]).rstrip(b"=").decode()
    return f"{exp}.{sig}"


def verify_preview_ticket(job_id: str, ticket: str) -> bool:
    try:
        exp_s, sig = ticket.split(".", 1)
        exp = int(exp_s)
    except (ValueError, AttributeError):
        return False
    if exp < time.time() or exp > time.time() + 3600:
        return False
    expected = make_preview_ticket(job_id, ttl=exp - int(time.time())).split(".", 1)[1]
    return hmac.compare_digest(expected, sig)


def is_admin(token: str) -> bool:
    if not token or len(token) > 8192:
        return False
    key = hashlib.sha256(token.encode("utf-8")).hexdigest()
    now = time.monotonic()
    with CACHE_LOCK:
        cached = AUTH_CACHE.get(key)
        if cached and cached[0] > now:
            return bool(cached[1])
    try:
        req = urllib.request.Request(AUTH_URL, headers={"Authorization": f"Bearer {token}", "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=6) as resp:
            payload = json.load(resp)
            user = payload.get("data") if isinstance(payload, dict) else {}
            ok = resp.status == 200 and isinstance(user, dict) and user.get("role") == "admin" and user.get("status") == "active"
    except Exception:
        ok = False
    with CACHE_LOCK:
        if len(AUTH_CACHE) > 512:
            AUTH_CACHE.clear()
        AUTH_CACHE[key] = (now + (60 if ok else 5), ok)
    return ok


def frame_ancestors(_query: str = "") -> str:
    # Allow embedding from any HTTP(S) admin origin/port (e.g. IP:port or custom domain).
    # Data/API endpoints still strictly require an admin Bearer token, never cookies alone.
    origins = {"'self'", "http:", "https:"}
    if FRAME_ORIGIN and FRAME_ORIGIN.startswith("https://"):
        origins.add(FRAME_ORIGIN)
    for item in FRAME_ANCESTORS:
        if re.fullmatch(r"https?://(?:\*\.)?[A-Za-z0-9.-]+(?::[0-9]{1,5})?", item):
            origins.add(item)
    return " ".join(sorted(origins))


def send_json(handler: BaseHTTPRequestHandler, status: int, value: dict) -> None:
    payload = json.dumps(value, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    compressed = "gzip" in handler.headers.get("Accept-Encoding", "").lower() and len(payload) >= 1024
    if compressed:
        payload = gzip.compress(payload, compresslevel=4)
    close_conn = status >= 400 or bool(getattr(handler, "close_connection", False))
    if close_conn:
        handler.close_connection = True
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(payload)))
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Vary", "Accept-Encoding")
    handler.send_header("X-Content-Type-Options", "nosniff")
    if close_conn:
        handler.send_header("Connection", "close")
    if compressed:
        handler.send_header("Content-Encoding", "gzip")
    try:
        handler.end_headers()
        handler.wfile.write(payload)
    except OSError:
        handler.close_connection = True


_ASSET_VER: dict[str, tuple[float, str]] = {}


def asset_version(name: str) -> str:
    """Content hash of a static asset so HTML always references fresh URLs."""
    try:
        stat = (ROOT / name).stat()
    except OSError:
        return "0"
    cached = _ASSET_VER.get(name)
    if cached and cached[0] == stat.st_mtime and cached[0] != 0:
        return cached[1]
    try:
        ver = hashlib.sha256((ROOT / name).read_bytes()).hexdigest()[:10]
    except OSError:
        return "0"
    _ASSET_VER[name] = (stat.st_mtime, ver)
    return ver


class Handler(BaseHTTPRequestHandler):
    server_version = "Sub2APIIntelTest/1.0"
    protocol_version = "HTTP/1.1"
    timeout = 30

    def log_message(self, _format: str, *_args: object) -> None:
        return

    def _read_json(self) -> dict | None:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = 0
        if length < 0 or length > 2 * 1024 * 1024:
            send_json(self, 413, {"message": "请求体过大"})
            return None
        raw = self.rfile.read(length) if length else b"{}"
        try:
            data = json.loads(raw.decode("utf-8"))
        except ValueError:
            send_json(self, 400, {"message": "JSON 格式无效"})
            return None
        if not isinstance(data, dict):
            send_json(self, 400, {"message": "请求体必须是 JSON 对象"})
            return None
        return data

    def _authorize(self) -> str | None:
        auth = self.headers.get("Authorization", "")
        token = auth[7:].strip() if auth.lower().startswith("bearer ") else ""
        if not token or not is_admin(token):
            send_json(self, 401, {"message": "需要管理员登录态，请从 Sub2API 后台菜单进入本页"})
            return None
        return auth

    @staticmethod
    def _strip_prefix(path: str) -> str:
        for p in API_PATH_PREFIXES:
            if path == p:
                return "/api"
            if path.startswith(p + "/"):
                return "/api" + path[len(p):]
        for p in PATH_PREFIXES:
            if path == p:
                return "/"
            if path.startswith(p + "/"):
                return path[len(p):] or "/"
        return path

    def do_GET(self) -> None:
        parsed = urlsplit(self.path)
        path = self._strip_prefix(parsed.path)
        params = parse_qs(parsed.query)
        if path in ("/healthz", "/intel-test/healthz"):
            send_json(self, 200, {"ok": True, "workers": WORKERS})
            return
        if path in ("/favicon.ico", "/intel-test/favicon.ico"):
            self.send_response(204)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if path.startswith("/preview/"):
            job_id = path.split("/", 2)[2]
            ticket = params.get("ticket", [""])[0]
            if not verify_preview_ticket(job_id, ticket):
                send_json(self, 403, {"message": "预览链接已过期，请刷新后重试"})
                return
            job = get_job(job_id, include_output=True)
            if not job:
                send_json(self, 404, {"message": "记录不存在"})
                return
            html = preview_document(job.get("output") or "", job.get("prompt_kind") or "custom")
            payload = html.encode("utf-8")
            ancestors = frame_ancestors(parsed.query)
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cross-Origin-Resource-Policy", "cross-origin")
            self.send_header(
                "Content-Security-Policy",
                "sandbox allow-scripts; default-src 'none'; style-src 'unsafe-inline'; "
                "script-src 'unsafe-inline' https://cdn.jsdelivr.net https://unpkg.com https://cdnjs.cloudflare.com; "
                "img-src data: blob:; font-src data:; connect-src 'none'; frame-ancestors " + ancestors,
            )
            try:
                self.end_headers()
                self.wfile.write(payload)
            except OSError:
                self.close_connection = True
            return

        if not path.startswith("/api"):
            self._serve_static(path, parsed.query, self.path)
            return

        if not self._authorize():
            return

        try:
            if path == "/api/overview":
                self._get_overview(params)
            elif path == "/api/jobs":
                status = params.get("status", [""])[0]
                statuses = tuple(s for s in status.split(",") if s in ("queued", "running", "completed", "failed", "cancelled")) or None
                cid = int(params.get("channel_id", ["0"])[0] or 0) or None
                limit = int(params.get("limit", ["100"])[0] or 100)
                send_json(self, 200, {"jobs": list_jobs(statuses, cid, limit)})
            elif path.startswith("/api/jobs/"):
                job_id = path.rsplit("/", 1)[-1]
                job = get_job(job_id, include_output=True)
                if not job:
                    send_json(self, 404, {"message": "任务不存在"})
                    return
                ticket = make_preview_ticket(job_id)
                # Relative URL: the browser resolves it against the current page address (<base>).
                job["preview_url"] = f"preview/{job_id}?ticket={ticket}"
                send_json(self, 200, {"job": job})
            elif path.startswith("/api/channels/") and path.endswith("/models"):
                cid = int(path.split("/")[3])
                force = params.get("force", [""])[0] == "1"
                data = fetch_channel_models(cid, self.headers.get("Authorization", ""), force=force)
                send_json(self, 200, data)
            elif path == "/api/stats/degradation":
                raw_hours = params.get("hours", ["24"])[0]
                try:
                    dhours = int(raw_hours)
                except ValueError:
                    raise ValueError("hours 需为 1-720 的整数")
                if not (1 <= dhours <= 720):
                    raise ValueError("hours 需为 1-720 的整数")
                cached = DEG_CACHE.get(dhours)
                if params.get("fresh", [""])[0] != "1" and cached and cached[0] > time.monotonic():
                    send_json(self, 200, cached[1])
                    return
                since = int(time.time()) - dhours * 3600
                rows = db_query(
                    "SELECT requested_model, channel_id, channel_name, status, verdict_json, manual_rating, prompt_kind, finished_at, created_at "
                    "FROM jobs WHERE COALESCE(finished_at, created_at) >= ? ORDER BY finished_at DESC LIMIT 20000",
                    (since,),
                )
                stats = build_degradation_stats(rows, dhours, int(time.time()))
                DEG_CACHE[dhours] = (time.monotonic() + 30, stats)
                send_json(self, 200, stats)
            elif path == "/api/schedules":
                rows = db_query("SELECT * FROM schedules ORDER BY enabled DESC, next_run_at ASC")
                items = []
                for r in rows:
                    d = dict(r)
                    d["channel_ids"] = schedule_channel_ids(r)
                    j = db_query("SELECT status, verdict_json, finished_at FROM jobs WHERE id=?", (d["last_job_id"],))
                    if j:
                        vj = json.loads(j[0]["verdict_json"] or "{}")
                        d["last_job_status"] = j[0]["status"]
                        d["last_job_verdict_label"] = vj.get("label", "")
                        d["last_job_finished_at"] = j[0]["finished_at"]
                    items.append(d)
                send_json(self, 200, {"schedules": items})
            else:
                send_json(self, 404, {"message": "接口不存在"})
        except ValueError as exc:
            send_json(self, 400, {"message": str(exc) or "参数格式错误"})
        except Exception as exc:  # noqa: BLE001
            print(f"GET {path} failed: {type(exc).__name__}: {exc}", flush=True)
            send_json(self, 502, {"message": f"读取失败：{str(exc)[:200]}"})

    def _get_overview(self, params: dict[str, list[str]]) -> None:
        accounts = fetch_accounts_raw()
        channels = [public_channel(a) for a in accounts]
        running = list_jobs(("queued", "running"), limit=100)
        limit = int(params.get("history_limit", ["80"])[0] or 80)
        history = list_jobs(("completed", "failed", "cancelled"), limit=limit)
        srows = db_query("SELECT * FROM schedules ORDER BY enabled DESC, next_run_at ASC")
        schedules = []
        for r in srows:
            d = dict(r)
            ids = schedule_channel_ids(r)
            d["channel_ids"] = ids
            d["channel_names"] = [
                next((c["name"] for c in channels if c["id"] == cid), f"#{cid}") for cid in ids
            ]
            d["channel_name"] = d["channel_names"][0] if d["channel_names"] else f"已删除渠道 #{d['channel_id']}"
            if d["last_job_id"]:
                j = db_query("SELECT status, verdict_json FROM jobs WHERE id=?", (d["last_job_id"],))
                if j:
                    d["last_job_status"] = j[0]["status"]
                    try:
                        d["last_job_verdict_label"] = json.loads(j[0]["verdict_json"] or "{}").get("label", "")
                    except ValueError:
                        d["last_job_verdict_label"] = ""
            schedules.append(d)
        stats = {
            "running": sum(1 for j in running if j["status"] == "running"),
            "queued": sum(1 for j in running if j["status"] == "queued"),
            "schedules_enabled": sum(1 for s in schedules if s["enabled"]),
            "channels_total": len(channels),
        }
        send_json(self, 200, {
            "channels": channels,
            "running": running,
            "history": history,
            "schedules": schedules,
            "stats": stats,
            "presets": PRESETS,
            "api_types": API_TYPES,
            "ua_presets": UA_PRESETS,
            "codex_version": get_codex_version(),
        })

    def _public_base_href(self, raw_request_path: str) -> str:
        """Compute directory href relative to current origin so <base> uses the page's own address."""
        candidate = (self.headers.get("X-Forwarded-Prefix") or "").strip()
        if not candidate or not candidate.startswith("/"):
            path_only = urlsplit(raw_request_path).path.rstrip("/")
            for prefix in ("/sub2api-intel-test", "/intel-test"):
                if path_only == prefix or path_only.startswith(prefix + "/"):
                    candidate = prefix
                    break
            else:
                ref = urlsplit(self.headers.get("Referer") or "").path.rstrip("/")
                for prefix in ("/sub2api-intel-test", "/intel-test"):
                    if ref == prefix or ref.startswith(prefix + "/"):
                        candidate = prefix
                        break
        if not candidate or candidate == "/" or not re.fullmatch(r"/[A-Za-z0-9/_-]+", candidate):
            candidate = "/intel-test"
        return candidate.rstrip("/") + "/"

    def _serve_static(self, path: str, query: str, raw_request_path: str = "") -> None:
        asset = "index.html" if path in ("/", "/index.html") else path.lstrip("/")
        if asset not in ("index.html", "app.js", "styles.css"):
            send_json(self, 404, {"message": "not found"})
            return
        nonce = ""
        try:
            payload = (ROOT / asset).read_bytes()
            if asset == "index.html":
                base_href = self._public_base_href(raw_request_path or path)
                html_text = payload.decode("utf-8")
                # Self-contained page: inline CSS and JS so a flaky network cannot produce
                # an unstyled page or a forever-blank skeleton from a failed subrequest.
                nonce = secrets.token_urlsafe(16)
                inlined = False
                try:
                    css = (ROOT / "styles.css").read_text(encoding="utf-8")
                    js = (ROOT / "app.js").read_text(encoding="utf-8")
                    js = js.replace("</script", "<\\/script").replace("<!--", "<\\!--")
                    html_css = html_text.replace('<link rel="stylesheet" href="styles.css">', "<style>\n" + css + "\n</style>", 1)
                    html_js = html_css.replace('<script src="app.js" defer></script>', "", 1)
                    html_js = html_js.replace("</body>", '<script nonce="' + nonce + '">\n' + js + "\n</script>\n</body>", 1)
                    if html_js != html_text and "<style>" in html_js and ('nonce="' + nonce) in html_js:
                        html_text = html_js
                        inlined = True
                except OSError:
                    inlined = False
                if not inlined:
                    # Fallback: versioned same-origin external assets (older behavior).
                    base_dir = base_href.rstrip("/")
                    html_text = html_text.replace('href="styles.css"', f'href="{base_dir}/styles.css?v=' + asset_version("styles.css") + '"', 1)
                    html_text = html_text.replace('src="app.js"', f'src="{base_dir}/app.js?v=' + asset_version("app.js") + '"', 1)
                base_tag = f'<base href="{base_href}">'
                if "<base " in html_text:
                    html_text = re.sub(r'<base\s+href="[^"]*">', base_tag, html_text, count=1)
                elif '<meta charset="utf-8">' in html_text:
                    html_text = html_text.replace('<meta charset="utf-8">', '<meta charset="utf-8">\n  ' + base_tag, 1)
                else:
                    html_text = html_text.replace("<head>", "<head>\n  " + base_tag, 1)
                payload = html_text.encode("utf-8")
        except OSError:
            send_json(self, 500, {"message": "页面资源不可用"})
            return
        ctype = mimetypes.guess_type(asset)[0] or "application/octet-stream"
        compressed = "gzip" in self.headers.get("Accept-Encoding", "").lower() and len(payload) >= 1024
        headers = [
            ("Content-Type", f"{ctype}; charset=utf-8"),
            ("Cache-Control", "no-store" if asset == "index.html" else "public, max-age=300"),
            ("Referrer-Policy", "no-referrer"),
            ("X-Content-Type-Options", "nosniff"),
            ("Cross-Origin-Resource-Policy", "cross-origin"),
            ("Vary", "Accept-Encoding"),
        ]
        script_src = "script-src 'self'" + (f" 'nonce-{nonce}'" if nonce else "")
        headers.append((
            "Content-Security-Policy",
            "default-src 'self'; " + script_src + "; style-src 'self' 'unsafe-inline'; connect-src 'self'; "
            "img-src 'self' data:; object-src 'none'; base-uri 'self'; frame-src 'self' about:; frame-ancestors "
            + frame_ancestors(query),
        ))
        if compressed:
            payload = gzip.compress(payload, compresslevel=5)
            headers.append(("Content-Encoding", "gzip"))
        try:
            self.send_response(200)
            for k, v in headers:
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
        except OSError:
            # Client (browser/Cloudflare) vanished mid-transfer on a flaky network: normal, not a bug.
            self.close_connection = True

    def do_POST(self) -> None:
        parsed = urlsplit(self.path)
        path = self._strip_prefix(parsed.path)
        auth_header = self._authorize()
        if not auth_header:
            return
        body = self._read_json()
        if body is None:
            return
        try:
            if path == "/api/jobs":
                self._post_jobs(body)
            elif path.startswith("/api/jobs/") and path.endswith("/cancel"):
                job_id = path.split("/")[3]
                self._post_cancel(job_id)
            elif path.startswith("/api/jobs/") and path.endswith("/review"):
                job_id = path.split("/")[3]
                rating = str(body.get("manual_rating", "") or "")
                if rating not in ("", "good", "slight", "severe"):
                    raise ValueError("manual_rating 必须是 good/slight/severe 之一")
                note = str(body.get("manual_note", "") or "")[:2000]
                n = db_execute("UPDATE jobs SET manual_rating=?, manual_note=? WHERE id=?", (rating, note, job_id))
                if not n:
                    send_json(self, 404, {"message": "任务不存在"})
                    return
                send_json(self, 200, {"job": get_job(job_id, include_output=True)})
            elif path == "/api/history/clear":
                cid = body.get("channel_id")
                if cid:
                    n = db_execute("DELETE FROM jobs WHERE status IN ('completed','failed','cancelled') AND channel_id=?", (int(cid),))
                else:
                    n = db_execute("DELETE FROM jobs WHERE status IN ('completed','failed','cancelled')")
                send_json(self, 200, {"deleted": n})
            elif path == "/api/schedules":
                self._post_schedule(body)
            elif path.startswith("/api/schedules/") and path.endswith("/run"):
                sid = int(path.split("/")[3])
                self._run_schedule_now(sid)
            else:
                send_json(self, 404, {"message": "接口不存在"})
        except ValueError as exc:
            send_json(self, 400, {"message": str(exc) or "参数校验失败"})
        except Exception as exc:  # noqa: BLE001
            print(f"POST {path} failed: {type(exc).__name__}: {exc}", flush=True)
            send_json(self, 502, {"message": f"操作失败：{str(exc)[:200]}"})

    def do_DELETE(self) -> None:
        path = self._strip_prefix(urlsplit(self.path).path)
        if not self._authorize():
            return
        try:
            if path.startswith("/api/jobs/"):
                job_id = path.rsplit("/", 1)[-1]
                rows = db_query("SELECT status FROM jobs WHERE id=?", (job_id,))
                if not rows:
                    send_json(self, 404, {"message": "任务不存在"})
                    return
                if rows[0]["status"] in ("queued", "running"):
                    send_json(self, 409, {"message": "任务仍在执行，请先取消"})
                    return
                db_execute("DELETE FROM jobs WHERE id=?", (job_id,))
                send_json(self, 200, {"deleted": True})
            elif path.startswith("/api/schedules/"):
                sid = int(path.rsplit("/", 1)[-1])
                db_execute("DELETE FROM schedules WHERE id=?", (sid,))
                send_json(self, 200, {"deleted": True})
            else:
                send_json(self, 404, {"message": "接口不存在"})
        except ValueError as exc:
            send_json(self, 400, {"message": str(exc)})
        except Exception as exc:  # noqa: BLE001
            send_json(self, 502, {"message": f"删除失败：{str(exc)[:200]}"})

    def _post_jobs(self, body: dict) -> None:
        raw_ids = body.get("channel_ids")
        if not raw_ids:
            raw_ids = [body.get("channel_id")]
        channel_ids = []
        for value in raw_ids:
            try:
                cid = int(value)
            except (TypeError, ValueError):
                continue
            if cid > 0 and cid not in channel_ids:
                channel_ids.append(cid)
        if not channel_ids:
            raise ValueError("请至少选择一个渠道")
        if len(channel_ids) > 30:
            raise ValueError("单次最多同时提交 30 个渠道")

        model = str(body.get("model") or "").strip()
        if not model or len(model) > 200:
            raise ValueError("请填写有效的模型名称（或自定义模型名）")
        api_type = str(body.get("api_type") or "auto")
        if api_type not in API_TYPES:
            raise ValueError("不支持的测试接口类型")
        prompt_preset = str(body.get("prompt_preset") or "ascii_pet")
        if prompt_preset not in PRESETS:
            raise ValueError("未知的提示词模板")
        prompt = str(body.get("prompt") if body.get("prompt") is not None else "").strip()
        if not prompt:
            prompt = PRESETS[prompt_preset]["prompt"]
        if prompt_preset == "custom" and not prompt:
            raise ValueError("自定义提示词不能为空")
        if len(prompt) > 50000:
            raise ValueError("提示词长度不能超过 50000 字符")
        try:
            max_tokens = int(body.get("max_tokens") or 8192)
        except (TypeError, ValueError):
            raise ValueError("max_tokens 必须是整数")
        max_tokens = max(64, min(32768, max_tokens))
        accounts = {int(a["id"]): a for a in fetch_accounts_raw() if int(a["id"]) in channel_ids}
        missing = [cid for cid in channel_ids if cid not in accounts]
        if missing:
            raise ValueError(f"渠道不存在或已删除：{missing}")

        ua_preset = str(body.get("ua_preset") or "auto")
        if ua_preset not in UA_PRESETS:
            ua_preset = "auto"
        ua_custom = str(body.get("ua_custom") or "")[:512]
        created = []
        for cid in channel_ids:
            created.append(enqueue_job(
                account=accounts[cid], model=model, api_type=api_type, prompt_preset=prompt_preset,
                prompt=prompt, max_tokens=max_tokens, apply_mapping=False,
                ua_preset=ua_preset, ua_custom=ua_custom,
            ))
        send_json(self, 200, {"jobs": created, "count": len(created)})

    def _post_cancel(self, job_id: str) -> None:
        rows = db_query("SELECT status FROM jobs WHERE id=?", (job_id,))
        if not rows:
            send_json(self, 404, {"message": "任务不存在"})
            return
        status = rows[0]["status"]
        if status not in ("queued", "running"):
            send_json(self, 200, {"job": get_job(job_id, include_output=False)})
            return
        ev = CANCEL_EVENTS.get(job_id)
        if ev is not None:
            ev.set()
        # If still queued (not picked up by a worker), mark cancelled right away.
        now_c = time.time()
        n = db_execute(
            "UPDATE jobs SET status='cancelled', finished_at=?, duration_ms=NULL, verdict_json=? WHERE id=? AND status='queued'",
            (now_c, json.dumps({"level": "warn", "label": "已取消", "summary": "排队时被取消", "flags": [], "metrics": {}}, ensure_ascii=False), job_id),
        )
        if not n:
            # Running: worker will observe cancel_event shortly; also do not force status so partial output is saved by worker.
            send_json(self, 200, {"job": get_job(job_id, include_output=False), "cancelling": True})
            return
        send_json(self, 200, {"job": get_job(job_id, include_output=False)})

    def _post_schedule(self, body: dict) -> None:
        raw_ids = body.get("channel_ids")
        if not isinstance(raw_ids, list) or not raw_ids:
            raw_ids = [body.get("channel_id")]
        channel_ids: list[int] = []
        for value in raw_ids:
            try:
                cid = int(value)
            except (TypeError, ValueError):
                continue
            if cid > 0 and cid not in channel_ids:
                channel_ids.append(cid)
        if not channel_ids:
            raise ValueError("请至少选择一个渠道")
        if len(channel_ids) > 30:
            raise ValueError("单个定时计划最多选择 30 个渠道")
        known = {int(a["id"]) for a in fetch_accounts_raw()}
        missing = [cid for cid in channel_ids if cid not in known]
        if missing:
            raise ValueError(f"渠道不存在或已删除：{missing}")
        channel_id = channel_ids[0]
        channel_ids_json = json.dumps(channel_ids)
        model = str(body.get("model") or "").strip()
        if not model or len(model) > 200:
            raise ValueError("定时任务必须指定模型")
        api_type = str(body.get("api_type") or "auto")
        if api_type not in API_TYPES:
            raise ValueError("测试接口类型无效")
        prompt_preset = str(body.get("prompt_preset") or "pelican_svg")
        if prompt_preset not in PRESETS:
            raise ValueError("提示词模板无效")
        custom_prompt = str(body.get("custom_prompt") or body.get("prompt") or "")[:50000]
        prompt, _, _ = compute_prompt_for(prompt_preset, custom_prompt)
        if not prompt:
            raise ValueError("自定义提示词不能为空")
        try:
            interval_minutes = int(body.get("interval_minutes") or 60)
            max_tokens = int(body.get("max_tokens") or 8192)
        except (TypeError, ValueError):
            raise ValueError("间隔与 max_tokens 必须为整数")
        if not (1 <= interval_minutes <= 10080):
            raise ValueError("执行间隔需在 1 分钟到 7 天（10080 分钟）之间")
        max_tokens = max(64, min(32768, max_tokens))
        enabled = 1 if body.get("enabled", True) else 0
        now = time.time()
        sid = body.get("id")
        if sid:
            sid = int(sid)
            old = db_query("SELECT * FROM schedules WHERE id=?", (sid,))
            if not old:
                send_json(self, 404, {"message": "定时计划不存在"})
                return
            next_run = now + interval_minutes * 60 if enabled else float(old[0]["next_run_at"])
            ua_preset_s = str(body.get("ua_preset") or "auto")
            if ua_preset_s not in UA_PRESETS:
                ua_preset_s = "auto"
            ua_custom_s = str(body.get("ua_custom") or "")[:512]
            db_execute(
                "UPDATE schedules SET channel_id=?, channel_ids=?, enabled=?, interval_minutes=?, model=?, api_type=?, prompt_preset=?, "
                "custom_prompt=?, max_tokens=?, next_run_at=?, updated_at=?, ua_preset=?, ua_custom=? WHERE id=?",
                (channel_id, channel_ids_json, enabled, interval_minutes, model, api_type, prompt_preset, custom_prompt, max_tokens, next_run, now, ua_preset_s, ua_custom_s, sid),
            )
        else:
            with DB_LOCK:
                conn = _connect()
                try:
                    ua_preset_s = str(body.get("ua_preset") or "auto")
                    if ua_preset_s not in UA_PRESETS:
                        ua_preset_s = "auto"
                    ua_custom_s = str(body.get("ua_custom") or "")[:512]
                    cur = conn.execute(
                        "INSERT INTO schedules (channel_id, channel_ids, enabled, interval_minutes, model, api_type, prompt_preset, "
                        "custom_prompt, max_tokens, next_run_at, created_at, updated_at, ua_preset, ua_custom) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (channel_id, channel_ids_json, enabled, interval_minutes, model, api_type, prompt_preset, custom_prompt, max_tokens, now + interval_minutes * 60, now, now, ua_preset_s, ua_custom_s),
                    )
                    conn.commit()
                    sid = int(cur.lastrowid)
                finally:
                    conn.close()
        send_json(self, 200, {"id": sid, "schedules": [dict(r) for r in db_query("SELECT * FROM schedules WHERE id=?", (sid,))]})

    def _run_schedule_now(self, sid: int) -> None:
        rows = db_query("SELECT * FROM schedules WHERE id=?", (sid,))
        if not rows:
            send_json(self, 404, {"message": "定时计划不存在"})
            return
        sched = rows[0]
        prompt, preset_id, _ = compute_prompt_for(sched["prompt_preset"], sched["custom_prompt"])
        if not prompt:
            raise ValueError("该计划的提示词为空")
        created = []
        for cid in schedule_channel_ids(sched):
            account = fetch_account_raw(cid)
            if not account:
                continue
            created.append(enqueue_job(
                account=account, model=sched["model"], api_type=sched["api_type"], prompt_preset=preset_id,
                prompt=prompt, max_tokens=int(sched["max_tokens"]), apply_mapping=False,
                ua_preset=sched["ua_preset"] or "auto", ua_custom=sched["ua_custom"] or "",
                source="schedule", schedule_id=sid,
            ))
        if not created:
            raise ValueError("该计划绑定的渠道均已不存在")
        now = time.time()
        db_execute("UPDATE schedules SET last_run_at=?, next_run_at=?, last_job_id=?, updated_at=? WHERE id=?",
                   (now, now + int(sched["interval_minutes"]) * 60, created[-1]["id"], now, sid))
        send_json(self, 200, {"job": created[0], "jobs": created, "count": len(created)})


def main() -> None:
    init_storage()
    for idx in range(WORKERS):
        threading.Thread(target=worker_loop, name=f"intel-worker-{idx}", daemon=True).start()
    threading.Thread(target=scheduler_loop, name="intel-scheduler", daemon=True).start()
    class QuietServer(ThreadingHTTPServer):
        daemon_threads = True

        def handle_error(self, request, client_address):
            exc = sys.exc_info()[1]
            if isinstance(exc, (BrokenPipeError, ConnectionResetError, TimeoutError, OSError)) and \
               isinstance(exc, (ConnectionError, TimeoutError, BrokenPipeError)):
                return
            super().handle_error(request, client_address)

    server = QuietServer((LISTEN_HOST, LISTEN_PORT), Handler)
    print(f"sub2api-intel-test listening on {LISTEN_HOST}:{LISTEN_PORT}, workers={WORKERS}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
