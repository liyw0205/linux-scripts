#!/usr/bin/env python3
"""Notify Sub2API through its settings API so iframe CSP/cache refreshes without a restart."""

import base64
import hashlib
import hmac
import json
import subprocess
import time
import urllib.request


def db(query):
    result = subprocess.run(
        ["docker", "exec", "-i", "sub2api-postgres", "psql", "-X", "-q", "-At", "-v", "ON_ERROR_STOP=1", "-U", "sub2api", "-d", "sub2api"],
        input=query, text=True, capture_output=True, check=True,
    )
    return json.loads(result.stdout)


def token_for(actor, secret):
    now = int(time.time())
    material = actor["email"].strip().lower() + "\n" + actor["password_hash"]
    version = int.from_bytes(hashlib.sha256(material.encode()).digest()[:8], "big") & 0x7fffffffffffffff
    claims = {
        "user_id": actor["id"], "email": actor["email"], "role": actor["role"],
        "token_version": version, "iat": now - 1, "nbf": now - 10, "exp": now + 120,
    }
    encode = lambda value: base64.urlsafe_b64encode(json.dumps(value, separators=(",", ":")).encode()).rstrip(b"=").decode()
    signing = encode({"alg": "HS256", "typ": "JWT"}) + "." + encode(claims)
    signature = base64.urlsafe_b64encode(hmac.new(secret.encode(), signing.encode(), hashlib.sha256).digest()).rstrip(b"=").decode()
    return signing + "." + signature


def main():
    info = json.loads(subprocess.check_output(["docker", "inspect", "sub2api"]))[0]
    environment = dict(item.split("=", 1) for item in info["Config"]["Env"] if "=" in item)
    actor = db("SELECT row_to_json(actor) FROM (SELECT id,email,password_hash,role FROM users WHERE deleted_at IS NULL AND status='active' AND role='admin' ORDER BY id LIMIT 1) actor;")
    items = db("SELECT value::json FROM settings WHERE key='custom_menu_items';")
    token = token_for(actor, environment["JWT_SECRET"])
    request = urllib.request.Request(
        "http://127.0.0.1:6780/api/v1/admin/settings",
        data=json.dumps({"custom_menu_items": items}).encode(),
        headers={"Content-Type": "application/json", "Authorization": "Bearer " + token},
        method="PUT",
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        payload = json.load(response)
        if payload.get("code") != 0:
            raise SystemExit("Sub2API settings cache refresh failed")
    print("Sub2API menu and iframe policy cache refreshed")


if __name__ == "__main__":
    main()
