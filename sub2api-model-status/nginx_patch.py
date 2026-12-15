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
HOST_START = "# BEGIN sub2api-model-status host route"
HOST_END = "# END sub2api-model-status host route"
MANAGED_DEFAULT_LISTEN = "listen 3000 default_server; # sub2api-model-status managed default"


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


def host_block(host: str, port: int, server_name: str) -> str:
    if not server_name or not re.fullmatch(r"[A-Za-z0-9_.:\[\]-]+", server_name):
        raise SystemExit("invalid Nginx server name")
    upstream = f"http://{host}:{port}"
    return "\n".join([
        HOST_START,
        "server {",
        "    listen 3000;",
        f"    server_name {server_name};",
        "    client_max_body_size 50m;",
        "    location = /model-status {",
        f"        proxy_pass {upstream}/;",
        "        proxy_http_version 1.1;",
        "        proxy_set_header Host $host;",
        "        proxy_set_header X-Real-IP $remote_addr;",
        "        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;",
        "        proxy_set_header X-Forwarded-Proto $scheme;",
        "        proxy_set_header X-Frame-Options \"\";",
        "        proxy_hide_header X-Frame-Options;",
        "        access_log off;",
        "        add_header Cache-Control \"no-store\" always;",
        "    }",
        "    location ^~ /model-status/ {",
        f"        proxy_pass {upstream}/;",
        "        proxy_http_version 1.1;",
        "        proxy_set_header Host $host;",
        "        proxy_set_header X-Real-IP $remote_addr;",
        "        proxy_set_header X-Forwarded-Proto $scheme;",
        "        access_log off;",
        "        add_header Cache-Control \"no-store\" always;",
        "    }",
        "    location ^~ /api/enhancements/model-status/ {",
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
        "    location = /sub2api-model-status {",
        f"        proxy_pass {upstream}/;",
        "        proxy_http_version 1.1;",
        "        proxy_set_header Host $host;",
        "        proxy_set_header X-Frame-Options \"\";",
        "        proxy_hide_header X-Frame-Options;",
        "        access_log off;",
        "        add_header Cache-Control \"no-store\" always;",
        "    }",
        "    location ^~ /sub2api-model-status/ {",
        f"        proxy_pass {upstream}/;",
        "        proxy_http_version 1.1;",
        "        proxy_set_header Host $host;",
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
        "        proxy_read_timeout 45s;",
        "        access_log off;",
        "        add_header Cache-Control \"no-store\" always;",
        "    }",
        "    location / {",
        "        proxy_pass http://new-api:3000;",
        "        proxy_http_version 1.1;",
        "        proxy_set_header Host $host;",
        "        proxy_set_header X-Real-IP $remote_addr;",
        "        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;",
        "        proxy_set_header X-Forwarded-Proto $scheme;",
        "        proxy_set_header Upgrade $http_upgrade;",
        "        proxy_set_header Connection \"upgrade\";",
        "        proxy_read_timeout 3600s;",
        "        proxy_buffering off;",
        "    }",
        "}",
        HOST_END,
    ])


def write_config(path: Path, content: str, mode: int) -> None:
    # Preserve the inode: Docker bind-mounts this individual configuration file.
    with path.open("w", encoding="utf-8") as output:
        output.write(content)
        output.flush()
        os.fsync(output.fileno())
    os.chmod(path, mode)


def update(path: Path, action: str, host: str = "", port: int = 8162, server_name: str = "sub.0402051.xyz") -> None:
    original = path.read_text(encoding="utf-8")
    mode = path.stat().st_mode & 0o777
    start_count = original.count(START)
    end_count = original.count(END)
    host_start_count = original.count(HOST_START)
    host_end_count = original.count(HOST_END)
    if (
        start_count != end_count or start_count > 1
        or host_start_count != host_end_count or host_start_count > 1
    ):
        raise SystemExit("managed Nginx markers are incomplete or duplicated")

    if start_count:
        pattern = re.compile(re.escape(START) + r".*?" + re.escape(END) + r"\n?", re.S)
        updated = pattern.sub("", original)
    else:
        updated = original
    if host_start_count:
        pattern = re.compile(re.escape(HOST_START) + r".*?" + re.escape(HOST_END) + r"\n{0,2}", re.S)
        updated = pattern.sub("", updated)
    if action == "remove":
        updated = updated.replace(MANAGED_DEFAULT_LISTEN, "listen 3000;")

    if action == "install":
        server_match = re.search(r"^\s*server\s*\{", updated, re.M)
        if not server_match:
            raise SystemExit("Nginx server block was not found")
        match = re.search(r"^\s*location\s+/\s*\{", updated, re.M)
        if not match:
            raise SystemExit("Nginx fallback location was not found")
        updated = (
            updated[:server_match.start()] + host_block(host, port, server_name) + "\n\n" +
            updated[server_match.start():match.start()] + block(host, port) + "\n" +
            updated[match.start():]
        )
        # The dedicated hostname server is inserted before the existing fallback.
        # Make the fallback explicit so unrelated tunnel hostnames do not receive
        # the Sub2API page (which can trigger iframe response blocking).
        if not re.search(r"(?m)^\s*listen\s+3000\s+default_server\s*;", updated):
            updated = re.sub(
                r"(?m)^(\s*server\s*\{\s*\n\s*)listen\s+3000;\s*\n(\s*server_name\s+_;)",
                lambda match: match.group(1) + MANAGED_DEFAULT_LISTEN + "\n" + match.group(2),
                updated,
                count=1,
            )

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
    parser.add_argument("--server-name", default="sub.0402051.xyz")
    args = parser.parse_args()
    update(args.config, args.action, args.host, args.port, args.server_name)


if __name__ == "__main__":
    main()
