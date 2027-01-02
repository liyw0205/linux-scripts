(function () {
  "use strict";

  var params = new URLSearchParams(window.location.search);
  var token = params.get("token") || "";
  var theme = params.get("theme");
  if (theme === "dark" || theme === "light") {
    document.documentElement.dataset.theme = theme;
  }
  if (token) {
    params.delete("token");
    var cleanQuery = params.toString();
    history.replaceState(null, "", window.location.pathname + (cleanQuery ? "?" + cleanQuery : ""));
  }

  var state = { models: [], loading: false, selectedModel: null, hours: 24, mappingItems: Object.create(null), rankSort: 'all', rankExpanded: Object.create(null), deg: null, degFailed: false, degOnly: false };
  try { var savedDeg = localStorage.getItem('ms_rank_sort'); if (savedDeg === 'deg') state.rankSort = 'deg'; } catch (_e) {}
  try { var savedRank = localStorage.getItem('ms_rank_sort'); if (['all','ttft','speed','deg'].indexOf(savedRank) !== -1) state.rankSort = savedRank; } catch (_e) {}
  var el = {
    updated: document.getElementById("ms-updated"),
    search: document.getElementById("ms-search"),
    window: document.getElementById("ms-window"),
    channel: document.getElementById("ms-channel"),
    refresh: document.getElementById("ms-refresh"),
    degOnly: document.getElementById("ms-deg-only"),
    error: document.getElementById("ms-error"),
    grid: document.getElementById("ms-grid"),
    empty: document.getElementById("ms-empty"),
    modelCount: document.getElementById("ms-model-count"),
    requestCount: document.getElementById("ms-request-count"),
    totalTokens: document.getElementById("ms-total-tokens"),
    totalTokenBreakdown: document.getElementById("ms-total-token-breakdown"),
    filteredTokens: document.getElementById("ms-filtered-tokens"),
    filteredTokenBreakdown: document.getElementById("ms-filtered-token-breakdown"),
    successRate: document.getElementById("ms-success-rate"),
    unhealthyCount: document.getElementById("ms-unhealthy-count"),
    healthyCount: document.getElementById("ms-healthy-count"),
    dialog: document.getElementById("ms-dialog"),
    dialogTitle: document.getElementById("ms-dialog-title"),
    dialogSummary: document.getElementById("ms-dialog-summary"),
    dialogBody: document.getElementById("ms-dialog-body"),
    close: document.getElementById("ms-close"),
    mappingDialog: document.getElementById("ms-mapping-dialog"),
    mappingTitle: document.getElementById("ms-mapping-title"),
    mappingSummary: document.getElementById("ms-mapping-summary"),
    mappingBody: document.getElementById("ms-mapping-body"),
    mappingClose: document.getElementById("ms-mapping-close")
  };

  function escapeHtml(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (char) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[char];
    });
  }

  function number(value) {
    return new Intl.NumberFormat().format(Number(value || 0));
  }

  function formatTokens(value) {
    var count = Math.max(0, Number(value) || 0);
    var units = [[1e12, "T"], [1e9, "B"], [1e6, "M"], [1e3, "K"]];
    for (var i = 0; i < units.length; i += 1) {
      if (count >= units[i][0]) {
        var scaled = count / units[i][0];
        return (scaled >= 100 ? Math.round(scaled) : Math.round(scaled * 10) / 10)
          .toString() + units[i][1];
      }
    }
    return number(count);
  }

  function tokenBreakdownHtml(input, output, cache) {
    var cacheRate = input > 0 ? (cache / input * 100).toFixed(1) + "%" : "—";
    return '<span>输入 ' + formatTokens(input) + '</span><span>输出 ' + formatTokens(output) +
      '</span><span>缓存 ' + formatTokens(cache) + '</span><span>缓存率 ' + cacheRate + '</span>';
  }

  function tokenMetrics(status) {
    var input = Number(status.input_tokens || 0);
    var output = Number(status.output_tokens || 0);
    var cache = Number(status.cache_tokens || 0);
    var total = Number(status.total_tokens == null ? input + output : status.total_tokens);
    var cacheRate = input > 0 ? (cache / input * 100).toFixed(1) + "%" : "—";
    var exact = "总 Token " + number(total) + " · 输入 " + number(input) +
      " · 输出 " + number(output) + " · 缓存 " + number(cache) + " · 缓存率 " + cacheRate;
    return '<div class="ms-token-summary" title="' + escapeHtml(exact) + '">' +
      '<div class="ms-token-total"><span>总 Token</span><div class="ms-token-value"><strong>' + formatTokens(total) +
      '</strong><span class="ms-token-rate">缓存率 ' + cacheRate + '</span></div></div>' +
      '<div class="ms-token-breakdown"><span>输入 ' + formatTokens(input) + '</span><span>输出 ' +
      formatTokens(output) + '</span><span>缓存 ' + formatTokens(cache) + '</span></div></div>';
  }

  function percent(value) {
    return (Number.isFinite(Number(value)) ? Number(value) : 100).toFixed(1) + "%";
  }

  function fmtTtftShort(ms) {
    var n = Number(ms || 0);
    if (!(n > 0)) return "-";
    return (n / 1000).toFixed(2).replace(/0+$/, "").replace(/\.$/, "") + "s";
  }

  function fmtSpeedShort(v) {
    var n = Number(v || 0);
    if (!(n > 0)) return "-";
    return String(n >= 10 ? Math.round(n) : Math.round(n * 10) / 10);
  }

  function latencyMetrics(status) {
    var first = Number(status.recent_avg_first_response_time || 0);
    var speed = Number(status.recent_avg_output_token_speed || 0);
    return '<div class="ms-latency ms-latency-compact"><span title="近期平均首字延迟">TTFT <strong>' + fmtTtftShort(first) +
      '</strong></span><span title="近期平均输出速度">速度 <strong>' + fmtSpeedShort(speed) + '</strong>' + (speed > 0 ? '<small> t/s</small>' : '') + "</span></div>";
  }

  function rankKey(c) {
    return c.channel_id == null ? "unattributed" : String(c.channel_id);
  }

  // Compute TTFT rank, output-speed rank and composite (0-100) ranking for channels of one model.
  function computeRanks(channels) {
    var list = (channels || []).map(function (c) {
      var first = Number(c.recent_avg_first_response_time || 0);
      var speed = Number(c.recent_avg_output_token_speed || 0);
      return {
        c: c,
        key: rankKey(c),
        ttft: first > 0 ? first : 0,
        speed: speed > 0 ? speed : 0,
        rankT: null,
        rankS: null,
        score: null,
        compRank: null,
        byKey: {}
      };
    });
    var withT = list.filter(function (e) { return e.ttft > 0; }).sort(function (a, b) {
      return a.ttft - b.ttft || b.speed - a.speed;
    });
    var withS = list.filter(function (e) { return e.speed > 0; }).sort(function (a, b) {
      return b.speed - a.speed || a.ttft - b.ttft;
    });
    withT.forEach(function (e, i) { e.rankT = i + 1; });
    withS.forEach(function (e, i) { e.rankS = i + 1; });
    list.forEach(function (e) {
      var pT = e.rankT != null ? (withT.length > 1 ? (withT.length - e.rankT) / (withT.length - 1) : 1) : null;
      var pS = e.rankS != null ? (withS.length > 1 ? (withS.length - e.rankS) / (withS.length - 1) : 1) : null;
      if (pT != null && pS != null) e.score = Math.round(100 * (pT + pS) / 2);
      else if (pT != null) e.score = Math.round(100 * pT);
      else if (pS != null) e.score = Math.round(100 * pS);
    });
    var ranked = list.filter(function (e) { return e.score != null; }).sort(function (a, b) {
      return b.score - a.score || b.speed - a.speed || a.ttft - b.ttft || a.c.channel_name.localeCompare(b.c.channel_name, "zh-CN");
    });
    ranked.forEach(function (e, i) { e.compRank = i + 1; });
    var byKey = Object.create(null);
    list.forEach(function (e) { byKey[e.key] = e; });
    return { byKey: byKey, list: list };
  }

  function sortedRankEntries(model) {
    var ranks = computeRanks(model.channels);
    var arr = ranks.list.slice();
    var mode = state.rankSort;
    var degM = degModelEntry(model.model_name);
    arr.forEach(function (e) {
      var d = degChannelEntry(degM, e.c.channel_id);
      e.degRate = d && d.scored ? d.degraded_rate : null;
      e.degScored = d ? d.scored : 0;
      e.degFailed = d ? d.failed : 0;
    });
    if (mode === 'deg') {
      arr.sort(function (a, b) {
        var va = a.degRate == null ? 1e9 : a.degRate, vb = b.degRate == null ? 1e9 : b.degRate;
        return va - vb || b.degScored - a.degScored;
      });
      return { sorted: arr, byKey: ranks.byKey };
    }
    arr.sort(function (a, b) {
      if (mode === "ttft") {
        var ta = a.ttft > 0 ? a.ttft : 1e12, tb = b.ttft > 0 ? b.ttft : 1e12;
        return ta - tb || b.speed - a.speed;
      }
      if (mode === "speed") {
        if (a.speed !== b.speed) return b.speed - a.speed;
        return (a.ttft || 1e12) - (b.ttft || 1e12);
      }
      var ra = a.compRank == null ? 99999 : a.compRank, rb = b.compRank == null ? 99999 : b.compRank;
      return ra - rb || b.score - a.score;
    });
    return { sorted: arr, byKey: ranks.byKey };
  }

  function rankBadgeHtml(entry) {
    if (entry.compRank == null) return '<span class="ms-rank-num is-none" title="暂无速度数据">-</span>';
    var cls = entry.compRank === 1 ? "r1" : entry.compRank === 2 ? "r2" : entry.compRank === 3 ? "r3" : "rn";
    return '<span class="ms-rank-num ' + cls + '" title="综合排名 #' + entry.compRank + (entry.score != null ? "（综合分 " + entry.score + "）" : "") + '">#' + entry.compRank + "</span>";
  }

  function channelBoardHtml(model) {
    var channels = model.channels || [];
    if (channels.length <= 1) return "";
    var pack = sortedRankEntries(model);
    var expanded = !!state.rankExpanded[model.model_name];
    var shown = expanded ? pack.sorted : pack.sorted.slice(0, 3);
    var safeModel = escapeHtml(model.model_name);
    var mode = state.rankSort;
    function sortBtn(key, label, title) {
      return '<button type="button" class="ms-rank-sort' + (mode === key ? " active" : "") + '" data-rank-sort="' + key + '" title="' + escapeHtml(title) + '">' + label + "</button>";
    }
    var rowsHtml = shown.map(function (entry) {
      var c = entry.c;
      var sInfo = statusInfo(c.current_status);
      var statusDot = c.current_status || "green";
      var dotTitle = sInfo.label + (c.account_status ? " · " + c.account_status : "");
      return '<div class="ms-cb-row" data-details="' + safeModel + '" role="button" tabindex="0" title="' +
        escapeHtml(c.channel_name) + " · " + escapeHtml(dotTitle) + " · 点击查看全部渠道详情" + '">' +
        '<span class="ms-cb-rank">' + rankBadgeHtml(entry) + "</span>" +
        '<span class="ms-cb-name"><i class="ms-dot ' + escapeHtml(statusDot) + '" title="' + escapeHtml(dotTitle) + '"></i><span>' + escapeHtml(c.channel_name) + "</span></span>" +
        '<span class="ms-cb-ttft" title="近期平均首字延迟 ' + escapeHtml(fmtTtftShort(entry.ttft)) + '">' + fmtTtftShort(entry.ttft) + "</span>" +
        '<span class="ms-cb-speed" title="近期平均输出速度 ' + escapeHtml(fmtSpeedShort(entry.speed)) + ' t/s">' + fmtSpeedShort(entry.speed) + "</span>" +
        '<span class="ms-cb-deg ' + (entry.degRate == null ? 'none' : entry.degRate >= 50 ? 'bad' : entry.degRate > 0 ? 'warn' : 'ok') + '" title="降智率（来自降智测试）">' + (entry.degRate == null ? '-' : entry.degRate + '%') + "</span></div>";
    }).join("");
    return '<div class="ms-ch-board">' +
      '<div class="ms-ch-board-head"><div class="ms-ch-board-left"><span class="ms-ch-board-label">渠道排行</span>' +
      '<div class="ms-rank-tabs">' + sortBtn("all", "综合", "按首字延迟与输出速度综合排名") + sortBtn("ttft", "TTFT", "按近期平均首字延迟排序（越低越快）") + sortBtn("speed", "t/s", "按近期平均输出速度排序（越高越快）") + sortBtn("deg", "降智", "按降智测试的降智率排序（越低越靠谱）") + "</div></div>" +
      (channels.length > 3
        ? '<button type="button" class="ms-board-toggle" data-rank-toggle="' + safeModel + '">' + (expanded ? "收起" : "全部 " + channels.length) + "</button>"
        : '<button type="button" class="ms-board-toggle" data-details="' + safeModel + '">详情</button>') +
      "</div>" +
      '<div class="ms-cb-cols"><span>综</span><span>渠道</span><span title="近期平均首字延迟">TTFT</span><span title="近期平均输出速度">t/s</span><span title="降智率（来自降智测试）">降智</span></div>' +
      rowsHtml + "</div>";
  }

  // ---- degradation stats merged from the intel-test sidecar (same origin) ----
  function loadDegradation() {
    if (!token) { state.deg = null; return Promise.resolve(); }
    var hours = state.hours;
    var candidates = ["/intel-test/api/stats/degradation?hours=", "/sub2api-intel-test/api/stats/degradation?hours="];
    function attempt(i) {
      if (i >= candidates.length) throw new Error("unavailable");
      return fetch(candidates[i] + hours, {
        headers: { Accept: "application/json", Authorization: "Bearer " + token },
        credentials: "omit", cache: "no-store"
      }).then(function (res) {
        if (!res.ok) throw new Error("HTTP " + res.status);
        return res.json();
      }).catch(function (err) {
        if (err && /HTTP 40[134]/.test(String(err.message))) throw err;
        return attempt(i + 1);
      });
    }
    return attempt(0).then(function (data) {
      state.deg = data && Array.isArray(data.models) ? data : null;
      state.degFailed = !state.deg;
    }).catch(function () {
      state.deg = null;
      state.degFailed = true;
    });
  }

  function degModelEntry(modelName) {
    if (!state.deg) return null;
    var hit = state.deg.models.find(function (m) { return m.model === modelName; });
    return hit || null;
  }

  function degChannelEntry(modelEntry, channelId) {
    if (!modelEntry) return null;
    var key = channelId == null ? "un" : String(channelId);
    return (modelEntry.channels || []).find(function (c) {
      return String(c.channel_id == null ? "un" : c.channel_id) === key;
    }) || null;
  }

  function degBadgeHtml(entry) {
    if (!entry || !entry.scored) return "";
    var rate = entry.degraded_rate;
    var cls = rate == null ? "unknown" : rate >= 50 ? "bad" : rate > 0 ? "warn" : "ok";
    var label = rate == null ? "降智 -" : rate >= 100 ? "全部降智" : rate > 0 ? "降智 " + rate + "%" : "正常 100%";
    var tip = "近 " + state.deg.hours + " 小时降智测试：降智 " + entry.bad + " / 疑似 " + entry.warn + " / 正常 " + entry.good +
      "，样本 " + entry.scored + (entry.failed ? "，另有 " + entry.failed + " 次请求失败（不计入降智率）" : "") +
      (entry.insufficient ? "；样本较少，仅供参考" : "");
    return '<span class="ms-deg-badge is-' + cls + '" title="' + escapeHtml(tip) + '">' + label + "</span>";
  }

  function degTrendHtml(entry) {
    if (!entry || !entry.scored) return "";
    var buckets = entry.buckets || [];
    var minutes = Math.max(1, Math.round((state.deg.bucket_seconds || 1800) / 60));
    var bars = buckets.map(function (b) {
      var cls, tip;
      if (!b.total) { cls = "empty"; tip = "无样本"; }
      else {
        var rate = b.rate == null ? 0 : b.rate;
        cls = (b.bad > 0 || rate >= 50) ? "r4" : (b.warn > 0 ? "r2" : "ok");
        tip = "降智率 " + rate.toFixed(1) + "% · 正常 " + (b.good || 0) + " / 疑似 " + (b.warn || 0) + " / 降智 " + (b.bad || 0) + " · 共 " + b.total + " 次";
        if (b.failed) tip += " · 失败 " + b.failed;
      }
      return '<span class="ms-deg-bar ' + cls + '" title="' + escapeHtml(formatTime(b.t) + " · " + tip) + '"></span>';
    }).join("");
    var rate = entry.degraded_rate;
    return '<div class="ms-deg-block">' +
      '<div class="ms-deg-head"><span class="ms-deg-title">降智率趋势 · 每' + minutes + "分钟</span>" +
      '<span class="ms-deg-rate ' + (rate >= 50 ? "bad" : rate > 0 ? "warn" : "ok") + '">' + (rate == null ? "-" : rate.toFixed(1) + "%") + "</span>" +
      '<span class="ms-deg-sub">正常 ' + (entry.good + entry.warn > 0 ? Math.round(entry.good * 100 / (entry.good + entry.warn + entry.bad)) : 100) + "%</span>" +
      '<span class="ms-deg-sub">样本 ' + entry.scored + (entry.insufficient ? "（偏少）" : "") + "</span></div>" +
      '<div class="ms-deg-bars">' + bars + "</div>" +
      '<div class="ms-deg-legend"><span>降智率 <i class="ms-deg-key r4"></i><i class="ms-deg-key r2"></i><i class="ms-deg-key ok"></i></span><span>无样本 <i class="ms-deg-key empty"></i></span></div>' +
      "</div>";
  }

  function statusInfo(key) {
    if (key === "red") return { label: "异常", className: "red" };
    if (key === "yellow") return { label: "不稳定", className: "yellow" };
    return { label: "正常", className: "green" };
  }

  function formatTime(epoch) {
    if (!epoch) return "-";
    return new Intl.DateTimeFormat(undefined, { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" })
      .format(new Date(Number(epoch) * 1000));
  }

  function timeline(slots) {
    var rows = Array.isArray(slots) ? slots : [];
    if (!rows.length) return "";
    var bars = rows.map(function (slot) {
      var info = statusInfo(slot.status);
      var cls = Number(slot.total_requests) ? info.className : "empty";
      var label = Number(slot.total_requests) ? percent(slot.success_rate) : "无请求";
      var title = formatTime(slot.start_time) + " · " + label + " · " + number(slot.total_requests) + " 次";
      return '<span class="ms-slot ' + cls + '" title="' + escapeHtml(title) + '"></span>';
    }).join("");
    return '<div class="ms-timeline"><div class="ms-slots">' + bars +
      '</div><div class="ms-slot-labels"><span>过去</span><span>现在</span></div></div>';
  }

  function mappedRows(mappings) {
    return (Array.isArray(mappings) ? mappings : []).filter(function (mapping) {
      return mapping && String(mapping.mapping_label || "").trim() && mapping.mapping_label !== "直连";
    });
  }

  function mappingButton(mappings, key, label) {
    var rows = mappedRows(mappings);
    if (!rows.length) return "";
    state.mappingItems[key] = { rows: rows, label: label };
    return '<button class="ms-button ms-mapping-button" type="button" data-mapping-key="' + escapeHtml(key) +
      '" aria-label="查看 ' + escapeHtml(label) + ' 的 ' + rows.length + ' 种映射" title="查看模型映射">' +
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m16 3 4 4-4 4M20 7H4m4 14-4-4 4-4m-4 4h16"/></svg>' +
      '<span>映射</span><span class="ms-mapping-count">' + rows.length + '</span></button>';
  }

  function mappingListHtml(rows) {
    return rows.map(function (mapping) {
      var total = Number(mapping.total_requests || 0);
      var success = Number(mapping.success_count || 0);
      var errors = Number(mapping.error_count || 0);
      var rate = mapping.success_rate == null ? (total ? success * 100 / total : 100) : mapping.success_rate;
      return '<div class="ms-mapping-row"><div class="ms-mapping-name">' +
        escapeHtml(mapping.mapping_label || "直连") + '</div><div class="ms-mapping-stats">' +
        '<span>请求 ' + number(total) + '</span><span>成功 ' + number(success) +
        '</span><span>错误 ' + number(errors) + '</span><span>成功率 ' + percent(rate) +
        '</span></div></div>';
    }).join("");
  }

  function openMappings(key) {
    var item = state.mappingItems[key];
    if (!item || !item.rows.length) return;
    var total = item.rows.reduce(function (sum, mapping) {
      return sum + Number(mapping.total_requests || 0);
    }, 0);
    el.mappingTitle.textContent = item.label + " · 模型映射";
    el.mappingSummary.textContent = item.rows.length + " 种映射 · " + number(total) + " 次请求";
    el.mappingBody.innerHTML = '<div class="ms-mapping-list">' + mappingListHtml(item.rows) + '</div>';
    el.mappingDialog.showModal();
  }

  function modelCard(model, filteredChannel) {
    var channels = model.channels || [];
    var selected = filteredChannel ? channels.find(function (item) {
      return String(item.channel_id == null ? "unattributed" : item.channel_id) === filteredChannel;
    }) : null;
    var shown = selected || model;
    var info = statusInfo(shown.current_status);
    var channelCount = channels.length;
    var subtitle = selected
      ? escapeHtml(selected.channel_name) + " · " + escapeHtml(selected.platform || "-")
      : channelCount + " 个渠道";
    var boardHtml = (!selected && channelCount > 1) ? channelBoardHtml(model) : '';
    return '<article class="ms-card">' +
      '<div class="ms-card-head"><div><h2 class="ms-card-title">' + escapeHtml(model.display_name || model.model_name) + '</h2>' +
      '<div class="ms-card-subtitle">' + subtitle + '</div></div>' +
      '<div class="ms-card-actions"><span class="ms-status ' + info.className + '">' + info.label + '</span>' +
      degBadgeHtml(degModelEntry(model.model_name)) +
      mappingButton(shown.mappings, JSON.stringify([model.model_name, selected ? selected.channel_id : "model"]),
        selected ? (model.display_name || model.model_name) + " · " + selected.channel_name : (model.display_name || model.model_name)) +
      '<button class="ms-icon-button" type="button" data-details="' + escapeHtml(model.model_name) + '" title="查看渠道详情" aria-label="查看 ' + escapeHtml(model.model_name) + ' 的渠道详情">' +
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7-10-7-10-7Z"/><circle cx="12" cy="12" r="3"/></svg></button>' +
      '</div></div>' + boardHtml +
      '<div class="ms-metrics">' +
      '<div class="ms-metric"><div class="ms-metric-label">总请求</div><div class="ms-metric-value">' + number(shown.total_requests) + '</div></div>' +
      '<div class="ms-metric"><div class="ms-metric-label">成功率</div><div class="ms-metric-value">' + percent(shown.success_rate) + '</div></div>' +
      '<div class="ms-metric"><div class="ms-metric-label">成功</div><div class="ms-metric-value">' + number(shown.success_count) + '</div></div>' +
      '<div class="ms-metric"><div class="ms-metric-label">错误</div><div class="ms-metric-value">' + number(shown.error_count) + '</div></div></div>' +
      tokenMetrics(shown) +
      timeline(shown.slot_data) +
      latencyMetrics(shown) +
      degTrendHtml(degModelEntry(model.model_name)) +
      '<div class="ms-card-foot"><span>最近请求：' + escapeHtml(formatTime(shown.last_request_at)) + '</span>' +
      '<span>窗口：' + state.hours + ' 小时</span></div>' +
      '<div class="ms-recent-agent"><span>最近 User-Agent</span><span title="' + escapeHtml(shown.recent_user_agent || "暂无记录") + '">' +
      escapeHtml(shown.recent_user_agent || "暂无记录") + '</span></div></article>';
  }

  function fillChannels() {
    var current = el.channel.value;
    var seen = new Map();
    state.models.forEach(function (model) {
      (model.channels || []).forEach(function (channel) {
        var id = channel.channel_id == null ? "unattributed" : String(channel.channel_id);
        seen.set(id, channel.channel_name);
      });
    });
    var options = Array.from(seen.entries()).sort(function (a, b) {
      return String(a[1]).localeCompare(String(b[1]), "zh-CN") || String(a[0]).localeCompare(String(b[0]));
    });
    el.channel.innerHTML = '<option value="">全部渠道</option>' + options.map(function (entry) {
      var id = entry[0];
      return '<option value="' + escapeHtml(id) + '">' + escapeHtml(entry[1]) +
        (id === "unattributed" ? "" : " (#" + escapeHtml(id) + ")") + '</option>';
    }).join("");
    if (options.some(function (entry) { return entry[0] === current; })) el.channel.value = current;
  }

  function visibleModels() {
    var query = el.search.value.trim().toLocaleLowerCase();
    var channel = el.channel.value;
    return state.models.filter(function (model) {
      var matchesName = !query || String(model.model_name).toLocaleLowerCase().includes(query);
      var matchesChannel = !channel || (model.channels || []).some(function (item) {
        return String(item.channel_id == null ? "unattributed" : item.channel_id) === channel;
      });
      var matchesDeg = !state.degOnly || !!degModelEntry(model.model_name);
      return matchesName && matchesChannel && matchesDeg;
    });
  }

  function render() {
    state.mappingItems = Object.create(null);
    var items = visibleModels();
    var channel = el.channel.value;
    var shown = items.map(function (model) {
      return channel ? modelCard(model, channel) : modelCard(model, "");
    });
    var stats = items.reduce(function (acc, model) {
      var selected = channel && model.channels.find(function (item) {
        return String(item.channel_id == null ? "unattributed" : item.channel_id) === channel;
      });
      var source = selected || model;
      acc.requests += Number(source.total_requests || 0);
      acc.success += Number(source.success_count || 0);
      acc.tokens += Number(source.total_tokens || 0);
      acc.inputTokens += Number(source.input_tokens || 0);
      acc.outputTokens += Number(source.output_tokens || 0);
      acc.cacheTokens += Number(source.cache_tokens || 0);
      if (source.current_status === "green") acc.healthy += 1;
      else acc.unhealthy += 1;
      return acc;
    }, { requests: 0, success: 0, tokens: 0, inputTokens: 0, outputTokens: 0, cacheTokens: 0, healthy: 0, unhealthy: 0 });
    var allTokens = state.models.reduce(function (acc, model) {
      acc.total += Number(model.total_tokens || 0);
      acc.input += Number(model.input_tokens || 0);
      acc.output += Number(model.output_tokens || 0);
      acc.cache += Number(model.cache_tokens || 0);
      return acc;
    }, { total: 0, input: 0, output: 0, cache: 0 });
    el.modelCount.textContent = number(items.length);
    el.requestCount.textContent = number(stats.requests);
    el.totalTokens.textContent = formatTokens(allTokens.total);
    el.totalTokens.title = number(allTokens.total) + " tokens";
    el.totalTokenBreakdown.innerHTML = tokenBreakdownHtml(allTokens.input, allTokens.output, allTokens.cache);
    el.filteredTokens.textContent = formatTokens(stats.tokens);
    el.filteredTokens.title = number(stats.tokens) + " tokens";
    el.filteredTokenBreakdown.innerHTML = tokenBreakdownHtml(stats.inputTokens, stats.outputTokens, stats.cacheTokens);
    el.successRate.textContent = percent(stats.requests ? stats.success * 100 / stats.requests : 100);
    el.unhealthyCount.textContent = number(stats.unhealthy);
    el.healthyCount.textContent = "正常 " + number(stats.healthy);
    el.grid.innerHTML = shown.join("");
    if (el.dialog.open && state.selectedModel) openDetails(state.selectedModel);
    el.empty.hidden = shown.length > 0;
    el.empty.textContent = state.models.length ? "没有符合筛选条件的模型" : "当前统计窗口内没有模型请求记录";
  }

  function accountCard(channel, model, entry, degEntry) {
    var info = statusInfo(channel.current_status);
    var modelName = model.model_name;
    var mappingKey = JSON.stringify([modelName, channel.channel_id]);
    var rankHtml = entry && entry.compRank != null
      ? '<span class="ms-rank-chip" title="综合排名 #' + entry.compRank + ' · 首字与速度综合比较">综 #' + entry.compRank + '</span>'
      : '';
    return '<article class="ms-card"><div class="ms-card-head"><div>' +
      '<h3 class="ms-card-title">' + escapeHtml(channel.channel_name) + '</h3>' +
      '<div class="ms-card-subtitle">' + escapeHtml(channel.platform || "-") +
      (channel.channel_id == null ? "" : " · 渠道 ID #" + escapeHtml(channel.channel_id)) + '</div></div>' +
      '<div class="ms-card-actions">' + rankHtml + degBadgeHtml(degEntry) + '<span class="ms-status ' + info.className + '">' + info.label + '</span>' +
      mappingButton(channel.mappings, mappingKey, (model.display_name || modelName) + ' · ' + channel.channel_name) +
      '</div></div>' +
      '<div class="ms-card-subtitle">账号状态：' + escapeHtml(channel.account_status || "未知") + '</div>' +
      '<div class="ms-metrics">' +
      '<div class="ms-metric"><div class="ms-metric-label">总请求</div><div class="ms-metric-value">' + number(channel.total_requests) + '</div></div>' +
      '<div class="ms-metric"><div class="ms-metric-label">成功率</div><div class="ms-metric-value">' + percent(channel.success_rate) + '</div></div>' +
      '<div class="ms-metric"><div class="ms-metric-label">成功</div><div class="ms-metric-value">' + number(channel.success_count) + '</div></div>' +
      '<div class="ms-metric"><div class="ms-metric-label">错误</div><div class="ms-metric-value">' + number(channel.error_count) + '</div></div></div>' +
      tokenMetrics(channel) +
      timeline(channel.slot_data) +
      latencyMetrics(channel) +
      degTrendHtml(degEntry) +
      '<div class="ms-card-foot"><span>最近请求：' + escapeHtml(formatTime(channel.last_request_at)) + '</span><span>' + state.hours + ' 小时</span></div>' +
      '<div class="ms-recent-agent"><span>最近 User-Agent</span><span title="' + escapeHtml(channel.recent_user_agent || "暂无记录") + '">' +
      escapeHtml(channel.recent_user_agent || "暂无记录") + '</span></div></article>';
  }

  function openDetails(modelName) {
    var model = state.models.find(function (entry) { return entry.model_name === modelName; });
    if (!model) return;
    state.selectedModel = modelName;
    el.dialogTitle.textContent = model.display_name || model.model_name;
    var pack = sortedRankEntries(model);
    el.dialogSummary.textContent = (model.channels || []).length + " 个渠道 · 按" +
      (state.rankSort === "ttft" ? "首字延迟" : state.rankSort === "speed" ? "输出速度" : "综合") + "排序 · " +
      number(model.total_requests) + " 次请求 · 成功率 " + percent(model.success_rate) +
      " · " + formatTokens(model.total_tokens) + " Token";
    var degM = degModelEntry(model.model_name);
    el.dialogBody.innerHTML = pack.sorted.length
      ? pack.sorted.map(function (entry) { return accountCard(entry.c, model, entry, degChannelEntry(degM, entry.c.channel_id)); }).join("")
      : '<div class="ms-empty">暂无渠道明细</div>';
    el.dialog.showModal();
  }

  function setLoading(loading) {
    state.loading = loading;
    el.refresh.disabled = loading;
    el.refresh.querySelector("span").textContent = loading ? "加载中" : "刷新";
  }

  function loadData() {
    if (state.loading) return;
    if (!token) {
      el.error.hidden = false;
      el.error.textContent = "请从 Sub2API 管理菜单打开此页面";
      return;
    }
    state.hours = Number(el.window.value) || 24;
    setLoading(true);
    el.error.hidden = true;
    fetch("/api/enhancements/model-status/embed/status/all?hours=" + state.hours, {
      headers: { Accept: "application/json", Authorization: "Bearer " + token },
      cache: "no-store"
    }).then(function (response) {
      return response.json().then(function (body) {
        if (!response.ok) throw new Error(body.message || ("HTTP " + response.status));
        if (body.success === false) throw new Error(body.message || "状态数据加载失败");
        return body.data;
      });
    }).then(function (models) {
      state.models = Array.isArray(models) ? models : [];
      fillChannels();
      return loadDegradation().then(function () { render(); });
      el.updated.textContent = "最近 " + state.hours + " 小时 · 更新于 " + new Intl.DateTimeFormat(undefined, {
        dateStyle: "short", timeStyle: "medium"
      }).format(new Date());
      render();
    }).catch(function (error) {
      el.error.hidden = false;
      el.error.textContent = error.message === "administrator authentication required"
        ? "管理员身份校验失败，请刷新 Sub2API 后重新打开。"
        : "状态数据加载失败：" + error.message;
      state.models = [];
      render();
    }).finally(function () {
      setLoading(false);
    });
  }

  el.search.addEventListener("input", render);
  el.channel.addEventListener("change", render);
  el.window.addEventListener("change", loadData);
  el.refresh.addEventListener("click", loadData);
  if (el.degOnly) {
    el.degOnly.addEventListener("click", function () {
      state.degOnly = !state.degOnly;
      el.degOnly.setAttribute("aria-pressed", state.degOnly ? "true" : "false");
      el.degOnly.classList.toggle("active", state.degOnly);
      render();
    });
  }
  function handleMappingClick(event) {
    var button = event.target.closest("button[data-mapping-key]");
    if (button) openMappings(button.dataset.mappingKey);
  }

  el.grid.addEventListener("click", function (event) {
    var sortBtn = event.target.closest("button[data-rank-sort]");
    if (sortBtn) {
      state.rankSort = sortBtn.getAttribute("data-rank-sort");
      try { localStorage.setItem("ms_rank_sort", state.rankSort); } catch (_e) {}
      render();
      return;
    }
    var toggleBtn = event.target.closest("button[data-rank-toggle]");
    if (toggleBtn) {
      var name = toggleBtn.getAttribute("data-rank-toggle");
      state.rankExpanded[name] = !state.rankExpanded[name];
      render();
      return;
    }
    handleMappingClick(event);
    var row = event.target.closest("[data-details]");
    if (row) openDetails(row.getAttribute("data-details"));
  });
  el.grid.addEventListener("keydown", function (event) {
    if (event.key === "Enter" && event.target.classList && event.target.classList.contains("ms-cb-row")) {
      openDetails(event.target.getAttribute("data-details"));
    }
  });
  el.dialogBody.addEventListener("click", handleMappingClick);
  el.close.addEventListener("click", function () { el.dialog.close(); });
  el.mappingClose.addEventListener("click", function () { el.mappingDialog.close(); });
  el.dialog.addEventListener("click", function (event) {
    if (event.target === el.dialog) el.dialog.close();
  });
  el.mappingDialog.addEventListener("click", function (event) {
    if (event.target === el.mappingDialog) el.mappingDialog.close();
  });
  window.setInterval(function () {
    if (!document.hidden) loadData();
  }, 300000);
  window.setInterval(function () {
    if (!document.hidden) loadDegradation().then(render);
  }, 120000);
  loadData();
})();
