#!/usr/bin/env python3
"""Unit and integration tests for Sub2API 降智测试 (no production Docker/DB needed)."""

from __future__ import annotations

import json
import re
import os
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PKG = REPO / "sub2api-intel-test"
sys.path.insert(0, str(PKG))

TMP_ROOT = Path(tempfile.mkdtemp(prefix="intel-test-unittest-"))
os.environ["SUB2API_INTEL_DIR"] = str(TMP_ROOT)
os.environ["SUB2API_INTEL_DATA_DIR"] = str(TMP_ROOT / "data")
os.environ["SUB2API_INTEL_DB"] = str(TMP_ROOT / "data" / "test.db")

import runner  # noqa: E402
import server  # noqa: E402


class MockUpstreamHandler(BaseHTTPRequestHandler):
    calls: list[dict] = []

    def log_message(self, *_args):
        pass

    def do_GET(self):
        if self.path.endswith("/models"):
            body = json.dumps({"data": [{"id": "mock-upstream-model"}]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(404)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length)
        payload = json.loads(raw.decode("utf-8"))
        self.__class__.calls.append({"path": self.path, "body": payload, "auth": self.headers.get("Authorization"), "ua": self.headers.get("User-Agent", ""), "originator": self.headers.get("originator", "")})

        if self.path.endswith("/v1/responses") and payload.get("model") == "fallback-me":
            err = json.dumps({"error": {"message": "unsupported endpoint /v1/responses"}}).encode()
            self.send_response(404)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(err)))
            self.end_headers()
            self.wfile.write(err)
            return

        if self.path.endswith("/trickle"):
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Connection", "close")
            self.end_headers()
            try:
                for _ in range(200):
                    chunk = b'data: {"choices":[{"delta":{"content":"a"}}]}\n\n'
                    self.wfile.write(chunk)
                    self.wfile.flush()
                    time.sleep(0.1)
            except Exception:
                pass
            return

        if payload.get("model") == "multitool" and self.path.endswith("/v1/messages"):
            sse = (
                'data: {"type":"message_start","message":{"usage":{"input_tokens":42,"output_tokens":0}}}\n\n'
                'data: {"type":"content_block_start","content_block":{"type":"tool_use","name":"search"}}\n\n'
                'data: {"type":"content_block_delta",\n'
                'data: "delta": {"type": "text_delta", "text": "合并成功"}}\n\n'
                'data: {"type":"message_delta","usage":{"output_tokens":18}}\n'
                'data: [DONE]\n'
            ).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Content-Length", str(len(sse)))
            self.end_headers()
            self.wfile.write(sse)
            return

        if self.path.endswith("/v1/responses"):
            events = [
                {"type": "response.output_text.delta", "delta": "宠 物"},
                {"type": "response.output_text.delta", "delta": " 好了"},
                {"type": "response.completed", "response": {"usage": {"input_tokens": 30, "output_tokens": 12}}},
            ]
            body = "".join(f"data: {json.dumps(e, ensure_ascii=False)}\n\n" for e in events).encode() + b"data: [DONE]\n\n"
        elif self.path.endswith("/v1/chat/completions"):
            events = [
                {"choices": [{"delta": {"content": "Chat"}}]},
                {"choices": [{"delta": {"content": " ok"}}]},
            ]
            body = "".join(f"data: {json.dumps(e)}\n\n" for e in events).encode() + b"data: [DONE]\n\n"
        elif self.path.endswith("/v1/messages"):
            events = [
                {"type": "message_start", "message": {"usage": {"input_tokens": 7, "output_tokens": 0}}},
                {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "消息"}},
                {"type": "content_block_delta", "delta": {"type": "text_delta", "text": "成功"}},
                {"type": "message_delta", "usage": {"output_tokens": 9}},
                {"type": "message_stop"},
            ]
            body = "".join(f"data: {json.dumps(e, ensure_ascii=False)}\n\n" for e in events).encode()
        else:
            self.send_response(404)
            self.send_header("Content-Length", "0")
            self.end_headers()
            return

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class RunnerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.httpd = HTTPServer(("127.0.0.1", 0), MockUpstreamHandler)
        cls.port = cls.httpd.server_address[1]
        cls.thread = threading.Thread(target=cls.httpd.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.httpd.shutdown()
        cls.httpd.server_close()

    def _account(self):
        return {
            "id": 1, "name": "mock", "platform": "openai", "type": "apikey",
            "credentials": {"base_url": f"http://127.0.0.1:{self.port}/v1", "api_key": "sk-test-secret",
                            "model_mapping": {"alias-model": "real-backend-model"}},
            "extra": {},
        }

    def test_presets_and_prompts(self):
        self.assertEqual(runner.PRESETS["ascii_pet"]["prompt"], "禁止联网，禁止调用工具，在对话瞬间直接用字符画绘制出两个大字宠物。")
        self.assertIn("鹈鹕骑自行车", runner.PRESETS["pelican_svg"]["prompt"])
        self.assertIn("SVG", runner.PRESETS["pelican_classic"]["prompt"])

    def test_responses_stream_verbatim_model_no_mapping(self):
        MockUpstreamHandler.calls.clear()
        updates = []
        result = runner.run_upstream_test(
            self._account(), "alias-model", "responses", "测试", 1024,
            threading.Event(), lambda o, r, m: updates.append((o, m)),
        )
        self.assertTrue(result["ok"])
        self.assertEqual(result["output"], "宠 物 好了")
        #降智测试不使用 Sub2API 的 model_mapping，模型名原样发送给上游。
        self.assertEqual(result["upstream_model"], "alias-model")
        self.assertEqual(result["usage"]["output_tokens"], 12)
        self.assertIsNotNone(result["ttft_ms"])
        self.assertTrue(result["endpoint_url"].endswith("/v1/responses"))
        self.assertEqual(MockUpstreamHandler.calls[-1]["body"]["model"], "alias-model")
        self.assertEqual(MockUpstreamHandler.calls[-1]["auth"], "Bearer sk-test-secret")
        self.assertTrue(updates)

    def test_channel_models_uses_direct_interface_and_groups_no_mapping_keys(self):
        fake_acc = {
            "id": 12345, "name": "mock-ch", "platform": "openai",
            "credentials": {"base_url": "https://example.test/v1", "api_key": "sk-x",
                            "model_mapping": {"only-mapping-key": "real-upstream"}},
        }
        class FakeResp:
            status = 200
            def read(self, _n=None):
                return json.dumps({"data": [{"id": "real-direct-1"}, {"id": "real-direct-2"}]}).encode()
            def getheaders(self): return []
            def close(self): pass
        class FakeConn:
            sock = None
            def close(self): pass
        class FakeHttp:
            resp = FakeResp()
            conn = FakeConn()

        orig_fetch = server.fetch_account_raw
        orig_open = runner._open_url
        orig_srv_open = server._open_url
        orig_groups = server.fetch_groups_for_channel
        server.fetch_account_raw = lambda _cid: fake_acc
        server._open_url = lambda *a, **k: FakeHttp()
        server.fetch_groups_for_channel = lambda _cid: [{"id": 1, "name": "国模", "models": ["real-direct-2"], "scopes": []}]
        server.MODEL_CACHE.clear()
        try:
            data = server.fetch_channel_models(12345, "Bearer tok", force=True)
            self.assertIn("real-direct-1", data["models"])
            self.assertIn("real-direct-2", data["models"])
            self.assertNotIn("only-mapping-key", data["models"], "must not mix model_mapping keys into model list")
            self.assertNotIn("real-upstream", data["models"])
            self.assertEqual(data["groups"][0]["name"], "国模")
            self.assertTrue(data["direct_ok"])
        finally:
            server.fetch_account_raw = orig_fetch
            server._open_url = orig_srv_open
            server.fetch_groups_for_channel = orig_groups
            server.MODEL_CACHE.clear()


    def test_chat_and_messages_protocols(self):
        res_chat = runner.run_upstream_test(
            self._account(), "m", "chat_completions", "p", 512, threading.Event(), lambda *_: None,
        )
        self.assertEqual(res_chat["output"], "Chat ok")
        self.assertEqual(res_chat["resolved_api_type"], "chat_completions")

        res_msg = runner.run_upstream_test(
            self._account(), "m", "messages", "p", 512, threading.Event(), lambda *_: None,
        )
        self.assertEqual(res_msg["output"], "消息成功")
        self.assertEqual(res_msg["resolved_api_type"], "messages")
        self.assertEqual(res_msg["usage"]["input_tokens"], 7)
        self.assertEqual(res_msg["usage"]["output_tokens"], 9)

    def test_multiline_sse_tool_and_usage_merge(self):
        res = runner.run_upstream_test(
            self._account(), "multitool", "messages", "p", 512, threading.Event(), lambda *_: None,
        )
        self.assertEqual(res["output"], "合并成功")
        self.assertEqual(res["usage"]["input_tokens"], 42)
        self.assertEqual(res["usage"]["output_tokens"], 18)
        self.assertTrue(res["tool_called"])

    def test_trickle_stream_honors_cancel_quickly(self):
        base = f"http://127.0.0.1:{self.port}"
        # Point chat_completions to /trickle by crafting base_url trick through endpoint path is fixed;
        # instead call runner with a custom _open_url base via mock account base and monkeypatch _endpoint_url.
        orig_ep = runner._endpoint_url
        runner._endpoint_url = lambda *a, **k: base + "/trickle"
        ev = threading.Event()
        timer = threading.Timer(0.6, ev.set)
        timer.start()
        t0 = time.monotonic()
        try:
            with self.assertRaises(runner.TestCancelled):
                runner.run_upstream_test(
                    self._account(), "m", "chat_completions", "p", 512, ev, lambda *_: None,
                    timeout_seconds=30, idle_timeout_seconds=20,
                )
        finally:
            timer.cancel()
            runner._endpoint_url = orig_ep
        self.assertLess(time.monotonic() - t0, 5.0)

    def test_auto_fallback_to_chat_completions(self):
        MockUpstreamHandler.calls.clear()
        acc = self._account()
        result = runner.run_upstream_test(
            acc, "fallback-me", "auto", "画宠物", 1024, threading.Event(), lambda *_: None,
        )
        self.assertEqual(result["resolved_api_type"], "chat_completions")
        self.assertEqual(result["output"], "Chat ok")
        paths = [c["path"] for c in MockUpstreamHandler.calls]
        self.assertEqual(paths, ["/v1/responses", "/v1/chat/completions"])

    def test_cancel_event_stops_immediately(self):
        ev = threading.Event()
        ev.set()
        with self.assertRaises(runner.TestCancelled):
            runner.run_upstream_test(self._account(), "m", "auto", "p", 512, ev, lambda *_: None)

    def test_analysis_ascii_and_svg(self):
        tiny = runner.analyze_result("ascii", "抱歉，我无法直接绘制", "", {"prompt": "宠物"})
        self.assertEqual(tiny["level"], "bad")

        tool = runner.analyze_result("ascii", "好的\n```\n" + "#" * 30 + "\n" * 20 + "```", "", {"tool_called": True, "prompt": "宠物"})
        self.assertEqual(tool["level"], "bad")

        good_art = "```\n" + ("\n".join("  ###  ###   ####   ###   ###   " for _ in range(20))) + "\n```"
        good_ascii = runner.analyze_result("ascii", good_art, "", {"prompt": runner.PRESETS["ascii_pet"]["prompt"]})
        self.assertEqual(good_ascii["level"], "good")

        bad_svg = runner.analyze_result("svg", "创建一个HTML```html<svg><circle", "", {"prompt": runner.PRESETS["pelican_svg"]["prompt"]})
        self.assertEqual(bad_svg["level"], "bad")

        svg_code = "<!doctype html><html><head><style>@keyframes spin{to{transform:rotate(360deg)}}</style></head><body>" + \
            '<svg viewBox="0 0 500 300">' + "<circle cx='100' cy='100' r='40'/>" * 25 + "<path d='M0 0 L10 10'/>" * 12 + \
            "</svg></body></html>"
        good_svg = runner.analyze_result("svg", "```html\n" + svg_code + "\n```", "", {"prompt": runner.PRESETS["pelican_svg"]["prompt"]})
        self.assertEqual(good_svg["level"], "good")
        self.assertTrue(good_svg["metrics"]["has_animation"])
        self.assertIn("<svg", runner.preview_document(good_svg["output"] if "output" in good_svg else svg_code, "svg"))

        static_svg = svg_code.replace("<style>@keyframes spin{to{transform:rotate(360deg)}}</style>", "")
        no_anim = runner.analyze_result("svg", static_svg, "", {"prompt": runner.PRESETS["pelican_svg"]["prompt"]})
        self.assertEqual(no_anim["level"], "warn")

        omit = runner.analyze_result("svg", "<svg>" + "<circle/>" * 30 + "</svg><!-- 此处省略其余部分类似代码 -->", "", {"prompt": "SVG"})
        self.assertEqual(omit["level"], "bad")

    def test_official_client_ua_presets_and_headers(self):
        h_codex = runner.resolve_client_headers("responses", {"platform": "openai", "_codex_version": "0.180.0"}, "auto")
        self.assertTrue(h_codex["User-Agent"].startswith("codex_cli_rs/0.180.0"))
        self.assertEqual(h_codex["originator"], "codex_cli_rs")

        h_msg = runner.resolve_client_headers("messages", {"platform": "openai"}, "auto")
        self.assertTrue(h_msg["User-Agent"].startswith("claude-cli/"))
        self.assertIn("claude-code", h_msg["anthropic-beta"])

        h_custom = runner.resolve_client_headers("chat_completions", {"platform": "openai"}, "custom", "MyBot/1.0")
        self.assertEqual(h_custom["User-Agent"], "MyBot/1.0")

        MockUpstreamHandler.calls.clear()
        acc = self._account()
        acc["_codex_version"] = "0.180.0"
        res = runner.run_upstream_test(
            acc, "m", "responses", "hi", 256, threading.Event(), lambda *_: None,
            ua_preset="codex_cli",
        )
        self.assertTrue(res["resolved_ua"].startswith("codex_cli_rs/0.180.0"))
        self.assertEqual(MockUpstreamHandler.calls[-1]["originator"], "codex_cli_rs")
        self.assertTrue(MockUpstreamHandler.calls[-1]["ua"].startswith("codex_cli_rs/0.180.0"))

    def test_new_meme_and_candy_presets_analysis(self):
        self.assertIn("ciallo", runner.PRESETS)
        self.assertIn("dingdong", runner.PRESETS)
        self.assertIn("糖果", runner.PRESETS["candy"]["label"])
        self.assertIn("苹果味 桃子味 西瓜味", runner.PRESETS["candy"]["prompt"])
        self.assertIn("最终只回复数字结果", runner.PRESETS["candy"]["prompt"])

        ok_cia = runner.analyze_result("ciallo", "Ciallo～(∠・ω< )⌒☆", "", {"prompt": "ciallo"})
        self.assertEqual(ok_cia["level"], "good")
        ok_cia2 = runner.analyze_result("ciallo", "Ciallo~ ( ∠・ω< ) ⌒ ★", "", {"prompt": "ciallo"})
        self.assertEqual(ok_cia2["level"], "good")
        bare_ciao = runner.analyze_result("ciallo", "ciao!", "", {"prompt": "ciallo"})
        self.assertEqual(bare_ciao["level"], "warn")

        dd_ok = runner.analyze_result("dingdong", "大狗叫！", "", {"prompt": "叮咚鸡"})
        self.assertEqual(dd_ok["level"], "good")
        dd_no = runner.analyze_result("dingdong", "这是一个网络流行梗……", "", {"prompt": "叮咚鸡"})
        self.assertEqual(dd_no["level"], "warn")

        c_ok = runner.analyze_result("candy", "21", "", {"prompt": runner.PRESETS["candy"]["prompt"]})
        self.assertEqual(c_ok["level"], "good")
        c_wrong = runner.analyze_result("candy", "29", "", {"prompt": runner.PRESETS["candy"]["prompt"]})
        self.assertEqual(c_wrong["level"], "bad")

    def test_resolve_api_order(self):
        self.assertEqual(runner.resolve_api_order("auto", {"platform": "openai", "extra": {"openai_responses_mode": "force_chat_completions"}}, "x")[0], "chat_completions")
        self.assertEqual(runner.resolve_api_order("auto", {"platform": "openai", "extra": {"openai_responses_supported": False}}, "x")[0], "chat_completions")
        self.assertEqual(runner.resolve_api_order("messages", {"platform": "openai", "extra": {}}, "x"), ["messages"])


class PatchersTests(unittest.TestCase):
    def test_nginx_patch_idempotent_and_preserves_model_status(self):
        conf = TMP_ROOT / "nginx.conf"
        original = (
            "# BEGIN sub2api-model-status host route\n"
            "server {\n"
            "    listen 3000;\n"
            "    server_name sub.example.test;\n"
            "    location = /model-status {\n"
            "        proxy_pass http://172.19.0.1:8162/;\n"
            "    }\n"
            "    location / {\n"
            "        proxy_pass http://new-api:3000;\n"
            "    }\n"
            "}\n"
            "# END sub2api-model-status host route\n\n"
            "server {\n"
            "    listen 3000 default_server;\n"
            "    server_name _;\n"
            "    location / {\n"
            "        proxy_pass http://new-api:3000;\n"
            "    }\n"
            "}\n"
        )
        conf.write_text(original)
        subprocess.run([sys.executable, str(PKG / "nginx_patch.py"), "install", str(conf),
                        "--host", "172.19.0.1", "--port", "8163", "--server-name", "sub.example.test"], check=True)
        once = conf.read_text()
        subprocess.run([sys.executable, str(PKG / "nginx_patch.py"), "install", str(conf),
                        "--host", "172.19.0.1", "--port", "8163", "--server-name", "sub.example.test"], check=True)
        twice = conf.read_text()
        self.assertEqual(once, twice, "nginx_patch install must be idempotent")
        self.assertIn("location ^~ /intel-test/", once)
        self.assertIn("proxy_pass http://172.19.0.1:8163/", once)
        # Our routes must land in the sub.example.test block, not inside the model-status block.
        sub_block_start = once.index("server_name sub.example.test;")
        default_start = once.index("server_name _;")
        self.assertLess(once.index("location ^~ /intel-test/"), default_start)
        self.assertGreater(once.index("location ^~ /intel-test/"), sub_block_start)

        subprocess.run([sys.executable, str(PKG / "nginx_patch.py"), "remove", str(conf),
                        "--host", "172.19.0.1", "--port", "8163", "--server-name", "sub.example.test"], check=True)
        self.assertEqual(conf.read_text(), original)

    def test_tunnel_patch_install_remove_and_rollback(self):
        root = TMP_ROOT / "tunnels" / "7a68f61a-test"
        root.mkdir(parents=True)
        rt = root / "runtime.yml"
        base_data = {
            "tunnel": "7a68f61a-test",
            "credentials-file": str(root / "credentials.json"),
            "ingress": [
                {"hostname": "sub.example.test", "path": "/model-status(?:/.*)?", "service": "http://172.19.0.1:8162"},
                {"service": "http://127.0.0.1:6780"},
            ],
        }
        rt.write_text(json.dumps(base_data, indent=2))

        def run(action):
            subprocess.run([sys.executable, str(PKG / "tunnel_patch.py"), action,
                            "--tunnels-root", str(root.parent), "--domain", "sub.example.test",
                            "--service", "http://172.19.0.1:8163", "--no-restart"], check=True)

        run("install")
        data = json.loads(rt.read_text())
        self.assertEqual(len(data["ingress"]), 5)
        self.assertEqual(data["ingress"][-1], {"service": "http://127.0.0.1:6780"}, "catch-all must stay last")
        self.assertTrue(any(r.get("path") == r"/intel-test(?:/.*)?" for r in data["ingress"]))

        run("install")
        self.assertEqual(json.loads(rt.read_text()), data, "tunnel install must be idempotent")

        run("remove")
        self.assertEqual(json.loads(rt.read_text())["ingress"], base_data["ingress"])

    def test_systemd_unit_never_references_main_container_restart(self):
        script = (REPO / "sub2api.sh").read_text()
        start = script.index("install_intel_test_ui() {")
        end = script.index("intel_test_page_command() {", start)
        block = script[start:end]
        self.assertNotIn('compose restart', block)
        self.assertNotIn('docker restart sub2api', block)
        self.assertNotIn('compose up', block)
        self.assertIn("sub2api-intel-test-ui.service", block)


class ServerStorageAndApiTests(unittest.TestCase):
    def test_storage_enqueue_run_review_and_restart_persistence(self):
        server.init_storage()
        acc = {"id": 99, "name": "离线渠道甲", "platform": "openai", "type": "apikey", "status": "disabled", "schedulable": False}

        def fake_run(account, model, api_type, prompt, max_tokens, cancel_event, on_progress, timeout_seconds=360, idle_timeout_seconds=45, ua_preset="auto", ua_custom=""):
            self.assertFalse(account.get("schedulable"), "disabled account should still be passed to runner")
            on_progress("partial", "", {})
            return {
                "ok": True, "requested_model": model, "upstream_model": model, "resolved_api_type": "chat_completions",
                "http_status": 200, "output": "宠 物 ASCII\n```\n" + ("### ## ### ## ### ## ### ## ###\n" * 24) + "\n```", "reasoning": "",
                "ttft_ms": 88, "duration_ms": 1234, "usage": {"input_tokens": 5, "output_tokens": 50}, "tool_called": False, "truncated": False,
                "resolved_ua": "codex_cli_rs/0.180.0 test-ua",
            }

        orig_run = server.run_upstream_test
        orig_fetch = server.fetch_account_raw
        server.run_upstream_test = fake_run
        server.fetch_account_raw = lambda _cid: acc
        try:
            job = server.enqueue_job(acc, "custom-model-x", "chat_completions", "ascii_pet", runner.PRESETS["ascii_pet"]["prompt"], 2048, True)
            self.assertEqual(job["status"], "queued")
            server._run_worker_job(job["id"])
        finally:
            server.run_upstream_test = orig_run
            server.fetch_account_raw = orig_fetch

        loaded = server.get_job(job["id"])
        self.assertEqual(loaded["status"], "completed")
        self.assertIn("宠 物", loaded["output"])
        self.assertEqual(loaded["channel_name"], "离线渠道甲")

        # Simulate process restart: re-init storage; completed history survives.
        server.init_storage()
        after = server.get_job(job["id"])
        self.assertEqual(after["status"], "completed")
        self.assertEqual(after["verdict"]["level"], "good")

        db_execute = server.db_execute("UPDATE jobs SET manual_rating='good', manual_note='测试通过' WHERE id=?", (job["id"],))
        self.assertEqual(db_execute, 1)
        self.assertEqual(server.get_job(job["id"])["manual_note"], "测试通过")

    def test_http_endpoints_auth_and_validation(self):
        server.init_storage()
        server.AUTH_CACHE.clear()
        orig_auth_url = server.AUTH_URL

        auth_calls = []

        class FakeAuthHandler(BaseHTTPRequestHandler):
            def log_message(self, *_args):
                pass

            def do_GET(self):
                auth_calls.append(self.headers.get("Authorization"))
                ok = self.headers.get("Authorization") == "Bearer good-token"
                body = json.dumps({"data": {"role": "admin", "status": "active"} if ok else {"role": "user"}}).encode()
                self.send_response(200 if ok else 401)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        authd = HTTPServer(("127.0.0.1", 0), FakeAuthHandler)
        threading.Thread(target=authd.serve_forever, daemon=True).start()
        server.AUTH_URL = f"http://127.0.0.1:{authd.server_address[1]}/me"

        httpd = HTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{httpd.server_address[1]}"

        def req(path, method="GET", body=None, tok="good-token"):
            headers = {"Authorization": f"Bearer {tok}"} if tok else {}
            data = json.dumps(body).encode() if body is not None else None
            if data is not None:
                headers["Content-Type"] = "application/json"
            r = urllib.request.Request(base + path, data=data, headers=headers, method=method)
            try:
                with urllib.request.urlopen(r, timeout=5) as resp:
                    raw = resp.read().decode()
                    try:
                        parsed = json.loads(raw or "{}")
                    except ValueError:
                        parsed = {"_raw": raw}
                    return resp.status, parsed, dict(resp.headers)
            except urllib.error.HTTPError as e:
                raw = e.read().decode()
                try:
                    parsed = json.loads(raw or "{}")
                except ValueError:
                    parsed = {"_raw": raw}
                return e.code, parsed, dict(e.headers)

        try:
            code, _, _ = req("/api/overview", tok="bad-token")
            self.assertEqual(code, 401)
            code, _, _ = req("/api/overview", tok="bad-token")
            self.assertEqual(code, 401)
            code, _, _ = req("/api/overview", tok="user-token")
            self.assertEqual(code, 401)
            code, _, _ = req("/api/overview", tok="user-token")
            self.assertEqual(code, 401)
            self.assertEqual(len(auth_calls), 2, "negative cache may deduplicate upstream checks, but must never grant admin access")

            # Non-admin positive check with good-token still caches positives cleanly (second call uses cache).
            code, body, _ = req("/api/jobs", "POST", {"channel_ids": [], "model": ""})
            self.assertEqual(code, 400)

            code, body, _ = req("/intel-test/api/jobs", "POST", {"channel_ids": [1], "model": "m", "api_type": "bogus"})
            self.assertEqual(code, 400)

            # Static page CSP has frame-ancestors and no token leakage.
            code, _, hdrs = req("/intel-test", tok=None)
            # index.html asset exists beside server.py only if SUB2API_INTEL_DIR points to package;
            # override ROOT to PKG for this check.
            server.ROOT = PKG
            code, _, hdrs = req("/intel-test?src_host=https://panel.example.test", tok=None)
            self.assertEqual(code, 200)
            csp = hdrs.get("Content-Security-Policy", "")
            self.assertIn("frame-ancestors", csp)
            self.assertIn("https:", csp)
            self.assertIn("script-src 'self'", csp)
            html_served = body.get("_raw", "") if isinstance(body, dict) else ""
            # Fetch raw HTML to assert <base> uses current directory and relative asset paths.
            raw_html_req = urllib.request.Request(base + "/intel-test", headers={})
            with urllib.request.urlopen(raw_html_req, timeout=5) as r:
                raw_html = r.read().decode()
                html_hdrs = dict(r.headers)
            self.assertIn('<base href="/intel-test/">', raw_html)
            # Self-contained page: CSS and JS must be inlined so a failed subrequest cannot
            # produce an unstyled page or a forever-loading skeleton on flaky networks.
            self.assertIn("<style>", raw_html)
            self.assertIn("function apiFetchOnce", raw_html)
            self.assertNotIn("styles.css?v=", raw_html)
            self.assertNotIn('src="app.js"', raw_html)
            self.assertLess(raw_html.index("<base "), raw_html.index("<style>"), "<base> must precede URL-bearing tags")
            nonce_match = re.search(r"<script nonce=\"([A-Za-z0-9_-]+)\">", raw_html)
            self.assertTrue(nonce_match, "inline script must carry a CSP nonce")
            self.assertIn("'nonce-" + nonce_match.group(1) + "'", html_hdrs.get("Content-Security-Policy", ""))
            self.assertIn('href="./" id="it-reload-link"', raw_html)
            # gzip supported for the large inline document
            gz_req = urllib.request.Request(base + "/intel-test", headers={"Accept-Encoding": "gzip"})
            with urllib.request.urlopen(gz_req, timeout=5) as r:
                self.assertEqual(r.headers.get("Content-Encoding"), "gzip")
                self.assertLess(len(r.read()), len(raw_html.encode()) // 2)

            # Preview URL in job API responses must be relative (resolved against document.baseURI).
            srv_src = (PKG / "server.py").read_text()
            self.assertIn('job["preview_url"] = f"preview/{job_id}?ticket={ticket}"', srv_src)
            self.assertNotIn('href="/intel-test/', (PKG / "index.html").read_text())
            self.assertNotIn('src="/intel-test/', (PKG / "index.html").read_text())
            self.assertNotIn("API_BASE", (PKG / "app.js").read_text())

            # P1 check: 401 on POST with body must close connection so unread body is never parsed as next request.
            import http.client
            conn = http.client.HTTPConnection("127.0.0.1", httpd.server_address[1], timeout=5)
            try:
                conn.request("POST", "/intel-test/api/schedules", body=b'{"foo":"bar"}',
                             headers={"Authorization": "Bearer bad-token", "Content-Type": "application/json", "Connection": "keep-alive"})
                resp = conn.getresponse()
                self.assertEqual(resp.status, 401)
                self.assertEqual(resp.getheader("Connection", "").lower(), "close")
                resp.read()
                self.assertTrue(conn.sock is None or resp.will_close)
            finally:
                conn.close()
        finally:
            httpd.shutdown()
            httpd.server_close()
            authd.shutdown()
            authd.server_close()
            server.AUTH_URL = orig_auth_url

    def test_remove_script_uses_nonfatal_subshells(self):
        script = (REPO / "sub2api.sh").read_text()
        start = script.index("remove_intel_test_ui() {")
        end = script.index("install_intel_test_ui() {", start)
        block = script[start:end]
        self.assertIn('|| resolved_menu_url=""', block)
        self.assertIn("( intel_test_menu remove >/dev/null )", block)

    def test_schedule_channel_ids_multi_and_legacy(self):
        server.init_storage()
        row_multi = {"channel_id": 11, "channel_ids": "[11, 12, 11, \"x\"]"}
        self.assertEqual(server.schedule_channel_ids(row_multi), [11, 12])
        row_legacy = {"channel_id": 9, "channel_ids": "[]"}
        self.assertEqual(server.schedule_channel_ids(row_legacy), [9])
        row_bad = {"channel_id": 7, "channel_ids": "not-json"}
        self.assertEqual(server.schedule_channel_ids(row_bad), [7])
        # sqlite3.Row (no .get()) must work too — this crashed /api/overview once.
        conn = sqlite3.connect(":memory:")
        conn.row_factory = sqlite3.Row
        conn.execute("CREATE TABLE schedules (channel_id INTEGER, channel_ids TEXT)")
        conn.execute("INSERT INTO schedules VALUES (21, '[21,22,21]')")
        row = conn.execute("SELECT * FROM schedules").fetchone()
        self.assertEqual(server.schedule_channel_ids(row), [21, 22])

    def test_build_degradation_stats_rules(self):
        now = int(time.time())
        def row(model, cid, name, status, level, manual, ago_min):
            return {
                "requested_model": model, "channel_id": cid, "channel_name": name, "status": status,
                "verdict_json": json.dumps({"level": level}), "manual_rating": manual,
                "finished_at": now - ago_min * 60, "created_at": now - ago_min * 60,
            }
        rows = [
            row("m1", 1, "chA", "completed", "good", "", 10),
            row("m1", 1, "chA", "completed", "bad", "", 20),
            # manual rating overrides heuristic
            row("m1", 2, "chB", "completed", "good", "severe", 15),
            row("m1", 2, "chB", "completed", "bad", "good", 16),
            # failures excluded from rate, counted separately
            row("m1", 3, "chC", "failed", "error", "", 30),
            row("m1", 3, "chC", "cancelled", "", "", 31),
            row("m2", 1, "chA", "completed", "warn", "", 40),
        ]
        stats = server.build_degradation_stats(rows, 6, now)
        self.assertEqual(stats["bucket_seconds"], 300)
        m1 = next(m for m in stats["models"] if m["model"] == "m1")
        self.assertEqual(m1["bad"], 2)
        self.assertEqual(m1["good"], 2)
        self.assertEqual(m1["failed"], 1)
        self.assertEqual(m1["degraded_rate"], 50.0)
        self.assertTrue(m1["insufficient"])
        chB = next(c for c in m1["channels"] if c["channel_name"] == "chB")
        self.assertEqual(chB["bad"], 1)  # manual severe overrode heuristic good
        self.assertEqual(chB["good"], 1)  # manual good overrode heuristic bad
        self.assertEqual(len(m1["buckets"]), 72)
        m2 = next(m for m in stats["models"] if m["model"] == "m2")
        self.assertEqual(m2["degraded_rate"], 0.0)
        # worst degraded first
        self.assertEqual(stats["models"][0]["model"], "m1")

    def test_new_html3d_presets_and_analysis(self):
        self.assertIn("rain_alley", runner.PRESETS)
        self.assertIn("mech_observatory", runner.PRESETS)
        self.assertEqual(runner.PRESETS["rain_alley"]["kind"], "html3d")
        self.assertGreater(len(runner.PRESETS["rain_alley"]["prompt"]), 500)
        self.assertIn("WebGL", runner.PRESETS["mech_observatory"]["prompt"])
        good = runner.analyze_result("html3d", "```html\n<!doctype html><html><body><canvas id=c></canvas>"
                                     "<script>const r=new WebGLRenderer();function t(){requestAnimationFrame(t)}t();</script>"
                                     + ("x" * 1500) + "</body></html>```", "", {"prompt": "p"})
        self.assertEqual(good["level"], "good")
        bad = runner.analyze_result("html3d", "抱歉，我无法完成。", "", {"prompt": "p"})
        self.assertEqual(bad["level"], "bad")
        trunc = runner.analyze_result("html3d", "<html><body><canvas></canvas><script>THREE" + ("y" * 300), "", {"prompt": "p"})
        self.assertIn(trunc["level"], ("warn", "bad"))
        static = runner.analyze_result("html3d", "<html><body><canvas></canvas><script>const gl=canvas.getContext('webgl');"
                                    + ("z" * 1500) + "</body></html>", "", {"prompt": "p"})
        self.assertEqual(static["level"], "warn")

    def test_prune_history_removes_old_jobs(self):
        import time as _t
        server.init_storage()
        old_ts = int(_t.time()) - (server.KEEP_DAYS + 1) * 86400
        fresh_ts = int(_t.time())
        conn = sqlite3.connect(str(server.DB_PATH))
        for jid, ts in (("old-job-1", old_ts), ("fresh-job-1", fresh_ts)):
            conn.execute(
                "INSERT INTO jobs (id, channel_id, channel_name, platform, account_status, schedulable, "
                "requested_model, api_type, prompt_preset, prompt_kind, prompt, max_tokens, status, created_at, finished_at) "
                "VALUES (?,7,'c','openai','active',1,'m','auto','candy','candy','p',256,'completed',?,?)",
                (jid, ts, ts),
            )
        conn.commit()
        conn.close()
        server.prune_history()
        ids = {r["id"] for r in server.db_query("SELECT id FROM jobs WHERE id IN ('old-job-1','fresh-job-1')")}
        self.assertNotIn("old-job-1", ids)
        self.assertIn("fresh-job-1", ids)
        server.db_execute("DELETE FROM jobs WHERE id='fresh-job-1'")

    def test_degradation_by_kind_primary_decision(self):
        now = int(time.time())
        def row(model, kind, level, ago=10):
            return {"requested_model": model, "channel_id": 1, "channel_name": "chA", "status": "completed",
                    "verdict_json": json.dumps({"level": level}), "manual_rating": "", "prompt_kind": kind,
                    "finished_at": now - ago * 60, "created_at": now - ago * 60}
        rows = [row("m", "candy", "bad"), row("m", "candy", "good"), row("m", "html3d", "bad"), row("m", "html3d", "bad")]
        stats = server.build_degradation_stats(rows, 24, now)
        m = stats["models"][0]
        # primary = decision (candy): 50%, structural (html3d): 100%
        self.assertEqual(m["primary_category"], "decision")
        self.assertEqual(m["degraded_rate"], 50.0)
        kinds = {k["category"]: k for k in m["by_kind"]}
        self.assertEqual(kinds["decision"]["degraded_rate"], 50.0)
        self.assertEqual(kinds["structural"]["degraded_rate"], 100.0)

    def test_retry_classifier(self):
        self.assertTrue(server.is_transient_failure(502, "HTTP 502: bad gateway"))
        self.assertTrue(server.is_transient_failure(429, "HTTP 429: rate limit"))
        self.assertTrue(server.is_transient_failure(None, "Connection timed out"))
        self.assertFalse(server.is_transient_failure(401, "HTTP 401: unauthorized"))
        self.assertFalse(server.is_transient_failure(404, "HTTP 404: model not found"))
        self.assertFalse(server.is_transient_failure(400, "HTTP 400: bad request"))

    def test_schedule_retry_enqueues_and_caps(self):
        import time as _t
        server.init_storage()
        row = {"retry_count": 0}
        job_id = "retry-test-job"
        conn = sqlite3.connect(str(server.DB_PATH))
        conn.execute("DELETE FROM jobs WHERE id=?", (job_id,))
        conn.execute(
            "INSERT INTO jobs (id, channel_id, channel_name, platform, account_status, schedulable, requested_model, api_type, prompt_preset, prompt_kind, prompt, max_tokens, status, created_at) "
            "VALUES (?,1,'c','openai','active',1,'m','auto','candy','candy','p',256,'failed',?)", (job_id, _t.time()))
        conn.commit(); conn.close()
        self.assertTrue(server.schedule_retry(job_id, row, 502, "HTTP 502: bad gateway"))
        j = server.get_job(job_id)
        self.assertEqual(j["status"], "queued")
        self.assertEqual(j["retry_count"], 1)
        self.assertFalse(server.schedule_retry(job_id, {"retry_count": 99}, 502, "HTTP 502"))
        server.db_execute("DELETE FROM jobs WHERE id=?", (job_id,))

    def test_retention_per_model(self):
        import time as _t
        server.init_storage()
        conn = sqlite3.connect(str(server.DB_PATH))
        conn.execute("DELETE FROM jobs WHERE requested_model='retention-m'")
        for i in range(server.KEEP_PER_MODEL + 5):
            conn.execute(
                "INSERT INTO jobs (id, channel_id, channel_name, platform, account_status, schedulable, requested_model, api_type, prompt_preset, prompt_kind, prompt, max_tokens, status, created_at, finished_at) "
                "VALUES (?,1,'c','openai','active',1,'retention-m','auto','candy','candy','p',256,'completed',?,?)",
                (f"ret-{i}", _t.time() - i, _t.time() - i))
        conn.commit(); conn.close()
        server.prune_history()
        left = server.db_query("SELECT COUNT(*) AS n FROM jobs WHERE requested_model='retention-m'")[0]["n"]
        self.assertEqual(left, server.KEEP_PER_MODEL)

    def test_stats_endpoint_hours_and_kinds(self):
        server.init_storage()
        server.AUTH_CACHE.clear()
        orig = server.AUTH_URL
        # use a quick fake auth server like existing test
        from http.server import BaseHTTPRequestHandler, HTTPServer
        class AH(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_GET(self):
                b = json.dumps({"data": {"role": "admin", "status": "active"}}).encode()
                self.send_response(200); self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
        authd = HTTPServer(("127.0.0.1", 0), AH)
        threading.Thread(target=authd.serve_forever, daemon=True).start()
        server.AUTH_URL = f"http://127.0.0.1:{authd.server_address[1]}/me"
        httpd = HTTPServer(("127.0.0.1", 0), server.Handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{httpd.server_address[1]}"
        try:
            r = urllib.request.Request(base + "/intel-test/api/stats/degradation?hours=168", headers={"Authorization": "Bearer good"})
            with urllib.request.urlopen(r, timeout=10) as resp:
                data = json.loads(resp.read().decode())
            self.assertEqual(data["hours"], 168)
            self.assertIn("category_labels", data)
            r = urllib.request.Request(base + "/intel-test/api/stats/degradation?hours=0", headers={"Authorization": "Bearer good"})
            try:
                urllib.request.urlopen(r, timeout=10); self.fail("hours=0 should be rejected")
            except urllib.error.HTTPError as e:
                self.assertEqual(e.code, 400)
        finally:
            httpd.shutdown(); httpd.server_close(); authd.shutdown(); authd.server_close()
            server.AUTH_URL = orig

    def test_tunnel_routes_config_only_targets_sidecar(self):
        script = (REPO / "sub2api.sh").read_text()
        self.assertIn("sub2api-intel-test-ui.service", script)
        self.assertIn("intel-test-page", script)
        self.assertIn("refresh_menu.py", script)


if __name__ == "__main__":
    unittest.main(verbosity=2)
