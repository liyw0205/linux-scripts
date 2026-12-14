#!/usr/bin/env python3
"""Add or remove only the Sub2API status locations in the shared Nginx config."""

from __future__ import annotations

import argparse
import os
import re
import shutil
from pathlib import Path

START = "    # BEGIN sub2api-model-status managed routes"
END = "    # END sub2api-model-status managed routes"


def block(host: str, port: int) -> str:
    upstream = f"http://{host}:{port}"
    return "\n".join([
        START,
        "    location = /sub2api-model-status {",
        f"        proxy_pass {upstream}/;",
        "        proxy_http_version 1.1;",
        "        proxy_set_header Host $host;",
        "        proxy_set_header Authorization $http_authorization;",
        "        proxy_set_header X-Real-IP $remote_addr;",
        "        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;",
        "        proxy_set_header X-Forwarded-Proto $scheme;",
        "        proxy_set_header X-Frame-Options \"\";",
        "        proxy_hide_header X-Frame-Options;",
        "        access_log off;",
        "        add_header Cache-Control \"no-store\" always;",
        "    }",
        "    location ^~ /sub2api-model-status/ {",
        f"        proxy_pass {upstream}/;",
        "        proxy_http_version 1.1;",
        "        proxy_set_header Host $host;",
        "        proxy_set_header X-Real-IP $remote_addr;",
        "        proxy_set_header X-Forwarded-Proto $scheme;",
        "        access_log off;",
        "        add_header Cache-Control \"no-store\" always;",
        "    }",
        "    location ^~ /api/enhancements/sub2api-model-status/ {",
        f"        proxy_pass {upstream};",
        "        proxy_http_version 1.1;",
        "        proxy_set_header Host $host;",
        "        proxy_set_header Authorization $http_authorization;",
        "        proxy_set_header X-Real-IP $remote_addr;",
        "        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;",
        "        proxy_set_header X-Forwarded-Proto $scheme;",
        "        proxy_read_timeout 45s;",
        "        access_log off;",
        "        add_header Cache-Control \"no-store\" always;",
        "    }",
        END,
    ])


def write_config(path: Path, content: str, mode: int) -> None:
    # Preserve the inode: Docker bind-mounts this individual configuration file.
    with path.open("w", encoding="utf-8") as output:
        output.write(content)
        output.flush()
        os.fsync(output.fileno())
    os.chmod(path, mode)


def update(path: Path, action: str, host: str = "", port: int = 8162) -> None:
    original = path.read_text(encoding="utf-8")
    mode = path.stat().st_mode & 0o777
    start_count = original.count(START)
    end_count = original.count(END)
    if start_count != end_count or start_count > 1:
        raise SystemExit("managed Nginx markers are incomplete or duplicated")

    if start_count:
        pattern = re.compile(re.escape(START) + r".*?" + re.escape(END) + r"\n?", re.S)
        updated = pattern.sub("", original)
    else:
        updated = original

    if action == "install":
        if not re.search(r"^\s*server\s*\{", updated, re.M):
            raise SystemExit("Nginx server block was not found")
        match = re.search(r"^\s*location\s+/\s*\{", updated, re.M)
        if not match:
            raise SystemExit("Nginx fallback location was not found")
        updated = updated[:match.start()] + block(host, port) + "\n" + updated[match.start():]

    if updated == original:
        return
    backup = path.with_name(path.name + ".before-sub2api-model-status")
    if not backup.exists():
        shutil.copy2(path, backup)
    write_config(path, updated, mode)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices={"install", "remove"})
    parser.add_argument("config", type=Path)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8162)
    args = parser.parse_args()
    update(args.config, args.action, args.host, args.port)


if __name__ == "__main__":
    main()
