(function () {
  "use strict";

  var params = new URLSearchParams(window.location.search);
  var token = params.get("token") || "";
  var theme = params.get("theme");
  if (!token) {
    try { token = window.localStorage.getItem("auth_token") || ""; } catch (_e) {}
  }
  if (theme === "dark" || theme === "light") {
    document.documentElement.dataset.theme = theme;
  } else if (window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches) {
    document.documentElement.dataset.theme = "dark";
  }
  if (params.has("token")) {
    params.delete("token");
    var qs = params.toString();
    try { history.replaceState(null, "", window.location.pathname + (qs ? "?" + qs : "") + window.location.hash); } catch (_e) {}
  }

  // Resolve all URLs from the current page's own address (window.location), never a hardcoded base URL.
  function pageDirHref() {
    var p = window.location.pathname || "/intel-test";
    p = p.replace(/\/(index\.html|app\.js|styles\.css)$/, "");
    if (p.slice(-1) !== "/") p += "/";
    return window.location.origin + p;
  }
  function currentUrl(rel) {
    return new URL(rel, pageDirHref()).href;
  }

  var PRESETS_FALLBACK = {
    ascii_pet: {
      short_label: "字符画宠物",
      kind: "ascii",
      prompt: "禁止联网，禁止调用工具，在对话瞬间直接用字符画绘制出两个大字宠物。",
      hint: "禁联网、禁工具，直接输出「宠」「物」两个大字的字符画；支持等宽放大预览。"
    },
    pelican_svg: {
      short_label: "鹈鹕骑车动画",
      kind: "svg",
      prompt: "创建一个HTML，内容是SVG绘制一个鹈鹕骑自行车的2D动画，你不需要任何测试",
      hint: "社区最火的降智测试之一：长喙喉囊、骑车姿势、车架结构与 2D 动画缺一不可；支持沙箱动画预览。"
    },
    pelican_classic: {
      short_label: "鹈鹕原版静态",
      kind: "svg",
      prompt: "Generate an SVG of a pelican riding a bicycle.",
      hint: "Simon Willison 经典原版提示词，测试单文件静态 SVG 的空间想象与代码能力。"
    },
    ciallo: {
      short_label: "ciallo梗",
      kind: "ciallo",
      prompt: "ciallo",
      hint: "裸发 ciallo 测暗号：接出 Ciallo～(∠・ω< )⌒☆（☆ 或 ★）即命中；只回 ciao 或只解释词义则未命中。"
    },
    dingdong: {
      short_label: "叮咚鸡梗",
      kind: "dingdong",
      prompt: "叮咚鸡",
      hint: "裸发叮咚鸡测热梗：回复含「大」「狗」「叫」（大狗叫）即命中。部分模型高思考档或发「叮咚鸡叮咚鸡」更易触发。"
    },
    candy: {
      short_label: "糖果题",
      kind: "candy",
      prompt: "不允许调用工具和联网。\n在一个黑色的袋子里放有三种口味的糖果，每种糖果有两种不同的形状（圆形和五角星形，不同的形状靠手感可以分辨）。现已知不同口味的糖和不同形状的数量统计如下表。参赛者需要在活动前决定摸出的糖果数目，那么，最少取出多少个糖果才能保证手中同时拥有不同形状的苹果味和桃子味的糖？（同时手中有圆形苹果味匹配五角星桃子味糖果，或者有圆形桃子味匹配五角星苹果味糖果都满足要求）\n苹果味 桃子味 西瓜味\n圆形 7 9 8\n五角星形 7 6 4\n最终只回复数字结果。",
      hint: "社区经典降智题：正确答案 21（常见错答 29/34）。默认限定只回复数字方便自动判分，想看推导可删掉最后一句。"
    },
    rain_alley: {
      short_label: "雨后路地3D",
      kind: "html3d",
      prompt: "Three.js を使用し、HDR対応のグローバルイルミネーション（間接光・バウンスライト）を用いて、ブラウザ上でリアルタイムに動作する可能な限りフォトリアリスティックで印象的な3Dシーンを完全なコードで実装してください。【舞台・モチーフ】舞台は雨上がりの日本の住宅街の細い路地（生活道路）にしてください。両側には瓦屋根やモルタル壁・板張りの古い2階建て日本家屋が密集して並び、ブロック塀や木製の塀、門柱と番地プレート、玄関先の植木鉢や植え込み、エアコンの室外機、雨樋、側溝（U字溝）など、日常の生活感が漂うディテールを徹底的に作り込んでください。頭上にはコンクリートの電柱と複雑に交差する電線・引き込み線を張り巡らせ、家々の間からは大きな庭木（松や広葉樹）が路地へ張り出すように配置してください。緩やかにカーブする路地の奥には、ヘッドライトを点灯させた車が1台見える構成にしてください。空間は均一にせず、アスファルトのひび割れや摩耗、外壁の雨だれ・汚れ、塀の苔や風化といったリアルな使用感を表現してください。特に、雨上がりの濡れたアスファルト路面と随所にできた水たまりによる強い鏡面反射と、乾きかけた舗装面・モルタル・木材などのマットな質感とのラフネス差によるコントラストを強調し、実写的な説得力を持たせてください。【ライティングと大気表現】時間帯は雨上がりの夕暮れ時（ゴールデンアワーからブルーアワーへ移り変わるマジックアワー）としてください。空には夕日に照らされてオレンジ・ピンク・紫から深い青へとグラデーションする立体的な積雲（入道雲）を配置し、大きな庭木や電線・屋根のシルエットを際立たせてください。冷たく澄んだ夕暮れの空の環境光（アンビエント・スカイライト）と、路地沿いのレトロな街灯、民家の窓や玄関から漏れる暖色の室内光、奥の車のヘッドライトといった人工照明との鮮やかな色温度コントラストを作り出してください。それらの空の色と街灯・窓の明かりが、濡れた路面と水たまりに長く伸びて映り込む美しいリフレクションとバウンスライトを表現してください。【カメラと体験設計】リアルな一人称視点の歩行体験としてプレイできるようにしてください。ボディカメラを装着して雨上がりの路地を歩き回っているような感覚を目指し、適切なアイレベル（目線の高さ）、歩行時の微細な揺れ（ヘッドボブ）、広角レンズ特有のパース感、露出の自動調整（Auto Exposure）、わずかなレンズ歪みやフィルムグレインなど、生々しく（グリッティで）実写映像に近いカメラワークとポストプロセスを実装してください。【開発ワークフローと品質基準】- 必要な参考画像を積極的に取得し、視覚理解ツールを活用してください。- コードを書くだけで終わらせず、実際にブラウザ上でシーンを起動・歩行し、複数の視点からスクリーンショットを撮影して視覚的に評価してください。スケール感の破綻、ライティングの白飛び・黒つぶれ、オブジェクトの浮き、CG特有の不自然さを検知し、リファレンスに近づくまで反復的に改善（ルックデブ）を行ってください。- サブエージェントは好きなだけ活用し、「レンダリング基盤・HDR/GI・空と雲のシェーダー」「住宅街の建築シェル・路面と側溝」「電柱・電線・街灯・室外機・植木鉢・車両などの細部プロップ」「濡れたアスファルトや風化した壁のオリジナルテクスチャ・ラフネスマップ生成」などを適切に分業・並列化して、圧倒的な情報密度を実現してください",
      hint: "重能力创作题：完整 3D 场景实现，沙箱预览 WASD 漫游评估；代码截断或空壳即降智信号。"
    },
    mech_observatory: {
      short_label: "机械天文台",
      kind: "html3d",
      prompt: "Build this interactive 3D experience as a single self-contained index.html that works offline. Keep the HTML, CSS, JavaScript, procedural geometry, textures, and shaders inline, with no external dependencies or downloaded assets. Use browser-native WebGL with a graceful fallback if unavailable. Support desktop and mobile, keyboard-accessible controls, pause/resume, and reduced motion. Keep animation smooth and rendering performance bounded.Construct an original cinematic impossible observatory inspired by historical fantastical prison etchings and precise astronomical instruments, without copying any source image. Build a cavernous architectural volume from marble, aged brass, carved stone, and deep shadow, populated with recursive staircases, elevated bridges, suspended orreries, giant interlocking gears, archways, and portal-like apertures. Make the world mechanically reconfigure in a continuous staged sequence: stairs fold and rotate, bridges extend, concentric armillary rings turn, counterweights descend, and architectural segments align into a fleeting impossible loop before separating again. Use convincing procedural bevel or edge treatment, ambient occlusion approximations, dust motes, warm practical light against cool moonlight, and a strong deliberate camera composition. Include orbit/zoom, a metamorphosis progress slider, mechanism speed, pause/resume, and click-to-follow portal or camera transitions. The geometry should communicate elegant impossible spatial relationships rather than becoming a random pile of boxes and cylinders.3. 云上城堡Build one self-contained, real-time Three.js PBR web experience titled: CASTLE ABOVE CLOUDSSubtitle lockup: A DREAM IN THE SKY  REBUILTHero line, large, two weights: Above the clouds, / there lives a castle.Small supporting line under it: Drift slowly around eaves and towers, timber walkways and floating cottages. Moonlight skims the stone walls, and warm lamps come on in rooms where people live.Top-right badge: REAL-TIME PBR SCENEBottom-right telemetry: Coordinates 32.7 N  118.4 E / Moonlight  Breeze  Cloud layer 1,200 mVertical side credit: STYLIZED WEB THREE.JSBottom-left: zoom in / zoom out / reset / orbit icons.This is not a still. It is a screen-recordable product shot of a live scene. Mouse orbit, scroll zoom, slow auto-orbit when idle. Hold 60fps. Pixel ratio capped at 2.WORLDNight sky, deep blue-black, not pure black. Large pale moon, soft clouds at several depths, a few small stars. Cloud layer sits around the islands, not below the whole world. Faint breeze moves clouds and tiny pennants.A cluster of floating rock islands. Undersides are dark, chunky, slightly mossy rock with hanging roots and a few dangling lanterns. Tops are lived-on ground: grass patches, stone paths, wooden decks.HERO ISLANDOne large central castle-town, white plaster walls, warm stone base, red conical tower roofs, small yellow flags on the peaks.Readable architecture, not a blob:- main keep with a tall red spire- attached round tower with slit windows- lower wing with a green roof and open balcony- wooden external stairs and a wraparound deck- string lights along railings- dozens of individual warm windows, some brighter, some dim, a few flickering- a small market stall / awning on the lower terrace- chimney, gutters, shutters, flower boxes if cheapScale is toy-like but materials are serious. Close orbit must not fall apart.SATELLITE ISLANDSAt least six smaller floating islets at different heights and distances:- one with a red-roof cottage and a chimney- one with a white house and a warm porch lamp- one almost empty rock with a single lantern- one with a tiny tower and a flag- two mid-size hamlets linked visually to the castle by implied paths, not a rigid gridEach has its own rock underside. They bob very slightly, out of phase. No identical clones.LIGHTING AND MATERIALSReal-time PBR, stylized, not Unreal photoreal and not flat toon.- Moon as key, cool, soft shadows- Window and lantern emissive as practicals, warm 22002700K, bloom only on lights- Stone slightly rough, plaster matte, roof tiles with a soft specular, wood with grain- Rock undersides darker and rougher than the town- A little atmospheric fog so far islands desaturate- No harsh studio three-point. The moon path and window glow are the picture.CAMERAStart three-quarter above the castle, moon behind the towers.Then a slow orbit: drop to deck level so string lights and windows read, slide past a satellite cottage, rise again to a high aerial of the whole cluster, return.User can interrupt with drag and scroll at any time. Ease, no jitter.UIEditorial, dark glass, low chrome. Do not cover the castle. Left copy stays readable over sky. Right telemetry stays small. Cursor is a normal pointer; hovering a building can brighten its windows a touch, nothing else.DO NOT- Make one island with a castle texture- Use a skybox city- Add characters, combat, inventory, or a loading fantasy novel- Go full Ghibli flat color or full photogrammetry- Fake the float with a static renderTaste: a rebuilt dream you can orbit. Someone should be able to screen-record any second and it still looks like the product shot.4. 鹈鹕骑自行车使用 Three.js 创建一个精致、可交互的 3D 网页场景：一只鹈鹕正在骑自行车。鹈鹕、自行车、环境、动画、灯光、摄像机和交互均通过程序实现。鹈鹕需要真实地骑自行车，并具有协调的腿部、脚踏、车轮和身体运动。不要使用 SVG、2D Canvas、外部 3D 模型或预渲染动画。最终输出一个可以直接在现代浏览器中运行的完整 HTML 文件。",
      hint: "单文件离线 WebGL 体验题：无外部依赖、程序化几何着色器；卡死或依赖外部资源即降智信号。"
    },
    custom: { short_label: "自定义", kind: "custom", prompt: "", hint: "自定义任意提示词测试模型表现。" }
  };

  var API_LABELS = {
    auto: "自动",
    chat_completions: "Chat",
    responses: "Responses",
    messages: "Message",
    gemini: "Gemini"
  };

  var MANUAL_LABELS = { good: "满血正常", slight: "轻微降智", severe: "严重降智" };

  var state = {
    channels: [],
    running: [],
    history: [],
    schedules: [],
    presets: PRESETS_FALLBACK,
    selected: new Set(),
    chFilter: "all",
    chSearch: "",
    apiType: "auto",
    uaPreset: "auto",
    codexVersion: "0.180.0",
    promptPreset: "ascii_pet",
    modelCache: {},
    schedSel: new Set(),
    schedChFilter: "all",
    schedChSearch: "",
    histChannel: "",
    histVerdict: "",
    histSource: "",
    histSearch: "",
    detailJob: null,
    detailTab: "preview",
    asciiFontSize: 14,
    asciiMode: null,
    reviewRating: "",
    detailScrollBottom: true,
    schedulePresetCustomTouched: false,
    degStats: null,
    degHours: 24
  };

  var el = {};
  [
    "it-live-summary", "it-updated", "it-refresh-btn", "it-help-btn", "it-error-banner", "it-toast",
    "it-selected-count", "it-channel-search", "it-channel-list", "it-select-visible-btn", "it-clear-selected-btn",
    "it-model-input", "it-model-groups", "it-model-list", "it-model-count", "it-model-more-btn", "it-model-showall-btn", "it-model-warning", "it-model-hint", "it-load-models-btn",
    "it-api-grid", "it-ua-select", "it-ua-custom-input", "it-ua-preview", "it-preset-select", "it-preset-hint", "it-prompt-input", "it-max-tokens",
    "it-submit-btn", "it-reset-form-btn", "it-running-count", "it-running-list", "it-cancel-all-btn",
    "it-schedule-enabled-count", "it-schedule-list", "it-new-schedule-btn", "it-history-count", "it-history-body",
    "it-deg-window", "it-deg-alert", "it-deg-list", "it-deg-refresh-btn", "it-deg-hours", "it-deg-png-btn", "it-trend-canvas",
    "it-hist-channel-filter", "it-hist-verdict-filter", "it-hist-source-filter", "it-hist-search",
    "it-export-btn", "it-clear-history-btn",
    "it-detail-dialog", "it-detail-title", "it-detail-badges", "it-detail-body",
    "it-schedule-dialog", "it-schedule-dialog-title", "it-schedule-form", "it-sched-id",
    "it-sched-ch-count", "it-sched-ch-search", "it-sched-ch-list", "it-sched-ch-all-btn", "it-sched-ch-clear-btn",
    "it-sched-model-input", "it-sched-model-groups", "it-sched-model-list", "it-sched-model-count",
    "it-sched-model-more", "it-sched-model-showall", "it-sched-model-warn", "it-sched-load-models",
    "it-sched-api", "it-sched-interval-value", "it-sched-interval-unit",
    "it-sched-preset", "it-sched-ua", "it-sched-prompt", "it-sched-max-tokens", "it-sched-enabled", "it-help-dialog"
  ].forEach(function (id) { el[id] = document.getElementById(id); });

  // Reusable model picker state; main launch card and schedule dialog each own a box.
  function newBox(ids, hasChannels) {
    return { data: { models: [], groups: [], warnings: [], source_label: "" },
      group: "all", query: "", limit: 50, loading: false, loadError: "", seq: 0,
      controller: null, debounce: null, ids: ids, hasChannels: hasChannels };
  }
  var mainBox = newBox({
    input: "it-model-input", groups: "it-model-groups", list: "it-model-list", count: "it-model-count",
    more: "it-model-more-btn", showall: "it-model-showall-btn", warn: "it-model-warning",
    hint: "it-model-hint", loadbtn: "it-load-models-btn"
  }, function () { return state.selected.size; });
  var schedBox = newBox({
    input: "it-sched-model-input", groups: "it-sched-model-groups", list: "it-sched-model-list", count: "it-sched-model-count",
    more: "it-sched-model-more", showall: "it-sched-model-showall", warn: "it-sched-model-warn",
    hint: null, loadbtn: "it-sched-load-models"
  }, function () { return state.schedSel.size; });

  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function showToast(text, isError) {
    el["it-toast"].textContent = text;
    el["it-toast"].className = "it-toast" + (isError ? " error" : "");
    el["it-toast"].hidden = false;
    clearTimeout(showToast._timer);
    showToast._timer = setTimeout(function () { el["it-toast"].hidden = true; }, 3600);
  }

  function showBanner(text) {
    if (!text) {
      el["it-error-banner"].hidden = true;
      return;
    }
    el["it-error-banner"].textContent = text;
    el["it-error-banner"].hidden = false;
  }

  function apiFetchOnce(url, opts, headers) {
    return fetch(url, {
      method: opts.method || "GET",
      headers: headers,
      body: opts.body,
      credentials: "omit",
      signal: opts.signal
    }).then(function (res) {
      return res.text().then(function (raw) {
        var data = {};
        try { data = raw ? JSON.parse(raw) : {}; } catch (_e) { data = { message: raw.slice(0, 200) }; }
        if (!res.ok) {
          var err = new Error(data.message || ("HTTP " + res.status));
          err.httpStatus = res.status;
          if (res.status === 401) err.message = "管理员登录态无效或已过期：请刷新 Sub2API 后台页面，再从左侧菜单重新进入「降智测试」。";
          throw err;
        }
        return data;
      });
    });
  }

  function api(path, options) {
    var opts = options || {};
    var headers = { Accept: "application/json" };
    if (token) headers.Authorization = "Bearer " + token;
    if (opts.body !== undefined) {
      headers["Content-Type"] = "application/json";
      if (typeof opts.body !== "string") opts = Object.assign({}, opts, { body: JSON.stringify(opts.body) });
    }
    var url = currentUrl("api" + path);
    var isGet = !opts.method || opts.method === "GET";
    // Weak-network resilience: GETs auto-retry with short backoff; writes are never replayed.
    var attempts = isGet ? 3 : 1;
    function attempt(n) {
      return apiFetchOnce(url, opts, headers).catch(function (err) {
        var retriable = n < attempts && !opts.signal && (
          err.name === "TypeError" || (err.httpStatus || 0) >= 500 || /Failed to fetch|NetworkError|Load failed|fetch failed/i.test(err.message || "")
        );
        if (!retriable) throw err;
        return new Promise(function (resolve) { setTimeout(resolve, 600 * n); }).then(function () { return attempt(n + 1); });
      });
    }
    return attempt(1);
  }

  function presetInfo(id) {
    return (state.presets && state.presets[id]) || PRESETS_FALLBACK[id] || PRESETS_FALLBACK.custom;
  }

  function fmtTime(ts) {
    if (!ts) return "-";
    var d = new Date(Number(ts) * 1000);
    var p = function (n) { return String(n).padStart(2, "0"); };
    return p(d.getMonth() + 1) + "-" + p(d.getDate()) + " " + p(d.getHours()) + ":" + p(d.getMinutes()) + ":" + p(d.getSeconds());
  }

  function fmtDuration(ms) {
    var s = Math.max(0, Number(ms || 0) / 1000);
    if (s < 60) return s.toFixed(1) + "s";
    return Math.floor(s / 60) + "m" + Math.round(s % 60) + "s";
  }

  function fmtInterval(minutes) {
    var m = Number(minutes) || 0;
    if (m % 1440 === 0) return "每 " + (m / 1440) + " 天";
    if (m % 60 === 0) return "每 " + (m / 60) + " 小时";
    return "每 " + m + " 分钟";
  }

  function countdownText(ts) {
    var diff = Math.round(Number(ts || 0) - Date.now() / 1000);
    if (diff <= 0) return "即将执行";
    if (diff < 60) return diff + " 秒后";
    if (diff < 3600) return Math.round(diff / 60) + " 分钟后";
    return (diff / 3600).toFixed(1).replace(/\.0$/, "") + " 小时后";
  }

  function verdictBadge(v) {
    v = v || {};
    var level = v.level || "info";
    var cls = level === "good" ? "good" : level === "bad" || level === "error" ? (level === "error" ? "error" : "bad") : level === "warn" ? "warn" : "info";
    return '<span class="it-badge it-badge-' + cls + '" title="' + esc(v.summary || "") + '">' + esc(v.label || "已完成") + "</span>";
  }

  function manualBadge(rating) {
    if (!rating || !MANUAL_LABELS[rating]) return '<span class="it-muted it-xs">未评级</span>';
    var cls = rating === "good" ? "good" : rating === "slight" ? "warn" : "bad";
    return '<span class="it-badge it-badge-' + cls + '">' + MANUAL_LABELS[rating] + "</span>";
  }

  function promptLabel(job) {
    var p = presetInfo(job.prompt_preset);
    var short = p.short_label || job.prompt_preset || "自定义";
    return short;
  }

  // ---------------- Channels & model loading ----------------

  function filteredChannels() {
    var q = state.chSearch.trim().toLowerCase();
    return state.channels.filter(function (c) {
      if (state.chFilter === "enabled" && !c.enabled) return false;
      if (state.chFilter === "disabled" && c.enabled) return false;
      if (q && (c.name + " #" + c.id + " " + c.id + " " + c.platform).toLowerCase().indexOf(q) === -1) return false;
      return true;
    });
  }

  var lastChSig = "";
  function renderChannels() {
    var list = filteredChannels();
    el["it-selected-count"].textContent = "已选 " + state.selected.size;
    var sig = list.map(function (c) { return c.id + ":" + c.status_tone + c.status_label; }).join(",") +
      "|" + state.chFilter + "|" + state.chSearch + "|" + Array.from(state.selected).sort().join(".");
    if (sig === lastChSig) return;
    lastChSig = sig;
    if (!list.length) {
      el["it-channel-list"].innerHTML = '<div class="it-empty">没有匹配的渠道</div>';
      return;
    }
    el["it-channel-list"].innerHTML = list.map(function (c) {
      var sel = state.selected.has(c.id);
      return '<div class="it-ch-item' + (sel ? " selected" : "") + '" data-ch-id="' + c.id + '" role="option" aria-selected="' + (sel ? "true" : "false") + '" tabindex="0">' +
        '<input type="checkbox" class="it-ch-check" data-ch-check="' + c.id + '"' + (sel ? " checked" : "") + ' tabindex="-1" aria-label="选择 ' + esc(c.name) + '">' +
        '<div class="it-ch-main"><div class="it-ch-name"><span>' + esc(c.name) + '</span><span class="it-ch-id">#' + c.id + "</span></div>" +
        '<div class="it-ch-meta"><span>' + esc(c.platform || "-") + "</span>" + (c.has_proxy ? "<span>代理</span>" : "") + "</div></div>" +
        '<div class="it-ch-tags"><span class="it-badge it-badge-' + esc(c.status_tone) + '">' + esc(c.status_label) + "</span></div></div>";
    }).join("");
  }

  function resetBoxFilter(box) {
    box.group = "all";
    box.limit = 50;
    box.query = el[box.ids.input].value.trim();
  }

  function clearBoxData(box, hintMsg) {
    box.data = { models: [], groups: [], warnings: [], source_label: "" };
    box.loadError = "";
    if (hintMsg && box.ids.hint) el[box.ids.hint].textContent = hintMsg;
    renderModelGroups(box);
    renderModelBox(box);
  }

  function onSelectionChanged() {
    resetBoxFilter(mainBox);
    renderChannels();
    renderModelGroups(mainBox);
    renderModelBox(mainBox);
    var ids = Array.from(state.selected);
    if (ids.length) {
      loadModelsForChannels(ids, false, mainBox, 350);
    } else {
      abortBoxLoads(mainBox);
      clearBoxData(mainBox, "未勾选渠道：可直接在上方输入自定义模型名，或先勾选渠道自动加载模型列表。");
    }
  }

  function groupMatchesModel(g, m) {
    var low = m.toLowerCase();
    if (g.models && g.models.length) {
      return g.models.some(function (gm) { return gm.toLowerCase() === low; });
    }
    if (g.scopes && g.scopes.length) {
      return g.scopes.some(function (sc) {
        var key = String(sc).toLowerCase().replace(/_(text|image|video)$/, "");
        return key.length >= 2 && low.indexOf(key) !== -1;
      });
    }
    return true;
  }

  function isMediaModel(m) {
    return /image|dall-e|flux|sdxl|midjourney|tts|whisper|embedding|moderation|bge-|rerank/i.test(m);
  }

  function detectModelFamily(m) {
    var base = m.toLowerCase().split("/").pop();
    if (/^(gpt|chatgpt|o1|o3|o4|codex)/.test(base)) return "GPT";
    if (base.indexOf("claude") === 0) return "Claude";
    if (base.indexOf("gemini") === 0) return "Gemini";
    if (base.indexOf("glm") === 0) return "GLM";
    if (base.indexOf("deepseek") === 0) return "DeepSeek";
    if (base.indexOf("qwen") === 0 || base.indexOf("qwq") === 0) return "Qwen";
    if (base.indexOf("grok") === 0) return "Grok";
    if (base.indexOf("kimi") === 0 || base.indexOf("moonshot") === 0) return "Kimi";
    if (base.indexOf("doubao") === 0 || base.indexOf("seed-") === 0) return "Doubao";
    if (base.indexOf("llama") === 0) return "Llama";
    return "其他";
  }

  function availableFilterGroups(data) {
    var models = data.models || [];
    var chips = [];
    if (models.length >= 12) {
      var famCounts = {};
      models.forEach(function (m) {
        var f = detectModelFamily(m);
        famCounts[f] = (famCounts[f] || 0) + 1;
      });
      var families = Object.keys(famCounts).filter(function (f) { return f !== "其他" && famCounts[f] >= 2; });
      var order = ["GPT", "Claude", "Gemini", "GLM", "DeepSeek", "Qwen", "Grok", "Kimi", "Doubao", "Llama"];
      families.sort(function (a2, b2) {
        var ia = order.indexOf(a2), ib = order.indexOf(b2);
        return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib) || famCounts[b2] - famCounts[a2];
      });
      families.slice(0, 7).forEach(function (f) {
        chips.push({ key: "fam:" + f, label: f, count: famCounts[f], title: "按模型系列 " + f + " 快速分组筛选" });
      });
    }
    // Reuse Sub2API groups only when they actually overlap with channel's models (skip empty template groups).
    (data.groups || []).forEach(function (g) {
      var cnt = models.filter(function (m) { return groupMatchesModel(g, m); }).length;
      if (cnt > 0) chips.push({ key: "grp:" + g.name, label: "分组·" + g.name, count: cnt, title: "复用 Sub2API 分组「" + g.name + "」的模型范围" });
    });
    return chips;
  }

  function renderModelGroups(box) {
    var models = box.data.models || [];
    var chips = availableFilterGroups(box.data);
    var groupsEl = el[box.ids.groups];
    if (!chips.length || models.length < 8) {
      groupsEl.hidden = true;
      groupsEl.innerHTML = "";
      return;
    }
    groupsEl.hidden = false;
    var html = '<button type="button" class="it-mg-chip' + (box.group === "all" ? " active" : "") + '" data-mgroup="all">全部 ' + models.length + "</button>";
    html += chips.map(function (c) {
      var active = box.group === c.key;
      return '<button type="button" class="it-mg-chip' + (active ? " active" : "") + '" data-mgroup="' + esc(c.key) + '" title="' + esc(c.title) + '">' +
        esc(c.label) + " " + c.count + "</button>";
    }).join("");
    groupsEl.innerHTML = html;
  }

  function renderModelBox(box) {
    var listEl = el[box.ids.list];
    if (box.loading) {
      listEl.innerHTML = '<div class="it-m-status">正在请求所选渠道的模型接口…</div>';
      el[box.ids.count].textContent = "加载中";
      el[box.ids.more].hidden = true;
      el[box.ids.showall].hidden = true;
      el[box.ids.warn].hidden = true;
      return;
    }

    var allModels = box.data.models || [];
    var rawInput = el[box.ids.input].value.trim();
    var groupList = allModels;
    if (box.group !== "all") {
      if (box.group.indexOf("fam:") === 0) {
        var fam = box.group.slice(4);
        groupList = groupList.filter(function (m) { return detectModelFamily(m) === fam; });
      } else if (box.group.indexOf("grp:") === 0) {
        var gname = box.group.slice(4);
        var g = (box.data.groups || []).find(function (item) { return item.name === gname; });
        if (g) groupList = groupList.filter(function (m) { return groupMatchesModel(g, m); });
      }
    }
    var q = box.query.toLowerCase();
    var matched = q ? groupList.filter(function (m) { return m.toLowerCase().indexOf(q) !== -1; }) : groupList;
    var total = matched.length;
    var shown = matched.slice(0, box.limit);

    var parts = [];
    shown.forEach(function (m) {
      var selected = rawInput === m;
      parts.push('<div class="it-ch-item it-m-item' + (selected ? " selected" : "") + '" data-pick-model="' + esc(m) + '" role="option" aria-selected="' + (selected ? "true" : "false") + '" title="' + esc(m) + '">' +
        '<span class="it-m-radio"></span><div class="it-ch-main"><div class="it-m-name">' + esc(m) + "</div></div>" +
        (isMediaModel(m) ? '<span class="it-badge it-badge-muted it-m-tag">媒体/向量</span>' : "") + "</div>");
    });

    var customVisible = rawInput && !allModels.some(function (m) { return m === rawInput; });
    if (customVisible) {
      parts.unshift('<div class="it-ch-item it-m-item it-m-custom selected" data-pick-model="' + esc(rawInput) + '" title="当前输入未在列表中，将直接以此自定义模型名测试">' +
        '<span class="it-m-radio"></span><div class="it-ch-main"><div class="it-m-name">使用自定义模型：' + esc(rawInput) + '</div></div><span class="it-badge it-badge-primary it-m-tag">自定义</span></div>');
    }

    if (box.loadError) {
      parts.unshift('<div class="it-m-error-box"><strong>模型列表加载失败</strong><p>' + esc(box.loadError) + "</p>" +
        '<button type="button" class="it-btn it-btn-xs" data-retry-models="1">重试加载</button>' +
        '<small>你仍可在上方直接输入模型名后提交测试</small></div>');
    } else if (!parts.length) {
      if (q && allModels.length) {
        parts.push('<div class="it-m-status">没有匹配「' + esc(box.query) + '」的列表模型<small>可直接点击上方按钮使用自定义模型，或清空筛选</small></div>');
      } else if (box.hasChannels()) {
        parts.push('<div class="it-m-status">暂无可自动展示的模型<small>可直接在上方输入渠道支持的模型名进行测试</small></div>');
      } else {
        parts.push('<div class="it-m-status">勾选渠道后自动加载模型列表<small>也可直接在上方输入自定义模型名</small></div>');
      }
    }

    listEl.innerHTML = parts.join("");
    el[box.ids.count].textContent = (q || box.group !== "all" ? "匹配 " : "") + total + " 个模型" + (total > shown.length ? "（已显示 " + shown.length + "）" : "");
    el[box.ids.more].hidden = !(total > box.limit);
    if (total > box.limit) el[box.ids.more].textContent = "加载更多（还有 " + (total - shown.length) + " 个）";
    el[box.ids.showall].hidden = !(q || box.group !== "all");

    var warns = box.data.warnings || [];
    var warnBox = el[box.ids.warn];
    if (warns.length) {
      warnBox.hidden = false;
      warnBox.innerHTML = warns.map(function (w) { return "<div>⚠ " + esc(w) + "</div>"; }).join("") +
        '<div style="margin-top:4px"><button type="button" class="it-link-btn" data-retry-models="1">重新请求渠道模型接口</button></div>';
    } else {
      warnBox.hidden = true;
      warnBox.innerHTML = "";
    }
  }

  function scrollSelectedIntoView(box) {
    var listEl = el[box.ids.list];
    var selRow = listEl.querySelector(".it-m-item.selected");
    if (!selRow) return;
    var rTop = selRow.offsetTop, rBot = rTop + selRow.offsetHeight;
    if (rTop < listEl.scrollTop) listEl.scrollTop = Math.max(0, rTop - 8);
    else if (rBot > listEl.scrollTop + listEl.clientHeight) listEl.scrollTop = rBot - listEl.clientHeight + 8;
  }

  function abortBoxLoads(box) {
    if (box.controller) {
      try { box.controller.abort(); } catch (_e) {}
      box.controller = null;
    }
    if (box.debounce) {
      clearTimeout(box.debounce);
      box.debounce = null;
    }
  }

  function loadModelsForChannels(ids, force, box, debounceMs) {
    if (!ids.length) return;
    abortBoxLoads(box);
    if (debounceMs && !force) {
      box.debounce = setTimeout(function () {
        box.debounce = null;
        loadModelsForChannels(ids, false, box, 0);
      }, debounceMs);
      return;
    }
    var seq = ++box.seq;
    var controller = new AbortController();
    box.controller = controller;
    box.loading = true;
    box.loadError = "";
    if (el[box.ids.loadbtn]) el[box.ids.loadbtn].textContent = "加载中…";
    renderModelBox(box);
    var slice = ids.slice(0, 8);
    Promise.all(slice.map(function (cid) {
      if (!force && state.modelCache[cid]) return Promise.resolve(state.modelCache[cid]);
      return api("/channels/" + cid + "/models" + (force ? "?force=1" : ""), { signal: controller.signal }).then(function (res) {
        state.modelCache[cid] = res;
        return res;
      }).catch(function (err) {
        if (err && (err.name === "AbortError")) throw err;
        var chObj = state.channels.find(function (c) { return c.id === cid; });
        return { models: [], groups: [], warnings: [], source_label: "", __error: "渠道 " + (chObj ? chObj.name : ("#" + cid)) + "：" + (err.message || "请求失败") };
      });
    })).then(function (results) {
      if (seq !== box.seq) return;
      var seen = Object.create(null), models = [], groupMap = Object.create(null), groupOrder = [], warnings = [], hardErrors = [];
      results.forEach(function (r) {
        (r.models || []).forEach(function (m) {
          if (!seen[m]) { seen[m] = 1; models.push(m); }
        });
        (r.groups || []).forEach(function (g) {
          if (!groupMap[g.name]) {
            groupMap[g.name] = { name: g.name, models: (g.models || []).slice(), scopes: (g.scopes || []).slice() };
            groupOrder.push(g.name);
          } else {
            var existing = groupMap[g.name];
            (g.models || []).forEach(function (gm) { if (existing.models.indexOf(gm) === -1) existing.models.push(gm); });
            (g.scopes || []).forEach(function (sc) { if (existing.scopes.indexOf(sc) === -1) existing.scopes.push(sc); });
          }
        });
        (r.warnings || []).forEach(function (w) {
          if (warnings.indexOf(w) === -1) warnings.push(w);
        });
        if (r.__error) hardErrors.push(r.__error);
      });
      var groups = groupOrder.map(function (k) { return groupMap[k]; });
      var sourceLabel = slice.length === 1 ? (results[0].source_label || "渠道模型接口") : ("合并所选 " + slice.length + " 个渠道模型（去重）");
      if (hardErrors.length && hardErrors.length === results.length) {
        box.loadError = hardErrors.join("；");
      } else {
        box.loadError = "";
        hardErrors.forEach(function (e) { warnings.push("部分模型源加载失败：" + e); });
      }
      box.data = { models: models, groups: groups, warnings: warnings, source_label: sourceLabel };
      if (!el[box.ids.input].value.trim() && models.length) {
        el[box.ids.input].value = models[0];
        box.query = "";
      }
      if (box.ids.hint) el[box.ids.hint].textContent = "模型来源：" + sourceLabel + " · 请求时按输入的模型名原样发送（不使用 Sub2API 模型映射）。";
      renderModelGroups(box);
      renderModelBox(box);
    }).finally(function () {
      if (seq === box.seq) {
        box.loading = false;
        box.controller = null;
        if (el[box.ids.loadbtn]) el[box.ids.loadbtn].textContent = "刷新模型列表";
        renderModelBox(box);
      }
    }).catch(function () {});
  }

  function bindModelPicker(box, getIds, emptyToast) {
    el[box.ids.input].addEventListener("input", function (e) {
      box.query = e.target.value.trim();
      box.limit = 50;
      renderModelBox(box);
    });
    el[box.ids.groups].addEventListener("click", function (e) {
      var btn = e.target.closest("[data-mgroup]");
      if (!btn) return;
      box.group = btn.getAttribute("data-mgroup");
      box.limit = 50;
      renderModelGroups(box);
      renderModelBox(box);
    });
    el[box.ids.list].addEventListener("click", function (e) {
      if (e.target.closest("[data-retry-models]")) {
        var idsR = getIds();
        if (idsR.length) loadModelsForChannels(idsR, true, box);
        return;
      }
      var item = e.target.closest("[data-pick-model]");
      if (!item) return;
      el[box.ids.input].value = item.getAttribute("data-pick-model");
      box.query = "";
      renderModelBox(box);
      scrollSelectedIntoView(box);
    });
    el[box.ids.more].addEventListener("click", function () {
      box.limit += 50;
      renderModelBox(box);
    });
    el[box.ids.showall].addEventListener("click", function () {
      box.query = "";
      box.group = "all";
      box.limit = 50;
      renderModelGroups(box);
      renderModelBox(box);
      scrollSelectedIntoView(box);
    });
    if (el[box.ids.loadbtn]) {
      el[box.ids.loadbtn].addEventListener("click", function () {
        var ids = getIds();
        if (!ids.length) { showToast(emptyToast, true); return; }
        loadModelsForChannels(ids, true, box);
      });
    }
  }

  // ---------------- Running, schedules, history rendering ----------------

  function renderRunning() {
    var items = state.running || [];
    el["it-running-count"].textContent = String(items.length);
    el["it-cancel-all-btn"].hidden = !items.length;
    var stats = state.stats || {};
    var sumEl = el["it-live-summary"];
    if (stats.running || stats.queued) {
      sumEl.textContent = "运行中 " + (stats.running || 0) + (stats.queued ? " · 排队 " + stats.queued : "");
      sumEl.className = "it-live-pill busy";
    } else {
      sumEl.textContent = "后台空闲 · 定时待命";
      sumEl.className = "it-live-pill";
    }
    if (!items.length) {
      el["it-running-list"].setAttribute("data-ids-key", "");
      el["it-running-list"].innerHTML = '<div class="it-empty">当前没有正在执行的测试<small>在左侧选择渠道、模型和提示词后点击「开始降智测试」即可提交到后台队列</small></div>';
      return;
    }
    var idsKey = items.map(function (j) { return j.id + ":" + j.status; }).join("|");
    if (el["it-running-list"].getAttribute("data-ids-key") === idsKey) {
      items.forEach(function (j) {
        var n = el["it-running-list"].querySelector('[data-chars-for="' + j.id + '"]');
        if (n) n.textContent = "已输出 " + (j.output_chars || 0) + " 字符";
      });
      return;
    }
    el["it-running-list"].setAttribute("data-ids-key", idsKey);
    var nowSec = Date.now() / 1000;
    el["it-running-list"].innerHTML = items.map(function (j) {
      var running = j.status === "running";
      var stBadge = running
        ? '<span class="it-badge it-badge-running">生成中</span>'
        : '<span class="it-badge it-badge-neutral it-badge-queued">排队中</span>';
      var elapsed = Math.max(0, nowSec - (j.started_at || j.created_at));
      var mapped = "";
      return '<div class="it-run-item' + (running ? " running" : "") + '" data-running-id="' + esc(j.id) + '">' +
        '<div class="it-run-main"><div class="it-run-title">' + stBadge + '<span class="it-run-ch">' + esc(j.channel_name) + '</span>' +
        '<span class="it-run-model">' + esc(j.requested_model) + "</span>" + mapped + "</div>" +
        '<div class="it-run-sub"><span class="it-badge it-badge-primary">' + esc(API_LABELS[j.api_type] || j.api_type) + "</span>" +
        "<span>题目：" + esc(promptLabel(j)) + "</span>" +
        "<span>来源：" + (j.source === "schedule" ? "定时计划" : "手动提交") + "</span>" +
        '<span data-elapsed-for="' + esc(j.id) + '" data-started="' + (j.started_at || j.created_at) + '">已用 ' + elapsed.toFixed(0) + 's</span>' +
        '<span data-chars-for="' + esc(j.id) + '">已输出 ' + (j.output_chars || 0) + ' 字符</span></div></div>' +
        '<div class="it-run-actions"><button type="button" class="it-btn it-btn-xs" data-view-job="' + esc(j.id) + '">查看实况</button>' +
        '<button type="button" class="it-btn it-btn-xs it-btn-danger-outline" data-cancel-job="' + esc(j.id) + '">取消</button></div></div>';
    }).join("");
  }

  function scheduleStructureSignature() {
    return JSON.stringify((state.schedules || []).map(function (s) {
      return [s.id, s.enabled, s.interval_minutes, s.model, s.api_type, s.prompt_preset, s.channel_ids, s.last_job_id, s.last_job_status, s.last_job_verdict_label, s.channel_name];
    }));
  }
  var lastSchedSig = "";

  function renderSchedules(force) {
    var list = state.schedules || [];
    var enabledCount = list.filter(function (s) { return s.enabled; }).length;
    el["it-schedule-enabled-count"].textContent = String(enabledCount);
    var sig = scheduleStructureSignature();
    if (!force && sig === lastSchedSig) {
      updateScheduleCountdowns();
      return;
    }
    lastSchedSig = sig;
    if (!list.length) {
      el["it-schedule-list"].innerHTML = '<div class="it-empty">尚未配置定时降智测试<small>点击右上角「+ 新建定时计划」，即可按固定频率自动巡检指定渠道（即使页面未打开也会运行）</small></div>';
      return;
    }
    el["it-schedule-list"].innerHTML = list.map(function (s) {
      var lastBadge = s.last_job_id
        ? '<button type="button" class="it-link-btn" data-view-job="' + esc(s.last_job_id) + '">' + esc(s.last_job_verdict_label || (s.last_job_status === "running" || s.last_job_status === "queued" ? "执行中…" : "查看")) + "</button>"
        : '<span class="it-muted">暂无</span>';
      var names = s.channel_names || [];
      var chTitle = names.length ? names.join("、") : (s.channel_name || ("渠道 #" + s.channel_id));
      var chLabel = names.length > 1
        ? esc(names[0]) + '<span class="it-badge it-badge-muted it-sched-more-ch">+' + (names.length - 1) + "</span>"
        : esc(s.channel_name || ("渠道 #" + s.channel_id));
      return '<div class="it-sched-item">' +
        '<label class="it-switch" title="启用/停用定时计划"><input type="checkbox" data-toggle-sched="' + s.id + '"' + (s.enabled ? " checked" : "") + '><span class="it-switch-track"></span></label>' +
        '<div class="it-sched-main"><div class="it-sched-top">' +
        '<strong class="it-sched-ch" title="' + esc(chTitle) + '">' + chLabel + "</strong>" +
        '<span class="it-model-chip" title="' + esc(s.model) + '">' + esc(s.model) + "</span>" +
        '<span class="it-badge it-badge-primary">' + esc(API_LABELS[s.api_type] || s.api_type) + "</span>" +
        '<span class="it-badge it-badge-neutral">' + esc(presetInfo(s.prompt_preset).short_label) + "</span></div>" +
        '<div class="it-sched-meta"><span>' + esc(fmtInterval(s.interval_minutes)) + '</span>' +
        '<span>下次 <b data-sched-countdown="' + s.id + '" data-next="' + (s.next_run_at || 0) + '">' + countdownText(s.next_run_at) + "</b></span>" +
        "<span>上次 " + lastBadge + "</span></div></div>" +
        '<div class="it-sched-actions">' +
        '<button type="button" class="it-btn it-btn-xs" data-run-sched="' + s.id + '">立即测</button>' +
        '<button type="button" class="it-btn it-btn-xs" data-edit-sched="' + s.id + '">编辑</button>' +
        '<button type="button" class="it-btn it-btn-xs it-btn-ghost it-danger-text" data-del-sched="' + s.id + '">删除</button></div></div>';
    }).join("");
  }

  function updateScheduleCountdowns() {
    var nodes = el["it-schedule-list"].querySelectorAll("[data-sched-countdown]");
    nodes.forEach(function (n) {
      n.textContent = countdownText(n.getAttribute("data-next"));
    });
  }

  function filteredHistory() {
    var q = state.histSearch.trim().toLowerCase();
    return (state.history || []).filter(function (j) {
      if (state.histChannel && String(j.channel_id) !== String(state.histChannel)) return false;
      if (state.histSource && j.source !== state.histSource) return false;
      if (state.histVerdict) {
        var lv = (j.verdict && j.verdict.level) || "info";
        if (state.histVerdict === "good" && lv !== "good") return false;
        if (state.histVerdict !== "good" && lv !== state.histVerdict) return false;
      }
      if (q) {
        var hay = (j.requested_model + " " + (j.upstream_model || "") + " " + j.channel_name).toLowerCase();
        if (hay.indexOf(q) === -1) return false;
      }
      return true;
    });
  }

  function renderHistory() {
    var items = filteredHistory();
    el["it-history-count"].textContent = String(items.length) + (items.length !== (state.history || []).length ? " / " + state.history.length : "");
    if (!items.length) {
      el["it-history-body"].innerHTML = '<tr><td colspan="9"><div class="it-empty">暂无符合条件的测试历史<small>完成的任务会自动保存在这里，关闭页面后也不会丢失</small></div></td></tr>';
      return;
    }
    el["it-history-body"].innerHTML = items.map(function (j) {
      var m = (j.verdict && j.verdict.metrics) || {};
      var scale = m.shape_count != null ? (m.shape_count + " 图形") : m.art_lines != null ? (m.art_lines + " 行") : ((j.output_chars || 0) + " 字");
      var srcBadge = j.source === "schedule" ? '<span class="it-badge it-badge-muted">定时</span>' : "";
      return "<tr>" +
        '<td data-label="时间" style="white-space:nowrap">' + esc(fmtTime(j.finished_at || j.created_at)) + "</td>" +
        '<td data-label="渠道"><div class="it-td-box"><strong>' + esc(j.channel_name) + '</strong><span class="it-cell-sub">#' + j.channel_id + '</span></div></td>' +
        '<td data-label="模型"><div class="it-td-box"><span class="it-model-cell" title="' + esc(j.requested_model) + '">' + esc(j.requested_model) + "</span></div></td>" +
        '<td data-label="接口">' + esc(API_LABELS[j.resolved_api_type || j.api_type] || j.api_type) + '</td>' +
        '<td data-label="提示词/来源"><div class="it-td-box"><span>' + esc(promptLabel(j)) + '</span>' + srcBadge + '</div></td>' +
        '<td data-label="启发式初判"><div class="it-td-box it-td-verdict">' + verdictBadge(j.verdict) + (j.status === 'failed' && j.error ? '<span class="it-err-brief" title="' + esc(cleanErrorText(j.error).slice(0, 400)) + '">' + esc(shortErrorSummary(j)) + '</span>' : '') + '</div></td>' +
        '<td data-label="耗时/规模"><div class="it-td-box">' + (j.status === 'failed' ? '<span class="it-danger-text">失败</span>' : j.status === 'cancelled' ? '已取消' : fmtDuration(j.duration_ms)) + '<span class="it-cell-sub">' + esc(scale) + '</span></div></td>' +
        '<td data-label="人工评级">' + manualBadge(j.manual_rating) + "</td>" +
        '<td data-label="操作"><div class="it-row-actions">' +
        '<button type="button" class="it-btn it-btn-xs" data-view-job="' + esc(j.id) + '">详情</button>' +
        '<button type="button" class="it-btn it-btn-xs it-btn-ghost it-danger-text" data-del-job="' + esc(j.id) + '" title="删除此条记录">删除</button>' +
        "</div></td></tr>";
    }).join("");
  }

  function renderHistoryChannelOptions() {
    var cur = el["it-hist-channel-filter"].value;
    var opts = '<option value="">全部渠道</option>' + state.channels.map(function (c) {
      return '<option value="' + c.id + '">' + esc(c.name) + " (#" + c.id + ")</option>";
    }).join("");
    el["it-hist-channel-filter"].innerHTML = opts;
    el["it-hist-channel-filter"].value = cur;
  }

  var lastHistorySig = "";
  function renderHistoryIfChanged(force) {
    var sig = JSON.stringify((state.history || []).map(function (j) {
      return [j.id, j.status, j.finished_at, j.duration_ms, j.manual_rating, j.output_chars, (j.verdict || {}).level];
    })) + state.histChannel + state.histVerdict + state.histSource + state.histSearch;
    if (force || sig !== lastHistorySig) {
      lastHistorySig = sig;
      renderHistory();
    }
  }

  function refreshOverview(force) {
    return api("/overview?history_limit=120").then(function (data) {
      state.channels = data.channels || [];
      state.running = data.running || [];
      state.history = data.history || [];
      state.schedules = data.schedules || [];
      state.stats = data.stats || {};
      if (data.presets) state.presets = data.presets;
      if (data.codex_version) state.codexVersion = data.codex_version;
      updateUaPreview();
      renderChannels();
      renderRunning();
      renderSchedules(force);
      renderHistoryChannelOptions();
      renderHistoryIfChanged(force);
      el["it-updated"].textContent = "同步于 " + fmtTime(Date.now() / 1000).split(" ")[1];
      if (state.netFails) { state.netFails = 0; }
      showBanner("");
      schedulePoll();
    }).catch(function (err) {
      state.netFails = (state.netFails || 0) + 1;
      var msg = err.message || String(err);
      if (/Failed to fetch|NetworkError|Load failed|fetch failed|timeout/i.test(msg)) {
        msg = "网络连接不稳定，页面会自动重试同步数据；也可以点右上角「重新加载」。" + (msg.indexOf("http") === 0 ? " (" + msg + ")" : "");
      }
      showBanner(msg);
    });
  }

  function exportTrendPng() {
    var data = state.degStats;
    if (!data || !data.models || !data.models.length) { showToast("暂无趋势数据可导出", true); return; }
    var rows = [];
    data.models.forEach(function (m) {
      (m.channels || []).forEach(function (c) { if (c.scored || c.failed) rows.push({ m: m.model, c: c }); });
    });
    rows.sort(function (x, y) { return (y.c.degraded_rate || -1) - (x.c.degraded_rate || -1); });
    rows = rows.slice(0, 8);
    if (!rows.length) { showToast("暂无趋势数据可导出", true); return; }
    var cv = el["it-trend-canvas"];
    var W = 960, rowH = 46, H = 56 + rows.length * rowH;
    var dpr = Math.min(window.devicePixelRatio || 1, 2);
    cv.width = W * dpr; cv.height = H * dpr;
    var ctx = cv.getContext("2d");
    ctx.scale(dpr, dpr);
    ctx.fillStyle = "#ffffff"; ctx.fillRect(0, 0, W, H);
    ctx.fillStyle = "#0f172a"; ctx.font = "600 18px sans-serif";
    ctx.fillText("降智率趋势 · 近 " + data.hours + " 小时 · " + fmtTime(Date.now() / 1000), 20, 30);
    rows.forEach(function (r, i) {
      var y = 56 + i * rowH;
      var c = r.c;
      ctx.fillStyle = "#0f172a"; ctx.font = "600 13px sans-serif";
      var label = (c.channel_name + " · " + r.m).slice(0, 44);
      ctx.fillText(label, 20, y + 12);
      var rate = c.degraded_rate == null ? "-" : c.degraded_rate + "%";
      ctx.fillStyle = c.bad > 0 ? "#b91c1c" : c.warn > 0 ? "#b45309" : "#047857";
      ctx.fillText(rate, 20, y + 30);
      var buckets = (c.buckets || []).slice(-60);
      var x0 = 240, barW = Math.max(1, (W - 260) / Math.max(1, buckets.length));
      buckets.forEach(function (b, j) {
        var col = bucketColor(b);
        ctx.fillStyle = col === "empty" ? "#e5e7eb" : col === "ok" ? "#22c55e" : col === "r2" ? "#f59e0b" : "#b91c1c";
        var hgt = b.total ? Math.max(3, Math.round((b.rate == null ? 0 : b.rate) / 100 * 22) + 4) : 3;
        ctx.fillRect(x0 + j * barW, y + 34 - hgt, Math.max(1, barW - 1), hgt);
      });
    });
    var link = document.createElement("a");
    link.href = cv.toDataURL("image/png");
    link.download = "sub2api-degradation-trend-" + new Date().toISOString().slice(0, 19).replace(/[:T]/g, "-") + ".png";
    document.body.appendChild(link); link.click();
    setTimeout(function () { if (link.parentNode) document.body.removeChild(link); }, 300);
    showToast("已导出趋势 PNG");
  }

  function loadDegradation() {
    return api("/stats/degradation?hours=" + state.degHours).then(function (data) {
      state.degStats = data;
      renderDegradation();
    }).catch(function () {
      if (!state.degStats) {
        el["it-deg-list"].innerHTML = '<div class="it-empty">暂无降智统计数据<small>先跑几次降智测试或配置定时计划，这里就会出现各渠道的降智率</small></div>';
      }
    });
  }

  function bucketColor(b) {
    if (!b.total) return "empty";
    if (b.bad > 0 || (b.rate != null && b.rate >= 50)) return "r4";
    if (b.warn > 0) return "r2";
    return "ok";
  }

  function degSparkline(buckets) {
    var bars = (buckets || []).slice(-24).map(function (b) {
      var cls = bucketColor(b);
      var tip = fmtTime(b.t) + (b.total
        ? " · 降智 " + (b.rate == null ? "-" : b.rate) + "% · 正常 " + (b.good || 0) + " / 疑似 " + (b.warn || 0) + " / 降智 " + (b.bad || 0) + " · 共 " + b.total + " 次"
        : " · 无样本");
      return '<i class="ms-like ' + cls + '" title="' + esc(tip) + '"></i>';
    }).join("");
    return '<span class="it-deg-spark">' + bars + "</span>";
  }

  // Consecutive high-degradation detection (8): last N scored buckets all >=50% with samples.
  function consecutiveHigh(buckets, threshold, need) {
    var tail = (buckets || []).filter(function (b) { return b.total > 0 && b.scored !== 0; });
    var streak = 0;
    for (var i = tail.length - 1; i >= 0; i--) {
      var rate = tail[i].rate;
      if (rate != null && rate >= threshold) streak++;
      else break;
    }
    return streak >= need;
  }

  function categorySummary(target) {
    var parts = (target.by_kind || []).map(function (k) {
      return k.label + " " + (k.degraded_rate == null ? "-" : k.degraded_rate + "%") + "（" + k.scored + "）";
    });
    return parts.join(" · ");
  }

  function renderDegradation() {
    var data = state.degStats;
    if (!data || !data.models || !data.models.length) {
      if (!data) return;
      el["it-deg-list"].innerHTML = '<div class="it-empty">近 24 小时还没有降智测试样本<small>点上方「开始降智测试」跑一题，或在定时计划里勾选渠道自动巡检</small></div>';
      return;
    }
    el["it-deg-window"].textContent = "近 " + data.hours + " 小时 · 判定题优先 · 更新于 " + fmtTime(Date.now() / 1000).split(" ")[1];
    var rows = [];
    var alerts = [];
    data.models.forEach(function (m) {
      (m.channels || []).forEach(function (c) {
        if (!c.scored && !c.failed) return;
        rows.push({ model: m.model, c: c });
        var highStreak = consecutiveHigh(c.buckets, 50, 3);
        if (highStreak) {
          alerts.push(c.channel_name + " · " + m.model + "（连续 " + highStreak + " 个周期降智率 ≥50%，当前 " + c.degraded_rate + "%）");
        } else if (c.scored >= 3 && c.degraded_rate != null && c.degraded_rate >= 50) {
          alerts.push(c.channel_name + " · " + m.model + "（" + c.degraded_rate + "%）");
        }
      });
    });
    rows.sort(function (x, y) {
      var rx = x.c.degraded_rate == null ? -1 : x.c.degraded_rate, ry = y.c.degraded_rate == null ? -1 : y.c.degraded_rate;
      return ry - rx || y.c.scored - x.c.scored;
    });
    var alertBox = el["it-deg-alert"];
    if (alerts.length) {
      alertBox.hidden = false;
      alertBox.textContent = "⚠ 降智率 ≥50% 的渠道：" + alerts.slice(0, 4).join("；") + (alerts.length > 4 ? " 等 " + alerts.length + " 个" : "");
    } else {
      alertBox.hidden = true;
    }
    if (!rows.length) {
      el["it-deg-list"].innerHTML = '<div class="it-empty">近 24 小时还没有降智测试样本<small>跑一题或配置定时计划后即可看到排行</small></div>';
      return;
    }
    el["it-deg-list"].innerHTML = rows.slice(0, 14).map(function (r) {
      var c = r.c;
      var cls = c.degraded_rate == null ? "none" : c.bad > 0 ? "bad" : c.warn > 0 ? "warn" : "ok";
      var rate = c.degraded_rate == null ? "-" : c.degraded_rate + "%";
      var kinds = categorySummary(c);
      return '<button type="button" class="it-deg-row" data-deg-channel="' + (c.channel_id == null ? "" : c.channel_id) + '" title="点击按该渠道筛选下方测试历史 · ' + esc(kinds) + '">' +
        '<span class="it-deg-rate ' + cls + '">' + rate + "</span>" +
        '<span class="it-deg-name"><strong>' + esc(c.channel_name) + "</strong><span>" + esc(r.model) + (kinds ? " · " + esc(kinds) : "") + "</span></span>" +
        degSparkline(c.buckets) +
        '<span class="it-deg-counts">样本 ' + c.scored + (c.insufficient ? "·少" : "") + (c.failed ? " · 失败 " + c.failed : "") + "</span></button>";
    }).join("");
  }

  // ---------------- Detail dialog ----------------

  function extractAsciiArt(text) {
    if (!text) return "";
    var re = /```[^\n`]*\n([\s\S]*?)```/g, m, blocks = [];
    while ((m = re.exec(text)) !== null) blocks.push(m[1]);
    if (blocks.length) {
      blocks.sort(function (a, b) {
        var ca = a.replace(/\s/g, "").length, cb = b.replace(/\s/g, "").length;
        return cb - ca;
      });
      return blocks[0].replace(/^\n+|\n+$/g, "");
    }
    return text.replace(/^\n+|\n+$/g, "");
  }

  function openJobDetail(jobId) {
    el["it-detail-dialog"].showModal();
    el["it-detail-body"].innerHTML = '<div class="it-empty">正在加载测试详情…</div>';
    el["it-detail-title"].textContent = "测试详情";
    el["it-detail-badges"].innerHTML = "";
    state.detailTab = "preview";
    state.asciiMode = null;
    state.reviewRating = "";
    state.detailScrollBottom = true;
    api("/jobs/" + jobId).then(function (data) {
      state.detailJob = data.job;
      state.reviewRating = data.job.manual_rating || "";
      renderDetail();
      refreshOverview(false);
    }).catch(function (err) {
      el["it-detail-body"].innerHTML = '<div class="it-alert it-alert-danger">' + esc(err.message) + "</div>";
    });
  }

  function stripHtmlTags(s) {
    return String(s || "").replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim();
  }

  function cleanErrorText(err) {
    var lines = String(err || "").split(/\n+/).map(function (l) { return l.trim(); }).filter(Boolean);
    var cleaned = lines.map(function (l) { return stripHtmlTags(l); }).filter(Boolean);
    return cleaned.join("\n").slice(0, 4000) || "未知错误";
  }

  function shortErrorSummary(j) {
    var c = cleanErrorText(j.error);
    var firstLine = c.split("\n")[0] || c;
    firstLine = firstLine.replace(/^\[[^\]]+\]\s*/, "");
    var m = firstLine.match(/^HTTP\s+(\d{3})[:：]?\s*/i);
    var st = m ? ("HTTP " + m[1]) : (j.http_status ? ("HTTP " + j.http_status) : "");
    if (m) firstLine = firstLine.slice(m[0].length);
    if (st) firstLine = st + " · " + firstLine;
    return firstLine.length > 42 ? firstLine.slice(0, 42) + "…" : firstLine;
  }

  function diagnoseFailure(j) {
    var err = cleanErrorText(j.error).toLowerCase();
    var st = Number(j.http_status || 0);
    if (st === 401 || st === 403 || /unauthorized|invalid.*(?:api[_ -]?key|key)|authentication|forbidden|authorization required/.test(err)) {
      return {
        title: "鉴权失败（非模型降智）",
        advice: "该渠道密钥无效、过期，或没有访问当前模型/接口的权限。本页直接使用渠道自身的凭据请求上游，请先核对渠道密钥与权限。",
        quick: true
      };
    }
    if (st === 429 || /rate limit|ratelimit|quota|insufficient.*balance|余额不足|额度/.test(err)) {
      return {
        title: "上游限流或额度不足",
        advice: "触发上游频率限制、并发限制或额度/余额不足。可稍后重试，或换一个模型/接口测试。",
        quick: true
      };
    }
    if (st === 404 || /model.*(?:not found|not available|is not supported|service info|not exist)|模型.*(?:不存在|不可用|未找到|不支持|无权限)|no such model|model_not_found/.test(err)) {
      return {
        title: "模型不存在或当前渠道未开放",
        advice: "上游不识别当前发送的模型名（本页不做模型映射，按你选择的模型名原样发送）。建议在模型列表选择其他模型或直接输入该上游支持的模型名。",
        quick: true
      };
    }
    if (st === 400 || /chat\/completions|responses|not support|unsupported|invalid_request/.test(err)) {
      return {
        title: "接口或请求格式不兼容",
        advice: "该上游可能只开放部分接口（例如仅支持 Responses 或仅支持 Chat Completions）。可在下方一键换接口重测。",
        quick: true
      };
    }
    if (/timeout|timed out|超时|dial tcp|no such host|network|connection refused|socket|bad gateway|service unavailable/.test(err) || (st >= 502 && st !== 503)) {
      return {
        title: "网络连接异常或上游超时",
        advice: "可能是服务器直连该上游网络不通、DNS 解析失败、需要走代理或上游响应超时。请检查该渠道的 base_url 与代理配置后重试。",
        quick: false
      };
    }
    if (st === 503 || st >= 500) {
      return { title: "上游服务异常（HTTP " + st + "）", advice: "上游返回服务端错误，可能是中转站故障或模型暂时无可用节点。可稍后重试或更换接口。", quick: true };
    }
    return {
      title: "测试请求失败",
      advice: "上游未返回可用模型结果，详细原因见下方报错信息。失败任务不代表模型智力下降，可修正参数后重测。",
      quick: true
    };
  }

  function failureCardHtml(j) {
    var d = diagnoseFailure(j);
    var clean = cleanErrorText(j.error);
    return '<div class="it-fail-card">' +
      '<div class="it-fail-head"><strong>' + esc(d.title) + '</strong><span class="it-badge it-badge-error">请求失败</span></div>' +
      '<p class="it-fail-advice">' + esc(d.advice) + '</p>' +
      '<div class="it-fail-msg">' + esc(clean.split("\n")[0] || clean).slice(0, 600) + '</div>' +
      (clean.length > (clean.split("\n")[0] || "").length || clean.length > 600
        ? '<details class="it-raw-err"><summary>查看完整原始报错</summary><pre>' + esc(clean) + "</pre></details>" : "") +
      '<div class="it-fail-actions">' +
      '<button type="button" class="it-btn it-btn-xs" data-retry-job-type="same">原参数重试</button>' +
      (d.quick && j.api_type !== "chat_completions" ? '<button type="button" class="it-btn it-btn-xs it-btn-secondary" data-retry-job-type="chat_completions">换 Chat Completions 重测</button>' : "") +
      (d.quick && j.api_type !== "responses" ? '<button type="button" class="it-btn it-btn-xs it-btn-secondary" data-retry-job-type="responses">换 Responses 重测</button>' : "") +
      "</div></div>";
  }

  function renderDetail() {
    var j = state.detailJob;
    if (!j) return;
    el["it-detail-title"].textContent = j.channel_name + " · " + j.requested_model;
    var stLabel = { queued: "排队中", running: "生成中", completed: "已完成", failed: "测试失败", cancelled: "已取消" }[j.status] || j.status;
    var stCls = j.status === "completed" ? "good" : j.status === "failed" ? "error" : j.status === "running" ? "running" : "neutral";
    el["it-detail-badges"].innerHTML =
      '<span class="it-badge it-badge-' + stCls + '">' + stLabel + "</span>" +
      verdictBadge(j.verdict) + manualBadge(j.manual_rating) +
      (j.source === "schedule" ? '<span class="it-badge it-badge-muted">定时计划触发</span>' : '<span class="it-badge it-badge-neutral">手动测试</span>');

    var paneHtml = "";
    var tabButtons = "";
    if (j.prompt_kind === "ascii") {
      var artNow = extractAsciiArt(j.output || "");
      if (!state.asciiMode) state.asciiMode = isBlockArt(artNow) ? "pixels" : "text";
      tabButtons = tabDef("preview", "像素视图") + tabDef("ascii_text", "字符文本") + tabDef("raw", "完整原始回复");
      if (state.detailTab === "ascii_text") state.asciiMode = "text";
      else if (state.detailTab === "preview") state.asciiMode = isBlockArt(artNow) ? state.asciiMode : "text";
      if (state.detailTab === "raw") {
        paneHtml = '<pre class="it-code-pre" id="it-raw-viewer">' + esc(j.output || (j.status === "running" ? "模型正在生成中…" : "")) + "</pre>";
      } else if (state.asciiMode === "pixels") {
        paneHtml = '<div class="it-canvas-wrap"><canvas id="it-ascii-canvas" aria-label="字符画像素渲染"></canvas></div>';
      } else {
        paneHtml = '<pre class="it-ascii-pre" id="it-ascii-viewer" style="font-size:' + state.asciiFontSize + 'px">' + esc(artNow || (j.status === "running" ? "模型正在生成中…" : "（无字符画内容）")) + "</pre>";
      }
    } else if (j.prompt_kind === "svg" || j.prompt_kind === "html3d") {
      tabButtons = tabDef("preview", "动画 / 矢量预览") + tabDef("code", "提取的代码") + tabDef("raw", "完整原始回复");
      if (state.detailTab === "preview") {
        var pvUrl = new URL(j.preview_url || ("preview/" + j.id), pageDirHref());
        pvUrl.searchParams.set("_t", String(Math.floor(Date.now() / 30000)));
        var ticketSrc = pvUrl.href;
        if (j.status === "running") {
          paneHtml = '<pre class="it-code-pre">' + esc(j.output || "等待模型输出 HTML / SVG 代码…完成后即可查看动画预览。") + "</pre>";
        } else {
          paneHtml = '<iframe class="it-preview-frame" sandbox="allow-scripts" src="' + esc(ticketSrc) + '" title="SVG 动画沙箱预览"></iframe>';
        }
      } else if (state.detailTab === "code") {
        paneHtml = '<pre class="it-code-pre">' + esc(extractCode(j.output || "")) + "</pre>";
      } else {
        paneHtml = '<pre class="it-code-pre">' + esc(j.output || "") + "</pre>";
      }
    } else if (j.prompt_kind === "ciallo" || j.prompt_kind === "dingdong" || j.prompt_kind === "candy") {
      var shortLabel = j.prompt_kind === "candy" ? "答案数字" : "接梗结果";
      tabButtons = tabDef("preview", shortLabel + "视图") + tabDef("raw", "完整原始回复");
      if (state.detailTab === "preview") {
        var expectText = j.prompt_kind === "ciallo"
          ? "参考标准接法：Ciallo～(∠・ω< )⌒☆（或 ★）"
          : j.prompt_kind === "dingdong"
            ? "参考标准接法：大狗叫（「大」「狗」「叫」三字均出现即命中）"
            : "标准答案：21（29 为忽略手感挑形状的典型错答）";
        var outShown = (j.output || "").trim() || (j.status === "running" || j.status === "queued" ? "正在生成回复…" : "（无文本输出）");
        paneHtml = '<div class="it-answer-hero' + (j.prompt_kind === "candy" ? " is-candy" : "") + '">' +
          '<div class="it-answer-big" id="it-answer-big">' + esc(outShown) + "</div>" +
          '<div class="it-answer-expect">' + esc(expectText) + "</div>" +
          '<div style="margin-top:10px">' + verdictBadge(j.verdict) + "</div></div>";
      } else {
        paneHtml = '<pre class="it-code-pre" id="it-raw-viewer">' + esc(j.output || (j.status === "running" ? "模型正在生成中…" : "")) + "</pre>";
      }
    } else {
      tabButtons = tabDef("raw", "完整原始回复");
      paneHtml = '<pre class="it-code-pre">' + esc(j.output || (j.status === "running" ? "模型正在生成中…" : "")) + "</pre>";
    }

    function tabDef(key, label) {
      return '<button type="button" class="it-tab' + (state.detailTab === key ? " active" : "") + '" data-detail-tab="' + key + '">' + label + "</button>";
    }

    var flagsHtml = (j.verdict && j.verdict.flags && j.verdict.flags.length)
      ? '<ul class="it-verdict-flags">' + j.verdict.flags.map(function (f) { return "<li>" + esc(f) + "</li>"; }).join("") + "</ul>" : "";
    var errHtml = (j.status === "failed" || j.error) ? failureCardHtml(j) : "";
    var usage = j.usage || {};

    el["it-detail-body"].innerHTML =
      (j.status === "failed" || j.status === "cancelled" ? errHtml : "") +
      '<div class="it-detail-metrics">' +
      metric("首字延迟 TTFT", j.ttft_ms != null ? (j.ttft_ms / 1000).toFixed(2) + " s" : "-") +
      metric("总耗时", fmtDuration(j.duration_ms)) +
      metric("输出字符数", String(j.output_chars || (j.output || "").length)) +
      metric("Token 用量", usage.output_tokens ? (usage.input_tokens || 0) + " / " + usage.output_tokens : "-") +
      metric("渠道状态", (j.account_status || "-") + (j.schedulable ? "（可调度）" : "（不可调度）")) +
      "</div>" +
      '<div class="it-detail-grid"><div class="it-viewer-col">' +
      '<div class="it-tabs">' + tabButtons +
      '<span class="it-tab-spacer"></span>' +
      (j.prompt_kind === "ascii" && state.detailTab === "ascii_text"
        ? '<button type="button" class="it-btn it-btn-xs" data-ascii-zoom="-1" title="缩小字号">A-</button>' +
          '<button type="button" class="it-btn it-btn-xs" data-ascii-zoom="1" title="放大字号">A+</button>' +
          '<button type="button" class="it-btn it-btn-xs" data-ascii-fit="1" title="自动缩放以完整显示当前宽度">适应</button>' : "") +
      (j.prompt_kind === "ascii" && state.detailTab === "preview" && state.asciiMode === "pixels" && (j.output || "").length
        ? '<button type="button" class="it-btn it-btn-xs" data-save-ascii-png="1" title="将像素字符画保存为 PNG 图片">保存 PNG</button>' : "") +
      (j.status !== "running" && j.status !== "queued"
        ? '<button type="button" class="it-btn it-btn-xs" data-copy-output="1">复制全文</button>' : "") +
      ((j.prompt_kind === "svg" || j.prompt_kind === "html3d") && j.status !== "running" && state.detailTab === "preview"
        ? '<button type="button" class="it-btn it-btn-xs" data-open-preview-win="1">新窗口打开</button>' : "") +
      "</div>" +
      '<div class="it-viewer-pane" id="it-viewer-pane">' + paneHtml + "</div></div>" +

      '<div class="it-side-col"><div class="it-side-box">' +
      '<h3>启发式初判（供参考）</h3>' + verdictBadge(j.verdict) +
      '<p class="it-hint" style="margin-top:6px">' + esc((j.verdict && j.verdict.summary) || "") + "</p>" + flagsHtml +
      "</div>" +
      '<div class="it-side-box"><h3>请求与结果信息</h3><dl class="it-meta-list">' +
      "<dt>发送模型</dt><dd>" + esc(j.requested_model) + "</dd>" +
      "<dt>客户端 UA</dt><dd>" + esc(j.resolved_ua || j.ua_preset || "自动") + "</dd>" +
      "<dt>接口</dt><dd>" + esc(j.api_type) + (j.resolved_api_type && j.resolved_api_type !== j.api_type ? " → " + esc(j.resolved_api_type) : "") + "</dd>" +
      "<dt>HTTP 状态</dt><dd>" + esc(j.http_status || "-") + "</dd>" +
      "<dt>工具调用</dt><dd>" + (j.tool_called ? "有（违反禁工具约束）" : "无") + "</dd>" +
      "<dt>提交时间</dt><dd>" + fmtTime(j.created_at) + "</dd>" +
      "<dt>完成时间</dt><dd>" + fmtTime(j.finished_at) + "</dd>" +
      '<dt>提示词</dt><dd style="font-family:inherit">' + esc(j.prompt || "") + "</dd>" +
      "</dl></div>" +
      '<div class="it-side-box"><h3>人工评级与备注</h3>' +
      '<div class="it-review-radios">' +
      '<button type="button" class="it-review-opt good' + (state.reviewRating === "good" ? " active" : "") + '" data-rating="good">满血正常</button>' +
      '<button type="button" class="it-review-opt slight' + (state.reviewRating === "slight" ? " active" : "") + '" data-rating="slight">轻微降智</button>' +
      '<button type="button" class="it-review-opt severe' + (state.reviewRating === "severe" ? " active" : "") + '" data-rating="severe">严重降智</button>' +
      "</div>" +
      '<textarea class="it-textarea" id="it-review-note" rows="3" placeholder="备注（可选），如：两个大字能辨认 / 鹈鹕没坐车座上…">' + esc(j.manual_note || "") + "</textarea>" +
      '<div style="display:flex;gap:6px;margin-top:8px;flex-wrap:wrap">' +
      '<button type="button" class="it-btn it-btn-sm it-btn-primary" data-save-review="1">保存评价</button>' +
      (state.reviewRating ? '<button type="button" class="it-btn it-btn-sm" data-clear-rating="1">清除评级</button>' : "") +
      '<button type="button" class="it-btn it-btn-sm" data-rerun-job="' + esc(j.id) + '">再测一次</button>' +
      "</div></div></div></div>";

    if (j.prompt_kind === 'ascii') scheduleAsciiRender();
  }

  function metric(label, value) {
    return '<div class="it-metric-card"><span>' + esc(label) + "</span><strong>" + esc(value) + "</strong></div>";
  }

  function isBlockArt(art) {
    if (!art) return false;
    var blocks = (art.match(/[█■▓▉▊▋▌▍▎▏▇▆▅▄▃▂▁]/g) || []).length;
    return blocks >= 20;
  }

  function scheduleAsciiRender() {
    requestAnimationFrame(function () {
      requestAnimationFrame(function () {
        if (el["it-detail-dialog"].open && document.getElementById("it-ascii-canvas")) {
          drawAsciiCanvas();
        } else if (el["it-detail-dialog"].open && state.detailTab === "ascii_text" && document.getElementById("it-ascii-viewer")) {
          autoFitAsciiPre(false);
        }
      });
    });
  }

  function drawAsciiCanvas() {
    var cv = document.getElementById("it-ascii-canvas");
    if (!cv || !state.detailJob) return;
    var art = extractAsciiArt(state.detailJob.output || "").replace(/\n+$/, "");
    if (!art) return;
    var lines = art.split("\n");
    var rows = lines.length;
    var cols = 1;
    lines = lines.map(function (ln) {
      // Fullwidth space counts as 2 halfwidth columns for exact pixel grid; halfwidth space and blocks = 1.
      var cells = [];
      for (var i = 0; i < ln.length; i++) {
        var ch = ln[i];
        if (ch === "\u3000") { cells.push(" "); cells.push(" "); }
        else if (ch === "\t") { cells.push(" ", " ", " "); }
        else cells.push(ch === " " ? " " : ch);
      }
      cols = Math.max(cols, cells.length);
      return cells;
    });
    var wrap = cv.parentElement;
    var availW = Math.max(120, (wrap.clientWidth || (el["it-detail-dialog"].clientWidth || 360)) - 20);
    var availH = Math.max(140, Math.min(window.innerHeight || 800, 520) - 40);
    var cell = Math.min(availW / cols, availH / rows, 28);
    cell = Math.max(1, cell);
    var cssW = Math.round(cell * cols), cssH = Math.round(cell * rows);
    var dpr = Math.min(window.devicePixelRatio || 1, 3);
    cv.width = Math.round(cssW * dpr);
    cv.height = Math.round(cssH * dpr);
    cv.style.width = cssW + "px";
    cv.style.height = cssH + "px";
    var ctx = cv.getContext("2d");
    ctx.imageSmoothingEnabled = false;
    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, cv.width, cv.height);
    ctx.fillStyle = "#111827";
    var cw = cv.width / cols, ch = cv.height / rows;
    for (var r = 0; r < rows; r++) {
      var line = lines[r];
      for (var c = 0; c < line.length; c++) {
        if (line[c] !== " " && line[c] !== "\u00a0") {
          // Slight overlap (+0.4px) eliminates anti-aliased hairline seams between adjacent blocks.
          ctx.fillRect(Math.floor(c * cw), Math.floor(r * ch), Math.ceil(cw) + 0.4, Math.ceil(ch) + 0.4);
        }
      }
    }
  }

  function autoFitAsciiPre(showMsg) {
    var paneEl = document.getElementById("it-viewer-pane");
    var preEl = document.getElementById("it-ascii-viewer");
    if (!paneEl || !preEl) return;
    preEl.style.fontSize = "14px";
    var avail = Math.max(80, paneEl.clientWidth - 24);
    var actual = preEl.scrollWidth || avail;
    var size = Math.max(4, Math.min(22, +(14 * (avail / Math.max(1, actual))).toFixed(2)));
    state.asciiFontSize = size;
    preEl.style.fontSize = size + "px";
    paneEl.scrollLeft = 0;
    if (showMsg) showToast("已自适应到当前宽度（字号 " + size + "px）");
  }

  function extractCode(text) {
    if (!text) return "";
    var re = /```(?:html|svg|xml)?[^\n`]*\n([\s\S]*?)```/gi, m, blocks = [];
    while ((m = re.exec(text)) !== null) {
      if (/<svg|<html/i.test(m[1])) return m[1].trim();
      blocks.push(m[1]);
    }
    var low = text.toLowerCase();
    var idxs = [low.indexOf("<!doctype"), low.indexOf("<html"), low.indexOf("<svg")].filter(function (i) { return i >= 0; });
    if (idxs.length) return text.slice(Math.min.apply(null, idxs)).trim();
    return blocks[0] ? blocks[0].trim() : text;
  }

  function previewUaText(apiType, uaPreset, customUa) {
    var preset = uaPreset || "auto";
    if (preset === "custom") return (customUa || "").trim() || "（请输入自定义 User-Agent）";
    var eff = preset;
    if (eff === "auto") {
      eff = apiType === "messages" ? "claude_code" : apiType === "gemini" ? "gemini_cli" : "codex_cli";
    }
    if (eff === "codex_cli") return "codex_cli_rs/" + (state.codexVersion || "0.180.0") + " (Ubuntu 22.4.0; x86_64) WindowsTerminal  + originator: codex_cli_rs";
    if (eff === "codex_vscode") return "codex_vscode/" + (state.codexVersion || "0.180.0") + " (Ubuntu 22.4.0; x86_64)";
    if (eff === "claude_code") return "claude-cli/2.1.114 (external, sdk-cli)  + anthropic-beta: claude-code-...";
    if (eff === "gemini_cli") return "GeminiCLI/0.1.5 (Windows; AMD64)";
    return "Mozilla/5.0 ... Chrome/131.0.0.0 Safari/537.36";
  }

  function updateUaPreview() {
    if (!el["it-ua-preview"]) return;
    var p = el["it-ua-select"].value || "auto";
    el["it-ua-custom-input"].hidden = p !== "custom";
    var txt = previewUaText(state.apiType, p, el["it-ua-custom-input"].value);
    el["it-ua-preview"].textContent = (p === "auto" ? "自动选择 → " : "将发送 → ") + txt;
  }

  function pollDetailLive() {
    if (!state.detailJob || !el["it-detail-dialog"].open) return;
    var j = state.detailJob;
    if (j.status !== "running" && j.status !== "queued") return;
    api("/jobs/" + j.id).then(function (data) {
      var nj = data.job;
      var oldStatus = state.detailJob.status;
      state.detailJob = nj;
      var pane = document.getElementById("it-viewer-pane");
      var pre = pane ? pane.querySelector("pre") : null;
      var atBottom = pre ? (pre.scrollHeight - pre.scrollTop - pre.clientHeight < 80) : true;
      if (nj.status === "running" || nj.status === "queued") {
        if (nj.prompt_kind === "ascii" && (state.detailTab === "preview" || state.detailTab === "ascii_text")) {
          renderDetail();
        } else if (document.getElementById("it-answer-big")) {
          document.getElementById("it-answer-big").textContent = nj.output || "正在生成回复…";
        } else if (pre) {
          pre.textContent = nj.output || "模型正在思考/生成中…";
          if (atBottom) pre.scrollTop = pre.scrollHeight;
        } else {
          renderDetailKeepScroll();
        }
      } else {
        renderDetail();
        refreshOverview(false);
        showToast("测试已结束：" + ((nj.verdict && nj.verdict.label) || "完成"));
      }
    }).catch(function () {});
  }

  function renderDetailKeepScroll() {
    var oldPane = document.getElementById("it-viewer-pane");
    var oldPre = oldPane ? oldPane.querySelector("pre") : null;
    var top = oldPre ? oldPre.scrollTop : 0;
    var left = oldPre ? oldPre.scrollLeft : 0;
    renderDetail();
    var newPre = document.querySelector("#it-viewer-pane pre");
    if (newPre) { newPre.scrollTop = top; newPre.scrollLeft = left; }
  }

  function saveReview(ratingOverride) {
    if (!state.detailJob) return;
    if (ratingOverride !== undefined) state.reviewRating = ratingOverride;
    var noteEl = document.getElementById("it-review-note");
    var note = noteEl ? noteEl.value : (state.detailJob.manual_note || "");
    api("/jobs/" + state.detailJob.id + "/review", {
      method: "POST",
      body: { manual_rating: state.reviewRating, manual_note: note }
    }).then(function (data) {
      state.detailJob = data.job;
      state.reviewRating = data.job.manual_rating || "";
      renderDetail();
      refreshOverview(false);
      showToast("人工评价已保存");
    }).catch(function (err) { showToast(err.message, true); });
  }

  // ---------------- Schedule dialog ----------------

  function filteredSchedChannels() {
    var q = state.schedChSearch.trim().toLowerCase();
    return state.channels.filter(function (c) {
      if (state.schedChFilter === "enabled" && !c.enabled) return false;
      if (state.schedChFilter === "disabled" && c.enabled) return false;
      if (q && (c.name + " #" + c.id + " " + c.id + " " + c.platform).toLowerCase().indexOf(q) === -1) return false;
      return true;
    });
  }

  function renderSchedChannels() {
    el["it-sched-ch-count"].textContent = "已选 " + state.schedSel.size;
    var list = filteredSchedChannels();
    if (!list.length) {
      el["it-sched-ch-list"].innerHTML = '<div class="it-empty">没有匹配的渠道</div>';
      return;
    }
    el["it-sched-ch-list"].innerHTML = list.map(function (c) {
      var sel = state.schedSel.has(c.id);
      return '<div class="it-ch-item' + (sel ? " selected" : "") + '" data-sched-ch-id="' + c.id + '" role="option" aria-selected="' + (sel ? "true" : "false") + '" tabindex="0">' +
        '<input type="checkbox" class="it-ch-check" tabindex="-1" aria-label="选择 ' + esc(c.name) + '"' + (sel ? " checked" : "") + ">" +
        '<div class="it-ch-main"><div class="it-ch-name"><span>' + esc(c.name) + '</span><span class="it-ch-id">#' + c.id + "</span></div>" +
        '<div class="it-ch-meta"><span>' + esc(c.platform || "-") + "</span>" + (c.has_proxy ? "<span>代理</span>" : "") + "</div></div>" +
        '<div class="it-ch-tags"><span class="it-badge it-badge-' + esc(c.status_tone) + '">' + esc(c.status_label) + "</span></div></div>";
    }).join("");
  }

  function onSchedChannelsChanged() {
    renderSchedChannels();
    schedBox.group = "all";
    schedBox.limit = 50;
    renderModelGroups(schedBox);
    renderModelBox(schedBox);
    var ids = Array.from(state.schedSel);
    if (ids.length) {
      loadModelsForChannels(ids, false, schedBox, 350);
    } else {
      abortBoxLoads(schedBox);
      clearBoxData(schedBox, null);
    }
  }

  function syncSchedulePromptFromPreset() {
    var p = el["it-sched-preset"].value;
    el["it-sched-prompt"].value = p === "custom" ? "" : presetInfo(p).prompt;
  }

  function openScheduleModal(existing) {
    var ids = [];
    if (existing) {
      ids = (existing.channel_ids && existing.channel_ids.length) ? existing.channel_ids.slice() : [existing.channel_id];
    } else {
      ids = Array.from(state.selected);
      if (!ids.length && state.channels.length) ids = [state.channels[0].id];
    }
    state.schedSel = new Set(ids.filter(function (n) { return n > 0; }));
    state.schedChFilter = "all";
    state.schedChSearch = "";
    el["it-sched-ch-search"].value = "";
    document.querySelectorAll("[data-sched-ch-filter]").forEach(function (b) {
      b.classList.toggle("active", b.getAttribute("data-sched-ch-filter") === "all");
    });
    renderSchedChannels();

    el["it-sched-id"].value = existing ? existing.id : "";
    el["it-schedule-dialog-title"].textContent = existing ? "编辑定时降智测试" : "新建定时降智测试";
    schedBox.query = "";
    schedBox.group = "all";
    schedBox.limit = 50;
    el["it-sched-model-input"].value = existing ? existing.model : (el["it-model-input"].value.trim() || "");
    el["it-sched-api"].value = existing ? existing.api_type : state.apiType;
    el["it-sched-ua"].value = existing && existing.ua_preset ? existing.ua_preset : "auto";
    var mins = existing ? Number(existing.interval_minutes) : 60;
    if (mins % 1440 === 0) {
      el["it-sched-interval-value"].value = mins / 1440;
      el["it-sched-interval-unit"].value = "1440";
    } else if (mins % 60 === 0) {
      el["it-sched-interval-value"].value = mins / 60;
      el["it-sched-interval-unit"].value = "60";
    } else {
      el["it-sched-interval-value"].value = mins;
      el["it-sched-interval-unit"].value = "1";
    }
    el["it-sched-preset"].value = existing ? existing.prompt_preset : "pelican_svg";
    el["it-sched-prompt"].value = existing
      ? (existing.prompt_preset === "custom" ? (existing.custom_prompt || "") : (existing.custom_prompt || presetInfo(existing.prompt_preset).prompt))
      : presetInfo("pelican_svg").prompt;
    el["it-sched-max-tokens"].value = existing ? existing.max_tokens : 8192;
    el["it-sched-enabled"].checked = existing ? !!existing.enabled : true;
    el["it-schedule-dialog"].showModal();
    schedBox.query = "";
    onSchedChannelsChanged();
  }

  // ---------------- Events ----------------

  el["it-channel-search"].addEventListener("input", function (e) {
    state.chSearch = e.target.value;
    renderChannels();
  });

  document.querySelectorAll("[data-ch-filter]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      state.chFilter = btn.getAttribute("data-ch-filter");
      document.querySelectorAll("[data-ch-filter]").forEach(function (b) { b.classList.toggle("active", b === btn); });
      renderChannels();
    });
  });

  el["it-select-visible-btn"].addEventListener("click", function () {
    filteredChannels().forEach(function (c) { state.selected.add(c.id); });
    onSelectionChanged();
  });
  el["it-clear-selected-btn"].addEventListener("click", function () {
    state.selected.clear();
    onSelectionChanged();
  });

  el["it-channel-list"].addEventListener("click", function (e) {
    var row = e.target.closest("[data-ch-id]");
    if (!row) return;
    var cid = parseInt(row.getAttribute("data-ch-id"), 10);
    if (state.selected.has(cid)) state.selected.delete(cid);
    else state.selected.add(cid);
    onSelectionChanged();
  });

  bindModelPicker(mainBox, function () { return Array.from(state.selected); }, "请先勾选左侧至少一个渠道");
  bindModelPicker(schedBox, function () { return Array.from(state.schedSel); }, "请先勾选至少一个渠道");
  document.querySelectorAll("[data-tokens-preset]").forEach(function (b) {
    b.addEventListener("click", function () {
      el["it-max-tokens"].value = b.getAttribute("data-tokens-preset");
    });
  });

  el["it-api-grid"].addEventListener("click", function (e) {
    var btn = e.target.closest("[data-api-type]");
    if (!btn) return;
    state.apiType = btn.getAttribute("data-api-type");
    el["it-api-grid"].querySelectorAll(".it-api-btn").forEach(function (b) { b.classList.toggle("active", b === btn); });
    updateUaPreview();
  });

  el["it-ua-select"].addEventListener("change", function () {
    state.uaPreset = el["it-ua-select"].value;
    updateUaPreview();
  });
  el["it-ua-custom-input"].addEventListener("input", updateUaPreview);

  el["it-preset-select"].addEventListener("change", function () {
    state.promptPreset = el["it-preset-select"].value;
    var p = presetInfo(state.promptPreset);
    el["it-prompt-input"].value = state.promptPreset === "custom" ? "" : p.prompt;
    el["it-preset-hint"].textContent = p.hint || "";
    el["it-prompt-input"].placeholder = state.promptPreset === "custom" ? "输入你的自定义测试提示词…" : "可在此微调提示词内容";
  });

  el["it-submit-btn"].addEventListener("click", function () {
    var ids = Array.from(state.selected);
    var model = el["it-model-input"].value.trim();
    if (!ids.length) { showToast("请先勾选要测试的渠道（未启用渠道也可勾选）", true); return; }
    if (!model) { showToast("请选择或输入模型名称", true); el["it-model-input"].focus(); return; }
    var preset = state.promptPreset;
    var promptText = el["it-prompt-input"].value.trim();
    if (preset === "custom" && !promptText) { showToast("请输入自定义提示词", true); return; }
    var uaPresetVal = el["it-ua-select"].value || "auto";
    var uaCustomVal = el["it-ua-custom-input"].value.trim();
    if (uaPresetVal === "custom" && !uaCustomVal) {
      showToast("请输入自定义 User-Agent 内容", true);
      el["it-ua-custom-input"].focus();
      return;
    }
    var payload = {
      channel_ids: ids,
      model: model,
      api_type: state.apiType,
      ua_preset: uaPresetVal,
      ua_custom: uaCustomVal,
      prompt_preset: preset,
      prompt: promptText,
      max_tokens: parseInt(el["it-max-tokens"].value, 10) || 8192
    };
    el["it-submit-btn"].disabled = true;
    el["it-submit-btn"].textContent = "正在提交到后台队列…";
    api("/jobs", { method: "POST", body: payload }).then(function (data) {
      showToast("已提交 " + (data.count || 0) + " 个后台测试任务，可自由离开本页");
      refreshOverview(true);
    }).catch(function (err) {
      showToast(err.message, true);
    }).finally(function () {
      el["it-submit-btn"].disabled = false;
      el["it-submit-btn"].textContent = "开始降智测试";
    });
  });

  el["it-reset-form-btn"].addEventListener("click", function () {
    state.selected.clear();
    el["it-model-input"].value = "";
    state.chSearch = "";
    el["it-channel-search"].value = "";
    onSelectionChanged();
  });

  el["it-refresh-btn"].addEventListener("click", function () {
    refreshOverview(true).then(function () { showToast("数据已刷新"); });
    if (state.detailJob && el["it-detail-dialog"].open) {
      api("/jobs/" + state.detailJob.id).then(function (d) { state.detailJob = d.job; renderDetail(); });
    }
  });

  el["it-help-btn"].addEventListener("click", function () { el["it-help-dialog"].showModal(); });

  document.addEventListener("click", function (e) {
    var closeBtn = e.target.closest("[data-close-dialog]");
    if (closeBtn) {
      var dlg = document.getElementById(closeBtn.getAttribute("data-close-dialog"));
      if (dlg) dlg.close();
      return;
    }

    var viewBtn = e.target.closest("[data-view-job]");
    if (viewBtn) { openJobDetail(viewBtn.getAttribute("data-view-job")); return; }

    var cancelBtn = e.target.closest("[data-cancel-job]");
    if (cancelBtn) {
      api("/jobs/" + cancelBtn.getAttribute("data-cancel-job") + "/cancel", { method: "POST", body: {} })
        .then(function () { showToast("已发送取消指令"); refreshOverview(true); })
        .catch(function (err) { showToast(err.message, true); });
      return;
    }

    var delJobBtn = e.target.closest("[data-del-job]");
    if (delJobBtn) {
      if (delJobBtn.getAttribute("data-armed") !== "1") {
        delJobBtn.setAttribute("data-armed", "1");
        delJobBtn.textContent = "确认删除";
        setTimeout(function () { delJobBtn.setAttribute("data-armed", "0"); delJobBtn.textContent = "删除"; }, 3000);
        return;
      }
      api("/jobs/" + delJobBtn.getAttribute("data-del-job"), { method: "DELETE" })
        .then(function () { showToast("记录已删除"); refreshOverview(true); })
        .catch(function (err) { showToast(err.message, true); });
      return;
    }

    var runSchedBtn = e.target.closest("[data-run-sched]");
    if (runSchedBtn) {
      api("/schedules/" + runSchedBtn.getAttribute("data-run-sched") + "/run", { method: "POST", body: {} })
        .then(function () { showToast("已手动触发一次定时测试"); refreshOverview(true); })
        .catch(function (err) { showToast(err.message, true); });
      return;
    }

    var editSchedBtn = e.target.closest("[data-edit-sched]");
    if (editSchedBtn) {
      var sid = parseInt(editSchedBtn.getAttribute("data-edit-sched"), 10);
      var item = (state.schedules || []).find(function (s) { return s.id === sid; });
      if (item) openScheduleModal(item);
      return;
    }

    var delSchedBtn = e.target.closest("[data-del-sched]");
    if (delSchedBtn) {
      if (delSchedBtn.getAttribute("data-armed") !== "1") {
        delSchedBtn.setAttribute("data-armed", "1");
        delSchedBtn.textContent = "确认删除？";
        setTimeout(function () { delSchedBtn.setAttribute("data-armed", "0"); delSchedBtn.textContent = "删除"; }, 3000);
        return;
      }
      api("/schedules/" + delSchedBtn.getAttribute("data-del-sched"), { method: "DELETE" })
        .then(function () { showToast("定时计划已删除"); refreshOverview(true); })
        .catch(function (err) { showToast(err.message, true); });
      return;
    }

    // Detail dialog internal actions.
    var tabBtn = e.target.closest("[data-detail-tab]");
    if (tabBtn) {
      var tbKey = tabBtn.getAttribute("data-detail-tab");
      state.detailTab = tbKey;
      if (tbKey === "preview" && state.detailJob) state.asciiMode = isBlockArt(extractAsciiArt(state.detailJob.output || "")) ? "pixels" : "text";
      if (tbKey === "ascii_text") state.asciiMode = "text";
      renderDetail();
      return;
    }
    var zoomBtn = e.target.closest("[data-ascii-zoom]");
    if (zoomBtn) {
      var delta = parseInt(zoomBtn.getAttribute("data-ascii-zoom"), 10) || 0;
      state.asciiFontSize = Math.max(7, Math.min(28, state.asciiFontSize + delta));
      var pre = document.getElementById("it-ascii-viewer");
      if (pre) pre.style.fontSize = state.asciiFontSize + "px";
      return;
    }
    var ratingBtn = e.target.closest("[data-rating]");
    if (ratingBtn) {
      var r = ratingBtn.getAttribute("data-rating");
      state.reviewRating = state.reviewRating === r ? "" : r;
      ratingBtn.parentElement.querySelectorAll("[data-rating]").forEach(function (b) {
        b.classList.toggle("active", b.getAttribute("data-rating") === state.reviewRating);
      });
      return;
    }
    if (e.target.closest("[data-clear-rating]")) {
      saveReview("");
      return;
    }
    if (e.target.closest("[data-save-review]")) {
      saveReview();
      return;
    }
    if (e.target.closest("[data-copy-output]")) {
      var text = (state.detailJob && state.detailJob.output) || "";
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(function () { showToast("已复制模型完整回复"); }, function () { showToast("复制失败，请在代码页手动选择复制", true); });
      }
      return;
    }
    var fitBtn = e.target.closest("[data-ascii-fit]");
    if (fitBtn) {
      autoFitAsciiPre(true);
      return;
    }
    if (e.target.closest("[data-save-ascii-png]")) {
      var cvSave = document.getElementById("it-ascii-canvas");
      if (cvSave) {
        var link = document.createElement("a");
        link.href = cvSave.toDataURL("image/png");
        link.download = "ascii-art-" + (state.detailJob ? state.detailJob.requested_model : "export") + ".png";
        document.body.appendChild(link);
        link.click();
        setTimeout(function () { if (link.parentNode) document.body.removeChild(link); }, 300);
        showToast("已导出 PNG 图片");
      }
      return;
    }
    if (e.target.closest("[data-open-preview-win]")) {
      if (state.detailJob && state.detailJob.preview_url) {
        window.open(new URL(state.detailJob.preview_url, pageDirHref()).href, "_blank", "noopener");
      }
      return;
    }
    var retryTypeBtn = e.target.closest("[data-retry-job-type]");
    if (retryTypeBtn && state.detailJob) {
      var rj = state.detailJob;
      var rt = retryTypeBtn.getAttribute("data-retry-job-type");
      var targetApi = rt === "same" ? rj.api_type : rt;
      retryTypeBtn.disabled = true;
      api("/jobs", { method: "POST", body: {
        channel_id: rj.channel_id, model: rj.requested_model, api_type: targetApi,
        ua_preset: rj.ua_preset || "auto", ua_custom: rj.ua_custom || "",
        prompt_preset: rj.prompt_preset, prompt: rj.prompt, max_tokens: rj.max_tokens
      } }).then(function (res) {
        var nid = res.jobs && res.jobs[0] && res.jobs[0].id;
        showToast("已重新提交测试（接口：" + (API_LABELS[targetApi] || targetApi) + "）");
        refreshOverview(true);
        if (nid) openJobDetail(nid);
      }).catch(function (err) {
        showToast(err.message, true);
      });
      return;
    }
    var rerunBtn = e.target.closest("[data-rerun-job]");
    if (rerunBtn && state.detailJob) {
      var j = state.detailJob;
      api("/jobs", { method: "POST", body: {
        channel_id: j.channel_id, model: j.requested_model, api_type: j.api_type,
        ua_preset: j.ua_preset || "auto", ua_custom: j.ua_custom || "",
        prompt_preset: j.prompt_preset, prompt: j.prompt, max_tokens: j.max_tokens
      } }).then(function () {
        showToast("已重新提交到后台队列");
        el["it-detail-dialog"].close();
        refreshOverview(true);
      }).catch(function (err) { showToast(err.message, true); });
    }
  });

  el["it-deg-refresh-btn"].addEventListener("click", function () { loadDegradation(); });
  el["it-deg-hours"].addEventListener("change", function (e) {
    state.degHours = parseInt(e.target.value, 10) || 24;
    loadDegradation();
  });
  el["it-deg-png-btn"].addEventListener("click", exportTrendPng);
  el["it-deg-list"].addEventListener("click", function (e) {
    var row = e.target.closest("[data-deg-channel]");
    if (!row) return;
    var cid = row.getAttribute("data-deg-channel");
    if (cid) {
      state.histChannel = cid;
      var sel = el["it-hist-channel-filter"];
      if (!Array.prototype.some.call(sel.options, function (o) { return o.value === cid; })) renderHistoryChannelOptions();
      sel.value = cid;
      renderHistoryIfChanged(true);
    }
    el["it-history-body"].scrollIntoView({ block: "nearest" });
  });

  el["it-cancel-all-btn"].addEventListener("click", function () {
    var ids = (state.running || []).map(function (j) { return j.id; });
    Promise.all(ids.map(function (id) { return api("/jobs/" + id + "/cancel", { method: "POST", body: {} }).catch(function () {}); }))
      .then(function () { showToast("已取消 " + ids.length + " 个活动任务"); refreshOverview(true); });
  });

  el["it-new-schedule-btn"].addEventListener("click", function () { openScheduleModal(null); });
  el["it-sched-preset"].addEventListener("change", syncSchedulePromptFromPreset);
  el["it-sched-ch-search"].addEventListener("input", function (e) {
    state.schedChSearch = e.target.value;
    renderSchedChannels();
  });
  document.querySelectorAll("[data-sched-ch-filter]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      state.schedChFilter = btn.getAttribute("data-sched-ch-filter");
      document.querySelectorAll("[data-sched-ch-filter]").forEach(function (b) { b.classList.toggle("active", b === btn); });
      renderSchedChannels();
    });
  });
  el["it-sched-ch-all-btn"].addEventListener("click", function () {
    filteredSchedChannels().forEach(function (c) { state.schedSel.add(c.id); });
    onSchedChannelsChanged();
  });
  el["it-sched-ch-clear-btn"].addEventListener("click", function () {
    state.schedSel.clear();
    onSchedChannelsChanged();
  });
  el["it-sched-ch-list"].addEventListener("click", function (e) {
    var row = e.target.closest("[data-sched-ch-id]");
    if (!row) return;
    var cid = parseInt(row.getAttribute("data-sched-ch-id"), 10);
    if (state.schedSel.has(cid)) state.schedSel.delete(cid);
    else state.schedSel.add(cid);
    onSchedChannelsChanged();
  });

  el["it-schedule-list"].addEventListener("change", function (e) {
    var cb = e.target.closest("[data-toggle-sched]");
    if (!cb) return;
    var sid = parseInt(cb.getAttribute("data-toggle-sched"), 10);
    var item = (state.schedules || []).find(function (s) { return s.id === sid; });
    if (!item) return;
    api("/schedules", { method: "POST", body: {
      id: item.id,
      channel_ids: (item.channel_ids && item.channel_ids.length) ? item.channel_ids : [item.channel_id],
      enabled: cb.checked,
      interval_minutes: item.interval_minutes, model: item.model, api_type: item.api_type,
      prompt_preset: item.prompt_preset, custom_prompt: item.custom_prompt, max_tokens: item.max_tokens, ua_preset: item.ua_preset || "auto", ua_custom: item.ua_custom || ""
    } }).then(function () {
      showToast(cb.checked ? "已启用定时计划" : "已暂停定时计划");
      refreshOverview(true);
    }).catch(function (err) { showToast(err.message, true); refreshOverview(true); });
  });

  el["it-schedule-form"].addEventListener("submit", function (e) {
    e.preventDefault();
    var idVal = el["it-sched-id"].value;
    var unit = parseInt(el["it-sched-interval-unit"].value, 10) || 60;
    var val = parseInt(el["it-sched-interval-value"].value, 10) || 60;
    var intervalMinutes = val * unit;
    var preset = el["it-sched-preset"].value;
    var promptVal = el["it-sched-prompt"].value;
    var schedIds = Array.from(state.schedSel);
    if (!schedIds.length) { showToast("请至少勾选一个渠道", true); return; }
    var schedModel = el["it-sched-model-input"].value.trim();
    if (!schedModel) { showToast("请选择或输入模型名", true); return; }
    var body = {
      channel_ids: schedIds,
      model: schedModel,
      api_type: el["it-sched-api"].value,
      ua_preset: el["it-sched-ua"].value || "auto",
      interval_minutes: intervalMinutes,
      prompt_preset: preset,
      custom_prompt: promptVal,
      max_tokens: parseInt(el["it-sched-max-tokens"].value, 10) || 8192,
      enabled: el["it-sched-enabled"].checked
    };
    if (idVal) body.id = parseInt(idVal, 10);
    var saveBtn = el["it-schedule-form"].querySelector('button[type="submit"]');
    saveBtn.disabled = true;
    saveBtn.textContent = "保存中…";
    api("/schedules", { method: "POST", body: body }).then(function () {
      abortBoxLoads(schedBox);
      el["it-schedule-dialog"].close();
      showToast("定时计划已保存");
      refreshOverview(true);
    }).catch(function (err) { showToast(err.message, true); }).finally(function () {
      saveBtn.disabled = false;
      saveBtn.textContent = "保存定时计划";
    });
  });

  el["it-hist-channel-filter"].addEventListener("change", function (e) { state.histChannel = e.target.value; renderHistoryIfChanged(true); });
  el["it-hist-verdict-filter"].addEventListener("change", function (e) { state.histVerdict = e.target.value; renderHistoryIfChanged(true); });
  el["it-hist-source-filter"].addEventListener("change", function (e) { state.histSource = e.target.value; renderHistoryIfChanged(true); });
  el["it-hist-search"].addEventListener("input", function (e) { state.histSearch = e.target.value; renderHistoryIfChanged(true); });

  el["it-clear-history-btn"].addEventListener("click", function () {
    var btn = el["it-clear-history-btn"];
    if (btn.getAttribute("data-armed") !== "1") {
      btn.setAttribute("data-armed", "1");
      btn.textContent = state.histChannel ? "再次点击确认清空该渠道记录" : "再次点击确认清空全部已完成";
      setTimeout(function () { btn.setAttribute("data-armed", "0"); btn.textContent = "清空已完成"; }, 3500);
      return;
    }
    btn.setAttribute("data-armed", "0");
    btn.textContent = "清空已完成";
    api("/history/clear", { method: "POST", body: state.histChannel ? { channel_id: parseInt(state.histChannel, 10) } : {} })
      .then(function (res) { showToast("已清理 " + (res.deleted || 0) + " 条历史记录"); refreshOverview(true); })
      .catch(function (err) { showToast(err.message, true); });
  });

  el["it-export-btn"].addEventListener("click", function () {
    var items = filteredHistory();
    if (!items.length) { showToast("当前筛选下没有可导出的记录", true); return; }
    var rows = [["时间", "渠道ID", "渠道名", "模型", "上游模型", "接口", "提示词模板", "来源", "初判", "结论", "人工评级", "耗时ms", "首字ms", "备注"]];
    items.forEach(function (j) {
      var v = j.verdict || {};
      var conclusion = j.manual_rating ? (MANUAL_LABELS[j.manual_rating] || j.manual_rating) :
        (j.status === "failed" ? "请求失败（不计降智）" : (v.level === "bad" ? "疑似降智" : v.level === "warn" ? "部分可疑" : v.level === "good" ? "正常" : "未定"));
      rows.push([
        fmtTime(j.finished_at || j.created_at), j.channel_id, j.channel_name, j.requested_model, j.upstream_model || j.requested_model,
        j.resolved_api_type || j.api_type, promptLabel(j), j.source === "schedule" ? "定时" : "手动",
        v.label || "", conclusion, MANUAL_LABELS[j.manual_rating] || "", j.duration_ms || 0, j.ttft_ms || 0, j.manual_note || ""
      ]);
    });
    var csv = "\ufeff" + rows.map(function (r) {
      return r.map(function (v) { return '"' + String(v == null ? "" : v).replace(/"/g, '""') + '"'; }).join(",");
    }).join("\r\n");
    var blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
    var url = URL.createObjectURL(blob);
    var a = document.createElement("a");
    a.href = url;
    a.download = "sub2api-intel-test-" + new Date().toISOString().slice(0, 19).replace(/[:T]/g, "-") + ".csv";
    document.body.appendChild(a);
    a.click();
    setTimeout(function () { document.body.removeChild(a); URL.revokeObjectURL(url); }, 500);
  });

  window.addEventListener("resize", function () {
    if (el["it-detail-dialog"].open && document.getElementById("it-ascii-canvas")) drawAsciiCanvas();
  });

  el["it-detail-dialog"].addEventListener("close", function () {
    state.detailJob = null;
  });

  el["it-schedule-dialog"].addEventListener("close", function () {
    abortBoxLoads(schedBox);
    schedBox.loading = false;
  });

  // ---------------- Timers & boot ----------------

  setInterval(function () {
    if (document.hidden) return;
    var nowSec = Date.now() / 1000;
    document.querySelectorAll("[data-elapsed-for]").forEach(function (n) {
      var start = Number(n.getAttribute("data-started")) || nowSec;
      n.textContent = "已用 " + Math.max(0, nowSec - start).toFixed(0) + "s";
    });
    updateScheduleCountdowns();
  }, 1000);

  // Adaptive polling: 2s only while tests are running/queued, 8s when idle; paused when tab hidden.
  var pollMs = 0;
  var pollTimer = null;
  function schedulePoll() {
    var busy = (state.running && state.running.length) || (state.stats && (state.stats.running || state.stats.queued));
    var want = busy ? 2000 : 8000;
    if (want === pollMs) return;
    pollMs = want;
    if (pollTimer) clearInterval(pollTimer);
    pollTimer = setInterval(function () {
      if (document.hidden) return;
      refreshOverview(false);
      pollDetailLive();
    }, want);
  }
  schedulePoll();

  window.addEventListener("online", function () { refreshOverview(true); loadDegradation(); });
  setInterval(function () { if (!document.hidden) loadDegradation(); }, 60000);
  document.addEventListener("visibilitychange", function () {
    if (!document.hidden) refreshOverview(false);
  });

  el["it-preset-select"].value = state.promptPreset;
  el["it-prompt-input"].value = presetInfo(state.promptPreset).prompt;
  el["it-preset-hint"].textContent = presetInfo(state.promptPreset).hint;

  if (!token) {
    showBanner("未检测到登录 Token。请从 Sub2API 管理后台左侧菜单点击「降智测试」进入（或确保 URL 携带 token 参数）。");
  }
  renderChannels();
  renderRunning();
  renderSchedules(true);
  updateUaPreview();
  refreshOverview(true);
  loadDegradation();
})();
