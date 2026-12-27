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
    promptPreset: "ascii_pet",
    modelCache: {},
    loadingModels: false,
    histChannel: "",
    histVerdict: "",
    histSource: "",
    histSearch: "",
    detailJob: null,
    detailTab: "preview",
    asciiFontSize: 14,
    reviewRating: "",
    detailScrollBottom: true,
    schedulePresetCustomTouched: false
  };

  var el = {};
  [
    "it-live-summary", "it-updated", "it-refresh-btn", "it-help-btn", "it-error-banner", "it-toast",
    "it-selected-count", "it-channel-search", "it-channel-list", "it-select-visible-btn", "it-clear-selected-btn",
    "it-model-input", "it-model-datalist", "it-model-chips", "it-model-hint", "it-load-models-btn",
    "it-api-grid", "it-preset-select", "it-preset-hint", "it-prompt-input", "it-max-tokens", "it-apply-mapping",
    "it-submit-btn", "it-reset-form-btn", "it-running-count", "it-running-list", "it-cancel-all-btn",
    "it-schedule-enabled-count", "it-schedule-list", "it-new-schedule-btn", "it-history-count", "it-history-body",
    "it-hist-channel-filter", "it-hist-verdict-filter", "it-hist-source-filter", "it-hist-search",
    "it-export-btn", "it-clear-history-btn",
    "it-detail-dialog", "it-detail-title", "it-detail-badges", "it-detail-body",
    "it-schedule-dialog", "it-schedule-dialog-title", "it-schedule-form", "it-sched-id", "it-sched-channel",
    "it-sched-model", "it-sched-model-datalist", "it-sched-api", "it-sched-interval-value", "it-sched-interval-unit",
    "it-sched-preset", "it-sched-prompt", "it-sched-max-tokens", "it-sched-enabled", "it-help-dialog"
  ].forEach(function (id) { el[id] = document.getElementById(id); });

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

  function api(path, options) {
    var opts = options || {};
    var headers = { Accept: "application/json" };
    if (token) headers.Authorization = "Bearer " + token;
    if (opts.body !== undefined) {
      headers["Content-Type"] = "application/json";
      if (typeof opts.body !== "string") opts = Object.assign({}, opts, { body: JSON.stringify(opts.body) });
    }
    return fetch(currentUrl("api" + path), {
      method: opts.method || "GET",
      headers: headers,
      body: opts.body,
      credentials: "omit"
    }).then(function (res) {
      return res.text().then(function (raw) {
        var data = {};
        try { data = raw ? JSON.parse(raw) : {}; } catch (_e) { data = { message: raw.slice(0, 200) }; }
        if (!res.ok) {
          var msg = data.message || ("HTTP " + res.status);
          if (res.status === 401) msg = "管理员登录态无效或已过期：请刷新 Sub2API 后台页面，再从左侧菜单重新进入「降智测试」。";
          throw new Error(msg);
        }
        return data;
      });
    });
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

  function renderChannels() {
    var list = filteredChannels();
    el["it-selected-count"].textContent = "已选 " + state.selected.size;
    if (!list.length) {
      el["it-channel-list"].innerHTML = '<div class="it-empty">没有匹配的渠道</div>';
      return;
    }
    el["it-channel-list"].innerHTML = list.map(function (c) {
      var sel = state.selected.has(c.id);
      return '<div class="it-ch-item' + (sel ? " selected" : "") + '" data-ch-id="' + c.id + '" role="option" aria-selected="' + (sel ? "true" : "false") + '" tabindex="0">' +
        '<input type="checkbox" class="it-ch-check" data-ch-check="' + c.id + '"' + (sel ? " checked" : "") + ' tabindex="-1" aria-label="选择 ' + esc(c.name) + '">' +
        '<div class="it-ch-main"><div class="it-ch-name"><span>' + esc(c.name) + '</span><span class="it-ch-id">#' + c.id + "</span></div>" +
        '<div class="it-ch-meta"><span>' + esc(c.platform || "-") + "</span>" + (c.has_mapping ? "<span>映射 " + c.mapping_count + "</span>" : "") + (c.has_proxy ? "<span>代理</span>" : "") + "</div></div>" +
        '<div class="it-ch-tags"><span class="it-badge it-badge-' + esc(c.status_tone) + '">' + esc(c.status_label) + "</span></div></div>";
    }).join("");
  }

  function onSelectionChanged() {
    renderChannels();
    var ids = Array.from(state.selected);
    if (ids.length === 1) {
      loadModelsForChannels(ids, false);
    } else if (ids.length === 0) {
      el["it-model-hint"].textContent = "未选择渠道时可直接输入自定义模型名；选中 1 个或多个渠道后会自动整理候选模型。";
      renderModelDatalist([]);
    }
  }

  function renderModelDatalist(models) {
    var cur = el["it-model-input"].value.trim();
    el["it-model-datalist"].innerHTML = models.map(function (m) { return '<option value="' + esc(m) + '"></option>'; }).join("");
    var nonImg = models.filter(function (m) { return !/image|tts|whisper|embedding|dall-e|moderation/i.test(m); });
    var picks = (nonImg.length ? nonImg : models).slice(0, 8);
    el["it-model-chips"].innerHTML = picks.map(function (m) {
      return '<button type="button" class="it-model-chip' + (cur === m ? " active" : "") + '" data-pick-model="' + esc(m) + '" title="' + esc(m) + '">' + esc(m) + "</button>";
    }).join("");
  }

  function loadModelsForChannels(ids, force) {
    if (!ids.length || state.loadingModels) return;
    state.loadingModels = true;
    el["it-load-models-btn"].textContent = "加载中…";
    var slice = ids.slice(0, 8);
    Promise.all(slice.map(function (cid) {
      if (!force && state.modelCache[cid]) return Promise.resolve(state.modelCache[cid]);
      return api("/channels/" + cid + "/models" + (force ? "?force=1" : "")).then(function (res) {
        state.modelCache[cid] = res;
        return res;
      }).catch(function () { return { models: [], mapping: {} }; });
    })).then(function (results) {
      var sets = results.map(function (r) { return new Set(r.models || []); });
      var union = [];
      var seen = {};
      results.forEach(function (r) {
        (r.models || []).forEach(function (m) {
          if (!seen[m]) { seen[m] = 1; union.push(m); }
        });
      });
      var finalModels = union;
      if (sets.length > 1) {
        var inter = union.filter(function (m) { return sets.every(function (s) { return s.has(m); }); });
        finalModels = inter.length ? inter : union;
      }
      renderModelDatalist(finalModels);
      if (!el["it-model-input"].value.trim() && finalModels.length) {
        el["it-model-input"].value = finalModels[0];
      }
      var tip = ids.length > 1
        ? "已从所选 " + ids.length + " 个渠道中整理出 " + finalModels.length + " 个候选模型（优先共同可用模型）；也可自由输入自定义模型。"
        : "已加载该渠道 " + finalModels.length + " 个候选模型；输入框支持任意自定义模型名。";
      if (ids.length > slice.length) tip += "（模型列表最多同时汇总前 8 个所选渠道）";
      el["it-model-hint"].textContent = tip;
    }).finally(function () {
      state.loadingModels = false;
      el["it-load-models-btn"].textContent = "加载渠道模型";
    });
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
      var mapped = j.upstream_model && j.upstream_model !== j.requested_model ? "<span>→ " + esc(j.upstream_model) + "</span>" : "";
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
      return [s.id, s.enabled, s.interval_minutes, s.model, s.api_type, s.prompt_preset, s.custom_prompt, s.channel_id, s.last_job_id, s.last_job_status, s.last_job_verdict_label, s.channel_name];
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
        ? '<button type="button" class="it-link-btn" data-view-job="' + esc(s.last_job_id) + '">' + esc(s.last_job_verdict_label || (s.last_job_status === "running" || s.last_job_status === "queued" ? "执行中…" : "查看上次")) + "</button>"
        : '<span>暂无记录</span>';
      return '<div class="it-sched-item">' +
        '<div class="it-sched-main"><div class="it-sched-top">' +
        '<label class="it-switch" title="启用/停用定时计划"><input type="checkbox" data-toggle-sched="' + s.id + '"' + (s.enabled ? " checked" : "") + '><span class="it-switch-track"></span></label>' +
        '<strong>' + esc(s.channel_name || ("渠道 #" + s.channel_id)) + "</strong>" +
        '<span class="it-model-chip">' + esc(s.model) + "</span>" +
        '<span class="it-badge it-badge-primary">' + esc(API_LABELS[s.api_type] || s.api_type) + "</span>" +
        '<span class="it-badge it-badge-neutral">' + esc(presetInfo(s.prompt_preset).short_label) + "</span></div>" +
        '<div class="it-sched-meta"><span>' + esc(fmtInterval(s.interval_minutes)) + '</span>' +
        "<span>下次：<b data-sched-countdown=\"" + s.id + '" data-next="' + (s.next_run_at || 0) + '">' + countdownText(s.next_run_at) + "</b></span>" +
        "<span>上次结果：" + lastBadge + "</span></div></div>" +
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
        '<td data-label="模型"><div class="it-td-box"><span class="it-model-cell" title="' + esc(j.requested_model) + '">' + esc(j.requested_model) + '</span>' +
        (j.upstream_model && j.upstream_model !== j.requested_model ? '<span class="it-cell-sub" title="' + esc(j.upstream_model) + '">→ ' + esc(j.upstream_model) + '</span>' : '') + '</div></td>' +
        '<td data-label="接口">' + esc(API_LABELS[j.resolved_api_type || j.api_type] || j.api_type) + '</td>' +
        '<td data-label="提示词/来源"><div class="it-td-box"><span>' + esc(promptLabel(j)) + '</span>' + srcBadge + '</div></td>' +
        '<td data-label="启发式初判">' + verdictBadge(j.verdict) + '</td>' +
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
      renderChannels();
      renderRunning();
      renderSchedules(force);
      renderHistoryChannelOptions();
      renderHistoryIfChanged(force);
      el["it-updated"].textContent = "同步于 " + fmtTime(Date.now() / 1000).split(" ")[1];
      showBanner("");
    }).catch(function (err) {
      showBanner(err.message || String(err));
    });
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
      tabButtons = tabDef("preview", "字符画视图") + tabDef("raw", "完整原始回复");
      if (state.detailTab === "preview") {
        var art = extractAsciiArt(j.output || "");
        paneHtml = '<pre class="it-ascii-pre" id="it-ascii-viewer" style="font-size:' + state.asciiFontSize + 'px">' + esc(art || (j.status === "running" ? "模型正在生成中…" : "（无字符画内容）")) + "</pre>";
      } else {
        paneHtml = '<pre class="it-code-pre" id="it-raw-viewer">' + esc(j.output || (j.status === "running" ? "模型正在生成中…" : "")) + "</pre>";
      }
    } else if (j.prompt_kind === "svg") {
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
    } else {
      tabButtons = tabDef("raw", "完整原始回复");
      paneHtml = '<pre class="it-code-pre">' + esc(j.output || (j.status === "running" ? "模型正在生成中…" : "")) + "</pre>";
    }

    function tabDef(key, label) {
      return '<button type="button" class="it-tab' + (state.detailTab === key ? " active" : "") + '" data-detail-tab="' + key + '">' + label + "</button>";
    }

    var flagsHtml = (j.verdict && j.verdict.flags && j.verdict.flags.length)
      ? '<ul class="it-verdict-flags">' + j.verdict.flags.map(function (f) { return "<li>" + esc(f) + "</li>"; }).join("") + "</ul>" : "";
    var errHtml = j.error ? '<div class="it-alert it-alert-danger" style="margin-bottom:0;white-space:pre-wrap">' + esc(j.error) + "</div>" : "";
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
      (j.prompt_kind === "ascii" && state.detailTab === "preview"
        ? '<button type="button" class="it-btn it-btn-xs" data-ascii-zoom="-1" title="缩小字号">A-</button>' +
          '<button type="button" class="it-btn it-btn-xs" data-ascii-zoom="1" title="放大字号">A+</button>' +
          '<button type="button" class="it-btn it-btn-xs" data-ascii-fit="1" title="自动缩放以完整显示当前宽度">适应</button>' : "") +
      (j.status !== "running" && j.status !== "queued"
        ? '<button type="button" class="it-btn it-btn-xs" data-copy-output="1">复制全文</button>' : "") +
      (j.prompt_kind === "svg" && j.status !== "running" && state.detailTab === "preview"
        ? '<button type="button" class="it-btn it-btn-xs" data-open-preview-win="1">新窗口打开</button>' : "") +
      "</div>" +
      '<div class="it-viewer-pane" id="it-viewer-pane">' + paneHtml + "</div></div>" +

      '<div class="it-side-col"><div class="it-side-box">' +
      '<h3>启发式初判（供参考）</h3>' + verdictBadge(j.verdict) +
      '<p class="it-hint" style="margin-top:6px">' + esc((j.verdict && j.verdict.summary) || "") + "</p>" + flagsHtml +
      "</div>" +
      '<div class="it-side-box"><h3>请求与结果信息</h3><dl class="it-meta-list">' +
      "<dt>请求模型</dt><dd>" + esc(j.requested_model) + "</dd>" +
      "<dt>上游模型</dt><dd>" + esc(j.upstream_model || j.requested_model) + "</dd>" +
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
  }

  function metric(label, value) {
    return '<div class="it-metric-card"><span>' + esc(label) + "</span><strong>" + esc(value) + "</strong></div>";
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
        if (nj.prompt_kind === "ascii" && state.detailTab === "preview") {
          renderDetailKeepScroll();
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

  function fillScheduleChannelOptions(selectedId) {
    el["it-sched-channel"].innerHTML = state.channels.map(function (c) {
      return '<option value="' + c.id + '">' + esc(c.name) + " (#" + c.id + ") · " + esc(c.status_label) + "</option>";
    }).join("");
    if (selectedId) el["it-sched-channel"].value = String(selectedId);
  }

  function syncSchedulePromptFromPreset() {
    var p = el["it-sched-preset"].value;
    el["it-sched-prompt"].value = p === "custom" ? "" : presetInfo(p).prompt;
  }

  function openScheduleModal(existing) {
    fillScheduleChannelOptions(existing ? existing.channel_id : (Array.from(state.selected)[0] || (state.channels[0] && state.channels[0].id)));
    el["it-sched-id"].value = existing ? existing.id : "";
    el["it-schedule-dialog-title"].textContent = existing ? "编辑定时降智测试" : "新建定时降智测试";
    el["it-sched-model"].value = existing ? existing.model : (el["it-model-input"].value.trim() || "");
    el["it-sched-api"].value = existing ? existing.api_type : state.apiType;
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
    loadScheduleModels();
  }

  function loadScheduleModels() {
    var cid = parseInt(el["it-sched-channel"].value, 10);
    if (!cid) return;
    var cached = state.modelCache[cid];
    if (cached) {
      el["it-sched-model-datalist"].innerHTML = (cached.models || []).map(function (m) { return '<option value="' + esc(m) + '"></option>'; }).join("");
      return;
    }
    api("/channels/" + cid + "/models").then(function (res) {
      state.modelCache[cid] = res;
      if (parseInt(el["it-sched-channel"].value, 10) === cid) {
        el["it-sched-model-datalist"].innerHTML = (res.models || []).map(function (m) { return '<option value="' + esc(m) + '"></option>'; }).join("");
      }
    }).catch(function () {});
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

  el["it-model-input"].addEventListener("input", function () {
    var cur = el["it-model-input"].value.trim();
    el["it-model-chips"].querySelectorAll("[data-pick-model]").forEach(function (b) {
      b.classList.toggle("active", b.getAttribute("data-pick-model") === cur);
    });
  });
  el["it-model-chips"].addEventListener("click", function (e) {
    var btn = e.target.closest("[data-pick-model]");
    if (!btn) return;
    el["it-model-input"].value = btn.getAttribute("data-pick-model");
  });
  el["it-load-models-btn"].addEventListener("click", function () {
    var ids = Array.from(state.selected);
    if (!ids.length) { showToast("请先勾选左侧至少一个渠道", true); return; }
    loadModelsForChannels(ids, true);
  });

  el["it-api-grid"].addEventListener("click", function (e) {
    var btn = e.target.closest("[data-api-type]");
    if (!btn) return;
    state.apiType = btn.getAttribute("data-api-type");
    el["it-api-grid"].querySelectorAll(".it-api-btn").forEach(function (b) { b.classList.toggle("active", b === btn); });
  });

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
    var payload = {
      channel_ids: ids,
      model: model,
      api_type: state.apiType,
      prompt_preset: preset,
      prompt: promptText,
      max_tokens: parseInt(el["it-max-tokens"].value, 10) || 8192,
      apply_mapping: el["it-apply-mapping"].checked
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
      state.detailTab = tabBtn.getAttribute("data-detail-tab");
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
      var paneEl = document.getElementById("it-viewer-pane");
      var preEl = document.getElementById("it-ascii-viewer");
      if (paneEl && preEl) {
        var avail = Math.max(80, paneEl.clientWidth - 20);
        var actual = preEl.scrollWidth || preEl.clientWidth || avail;
        state.asciiFontSize = Math.max(5, Math.min(26, +(state.asciiFontSize * (avail / Math.max(1, actual))).toFixed(1)));
        preEl.style.fontSize = state.asciiFontSize + "px";
        preEl.parentElement.scrollLeft = 0;
      }
      return;
    }
    if (e.target.closest("[data-open-preview-win]")) {
      if (state.detailJob && state.detailJob.preview_url) {
        window.open(new URL(state.detailJob.preview_url, pageDirHref()).href, "_blank", "noopener");
      }
      return;
    }
    var rerunBtn = e.target.closest("[data-rerun-job]");
    if (rerunBtn && state.detailJob) {
      var j = state.detailJob;
      api("/jobs", { method: "POST", body: {
        channel_id: j.channel_id, model: j.requested_model, api_type: j.api_type,
        prompt_preset: j.prompt_preset, prompt: j.prompt, max_tokens: j.max_tokens, apply_mapping: !!j.apply_mapping
      } }).then(function () {
        showToast("已重新提交到后台队列");
        el["it-detail-dialog"].close();
        refreshOverview(true);
      }).catch(function (err) { showToast(err.message, true); });
    }
  });

  el["it-cancel-all-btn"].addEventListener("click", function () {
    var ids = (state.running || []).map(function (j) { return j.id; });
    Promise.all(ids.map(function (id) { return api("/jobs/" + id + "/cancel", { method: "POST", body: {} }).catch(function () {}); }))
      .then(function () { showToast("已取消 " + ids.length + " 个活动任务"); refreshOverview(true); });
  });

  el["it-new-schedule-btn"].addEventListener("click", function () { openScheduleModal(null); });
  el["it-sched-channel"].addEventListener("change", loadScheduleModels);
  el["it-sched-preset"].addEventListener("change", syncSchedulePromptFromPreset);

  el["it-schedule-list"].addEventListener("change", function (e) {
    var cb = e.target.closest("[data-toggle-sched]");
    if (!cb) return;
    var sid = parseInt(cb.getAttribute("data-toggle-sched"), 10);
    var item = (state.schedules || []).find(function (s) { return s.id === sid; });
    if (!item) return;
    api("/schedules", { method: "POST", body: {
      id: item.id, channel_id: item.channel_id, enabled: cb.checked,
      interval_minutes: item.interval_minutes, model: item.model, api_type: item.api_type,
      prompt_preset: item.prompt_preset, custom_prompt: item.custom_prompt, max_tokens: item.max_tokens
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
    var body = {
      channel_id: parseInt(el["it-sched-channel"].value, 10),
      model: el["it-sched-model"].value.trim(),
      api_type: el["it-sched-api"].value,
      interval_minutes: intervalMinutes,
      prompt_preset: preset,
      custom_prompt: promptVal,
      max_tokens: parseInt(el["it-sched-max-tokens"].value, 10) || 8192,
      enabled: el["it-sched-enabled"].checked
    };
    if (idVal) body.id = parseInt(idVal, 10);
    api("/schedules", { method: "POST", body: body }).then(function () {
      el["it-schedule-dialog"].close();
      showToast("定时计划已保存");
      refreshOverview(true);
    }).catch(function (err) { showToast(err.message, true); });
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
    var rows = [["时间", "渠道ID", "渠道名", "模型", "上游模型", "接口", "提示词模板", "来源", "初判", "人工评级", "耗时ms", "首字ms", "备注"]];
    items.forEach(function (j) {
      rows.push([
        fmtTime(j.finished_at || j.created_at), j.channel_id, j.channel_name, j.requested_model, j.upstream_model || j.requested_model,
        j.resolved_api_type || j.api_type, promptLabel(j), j.source === "schedule" ? "定时" : "手动",
        (j.verdict || {}).label || "", MANUAL_LABELS[j.manual_rating] || "", j.duration_ms || 0, j.ttft_ms || 0, j.manual_note || ""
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

  el["it-detail-dialog"].addEventListener("close", function () {
    state.detailJob = null;
  });

  // ---------------- Timers & boot ----------------

  setInterval(function () {
    var nowSec = Date.now() / 1000;
    document.querySelectorAll("[data-elapsed-for]").forEach(function (n) {
      var start = Number(n.getAttribute("data-started")) || nowSec;
      n.textContent = "已用 " + Math.max(0, nowSec - start).toFixed(0) + "s";
    });
    updateScheduleCountdowns();
  }, 1000);

  setInterval(function () {
    refreshOverview(false);
    pollDetailLive();
  }, 2000);

  el["it-preset-select"].value = state.promptPreset;
  el["it-prompt-input"].value = presetInfo(state.promptPreset).prompt;
  el["it-preset-hint"].textContent = presetInfo(state.promptPreset).hint;

  if (!token) {
    showBanner("未检测到登录 Token。请从 Sub2API 管理后台左侧菜单点击「降智测试」进入（或确保 URL 携带 token 参数）。");
  }
  renderChannels();
  renderRunning();
  renderSchedules(true);
  refreshOverview(true);
})();
