#!/usr/bin/env python3
"""Verify auth, HTTP boundaries, and reversible Nginx route integration."""

import importlib.util
import json
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


status = load("status", ROOT / "sub2api-model-status/server.py")
nginx = load("nginx", ROOT / "sub2api-model-status/nginx_patch.py")


class AuthHandler(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def do_GET(self):
        token = self.headers.get("Authorization")
        users = {
            "Bearer admin": {"role": "admin", "status": "active"},
            "Bearer user": {"role": "user", "status": "active"},
            "Bearer disabled": {"role": "admin", "status": "disabled"},
        }
        user = users.get(token)
        self.send_response(200 if user else 401)
        self.end_headers()
        self.wfile.write(json.dumps({"data": user or {}}).encode())


class ApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.auth = ThreadingHTTPServer(("127.0.0.1", 0), AuthHandler)
        cls.api = ThreadingHTTPServer(("127.0.0.1", 0), status.Handler)
        status.AUTH_URL = f"http://127.0.0.1:{cls.auth.server_port}/api/v1/auth/me"
        status.ROOT = ROOT / "sub2api-model-status"
        for server in (cls.auth, cls.api):
            threading.Thread(target=server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        for server in (cls.api, cls.auth):
            server.shutdown()
            server.server_close()

    def request(self, path, token=None):
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        try:
            with urlopen(Request(f"http://127.0.0.1:{self.api.server_port}{path}", headers=headers)) as response:
                return response.status, response.read(), response.headers
        except HTTPError as error:
            return error.code, error.read(), error.headers

    def test_auth_and_filters(self):
        with patch.object(status, "load_rows", return_value=[]) as query:
            for token in (None, "user", "disabled", "bad"):
                code, _, _ = self.request("/api/enhancements/sub2api-model-status/status?hours=24", token)
                self.assertEqual(code, 401, token)
            query.assert_not_called()
            code, body, _ = self.request("/api/enhancements/sub2api-model-status/status?hours=24", "admin")
            self.assertEqual(code, 200)
            self.assertEqual(json.loads(body)["data"]["models"], [])
            code, _, _ = self.request("/api/enhancements/sub2api-model-status/status?hours=25", "admin")
            self.assertEqual(code, 400)

    def test_assets_and_unknown_paths(self):
        code, body, headers = self.request("/?token=must-not-be-logged")
        self.assertEqual(code, 200)
        self.assertIn(b"ms-window", body)
        self.assertIn("frame-ancestors", headers["Content-Security-Policy"])
        self.assertEqual(headers["Cache-Control"], "no-store")
        code, body, _ = self.request("/sub2api-model-status/index.html?token=must-not-be-logged")
        self.assertEqual(code, 200)
        self.assertIn(b"ms-window", body)
        code, _, headers = self.request(
            "/sub2api-model-status?src_host=https%3A%2F%2Fnew.example.test"
        )
        self.assertEqual(code, 200)
        self.assertIn("https://new.example.test", headers["Content-Security-Policy"])
        self.assertEqual(self.request("/server.py")[0], 404)


class NginxTests(unittest.TestCase):
    def test_routes_are_idempotent_and_reversible(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "nginx.conf"
            original = "server {\n    listen 3000;\n    location / {\n        proxy_pass http://new-api:3000;\n    }\n}\n"
            config.write_text(original)
            nginx.update(config, "install", "172.19.0.1", 8162)
            first = config.read_text()
            nginx.update(config, "install", "172.19.0.1", 8162)
            self.assertEqual(config.read_text(), first)
            self.assertIn("access_log off;", first)
            nginx.update(config, "remove")
            self.assertEqual(config.read_text(), original)


if __name__ == "__main__":
    unittest.main()
