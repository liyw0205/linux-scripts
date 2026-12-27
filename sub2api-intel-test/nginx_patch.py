#!/usr/bin/env python3
"""Add or remove only the Sub2API 降智测试 routes in the shared Nginx config.

Uses its own markers and never edits sub2api-model-status blocks or the main
Sub2API application proxy upstream. Preserves file inode for Docker bind mounts.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
from pathlib import Path

MARK_BEGIN = "# BEGIN sub2api-intel-test managed routes"
MARK_END = "# END sub2api-intel-test managed routes"


def block(host: str, port: int) -> str:
    upstream = f"http://{host}:{port}"
    lines = [f"    {MARK_BEGIN}"]
    for exact, prefix in (
        ("/intel-test", "/intel-test/"),
        ("/sub2api-intel-test", "/sub2api-intel-test/"),
    ):
        for loc, pass_url in ((f"= {exact}", f"{upstream}/"), (f"^~ {prefix}", f"{upstream}/")):
            lines.extend([
                f"    location {loc} {{",
                f"        proxy_pass {pass_url};",
                f"        proxy_set_header X-Forwarded-Prefix {exact};",
                "        proxy_http_version 1.1;",
                "        proxy_set_header Host $host;",
                "        proxy_set_header X-Real-IP $remote_addr;",
                "        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;",
                "        proxy_set_header X-Forwarded-Proto $scheme;",
                '        proxy_set_header X-Frame-Options "";',
                "        proxy_hide_header X-Frame-Options;",
                "        proxy_buffering off;",
                "        access_log off;",
                '        add_header Cache-Control "no-store" always;',
                "    }",
            ])
    lines.extend([
        "    location ^~ /api/enhancements/sub2api-intel-test/ {",
        f"        proxy_pass {upstream};",
        "        proxy_http_version 1.1;",
        "        proxy_set_header Host $host;",
        "        proxy_set_header Authorization $http_authorization;",
        "        proxy_set_header X-Real-IP $remote_addr;",
        "        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;",
        "        proxy_set_header X-Forwarded-Proto $scheme;",
        "        proxy_read_timeout 120s;",
        "        proxy_buffering off;",
        "        access_log off;",
        '        add_header Cache-Control "no-store" always;',
        "    }",
        f"    {MARK_END}",
    ])
    return "\n".join(lines)


def _find_matching_brace(text: str, open_pos: int) -> int:
    depth = 0
    in_quote: str | None = None
    i = open_pos
    while i < len(text):
        ch = text[i]
        if in_quote:
            if ch == "\\":
                i += 2
                continue
            if ch == in_quote:
                in_quote = None
        else:
            if ch in ("'", '"'):
                in_quote = ch
            elif ch == "#":
                nl = text.find("\n", i)
                if nl == -1:
                    return len(text) - 1
                i = nl
                continue
            elif ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return i
        i += 1
    raise SystemExit("Nginx 大括号不匹配")


def _server_blocks(text: str) -> list[tuple[int, int, str]]:
    blocks = []
    for m in re.finditer(r"(?m)^\s*server\s*\{", text):
        open_pos = text.index("{", m.start(), m.end())
        close_pos = _find_matching_brace(text, open_pos)
        blocks.append((m.start(), close_pos + 1, text[m.start():close_pos + 1]))
    return blocks


def _insert_into_server(text: str, marker_begin: str, marker_end: str, content: str, domain: str) -> str:
    pattern = re.compile(r"(?m)^[ \t]*" + re.escape(marker_begin) + r".*?" + re.escape(marker_end) + r"[ \t]*\n(?:[ \t]*\n)*", re.S)
    text = pattern.sub("", text)
    if not content:
        return text

    blocks = _server_blocks(text)
    target: tuple[int, int, str] | None = None
    for start, end, chunk in blocks:
        if re.search(rf"server_name\s+[^;]*\b{re.escape(domain)}\b", chunk):
            target = (start, end, chunk)
            break
    if target is None:
        # Fallback to a server block containing location / so routes are still published.
        for start, end, chunk in blocks:
            if re.search(r"location\s+/\s*\{", chunk):
                target = (start, end, chunk)
                break
    if target is None:
        raise SystemExit("未找到可注入的 Nginx server 块")

    start, end, chunk = target
    loc_match = re.search(r"(?m)^\s*location\s+/\s*\{", chunk)
    if loc_match:
        insert_offset = start + loc_match.start()
        return text[:insert_offset] + content + "\n\n" + text[insert_offset:]
    close_brace = end - 1
    return text[:close_brace] + content + "\n" + text[close_brace:]


def update(path: Path, action: str, host: str = "127.0.0.1", port: int = 8163, server_name: str = "") -> None:
    original = path.read_text(encoding="utf-8")
    mode = path.stat().st_mode & 0o777
    pattern = re.compile(r"(?m)^[ \t]*" + re.escape(MARK_BEGIN) + r".*?" + re.escape(MARK_END) + r"[ \t]*\n(?:[ \t]*\n)*", re.S)
    stripped = pattern.sub("", original)
    if stripped.count(MARK_BEGIN) or original.count(MARK_BEGIN) != original.count(MARK_END) or original.count(MARK_BEGIN) > 2:
        raise SystemExit("降智测试 Nginx 标记不完整或重复")

    content = block(host, port) if action == "install" else ""
    updated = _insert_into_server(stripped, MARK_BEGIN, MARK_END, content, server_name)
    if updated == original:
        return
    backup = path.with_name(path.name + ".before-sub2api-intel-test")
    if not backup.exists():
        shutil.copy2(path, backup)
    with path.open("w", encoding="utf-8") as out:
        out.write(updated)
        out.flush()
        os.fsync(out.fileno())
    os.chmod(path, mode)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices={"install", "remove"})
    parser.add_argument("config", type=Path)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8163)
    parser.add_argument("--server-name", default="sub.0402051.xyz")
    args = parser.parse_args()
    update(args.config, args.action, args.host, args.port, args.server_name)


if __name__ == "__main__":
    main()
