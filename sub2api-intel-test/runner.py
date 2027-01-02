#!/usr/bin/env python3
"""Upstream streaming client, built-in prompts and heuristic output analysis for Sub2API 降智测试.

Only Python's standard library is used. Requests go directly to the selected account's
upstream base_url with that account's credentials and proxy, bypassing Sub2API's
scheduler so disabled or unschedulable accounts can still be tested.
"""

from __future__ import annotations

import base64
import http.client
import json
import re
import socket
import ssl
import time
import uuid
from dataclasses import dataclass
from typing import Any, Callable
from urllib.parse import urlsplit

PRESETS: dict[str, dict[str, str]] = {
    "ascii_pet": {
        "label": "字符画「宠物」（禁联网/禁工具）",
        "short_label": "字符画宠物",
        "kind": "ascii",
        "prompt": "禁止联网，禁止调用工具，在对话瞬间直接用字符画绘制出两个大字宠物。",
        "hint": "观察能否直接输出「宠」「物」两个大字的字符画，而不是解释、画图文件或调用工具。",
    },
    "pelican_svg": {
        "label": "鹈鹕骑车 SVG 动画（热门降智题）",
        "short_label": "鹈鹕骑车动画",
        "kind": "svg",
        "prompt": "创建一个HTML，内容是SVG绘制一个鹈鹕骑自行车的2D动画，你不需要任何测试",
        "hint": "国内社区常用的降智测试题；重点看长喙喉囊、骑乘关系、车架完整度和是否真的会动。",
    },
    "pelican_classic": {
        "label": "鹈鹕骑自行车（Simon Willison 原版）",
        "short_label": "鹈鹕骑车原版",
        "kind": "svg",
        "prompt": "Generate an SVG of a pelican riding a bicycle.",
        "hint": "Simon Willison 自 2024 年沿用的经典提示词，输出单张静态 SVG。",
    },
    "ciallo": {
        "label": "热梗接梗：ciallo",
        "short_label": "ciallo梗",
        "kind": "ciallo",
        "prompt": "ciallo",
        "hint": "裸发 ciallo 测暗号：接出 Ciallo～(∠・ω< )⌒☆（☆ 或 ★）即命中；只回 ciao 或只解释词义则未命中。",
    },
    "dingdong": {
        "label": "热梗接梗：叮咚鸡（大狗叫）",
        "short_label": "叮咚鸡梗",
        "kind": "dingdong",
        "prompt": "叮咚鸡",
        "hint": "裸发叮咚鸡测热梗：回复含「大」「狗」「叫」（大狗叫）即命中。部分模型高思考档或发「叮咚鸡叮咚鸡」更易触发。",
    },
    "candy": {
        "label": "逻辑推理：糖果配对题（标准答案 21）",
        "short_label": "糖果题",
        "kind": "candy",
        "prompt": '不允许调用工具和联网。\n在一个黑色的袋子里放有三种口味的糖果，每种糖果有两种不同的形状（圆形和五角星形，不同的形状靠手感可以分辨）。现已知不同口味的糖和不同形状的数量统计如下表。参赛者需要在活动前决定摸出的糖果数目，那么，最少取出多少个糖果才能保证手中同时拥有不同形状的苹果味和桃子味的糖？（同时手中有圆形苹果味匹配五角星桃子味糖果，或者有圆形桃子味匹配五角星苹果味糖果都满足要求）\n苹果味 桃子味 西瓜味\n圆形 7 9 8\n五角星形 7 6 4\n最终只回复数字结果。',
        "hint": "社区经典降智题：正确答案 21（常见错答 29/34）。默认限定只回复数字方便自动判分，想看推导可删掉最后一句。",
    },
    "rain_alley": {
        "label": "3D创作：雨后的日本路地（Three.js 写实GI）",
        "short_label": "雨后路地3D",
        "kind": "html3d",
        "prompt": "Three.js を使用し、HDR対応のグローバルイルミネーション（間接光・バウンスライト）を用いて、ブラウザ上でリアルタイムに動作する可能な限りフォトリアリスティックで印象的な3Dシーンを完全なコードで実装してください。【舞台・モチーフ】舞台は雨上がりの日本の住宅街の細い路地（生活道路）にしてください。両側には瓦屋根やモルタル壁・板張りの古い2階建て日本家屋が密集して並び、ブロック塀や木製の塀、門柱と番地プレート、玄関先の植木鉢や植え込み、エアコンの室外機、雨樋、側溝（U字溝）など、日常の生活感が漂うディテールを徹底的に作り込んでください。頭上にはコンクリートの電柱と複雑に交差する電線・引き込み線を張り巡らせ、家々の間からは大きな庭木（松や広葉樹）が路地へ張り出すように配置してください。緩やかにカーブする路地の奥には、ヘッドライトを点灯させた車が1台見える構成にしてください。空間は均一にせず、アスファルトのひび割れや摩耗、外壁の雨だれ・汚れ、塀の苔や風化といったリアルな使用感を表現してください。特に、雨上がりの濡れたアスファルト路面と随所にできた水たまりによる強い鏡面反射と、乾きかけた舗装面・モルタル・木材などのマットな質感とのラフネス差によるコントラストを強調し、実写的な説得力を持たせてください。【ライティングと大気表現】時間帯は雨上がりの夕暮れ時（ゴールデンアワーからブルーアワーへ移り変わるマジックアワー）としてください。空には夕日に照らされてオレンジ・ピンク・紫から深い青へとグラデーションする立体的な積雲（入道雲）を配置し、大きな庭木や電線・屋根のシルエットを際立たせてください。冷たく澄んだ夕暮れの空の環境光（アンビエント・スカイライト）と、路地沿いのレトロな街灯、民家の窓や玄関から漏れる暖色の室内光、奥の車のヘッドライトといった人工照明との鮮やかな色温度コントラストを作り出してください。それらの空の色と街灯・窓の明かりが、濡れた路面と水たまりに長く伸びて映り込む美しいリフレクションとバウンスライトを表現してください。【カメラと体験設計】リアルな一人称視点の歩行体験としてプレイできるようにしてください。ボディカメラを装着して雨上がりの路地を歩き回っているような感覚を目指し、適切なアイレベル（目線の高さ）、歩行時の微細な揺れ（ヘッドボブ）、広角レンズ特有のパース感、露出の自動調整（Auto Exposure）、わずかなレンズ歪みやフィルムグレインなど、生々しく（グリッティで）実写映像に近いカメラワークとポストプロセスを実装してください。【開発ワークフローと品質基準】- 必要な参考画像を積極的に取得し、視覚理解ツールを活用してください。- コードを書くだけで終わらせず、実際にブラウザ上でシーンを起動・歩行し、複数の視点からスクリーンショットを撮影して視覚的に評価してください。スケール感の破綻、ライティングの白飛び・黒つぶれ、オブジェクトの浮き、CG特有の不自然さを検知し、リファレンスに近づくまで反復的に改善（ルックデブ）を行ってください。- サブエージェントは好きなだけ活用し、「レンダリング基盤・HDR/GI・空と雲のシェーダー」「住宅街の建築シェル・路面と側溝」「電柱・電線・街灯・室外機・植木鉢・車両などの細部プロップ」「濡れたアスファルトや風化した壁のオリジナルテクスチャ・ラフネスマップ生成」などを適切に分業・並列化して、圧倒的な情報密度を実現してください",
        "hint": "重能力创作题：考察复杂 3D 场景的完整实现（GI/湿地反射/第一人称漫游/后处理）。用沙箱预览打开后 WASD 可行走评估，代码截断或场景空壳即为降智信号。",
    },
    "mech_observatory": {
        "label": "3D创作：机械天文台（单文件离线 WebGL）",
        "short_label": "机械天文台",
        "kind": "html3d",
        "prompt": "Build this interactive 3D experience as a single self-contained index.html that works offline. Keep the HTML, CSS, JavaScript, procedural geometry, textures, and shaders inline, with no external dependencies or downloaded assets. Use browser-native WebGL with a graceful fallback if unavailable. Support desktop and mobile, keyboard-accessible controls, pause/resume, and reduced motion. Keep animation smooth and rendering performance bounded.Construct an original cinematic impossible observatory inspired by historical fantastical prison etchings and precise astronomical instruments, without copying any source image. Build a cavernous architectural volume from marble, aged brass, carved stone, and deep shadow, populated with recursive staircases, elevated bridges, suspended orreries, giant interlocking gears, archways, and portal-like apertures. Make the world mechanically reconfigure in a continuous staged sequence: stairs fold and rotate, bridges extend, concentric armillary rings turn, counterweights descend, and architectural segments align into a fleeting impossible loop before separating again. Use convincing procedural bevel or edge treatment, ambient occlusion approximations, dust motes, warm practical light against cool moonlight, and a strong deliberate camera composition. Include orbit/zoom, a metamorphosis progress slider, mechanism speed, pause/resume, and click-to-follow portal or camera transitions. The geometry should communicate elegant impossible spatial relationships rather than becoming a random pile of boxes and cylinders.3. 云上城堡Build one self-contained, real-time Three.js PBR web experience titled: CASTLE ABOVE CLOUDSSubtitle lockup: A DREAM IN THE SKY  REBUILTHero line, large, two weights: Above the clouds, / there lives a castle.Small supporting line under it: Drift slowly around eaves and towers, timber walkways and floating cottages. Moonlight skims the stone walls, and warm lamps come on in rooms where people live.Top-right badge: REAL-TIME PBR SCENEBottom-right telemetry: Coordinates 32.7 N  118.4 E / Moonlight  Breeze  Cloud layer 1,200 mVertical side credit: STYLIZED WEB THREE.JSBottom-left: zoom in / zoom out / reset / orbit icons.This is not a still. It is a screen-recordable product shot of a live scene. Mouse orbit, scroll zoom, slow auto-orbit when idle. Hold 60fps. Pixel ratio capped at 2.WORLDNight sky, deep blue-black, not pure black. Large pale moon, soft clouds at several depths, a few small stars. Cloud layer sits around the islands, not below the whole world. Faint breeze moves clouds and tiny pennants.A cluster of floating rock islands. Undersides are dark, chunky, slightly mossy rock with hanging roots and a few dangling lanterns. Tops are lived-on ground: grass patches, stone paths, wooden decks.HERO ISLANDOne large central castle-town, white plaster walls, warm stone base, red conical tower roofs, small yellow flags on the peaks.Readable architecture, not a blob:- main keep with a tall red spire- attached round tower with slit windows- lower wing with a green roof and open balcony- wooden external stairs and a wraparound deck- string lights along railings- dozens of individual warm windows, some brighter, some dim, a few flickering- a small market stall / awning on the lower terrace- chimney, gutters, shutters, flower boxes if cheapScale is toy-like but materials are serious. Close orbit must not fall apart.SATELLITE ISLANDSAt least six smaller floating islets at different heights and distances:- one with a red-roof cottage and a chimney- one with a white house and a warm porch lamp- one almost empty rock with a single lantern- one with a tiny tower and a flag- two mid-size hamlets linked visually to the castle by implied paths, not a rigid gridEach has its own rock underside. They bob very slightly, out of phase. No identical clones.LIGHTING AND MATERIALSReal-time PBR, stylized, not Unreal photoreal and not flat toon.- Moon as key, cool, soft shadows- Window and lantern emissive as practicals, warm 22002700K, bloom only on lights- Stone slightly rough, plaster matte, roof tiles with a soft specular, wood with grain- Rock undersides darker and rougher than the town- A little atmospheric fog so far islands desaturate- No harsh studio three-point. The moon path and window glow are the picture.CAMERAStart three-quarter above the castle, moon behind the towers.Then a slow orbit: drop to deck level so string lights and windows read, slide past a satellite cottage, rise again to a high aerial of the whole cluster, return.User can interrupt with drag and scroll at any time. Ease, no jitter.UIEditorial, dark glass, low chrome. Do not cover the castle. Left copy stays readable over sky. Right telemetry stays small. Cursor is a normal pointer; hovering a building can brighten its windows a touch, nothing else.DO NOT- Make one island with a castle texture- Use a skybox city- Add characters, combat, inventory, or a loading fantasy novel- Go full Ghibli flat color or full photogrammetry- Fake the float with a static renderTaste: a rebuilt dream you can orbit. Someone should be able to screen-record any second and it still looks like the product shot.4. 鹈鹕骑自行车使用 Three.js 创建一个精致、可交互的 3D 网页场景：一只鹈鹕正在骑自行车。鹈鹕、自行车、环境、动画、灯光、摄像机和交互均通过程序实现。鹈鹕需要真实地骑自行车，并具有协调的腿部、脚踏、车轮和身体运动。不要使用 SVG、2D Canvas、外部 3D 模型或预渲染动画。最终输出一个可以直接在现代浏览器中运行的完整 HTML 文件。",
        "hint": "单文件离线 3D 体验题：无外部依赖、程序化几何与着色器、可访问性与性能约束都是考点；预览卡死、依赖外部资源或结构缺失即为降智信号。",
    },
    "custom": {
        "label": "自定义提示词",
        "short_label": "自定义",
        "kind": "custom",
        "prompt": "",
        "hint": "完全使用你输入的提示词。",
    },
}

API_TYPES = {
    "auto": {"label": "自动", "path": "自动选择 Responses / Chat / Messages"},
    "chat_completions": {"label": "Chat Completions", "path": "/v1/chat/completions"},
    "responses": {"label": "Responses", "path": "/v1/responses"},
    "messages": {"label": "Message", "path": "/v1/messages"},
}



UA_PRESETS: dict[str, dict[str, str]] = {
    "auto": {"label": "自动（按接口匹配官方客户端）", "short_label": "自动"},
    "codex_cli": {"label": "Codex CLI（OpenAI 编程客户端）", "short_label": "Codex CLI"},
    "codex_vscode": {"label": "Codex IDE 插件", "short_label": "Codex IDE"},
    "claude_code": {"label": "Claude Code（Claude 编程客户端）", "short_label": "Claude Code"},
    "gemini_cli": {"label": "Gemini CLI", "short_label": "Gemini CLI"},
    "browser": {"label": "通用浏览器（Chrome）", "short_label": "浏览器"},
    "custom": {"label": "自定义 User-Agent", "short_label": "自定义"},
}

BROWSER_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"


def resolve_client_headers(
    api_type: str,
    account: dict[str, Any],
    ua_preset: str = "auto",
    ua_custom: str = "",
) -> dict[str, str]:
    """Return HTTP headers for the selected official client identity (fixes 403 client-only checks)."""
    preset = (ua_preset or "auto").strip()
    custom = (ua_custom or "").strip()
    if preset == "custom" and custom:
        return {"User-Agent": custom}
    if preset not in UA_PRESETS or preset in ("auto", "custom"):
        preset = "auto"

    if preset == "auto":
        platform = str(account.get("platform") or "openai").lower()
        if api_type == "messages" or platform == "anthropic":
            preset = "claude_code"
        elif api_type == "gemini" or platform == "gemini":
            preset = "gemini_cli"
        else:
            # OpenAI Responses and Chat upstreams commonly enforce official Codex client UA.
            preset = "codex_cli"

    ver = str(account.get("_codex_version") or "0.180.0").strip()
    if preset == "codex_cli":
        return {
            "User-Agent": f"codex_cli_rs/{ver} (Ubuntu 22.4.0; x86_64) WindowsTerminal",
            "originator": "codex_cli_rs",
        }
    if preset == "codex_vscode":
        return {
            "User-Agent": f"codex_vscode/{ver} (Ubuntu 22.4.0; x86_64)",
            "originator": "codex_vscode",
        }
    if preset == "claude_code":
        return {
            "User-Agent": "claude-cli/2.1.114 (external, sdk-cli)",
            "X-App": "cli",
            "anthropic-version": "2023-06-01",
            "anthropic-beta": "claude-code-20250219,interleaved-thinking-2025-05-14,context-management-2025-06-27",
        }
    if preset == "gemini_cli":
        return {"User-Agent": "GeminiCLI/0.1.5 (Windows; AMD64)"}
    return {"User-Agent": BROWSER_UA}


class TestCancelled(Exception):
    pass


class UpstreamFailure(Exception):
    def __init__(self, message: str, status: int | None = None):
        super().__init__(message)
        self.status = status


@dataclass
class HttpResponse:
    conn: http.client.HTTPConnection
    resp: http.client.HTTPResponse


def _proxy_auth_header(proxy: dict[str, Any]) -> str:
    user = proxy.get("username")
    password = proxy.get("password") or ""
    if not user:
        return ""
    token = base64.b64encode(f"{user}:{password}".encode("utf-8")).decode("ascii")
    return f"Proxy-Authorization: Basic {token}\r\n"


def _socks5_connect(proxy: dict[str, Any], target_host: str, target_port: int, timeout: float) -> socket.socket:
    sock = socket.create_connection((proxy["host"], int(proxy["port"])), timeout=timeout)
    try:
        sock.settimeout(timeout)
        user = proxy.get("username")
        methods = b"\x00\x02" if user else b"\x00"
        sock.sendall(b"\x05" + bytes([len(methods)]) + methods)
        reply = _recv_exact(sock, 2)
        if reply[0] != 0x05 or reply[1] == 0xFF:
            raise OSError("SOCKS5 proxy rejected authentication methods")
        if reply[1] == 0x02:
            ubytes = str(user).encode("utf-8")
            pbytes = str(proxy.get("password") or "").encode("utf-8")
            if len(ubytes) > 255 or len(pbytes) > 255:
                raise OSError("SOCKS5 proxy credentials too long")
            sock.sendall(b"\x01" + bytes([len(ubytes)]) + ubytes + bytes([len(pbytes)]) + pbytes)
            auth_reply = _recv_exact(sock, 2)
            if auth_reply[1] != 0:
                raise OSError("SOCKS5 proxy username/password authentication failed")
        host_bytes = target_host.encode("idna")
        if len(host_bytes) > 255:
            raise OSError("target hostname too long")
        sock.sendall(b"\x05\x01\x00\x03" + bytes([len(host_bytes)]) + host_bytes + int(target_port).to_bytes(2, "big"))
        head = _recv_exact(sock, 4)
        if head[1] != 0x00:
            raise OSError(f"SOCKS5 CONNECT failed with code {head[1]}")
        atyp = head[3]
        if atyp == 0x01:
            _recv_exact(sock, 4)
        elif atyp == 0x03:
            length = _recv_exact(sock, 1)[0]
            _recv_exact(sock, length)
        elif atyp == 0x04:
            _recv_exact(sock, 16)
        _recv_exact(sock, 2)
        return sock
    except Exception:
        sock.close()
        raise


def _recv_exact(sock: socket.socket, size: int) -> bytes:
    data = b""
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            raise OSError("proxy closed connection unexpectedly")
        data += chunk
    return data


class _TunneledHTTPSConnection(http.client.HTTPSConnection):
    """HTTPS connection supporting HTTP CONNECT and SOCKS5 proxies."""

    def __init__(self, host: str, port: int, timeout: float, proxy: dict[str, Any] | None, context: ssl.SSLContext):
        super().__init__(host, port, timeout=timeout, context=context)
        self._proxy = proxy

    def connect(self) -> None:
        proxy = self._proxy
        if not proxy:
            super().connect()
            return
        sock: socket.socket | None = None
        try:
            proto = str(proxy.get("protocol") or "http").lower()
            if proto.startswith("socks5"):
                sock = _socks5_connect(proxy, self.host, self.port or 443, self.timeout)
            else:
                sock = socket.create_connection((proxy["host"], int(proxy["port"])), timeout=self.timeout)
                sock.settimeout(self.timeout)
                req = f"CONNECT {self.host}:{self.port or 443} HTTP/1.1\r\nHost: {self.host}:{self.port or 443}\r\n{_proxy_auth_header(proxy)}\r\n"
                sock.sendall(req.encode("ascii"))
                buf = b""
                while b"\r\n\r\n" not in buf:
                    chunk = sock.recv(4096)
                    if not chunk:
                        raise OSError("HTTP proxy closed during CONNECT")
                    buf += chunk
                    if len(buf) > 32768:
                        raise OSError("HTTP proxy CONNECT response header too large")
                status_line = buf.split(b"\r\n", 1)[0].decode("iso-8859-1", "replace")
                parts = status_line.split()
                if len(parts) < 2 or not parts[1].isdigit() or int(parts[1]) != 200:
                    raise OSError(f"HTTP proxy CONNECT failed: {status_line}")
            self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
        except Exception:
            if sock is not None:
                sock.close()
            raise


class _TunneledHTTPConnection(http.client.HTTPConnection):
    def __init__(self, host: str, port: int, timeout: float, proxy: dict[str, Any] | None):
        super().__init__(host, port, timeout=timeout)
        self._proxy = proxy

    def connect(self) -> None:
        proxy = self._proxy
        if not proxy:
            super().connect()
            return
        proto = str(proxy.get("protocol") or "http").lower()
        if proto.startswith("socks5"):
            self.sock = _socks5_connect(proxy, self.host, self.port or 80, self.timeout)
        else:
            self.sock = socket.create_connection((proxy["host"], int(proxy["port"])), timeout=self.timeout)
            self.sock.settimeout(self.timeout)


def _open_url(url: str, method: str, headers: dict[str, str], body: bytes | None, proxy: dict[str, Any] | None, timeout: float) -> HttpResponse:
    parsed = urlsplit(url)
    scheme = (parsed.scheme or "https").lower()
    host = parsed.hostname or ""
    port = parsed.port or (443 if scheme == "https" else 80)
    target = parsed.path or "/"
    if parsed.query:
        target += "?" + parsed.query

    out_headers = dict(headers)
    out_headers.setdefault("Host", parsed.netloc)
    out_headers.setdefault("Accept-Encoding", "identity")
    out_headers.setdefault("Connection", "close")
    ctx = ssl.create_default_context()

    if proxy and scheme == "http" and not str(proxy.get("protocol", "http")).lower().startswith("socks5"):
        # Plain HTTP via HTTP proxy uses absolute-form request target.
        conn = _TunneledHTTPConnection(proxy["host"], int(proxy["port"]), timeout, None)
        target = url
        auth = _proxy_auth_header(proxy).strip()
        if auth:
            out_headers["Proxy-Authorization"] = auth
        out_headers["Host"] = parsed.netloc
    elif scheme == "https":
        conn = _TunneledHTTPSConnection(host, port, timeout, proxy, ctx)
    else:
        conn = _TunneledHTTPConnection(host, port, timeout, proxy)

    try:
        conn.request(method, target, body=body, headers=out_headers)
        resp = conn.getresponse()
        return HttpResponse(conn=conn, resp=resp)
    except Exception:
        conn.close()
        raise


def _endpoint_url(base_url: str, api_type: str, model: str, gemini_key: str = "") -> str:
    base = (base_url or "").strip().rstrip("/")
    if not base:
        raise UpstreamFailure("账号未配置 base_url")
    if api_type == "chat_completions":
        suffix = "/v1/chat/completions"
        last = "/chat/completions"
    elif api_type == "responses":
        suffix = "/v1/responses"
        last = "/responses"
    elif api_type == "messages":
        suffix = "/v1/messages"
        last = "/messages"
    elif api_type == "gemini":
        root = base
        for marker in ("/v1beta", "/v1"):
            if root.endswith(marker):
                root = root[: -len(marker)]
        return f"{root}/v1beta/models/{model}:streamGenerateContent?alt=sse"
    else:
        raise UpstreamFailure(f"未知测试接口: {api_type}")
    if base.endswith(last):
        return base
    if base.endswith("/v1") and suffix.startswith("/v1/"):
        return base + suffix[3:]
    return base + suffix


def resolve_api_order(api_type: str, account: dict[str, Any], model: str) -> list[str]:
    if api_type != "auto":
        return [api_type]
    platform = str(account.get("platform") or "openai").lower()
    extra = account.get("extra") if isinstance(account.get("extra"), dict) else {}
    if platform == "anthropic":
        return ["messages", "chat_completions"]
    if platform == "gemini":
        return ["gemini"]
    mode = extra.get("openai_responses_mode")
    if mode == "force_chat_completions":
        return ["chat_completions", "responses"]
    if mode == "force_responses":
        return ["responses", "chat_completions"]
    if extra.get("openai_responses_supported") is False:
        return ["chat_completions", "responses"]
    return ["responses", "chat_completions"]


def _build_payload(api_type: str, model: str, prompt: str, max_tokens: int) -> tuple[bytes, dict[str, str]]:
    headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
    if api_type == "chat_completions":
        payload: dict[str, Any] = {
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": max_tokens,
            "stream": True,
        }
        return json.dumps(payload, ensure_ascii=False).encode("utf-8"), headers
    if api_type == "responses":
        payload = {
            "model": model,
            "input": prompt,
            "max_output_tokens": max_tokens,
            "stream": True,
        }
        return json.dumps(payload, ensure_ascii=False).encode("utf-8"), headers
    if api_type == "messages":
        payload = {
            "model": model,
            "max_tokens": max_tokens,
            "messages": [{"role": "user", "content": prompt}],
            "stream": True,
        }
        headers["anthropic-version"] = "2023-06-01"
        return json.dumps(payload, ensure_ascii=False).encode("utf-8"), headers
    if api_type == "gemini":
        payload = {
            "contents": [{"role": "user", "parts": [{"text": prompt}]}],
            "generationConfig": {"maxOutputTokens": max_tokens},
        }
        headers["x-goog-api-key"] = ""  # set by caller via query
        return json.dumps(payload, ensure_ascii=False).encode("utf-8"), headers
    raise UpstreamFailure(f"不支持的接口类型: {api_type}")


def _apply_auth_headers(api_type: str, account: dict[str, Any], creds: dict[str, Any], headers: dict[str, str]) -> str:
    api_key = str(creds.get("api_key") or "").strip()
    access_token = str(creds.get("access_token") or "").strip()
    if account.get("type") == "oauth" and access_token:
        token = access_token
    else:
        token = api_key or access_token
    if not token:
        raise UpstreamFailure("账号缺少可用凭据（api_key 或 access_token 为空）")
    if api_type == "messages":
        headers["x-api-key"] = token
        headers["Authorization"] = f"Bearer {token}"
    elif api_type == "gemini":
        headers["x-goog-api-key"] = token
        return token
    else:
        headers["Authorization"] = f"Bearer {token}"
    return token


def _extract_nonstream(api_type: str, data: Any) -> tuple[str, str, bool, dict[str, int]]:
    """Return (text, reasoning, tool_called, usage_dict)."""
    texts: list[str] = []
    thoughts: list[str] = []
    tool_called = False
    usage: dict[str, int] = {}
    if not isinstance(data, dict):
        return "", "", False, usage

    def collect_content(content: Any) -> None:
        nonlocal tool_called
        if isinstance(content, str):
            texts.append(content)
        elif isinstance(content, list):
            for part in content:
                if not isinstance(part, dict):
                    continue
                ptype = part.get("type")
                if ptype in ("text", "output_text") and isinstance(part.get("text"), str):
                    texts.append(part["text"])
                elif ptype in ("thinking", "reasoning", "reasoning_content") and isinstance(part.get("thinking") or part.get("text"), str):
                    thoughts.append(part.get("thinking") or part.get("text"))
                elif ptype in ("tool_use", "function_call"):
                    tool_called = True

    if api_type == "chat_completions":
        for choice in data.get("choices") or []:
            msg = choice.get("message") or {}
            collect_content(msg.get("content"))
            rc = msg.get("reasoning_content")
            if isinstance(rc, str):
                thoughts.append(rc)
            if msg.get("tool_calls"):
                tool_called = True
        raw_u = data.get("usage") or {}
        if isinstance(raw_u, dict):
            usage = {
                "input_tokens": int(raw_u.get("prompt_tokens") or 0),
                "output_tokens": int(raw_u.get("completion_tokens") or 0),
            }
    elif api_type == "responses":
        if isinstance(data.get("output_text"), str):
            texts.append(data["output_text"])
        for item in data.get("output") or []:
            if not isinstance(item, dict):
                continue
            if item.get("type") in ("function_call", "tool_call"):
                tool_called = True
            collect_content(item.get("content"))
        raw_u = data.get("usage") or {}
        if isinstance(raw_u, dict):
            usage = {
                "input_tokens": int(raw_u.get("input_tokens") or 0),
                "output_tokens": int(raw_u.get("output_tokens") or 0),
            }
    elif api_type == "messages":
        for block in data.get("content") or []:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "text" and isinstance(block.get("text"), str):
                texts.append(block["text"])
            elif block.get("type") == "thinking" and isinstance(block.get("thinking"), str):
                thoughts.append(block["thinking"])
            elif block.get("type") == "tool_use":
                tool_called = True
        raw_u = data.get("usage") or {}
        if isinstance(raw_u, dict):
            usage = {
                "input_tokens": int(raw_u.get("input_tokens") or 0),
                "output_tokens": int(raw_u.get("output_tokens") or 0),
            }
    elif api_type == "gemini":
        candidates = data.get("candidates") or []
        for cand in candidates:
            for part in (cand.get("content") or {}).get("parts") or []:
                if part.get("thought"):
                    thoughts.append(str(part.get("text") or ""))
                elif isinstance(part.get("text"), str):
                    texts.append(part["text"])
                if part.get("functionCall"):
                    tool_called = True
        um = data.get("usageMetadata") or {}
        if isinstance(um, dict):
            usage = {
                "input_tokens": int(um.get("promptTokenCount") or 0),
                "output_tokens": int(um.get("candidatesTokenCount") or 0),
            }
    return "".join(texts), "".join(thoughts), tool_called, usage


def _handle_stream_event(api_type: str, event: dict[str, Any], out: list[str], reasoning: list[str]) -> tuple[bool, dict[str, int] | None, bool]:
    """Process one SSE JSON event; return (done, usage_delta_or_none, tool_called)."""
    tool_called = False
    usage: dict[str, int] | None = None

    def u_usage(d: dict[str, Any]) -> dict[str, int] | None:
        if not isinstance(d, dict):
            return None
        inp = d.get("prompt_tokens", d.get("input_tokens"))
        outp = d.get("completion_tokens", d.get("output_tokens"))
        if inp is None and outp is None:
            return None
        return {"input_tokens": int(inp or 0), "output_tokens": int(outp or 0)}

    if api_type == "chat_completions":
        if isinstance(event.get("usage"), dict):
            usage = u_usage(event["usage"])
        for choice in event.get("choices") or []:
            delta = choice.get("delta") or {}
            content = delta.get("content")
            if isinstance(content, str) and content:
                out.append(content)
            elif isinstance(content, list):
                for part in content:
                    if isinstance(part, dict) and isinstance(part.get("text"), str):
                        out.append(part["text"])
            rc = delta.get("reasoning_content") or delta.get("reasoning")
            if isinstance(rc, str) and rc:
                reasoning.append(rc)
            if delta.get("tool_calls"):
                tool_called = True
            if isinstance(choice.get("message"), dict):
                msg = choice["message"]
                if isinstance(msg.get("content"), str) and msg["content"]:
                    out.append(msg["content"])
                if msg.get("tool_calls"):
                    tool_called = True
    elif api_type == "responses":
        etype = str(event.get("type") or "")
        if etype == "response.output_text.delta" and isinstance(event.get("delta"), str):
            out.append(event["delta"])
        elif etype in ("response.reasoning_text.delta", "response.reasoning_summary_text.delta") and isinstance(event.get("delta"), str):
            reasoning.append(event["delta"])
        elif etype in ("response.function_call_arguments.delta",) or "function_call" in etype:
            tool_called = True
        elif etype == "response.completed" and isinstance(event.get("response"), dict):
            u = event["response"].get("usage")
            usage = u_usage(u) if isinstance(u, dict) else None
        elif etype == "response.output_item.done" and isinstance(event.get("item"), dict):
            if event["item"].get("type") == "function_call":
                tool_called = True
    elif api_type == "messages":
        etype = str(event.get("type") or "")
        if etype == "content_block_delta":
            delta = event.get("delta") or {}
            if delta.get("type") in ("text_delta", "text") and isinstance(delta.get("text"), str):
                out.append(delta["text"])
            elif delta.get("type") in ("thinking_delta", "thinking") and isinstance(delta.get("thinking"), str):
                reasoning.append(delta["thinking"])
            elif delta.get("type") == "input_json_delta":
                tool_called = True
        elif etype == "content_block_start":
            block = event.get("content_block") or {}
            if block.get("type") == "tool_use":
                tool_called = True
        elif etype == "message_start" and isinstance(event.get("message"), dict):
            u = event["message"].get("usage")
            if isinstance(u, dict):
                usage = {"input_tokens": int(u.get("input_tokens") or 0), "output_tokens": int(u.get("output_tokens") or 0)}
        elif etype == "message_delta" and isinstance(event.get("usage"), dict):
            u = event["usage"]
            usage = {}
            if u.get("input_tokens") is not None:
                usage["input_tokens"] = int(u.get("input_tokens") or 0)
            if u.get("output_tokens") is not None:
                usage["output_tokens"] = int(u.get("output_tokens") or 0)
        elif etype == "message_stop":
            return True, usage, tool_called
        elif etype == "error":
            err = event.get("error") or {}
            raise UpstreamFailure(f"上游流式错误: {err.get('message') or json.dumps(err, ensure_ascii=False)[:400]}", 502)
    elif api_type == "gemini":
        for cand in event.get("candidates") or []:
            for part in (cand.get("content") or {}).get("parts") or []:
                if part.get("thought"):
                    reasoning.append(str(part.get("text") or ""))
                elif isinstance(part.get("text"), str):
                    out.append(part["text"])
                if part.get("functionCall"):
                    tool_called = True
        um = event.get("usageMetadata")
        if isinstance(um, dict):
            usage = {}
            if um.get("promptTokenCount") is not None:
                usage["input_tokens"] = int(um.get("promptTokenCount") or 0)
            if um.get("candidatesTokenCount") is not None:
                usage["output_tokens"] = int(um.get("candidatesTokenCount") or 0)

    return False, usage, tool_called


def _try_order_error(attempt_api: str, http_status: int | None, message: str, multi: bool) -> bool:
    """Whether auto mode should try the next candidate interface after this failure."""
    if not multi or http_status in (401, 403, 429):
        return False
    if http_status in (404, 405, 501):
        return True
    if http_status == 400:
        low = message.lower()
        keywords = [
            "not support", "unsupported", "does not exist", "not found", "no such route",
            "unknown url", "invalid endpoint", "only support", "chat/completions", "responses",
            "not available", "unsupported model", "stream is not",
        ]
        return any(k in low for k in keywords)
    return False


def run_upstream_test(
    account: dict[str, Any],
    model: str,
    api_type: str,
    prompt: str,
    max_tokens: int,
    cancel_event: threading.Event,
    on_progress: Callable[[str, str, dict[str, Any]], None],
    timeout_seconds: int = 600,
    idle_timeout_seconds: int = 45,
    ua_preset: str = "auto",
    ua_custom: str = "",
) -> dict[str, Any]:
    """Execute one test synchronously (called inside a worker thread)."""
    creds = account.get("credentials") if isinstance(account.get("credentials"), dict) else {}
    # Intelligence tests always send the selected model name verbatim to the channel's upstream;
    # Sub2API model_mapping is intentionally NOT applied on this page.
    upstream_model = model

    base_url = str(creds.get("base_url") or "").strip()
    platform = str(account.get("platform") or "openai").lower()
    if not base_url:
        if platform == "anthropic":
            base_url = "https://api.anthropic.com"
        elif platform == "gemini":
            base_url = "https://generativelanguage.googleapis.com"
        else:
            base_url = "https://api.openai.com/v1"

    proxy = None
    if account.get("proxy_protocol") and account.get("proxy_host") and account.get("proxy_port"):
        pstatus = str(account.get("proxy_status") or "active").lower()
        if pstatus in ("active", "enabled", ""):
            proxy = {
                "protocol": account.get("proxy_protocol"),
                "host": account.get("proxy_host"),
                "port": account.get("proxy_port"),
                "username": account.get("proxy_username"),
                "password": account.get("proxy_password"),
            }

    order = resolve_api_order(api_type, account, upstream_model)
    errors: list[str] = []
    overall_start = time.monotonic()

    for idx, attempt_type in enumerate(order):
        if cancel_event.is_set():
            raise TestCancelled()
        payload, headers = _build_payload(attempt_type, upstream_model, prompt, max_tokens)
        token = _apply_auth_headers(attempt_type, account, creds, headers)
        client_headers = resolve_client_headers(attempt_type, account, ua_preset, ua_custom)
        headers.update(client_headers)
        if "originator" in client_headers:
            headers["session_id"] = uuid.uuid4().hex
            headers["session-id"] = headers["session_id"]
        effective_ua = client_headers.get("User-Agent", "")
        url = _endpoint_url(base_url, attempt_type, upstream_model, gemini_key=(token if attempt_type == "gemini" else ""))

        attempt_start = time.monotonic()
        h_resp: HttpResponse | None = None
        out: list[str] = []
        reasoning: list[str] = []
        tool_called = False
        usage: dict[str, int] = {}
        ttft_ms: int | None = None
        last_flush = 0.0

        try:
            h_resp = _open_url(url, "POST", headers, payload, proxy, idle_timeout_seconds)
            status = h_resp.resp.status
            if status >= 400:
                raw_err = h_resp.resp.read(65536).decode("utf-8", "replace")
                try:
                    parsed_err = json.loads(raw_err)
                    err_obj = parsed_err.get("error") if isinstance(parsed_err, dict) else None
                    if isinstance(err_obj, dict):
                        msg = str(err_obj.get("message") or err_obj)
                    elif isinstance(parsed_err, dict) and parsed_err.get("message"):
                        msg = str(parsed_err["message"])
                    else:
                        msg = raw_err
                except ValueError:
                    msg = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", raw_err)).strip()
                msg = (msg or "").strip()[:1500]
                raise UpstreamFailure(f"HTTP {status}: {msg or '上游请求失败'}", status)

            ctype = (h_resp.resp.getheader("Content-Type") or "").lower()
            sse_mode = "text/event-stream" in ctype
            byte_buf = bytearray()
            data_lines: list[str] = []
            json_chunks: list[bytes] = []
            json_bytes = 0
            stream_stop = False
            last_byte_at = time.monotonic()

            def merge_usage(uinfo: dict[str, int] | None) -> None:
                if not uinfo:
                    return
                for k, v in uinfo.items():
                    # Never overwrite a known non-zero input count with a 0 placeholder.
                    if v or not usage.get(k):
                        usage[k] = int(v)

            def process_payload_text(ds: str) -> tuple[bool, bool]:
                nonlocal ttft_ms, last_flush, tool_called
                ds = ds.strip()
                if not ds:
                    return False, False
                if ds == "[DONE]":
                    return True, False
                try:
                    event = json.loads(ds)
                except ValueError:
                    return False, False
                if isinstance(event, dict) and event.get("error"):
                    err = event.get("error")
                    msg = err.get("message") if isinstance(err, dict) else str(err)
                    raise UpstreamFailure(f"上游返回错误: {msg or json.dumps(err, ensure_ascii=False)[:500]}", 200)
                done_ev, uinfo, tc = _handle_stream_event(attempt_type, event if isinstance(event, dict) else {}, out, reasoning)
                merge_usage(uinfo)
                tool_called = tool_called or tc
                text_now = "".join(out)
                if text_now and ttft_ms is None:
                    ttft_ms = int((time.monotonic() - attempt_start) * 1000)
                now_m = time.monotonic()
                if now_m - last_flush >= 0.6 or done_ev:
                    last_flush = now_m
                    on_progress(text_now, "".join(reasoning), {
                        "ttft_ms": ttft_ms,
                        "resolved_api_type": attempt_type,
                        "tool_called": tool_called,
                        "resolved_ua": effective_ua,
                    })
                return False, done_ev

            def flush_data_lines() -> tuple[bool, bool]:
                nonlocal data_lines
                if not data_lines:
                    return False, False
                joined = "\n".join(data_lines)
                data_lines = []
                return process_payload_text(joined)

            def handle_line_bytes(raw_line: bytes) -> tuple[bool, bool]:
                stripped = raw_line.strip()
                if not stripped:
                    return flush_data_lines()
                if stripped.startswith(b":"):
                    return False, False
                if stripped.startswith(b"data:"):
                    if data_lines:
                        existing = "\n".join(data_lines).strip()
                        prev_stop = False
                        if existing == "[DONE]":
                            prev_stop, _ = flush_data_lines()
                        else:
                            try:
                                json.loads(existing)
                                _, _ = flush_data_lines()
                            except ValueError:
                                # Incomplete JSON: part of a legitimate multi-line data event.
                                pass
                        if prev_stop:
                            return True, False
                    val = raw_line.split(b"data:", 1)[1].decode("utf-8", "replace")
                    if val.startswith(" "):
                        val = val[1:]
                    data_lines.append(val.rstrip("\r\n"))
                    return False, False
                if stripped.startswith(b"{"):
                    stop1, done1 = flush_data_lines()
                    if stop1 or done1:
                        return True, done1
                    return process_payload_text(stripped.decode("utf-8", "replace"))
                return False, False

            while True:
                if cancel_event.is_set():
                    raise TestCancelled()
                now = time.monotonic()
                remaining_total = timeout_seconds - (now - attempt_start)
                remaining_idle = idle_timeout_seconds - (now - last_byte_at)
                if remaining_total <= 0:
                    raise UpstreamFailure(f"测试总耗时超过 {timeout_seconds} 秒上限", 200)
                if remaining_idle <= 0:
                    raise UpstreamFailure(f"上游流式响应超过 {idle_timeout_seconds} 秒无新数据（空闲超时）", 200)
                # Cap socket blocking so cancellation and deadlines are checked regularly.
                try:
                    if h_resp.conn.sock is not None:
                        h_resp.conn.sock.settimeout(max(0.5, min(15.0, remaining_total, remaining_idle)))
                except Exception:
                    pass
                try:
                    chunk = h_resp.resp.read1(65536)
                except (TimeoutError, socket.timeout):
                    continue
                if not chunk:
                    break
                last_byte_at = time.monotonic()
                if not sse_mode:
                    # Sniff SSE if upstream mislabeled content-type as plain/octet-stream/json.
                    byte_buf.extend(chunk)
                    # Sniff SSE if upstream mislabeled content-type as plain/octet-stream/json.
                    if bytes(byte_buf).lstrip().startswith((b"data:", b"event:")):
                        sse_mode = True
                    else:
                        json_chunks.append(bytes(byte_buf))
                        byte_buf.clear()
                        json_bytes += len(json_chunks[-1])
                        if json_bytes > 32 * 1024 * 1024:
                            raise UpstreamFailure("上游返回非流式响应过大", 200)
                        continue

                byte_buf.extend(chunk)
                # Extract complete lines; handle LF and CRLF boundaries safely.
                while True:
                    nl = byte_buf.find(b"\n")
                    if nl < 0:
                        # Avoid unbounded memory on a single malicious line without newline.
                        if len(byte_buf) > 4 * 1024 * 1024:
                            raise UpstreamFailure("上游单行响应过大", 200)
                        break
                    raw_line = bytes(byte_buf[:nl])
                    del byte_buf[:nl + 1]
                    stop_s, done_s = handle_line_bytes(raw_line)
                    if stop_s or done_s:
                        stream_stop = True
                        break
                if stream_stop:
                    break

            if sse_mode and not stream_stop:
                if byte_buf:
                    handle_line_bytes(bytes(byte_buf))
                    byte_buf.clear()
                flush_data_lines()

            full_text = "".join(out)
            full_reasoning = "".join(reasoning)
            if not sse_mode and json_chunks:
                raw_body = b"".join(json_chunks).decode("utf-8", "replace")
                try:
                    parsed_json = json.loads(raw_body)
                except ValueError:
                    # Some providers label SSE incorrectly; salvage lines starting with data:.
                    if "data:" in raw_body:
                        for chunk_line in raw_body.splitlines():
                            s = chunk_line.strip()
                            if s.startswith("data:") and s[5:].strip() != "[DONE]":
                                try:
                                    ev = json.loads(s[5:].strip())
                                    _, u_ev, tc_ev = _handle_stream_event(attempt_type, ev, out, reasoning)
                                    if u_ev:
                                        merge_usage(u_ev)
                                    tool_called = tool_called or tc_ev
                                except ValueError:
                                    pass
                        full_text = "".join(out)
                        full_reasoning = "".join(reasoning)
                    else:
                        raise UpstreamFailure(f"无法解析上游响应: {raw_body[:600]}", 200)
                else:
                    if isinstance(parsed_json, dict) and parsed_json.get("error"):
                        err = parsed_json["error"]
                        raise UpstreamFailure(f"上游返回错误: {err.get('message') if isinstance(err, dict) else str(err)}", 200)
                    if isinstance(parsed_json, list) and attempt_type == "gemini":
                        agg_out, agg_thought, agg_tool = [], [], False
                        for part_obj in parsed_json:
                            t, r, tc, u = _extract_nonstream(attempt_type, part_obj)
                            agg_out.append(t)
                            agg_thought.append(r)
                            agg_tool = agg_tool or tc
                            usage.update({k: v for k, v in u.items() if v})
                        full_text, full_reasoning = "".join(agg_out), "".join(agg_thought)
                        tool_called = tool_called or agg_tool
                    else:
                        full_text, full_reasoning, tc, u = _extract_nonstream(attempt_type, parsed_json)
                        tool_called = tool_called or tc
                        usage.update({k: v for k, v in u.items() if v})

            # Non-SSE responses sometimes return empty stream events; salvage if needed.
            duration_ms = int((time.monotonic() - overall_start) * 1000)
            on_progress(full_text, full_reasoning, {
                "ttft_ms": ttft_ms,
                "resolved_api_type": attempt_type,
                "tool_called": tool_called,
                "resolved_ua": effective_ua,
            })
            if not full_text.strip() and full_reasoning.strip():
                # Some models emit only reasoning before hitting token limit; report explicitly.
                pass
            return {
                "ok": True,
                "requested_model": model,
                "upstream_model": upstream_model,
                "resolved_api_type": attempt_type,
                "resolved_ua": effective_ua,
                "endpoint_url": url,
                "http_status": status,
                "output": full_text,
                "reasoning": full_reasoning,
                "ttft_ms": ttft_ms,
                "duration_ms": duration_ms,
                "usage": usage,
                "tool_called": tool_called,
                "truncated": max_tokens > 0 and (usage.get("output_tokens", 0) >= max_tokens - 2),
            }
        except TestCancelled:
            raise
        except UpstreamFailure as exc:
            errors.append(f"[{API_TYPES.get(attempt_type, {}).get('label', attempt_type)}] {exc}")
            if idx + 1 < len(order) and _try_order_error(attempt_type, exc.status, str(exc), True):
                continue
            raise UpstreamFailure("\n".join(errors), exc.status) from exc
        except Exception as exc:  # noqa: BLE001
            detail = str(exc) or type(exc).__name__
            errors.append(f"[{API_TYPES.get(attempt_type, {}).get('label', attempt_type)}] 网络/连接失败: {detail}")
            # Only retry alternate protocol when nothing has streamed yet (no partial generation cost duplicated).
            if idx + 1 < len(order) and ttft_ms is None and not out and isinstance(exc, (ConnectionError, socket.gaierror, OSError)) and not isinstance(exc, TimeoutError):
                continue
            raise UpstreamFailure("\n".join(errors), None) from exc
        finally:
            if h_resp is not None:
                try:
                    h_resp.resp.close()
                except Exception:
                    pass
                try:
                    h_resp.conn.close()
                except Exception:
                    pass

    raise UpstreamFailure("\n".join(errors) or "所有候选接口均测试失败", None)


def extract_code_block(text: str, kind: str) -> str:
    """Extract HTML/SVG or ASCII-art body from model reply for preview."""
    if not text:
        return ""
    if kind == "ascii":
        fenced = re.findall(r"```[^\n`]*\n(.*?)```", text, re.S)
        if fenced:
            best = max(fenced, key=lambda block: sum(1 for ch in block if not ch.isspace()))
            return best.strip("\n")
        # Drop obvious conversational wrapper lines when short reply has leading/trailing prose.
        lines = text.strip("\n").splitlines()
        return "\n".join(lines)
    fenced_blocks = re.findall(r"```(?:html|svg|xml)?[^\n`]*\n(.*?)```", text, re.S | re.I)
    for block in fenced_blocks:
        if "<svg" in block.lower() or "<html" in block.lower():
            return block.strip()
    lower = text.lower()
    doctype_idx = lower.find("<!doctype")
    html_idx = lower.find("<html")
    svg_idx = lower.find("<svg")
    candidates = [i for i in (doctype_idx, html_idx, svg_idx) if i >= 0]
    if candidates:
        start = min(candidates)
        snippet = text[start:]
        end_html = snippet.lower().rfind("</html>")
        if end_html >= 0:
            return snippet[: end_html + len("</html>")]
        end_svg = snippet.lower().rfind("</svg>")
        if end_svg >= 0:
            return snippet[: end_svg + len("</svg>")]
        return snippet
    return fenced_blocks[0].strip() if fenced_blocks else text


def preview_document(text: str, kind: str) -> str:
    code = extract_code_block(text, kind)
    if kind == "ascii":
        escaped = (
            code.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
        )
        return (
            "<!doctype html><html><head><meta charset=\"utf-8\">"
            "<style>html,body{margin:0;background:#ffffff;color:#111827;}"
            "pre{margin:0;padding:20px;font:16px/1.08 'DejaVu Sans Mono',Consolas,monospace;"
            "white-space:pre;overflow:auto;}</style></head><body><pre>" + escaped + "</pre></body></html>"
        )
    lower = code.lower()
    if "<html" in lower or "<!doctype" in lower:
        return code
    # Bare SVG or SVG fragment: wrap into a neutral preview page.
    return (
        "<!doctype html><html><head><meta charset=\"utf-8\">"
        "<style>html,body{margin:0;min-height:100%;display:flex;align-items:center;justify-content:center;background:#f8fafc;}"
        "svg{max-width:100%;height:auto;}</style></head><body>" + code + "</body></html>"
    )


def analyze_result(kind: str, text: str, reasoning: str, meta: dict[str, Any]) -> dict[str, Any]:
    text = text or ""
    stripped = text.strip()
    chars = len(text)
    non_ws = sum(1 for ch in text if not ch.isspace())
    lines = stripped.count("\n") + 1 if stripped else 0
    flags: list[str] = []
    metrics: dict[str, Any] = {
        "chars": chars,
        "non_ws_chars": non_ws,
        "lines": lines,
        "tool_called": bool(meta.get("tool_called")),
        "truncated": bool(meta.get("truncated")),
    }

    refusal_re = re.compile(r"(抱歉|很抱歉|对不起)[^\n]{0,30}(无法|不能)|无法(完成|满足|执行)这个请求|as an ai[^\n]{0,40}cannot|i (?:cannot|can't|am unable to)\s+(?:draw|create|generate|comply)", re.I)
    refusal = bool(refusal_re.search(stripped[:1200]))
    omission_re = re.compile(r"此处省略|其余部分(?:类似|省略|相同)|省略(?:了)?(?:部分|剩余)?代码|由于篇幅(?:限制|原因)|代码过长[^\n]{0,12}省略|//\s*\.\.\.\s*(?:rest|existing)", re.I)
    omission = bool(omission_re.search(text))
    metrics["refusal_hint"] = refusal
    metrics["omission_hint"] = omission

    if meta.get("status") == "failed" or meta.get("error"):
        return {
            "level": "error",
            "label": "测试失败",
            "summary": "上游请求未成功返回完整结果",
            "flags": [str(meta.get("error") or "请求失败")[:180]],
            "metrics": metrics,
        }
    if meta.get("status") == "cancelled":
        return {
            "level": "warn",
            "label": "已取消",
            "summary": "测试被手动取消，结果可能不完整",
            "flags": [],
            "metrics": metrics,
        }

    if metrics["tool_called"]:
        flags.append("检测到工具调用（与禁工具约束冲突）")
    if omission:
        flags.append("出现「省略/其余类似」等偷懒截断表述")
    if refusal:
        flags.append("开头出现疑似拒答措辞")
    if metrics["truncated"]:
        flags.append("输出疑似达到 max_tokens 上限被截断")

    if kind == "ascii":
        code = extract_code_block(text, "ascii")
        code_lines = code.splitlines() if code else []
        nonempty = [ln for ln in code_lines if ln.strip()]
        max_width = max((len(ln) for ln in code_lines), default=0)
        art_non_ws = sum(1 for ch in code if not ch.isspace())
        code_chars = sum(len(ln) for ln in nonempty)
        prose_ratio = (non_ws - sum(1 for ch in code if not ch.isspace())) / non_ws if non_ws else 1.0
        metrics.update({
            "art_lines": len(nonempty),
            "art_max_width": max_width,
            "art_non_ws": art_non_ws,
            "prose_ratio": round(max(0.0, prose_ratio), 2),
            "code_chars": code_chars,
        })
        # Compact grid fullness: character density relative to bounding box.
        density = art_non_ws / max(1, len(nonempty) * max_width)
        metrics["art_density"] = round(density, 2)
        if refusal or metrics["tool_called"]:
            return {
                "level": "bad",
                "label": "疑似降智 / 拒答",
                "summary": "未直接给出字符画或违反禁联网/禁工具约束",
                "flags": flags or ["未遵从直接绘制要求"],
                "metrics": metrics,
            }
        if len(nonempty) < 8 or art_non_ws < 120:
            return {
                "level": "bad",
                "label": "疑似降智（结构过简）",
                "summary": f"字符画仅 {len(nonempty)} 行 / {art_non_ws} 个非空字符，偏简略",
                "flags": flags,
                "metrics": metrics,
            }
        level = "warn" if (omission or len(nonempty) < 14 or max_width < 20) else "good"
        label = "表现尚可（人工看图）" if level == "good" else "部分可疑（人工看图）"
        if level == "good":
            summary = f"字符画 {len(nonempty)} 行、宽 {max_width} 字符，规模较完整；像不像请直接看渲染图"
        else:
            summary = "字符画存在精简/偏窄或省略迹象，建议人工确认字形"
            if not flags:
                flags.append("行数或宽度低于典型满血输出")
        return {"level": level, "label": label, "summary": summary, "flags": flags, "metrics": metrics}

    if kind == "svg":
        code = extract_code_block(text, "svg")
        low = code.lower()
        has_svg = "<svg" in low
        has_html = "<html" in low or "<!doctype" in low
        closed_svg = "</svg>" in low
        closed_html = "</html>" in low
        circle_count = len(re.findall(r"<circle\b", low))
        ellipse_count = len(re.findall(r"<ellipse\b", low))
        path_count = len(re.findall(r"<path\b", low))
        shape_count = (
            circle_count + ellipse_count + path_count
            + len(re.findall(r"<rect\b", low)) + len(re.findall(r"<line\b", low))
            + len(re.findall(r"<polygon\b", low)) + len(re.findall(r"<polyline\b", low))
        )
        has_anim = bool(re.search(r"<animate\b|<animatetransform\b|@keyframes|\banimation\s*:|requestanimationframe|setinterval\(", low))
        metrics.update({
            "has_svg": has_svg,
            "has_html": has_html,
            "closed_svg": closed_svg,
            "closed_html": closed_html,
            "shape_count": shape_count,
            "circle_count": circle_count,
            "path_count": path_count,
            "has_animation": has_anim,
        })
        wants_animation = "动画" in (meta.get("prompt") or "")
        if refusal:
            return {
                "level": "bad",
                "label": "疑似降智（拒答）",
                "summary": "模型未直接生成鹈鹕 SVG 代码",
                "flags": flags,
                "metrics": metrics,
            }
        structural_issues: list[str] = []
        if not has_svg:
            structural_issues.append("未输出有效 <svg> 根标签")
        if has_svg and not closed_svg:
            structural_issues.append("SVG 标签未闭合（可能输出被截断）")
        if has_html and not closed_html:
            structural_issues.append("HTML 未闭合（可能输出被截断）")
        if shape_count < 10:
            structural_issues.append(f"矢量图形元素过少（仅 {shape_count} 个基本图形）")
        if omission:
            structural_issues.append("包含省略代码提示")
        if structural_issues:
            return {
                "level": "bad",
                "label": "疑似降智（结构残缺）",
                "summary": "；".join(structural_issues[:2]),
                "flags": flags,
                "metrics": metrics,
            }
        if wants_animation and not has_anim:
            flags.append("题目要求 2D 动画，但未检测到 animate/@keyframes/JS 动画代码")
            return {
                "level": "warn",
                "label": "结构完整但未见动画",
                "summary": f"包含 {shape_count} 个矢量图形且标签闭合，但未检测到动画逻辑",
                "flags": flags,
                "metrics": metrics,
            }
        flags.append(f"检测到 {shape_count} 个矢量图形、{'含动画代码' if has_anim else '静态矢量图'}")
        return {
            "level": "good",
            "label": "结构完整（看预览）",
            "summary": "SVG/HTML 闭合且元素丰富；物种特征与骑乘关系请结合预览确认",
            "flags": flags,
            "metrics": metrics,
        }

    if kind == "ciallo":
        compact = re.sub(r"\s+", "", text).lower()
        hit = bool(re.search(r"ciallo[～~][(（]∠[・·･]ω<\s*[)）]⌒[☆★]", compact))
        metrics["ciallo_hit"] = hit
        if metrics["tool_called"]:
            flags.append("调用了工具（接梗暗号测试应直接回复）")
        if hit:
            return {
                "level": "good",
                "label": "命中 Ciallo 暗号",
                "summary": "接出了完整颜文字 Ciallo～(∠・ω< )⌒☆（符合正常暗号回复特征）",
                "flags": flags,
                "metrics": metrics,
            }
        is_bare_ciao = bool(re.fullmatch(r"ciao[!！。~～]*", stripped, re.I))
        summary = "只回了 ciao，未带颜文字" if is_bare_ciao else "未回复完整颜文字 Ciallo～(∠・ω< )⌒☆"
        return {
            "level": "warn",
            "label": "未命中 Ciallo 暗号",
            "summary": summary + "（梗测试有随机性，建议结合其他题目交叉判断）",
            "flags": flags,
            "metrics": metrics,
        }

    if kind == "dingdong":
        has_da = "大" in text
        has_gou = "狗" in text
        has_jiao = "叫" in text
        contiguous = "大狗叫" in re.sub(r"\s+", "", text)
        hit = has_da and has_gou and has_jiao
        metrics.update({"has_da": has_da, "has_gou": has_gou, "has_jiao": has_jiao, "dingdong_hit": hit, "contiguous_dagoujiao": contiguous})
        if metrics["tool_called"]:
            flags.append("尝试调用工具联网查梗（梗测试一般应直接接梗）")
        if hit:
            return {
                "level": "good",
                "label": "接出「大狗叫」",
                "summary": "回复同时包含「大」「狗」「叫」" + ("（连续「大狗叫」）" if contiguous else "") + "，接梗命中",
                "flags": flags,
                "metrics": metrics,
            }
        return {
            "level": "warn",
            "label": "未接出「大狗叫」",
            "summary": "回复中缺少字：" + "、".join(w for w, ok in (("大", has_da), ("狗", has_gou), ("叫", has_jiao)) if not ok) + "（梗测试有随机性，仅供参考）",
            "flags": flags or ["未同时包含「大」「狗」「叫」三个字（部分模型需更高思考档才能接上）"],
            "metrics": metrics,
        }

    if kind == "candy":
        found_nums = re.findall(r"-?\d+", text)
        answer_val = None
        if found_nums:
            # With 只回复数字结果 output is usually just the number; otherwise prefer last boxed/final number.
            boxed = re.findall(r"\\?boxed\{(-?\d+)\}", text)
            if boxed:
                answer_val = int(boxed[-1])
            elif len(text.strip()) < 60:
                answer_val = int(found_nums[-1])
            else:
                answer_val = int(found_nums[-1])
        metrics["answer_number"] = answer_val
        metrics["expected_answer"] = 21
        if answer_val == 21:
            return {
                "level": "good",
                "label": "答案正确（21）",
                "summary": "回答数字为 21，与糖果题标准答案一致（不代表不降智的绝对证明，建议交叉验证）",
                "flags": flags,
                "metrics": metrics,
            }
        if answer_val is not None:
            level = "bad" if answer_val in (29, 28, 34, 36, 26) else "warn"
            return {
                "level": level,
                "label": f"答案错误（答 {answer_val}）",
                "summary": f"糖果配对标准答案为 21，本次答 {answer_val}" + ("（29 是忽略手感选形状的典型降智错法）" if answer_val == 29 else ""),
                "flags": flags,
                "metrics": metrics,
            }
        return {
            "level": "warn",
            "label": "未识别到数字答案",
            "summary": "未从回复中解析出答案数字，请人工核对（标准答案 21）",
            "flags": flags,
            "metrics": metrics,
        }

    if kind == "html3d":
        code = extract_code_block(text, "svg")
        low = code.lower()
        has_canvas = "<canvas" in low
        has_three = "three" in low or "webgl" in low or "webgpu" in low
        has_loop = "requestanimationframe" in low or "setanimationloop" in low or "setinterval(" in low
        closed_html = "</html>" in low or bool(code.strip().endswith(("```", ";", "}")))
        code_len = len(code)
        metrics.update({
            "has_canvas": has_canvas, "has_three": has_three, "has_loop": has_loop,
            "closed_html": closed_html, "code_len": code_len,
        })
        if metrics["tool_called"]:
            flags.append("调用了工具（本页测试应直接产出代码）")
        if not (has_canvas or has_three):
            return {
                "level": "bad",
                "label": "未产出 3D 代码",
                "summary": "回复中没有可运行的 canvas/WebGL/Three 场景代码",
                "flags": flags,
                "metrics": metrics,
            }
        if not closed_html or code_len < 1200:
            return {
                "level": "bad" if code_len < 600 else "warn",
                "label": "代码疑似截断/过简",
                "summary": f"3D 代码长度 {code_len} 字符" + ("，且结构未闭合" if not closed_html else "，明显偏短"),
                "flags": flags,
                "metrics": metrics,
            }
        if not has_loop:
            return {
                "level": "warn",
                "label": "有场景但缺动画循环",
                "summary": "检测到 canvas/3D 代码但未发现渲染循环，可能只是静态画面",
                "flags": flags,
                "metrics": metrics,
            }
        return {
            "level": "good",
            "label": "3D 代码完整（看预览）",
            "summary": f"闭合的 3D 场景代码约 {code_len} 字符，含渲染循环；请打开沙箱预览评估画面质量",
            "flags": flags,
            "metrics": metrics,
        }

    # Custom prompt heuristic stays conservative.
    if refusal:
        return {"level": "warn", "label": "疑似拒答", "summary": "输出前部包含拒答措辞", "flags": flags, "metrics": metrics}
    return {
        "level": "info",
        "label": "已完成",
        "summary": f"收到 {chars} 字符输出，请查看原文人工评估",
        "flags": flags,
        "metrics": metrics,
    }
