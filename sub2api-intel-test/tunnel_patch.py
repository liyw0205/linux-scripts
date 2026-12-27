#!/usr/bin/env python3
"""Maintain Cloudflare Tunnel ingress rules for the Sub2API 降智测试 page.

Cloudflare tunnels managed locally via runtime.yml match path rules before the
fallback service (which points to the Sub2API container). Adding explicit path
rules routes /intel-test and its API to our sidecar without touching Sub2API.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

RULE_PATHS = (
    r"/intel-test(?:/.*)?",
    r"/sub2api-intel-test(?:/.*)?",
    r"/api/enhancements/sub2api-intel-test(?:/.*)?",
)
MANAGED_PATHS = set(RULE_PATHS)


def _load_runtime(path: Path) -> dict:
    raw = path.read_text(encoding="utf-8").strip()
    data = json.loads(raw) if raw.startswith("{") else None
    if not isinstance(data, dict) or not isinstance(data.get("ingress"), list):
        raise RuntimeError(f"{path}: runtime.yml 不是预期的 JSON 格式 ingress 配置，已跳过修改")
    return data


def find_matching_runtimes(tunnels_root: Path, domain: str) -> list[Path]:
    matches = []
    if not tunnels_root.is_dir():
        return matches
    for candidate in sorted(tunnels_root.glob("*/runtime.yml")):
        try:
            data = _load_runtime(candidate)
        except Exception:
            continue
        for rule in data["ingress"]:
            if isinstance(rule, dict) and rule.get("hostname") == domain:
                matches.append(candidate)
                break
    return matches


def update_runtime_file(path: Path, action: str, domain: str, service: str) -> bool:
    data = _load_runtime(path)
    ingress = data["ingress"]
    filtered = [
        rule for rule in ingress
        if not (
            isinstance(rule, dict)
            and rule.get("hostname") == domain
            and rule.get("path") in MANAGED_PATHS
        )
    ]
    if action == "install":
        new_rules = [
            {"hostname": domain, "path": rule_path, "service": service}
            for rule_path in RULE_PATHS
        ]
        # Insert before the catch-all (first rule with no path or different fallback).
        insert_at = len(filtered)
        for idx, rule in enumerate(filtered):
            if not isinstance(rule, dict) or not rule.get("path"):
                insert_at = idx
                break
        filtered = filtered[:insert_at] + new_rules + filtered[insert_at:]

    if filtered == ingress:
        return False
    data["ingress"] = filtered

    # Validate syntax first using cloudflared when available.
    mode = path.stat().st_mode & 0o777
    backup = path.with_name(path.name + ".before-intel-test")
    if not backup.exists():
        shutil.copy2(path, backup)
        os.chmod(backup, mode)

    fd, tmp_name = tempfile.mkstemp(prefix="runtime-", suffix=".yml", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(data, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp_name, mode)
        os.replace(tmp_name, path)
    finally:
        if os.path.exists(tmp_name):
            os.unlink(tmp_name)

    validator = find_cloudflared()
    if validator and not _validate_config(validator, path):
        # Restore previous content from our pre-write state instead of older first backup.
        previous_data = dict(data)
        previous_data["ingress"] = ingress
        path.write_text(json.dumps(previous_data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        os.chmod(path, mode)
        raise RuntimeError(f"{path}: cloudflared ingress validate 未通过，已回滚配置")
    return True


def find_cloudflared() -> str | None:
    candidates = ["/var/lib/cfpanel/bin/cloudflared", "/usr/local/bin/cloudflared", "/usr/bin/cloudflared"]
    for c in candidates:
        if os.path.isfile(c) and os.access(c, os.X_OK):
            return c
    which = shutil.which("cloudflared")
    return which


def _validate_config(binary: str, path: Path) -> bool:
    result = subprocess.run(
        [binary, "tunnel", "--config", str(path), "ingress", "validate"],
        text=True, capture_output=True, timeout=20, check=False,
    )
    return result.returncode == 0


def find_tunnel_unit(path: Path, data: dict) -> str | None:
    tunnel_id = str(data.get("tunnel") or path.parent.name)
    candidates = [f"cfpanel-tunnel-{tunnel_id}.service"]
    etc = Path("/etc/systemd/system")
    if etc.is_dir():
        for unit in sorted(etc.glob("*.service")):
            try:
                text = unit.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if str(path) in text:
                candidates.insert(0, unit.name)
    for unit in candidates:
        r = subprocess.run(["systemctl", "cat", unit], text=True, capture_output=True, timeout=10, check=False)
        if r.returncode == 0:
            return unit
    return None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices={"install", "remove"})
    parser.add_argument("--tunnels-root", type=Path, default=Path("/var/lib/cfpanel/tunnels"))
    parser.add_argument("--domain", required=True)
    parser.add_argument("--service", default="")
    parser.add_argument("--no-restart", action="store_true")
    args = parser.parse_args()

    if args.domain and not re.fullmatch(r"[A-Za-z0-9.:\-\[\]]+", args.domain):
        raise SystemExit("非法的域名参数")

    runtimes = find_matching_runtimes(args.tunnels_root, args.domain)
    if not runtimes:
        print(f"提示：在 {args.tunnels_root} 下未找到 {args.domain} 对应的本地 Tunnel 配置，跳过 Tunnel 路由修改。")
        return

    units_to_restart: list[str] = []
    for path in runtimes:
        data = _load_runtime(path)
        changed = update_runtime_file(path, args.action, args.domain, args.service)
        print(f"{'已更新' if changed else '无需变更'} Tunnel 配置: {path}")
        unit = find_tunnel_unit(path, data)
        if changed and unit and unit not in units_to_restart:
            units_to_restart.append(unit)

    if args.no_restart or not units_to_restart:
        return
    for unit in units_to_restart:
        subprocess.run(["systemctl", "restart", unit], check=True, timeout=30)
        deadline = time.time() + 20
        while time.time() < deadline:
            r = subprocess.run(["systemctl", "is-active", unit], text=True, capture_output=True, check=False)
            if r.stdout.strip() == "active":
                print(f"Tunnel 连接器已平滑重载: {unit}")
                break
            time.sleep(0.5)
        else:
            raise RuntimeError(f"Tunnel 服务 {unit} 重启后未恢复 active 状态")


if __name__ == "__main__":
    main()
