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

  var state = { models: [], loading: false, selectedModel: null, hours: 24 };
  var el = {
    updated: document.getElementById("ms-updated"),
    search: document.getElementById("ms-search"),
    window: document.getElementById("ms-window"),
    channel: document.getElementById("ms-channel"),
    refresh: document.getElementById("ms-refresh"),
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
    close: document.getElementById("ms-close")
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

  function latencyMetrics(status) {
    var first = Number(status.recent_avg_first_response_time || 0);
    var speed = Number(status.recent_avg_output_token_speed || 0);
    return '<div class="ms-latency"><span>近期平均首字延迟：' +
      (first > 0 ? (first / 1000).toFixed(2).replace(/0+$/, "").replace(/\.$/, "") + " s" : "-") +
      '</span><span>近期平均输出速度：' +
      (speed > 0 ? (speed >= 10 ? Math.round(speed) : speed.toFixed(1).replace(/\.0$/, "")) + " token/s" : "-") +
      "</span></div>";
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

  function mappingSummary(mappings) {
    var rows = Array.isArray(mappings) ? mappings : [];
    if (!rows.length) return "直连";
    return rows.map(function (mapping) {
      return escapeHtml(mapping.mapping_label || "直连") + " · " + number(mapping.total_requests) + " 次";
    }).join("，");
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
    return '<article class="ms-card">' +
      '<div class="ms-card-head"><div><h2 class="ms-card-title">' + escapeHtml(model.display_name || model.model_name) + '</h2>' +
      '<div class="ms-card-subtitle">' + subtitle + '</div></div>' +
      '<div class="ms-card-actions"><span class="ms-status ' + info.className + '">' + info.label + '</span>' +
      '<button class="ms-icon-button" type="button" data-details="' + escapeHtml(model.model_name) + '" title="查看渠道详情" aria-label="查看 ' + escapeHtml(model.model_name) + ' 的渠道详情">' +
      '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7-10-7-10-7Z"/><circle cx="12" cy="12" r="3"/></svg></button></div></div>' +
      '<div class="ms-metrics">' +
      '<div class="ms-metric"><div class="ms-metric-label">总请求</div><div class="ms-metric-value">' + number(shown.total_requests) + '</div></div>' +
      '<div class="ms-metric"><div class="ms-metric-label">成功率</div><div class="ms-metric-value">' + percent(shown.success_rate) + '</div></div>' +
      '<div class="ms-metric"><div class="ms-metric-label">成功</div><div class="ms-metric-value">' + number(shown.success_count) + '</div></div>' +
      '<div class="ms-metric"><div class="ms-metric-label">错误</div><div class="ms-metric-value">' + number(shown.error_count) + '</div></div></div>' +
      tokenMetrics(shown) +
      '<div class="ms-mapping"><span class="ms-mapping-label">映射</span><span>' + mappingSummary(shown.mappings) + '</span></div>' +
      timeline(shown.slot_data) +
      latencyMetrics(shown) +
      '<div class="ms-card-foot"><span>' + (selected ? '渠道状态：' + escapeHtml(selected.account_status) : '最近请求：' + escapeHtml(formatTime(model.last_request_at))) + '</span>' +
      '<span>窗口：' + state.hours + ' 小时</span></div></article>';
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
      return matchesName && matchesChannel;
    });
  }

  function render() {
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
    el.empty.hidden = shown.length > 0;
    el.empty.textContent = state.models.length ? "没有符合筛选条件的模型" : "当前统计窗口内没有模型请求记录";
  }

  function accountCard(channel) {
    var info = statusInfo(channel.current_status);
    return '<article class="ms-card"><div class="ms-card-head"><div>' +
      '<h3 class="ms-card-title">' + escapeHtml(channel.channel_name) + '</h3>' +
      '<div class="ms-card-subtitle">' + escapeHtml(channel.platform || "-") +
      (channel.channel_id == null ? "" : " · 渠道 ID #" + escapeHtml(channel.channel_id)) + '</div></div>' +
      '<span class="ms-status ' + info.className + '">' + info.label + '</span></div>' +
      '<div class="ms-card-subtitle">账号状态：' + escapeHtml(channel.account_status || "未知") + '</div>' +
      '<div class="ms-metrics">' +
      '<div class="ms-metric"><div class="ms-metric-label">总请求</div><div class="ms-metric-value">' + number(channel.total_requests) + '</div></div>' +
      '<div class="ms-metric"><div class="ms-metric-label">成功率</div><div class="ms-metric-value">' + percent(channel.success_rate) + '</div></div>' +
      '<div class="ms-metric"><div class="ms-metric-label">成功</div><div class="ms-metric-value">' + number(channel.success_count) + '</div></div>' +
      '<div class="ms-metric"><div class="ms-metric-label">错误</div><div class="ms-metric-value">' + number(channel.error_count) + '</div></div></div>' +
      tokenMetrics(channel) +
      '<div class="ms-mapping"><span class="ms-mapping-label">映射</span><span>' + mappingSummary(channel.mappings) + '</span></div>' +
      timeline(channel.slot_data) +
      latencyMetrics(channel) +
      '<div class="ms-card-foot"><span>最近请求：' + escapeHtml(formatTime(channel.last_request_at)) + '</span><span>' + state.hours + ' 小时</span></div></article>';
  }

  function openDetails(modelName) {
    var model = state.models.find(function (entry) { return entry.model_name === modelName; });
    if (!model) return;
    state.selectedModel = modelName;
    el.dialogTitle.textContent = model.display_name || model.model_name;
    el.dialogSummary.textContent = (model.channels || []).length + " 个渠道 · " +
      number(model.total_requests) + " 次请求 · 成功率 " + percent(model.success_rate) +
      " · " + (model.mappings || []).length + " 种映射 · " + formatTokens(model.total_tokens) + " Token";
    el.dialogBody.innerHTML = (model.channels || []).length
      ? model.channels.map(accountCard).join("")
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
  el.grid.addEventListener("click", function (event) {
    var button = event.target.closest("button[data-details]");
    if (button) openDetails(button.dataset.details);
  });
  el.close.addEventListener("click", function () { el.dialog.close(); });
  el.dialog.addEventListener("click", function (event) {
    if (event.target === el.dialog) el.dialog.close();
  });
  window.setInterval(function () {
    if (!document.hidden) loadData();
  }, 300000);
  loadData();
})();
