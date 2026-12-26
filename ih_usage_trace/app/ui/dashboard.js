/* Agents dashboard: HA data and service calls use the signed-in frontend session. */
(function () {
  'use strict';
  var $ = function (id) { return document.getElementById(id); };
  var cfg = null, samples = [], countdown = null, hass = null, history = {};
  var planRows = [], NS = 'http://www.w3.org/2000/svg';
  // The sections switch is the shared ih-segmented; each section is a panel that is shown or hidden.
  var seg = $('sections');
  function showSection(v) {
    ['usage', 'today', 'traces', 'weekly'].forEach(function (id) { $('panel-' + id).hidden = id !== v; });
    if (v === 'traces') window.dispatchEvent(new Event('resize'));
  }
  seg.addEventListener('change', function (e) { if (e.target === seg) showSection(seg.value); });

  function getHA() {
    try { return window.top.document.querySelector('home-assistant').hass || null; } catch (_) { return null; }
  }
  function state(id) { return hass && hass.states && hass.states[id]; }
  function number(s) { if (s === null || s === undefined || s === '' || s === 'unknown' || s === 'unavailable') return null; var n = Number(s); return Number.isFinite(n) ? n : null; }
  function value(id) { var x = state(id); return x ? number(x.state) : null; }
  function metric(id, n, suffix) { $(id).setAttribute('value', n === null ? '—' : (Math.round(n * 10) / 10) + suffix); }
  function resetText(id, entity) {
    var item = state(entity), raw = item && item.state, date = raw && new Date(raw);
    $(id).setAttribute('context', !raw || raw === 'unknown' || raw === 'unavailable' ? 'Reset time unavailable' : 'Resets ' + (date && !isNaN(date.getTime()) ? date.toLocaleString(undefined, {dateStyle: 'medium', timeStyle: 'short'}) : raw));
  }
  function resetEntity(id, suffix, reset) { return id && id.endsWith(suffix) ? id.slice(0, -suffix.length) + reset : ''; }
  function renderUsage() {
    if (!cfg) return;
    var latest = samples.length ? samples[samples.length - 1] : {}, week = value(cfg.week_entity), session = value(cfg.session_entity), pace = value(cfg.pace_entity);
    var usingSample = week === null || session === null || pace === null;
    if (week === null) week = number(latest.week); if (session === null) session = number(latest.session); if (pace === null) pace = number(latest.pace);
    $('usage-note').textContent = usingSample && latest.ts ? 'Some values use the last recorded sample from ' + new Date(latest.ts * 1000).toLocaleString() + '.' : usingSample ? 'Some usage values are unavailable.' : 'Live values from Home Assistant.';
    metric('week-used', week, '%'); metric('session-used', session, '%'); metric('week-pace', pace, ' pts');
    gauge('week-gauge', 'Week used', week, 0, 100, [[0,70,'good'],[70,90,'warning'],[90,100,'danger']]);
    gauge('session-gauge', 'Session used', session, 0, 100, [[0,70,'good'],[70,90,'warning'],[90,100,'danger']]);
    gauge('pace-gauge', 'Weekly pace', pace, -10, 10, [[-10,-1,'good'],[-1,0,'warning'],[0,10,'danger']]);
    drawHours();
    resetText('week-used', resetEntity(cfg.week_entity, '_week_usage', '_weekly_reset_time'));
    resetText('session-used', resetEntity(cfg.session_entity, '_session_usage', '_session_reset_time'));
  }
  var hoursLeft = null, hoursKey = '';
  // Scale of the hours gauge (Andrew 9 Dec 2026): 6 h by default, 24 h when more than 6 h is left, 1 h when under 1 h.
  function hoursMax(h) { return h !== null && h > 6 ? 24 : (h !== null && h < 1 ? 1 : 6); }
  function drawHours() {
    var max = hoursMax(hoursLeft), k = (hoursLeft === null ? '' : String(Math.round(hoursLeft * 240))) + '/' + max;
    if (k === hoursKey && $('hours-gauge').firstChild) return; hoursKey = k;
    gauge('hours-gauge', 'Hours until under pace', hoursLeft, 0, max, [[0, 0.5, 'good'], [0.5, 1, 'warning'], [1, max, 'danger']], 'h');
  }
  window.addEventListener('ih-clock', function (e) { hoursLeft = e.detail.hours; drawHours(); });
  function svg(tag, attrs, txt) { var n = document.createElementNS(NS, tag); Object.keys(attrs || {}).forEach(function (k) { n.setAttribute(k, attrs[k]); }); if (txt !== undefined) n.textContent = txt; return n; }
  function gauge(id, label, value, min, max, segments, unit) {
    var host = $(id); host.textContent = '';
    var chart = svg('svg', {viewBox:'0 0 200 112', role:'img', 'aria-label': label + (value === null ? ': no data' : ': ' + value + ', scale ' + min + ' to ' + max)});
    function point(v) { var angle = Math.PI + (v - min) / (max - min) * Math.PI; return [100 + 72 * Math.cos(angle), 92 + 72 * Math.sin(angle)]; }
    segments.forEach(function (seg) { if (seg[0] >= max) return; var a = point(seg[0]), b = point(Math.min(seg[1], max)); chart.appendChild(svg('path', {'class':'u-gauge-segment ' + seg[2], d:'M ' + a[0] + ' ' + a[1] + ' A 72 72 0 0 1 ' + b[0] + ' ' + b[1]})); });
    if (value !== null) { var tip = point(Math.max(min, Math.min(max, value))); chart.appendChild(svg('line', {'class':'u-gauge-needle',x1:100,y1:92,x2:tip[0],y2:tip[1]})); chart.appendChild(svg('circle', {'class':'u-gauge-hub',cx:100,cy:92,r:5})); }
    chart.appendChild(svg('text',{x:18,y:108},String(min) + (unit || ''))); chart.appendChild(svg('text',{x:182,y:108,'text-anchor':'end'},String(max) + (unit || '')));
    host.appendChild(chart);
  }
  function hasHistory(key) { return history[key] && history[key].some(function (r) { return r.value !== null; }); }
  function drawPace() {
    var host = $('pace-plot'); host.textContent = '';
    var rows = samples.filter(function (r) { return number(r.week) !== null; });
    if (!rows.length && !hasHistory('week')) { $('pace-chart-status').textContent = 'No usage history for the last seven days.'; return; }
    var W = 720, H = 220, left = 40, right = 12, top = 12, bottom = 30, end = Date.now() / 1000, start = end - 604800;
    var x = function (t) { return left + (t - start) / (end - start) * (W - left - right); };
    var y = function (n) { return top + (100 - Math.max(0, Math.min(100, n))) / 100 * (H - top - bottom); };
    var chart = svg('svg', {viewBox:'0 0 ' + W + ' ' + H, role:'img', 'aria-label':'Week usage and even pace over the last seven days'});
    [0,25,50,75,100].forEach(function (n) { chart.appendChild(svg('line', {'class':'u-grid',x1:left,x2:W-right,y1:y(n),y2:y(n)})); chart.appendChild(svg('text',{x:left-5,y:y(n)+4,'text-anchor':'end'}, n + '%')); });
    ['week', 'target'].forEach(function (key) {
      var path = '', pen = false, previous = null, recorded = hasHistory(key) ? history[key] : null;
      (recorded || samples).forEach(function (row) {
        var n = recorded ? number(row.value) : key === 'week' ? number(row.week) : (number(row.week) === null || number(row.pace) === null ? null : number(row.week) - number(row.pace));
        if (n === null || row.ts < start) { pen = false; previous = null; return; }
        if (!recorded && previous !== null && row.ts - previous > 900) pen = false;
        previous = row.ts;
        path += (pen ? 'L' : 'M') + x(row.ts).toFixed(1) + ' ' + y(n).toFixed(1); pen = true;
      });
      if (path) chart.appendChild(svg('path', {'class':'u-pace-line ' + (key === 'week' ? 'u-pace-used' : 'u-pace-target'),d:path}));
    });
    chart.appendChild(svg('text',{x:left,y:H-7},'7 days ago')); chart.appendChild(svg('text',{x:W-right,y:H-7,'text-anchor':'end'},'Now'));
    host.appendChild(chart); $('pace-chart-status').textContent = 'Solid line: week used. Dashed line: even pace. ' + (hasHistory('week') ? 'Uses Home Assistant history where available.' : 'Uses recorded Usage Trace samples.');
  }
  function parts(ts, zone) {
    var f = new Intl.DateTimeFormat('en-GB', {timeZone:zone || 'UTC', year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}), o = {};
    f.formatToParts(new Date(ts)).forEach(function (p) { o[p.type] = p.value; });
    return {date:o.year+'-'+o.month+'-'+o.day, time:o.hour+':'+o.minute};
  }
  // Today's plan: shared ih-filter-panel (search + Status / For / Type) driving a shared ih-table (cards on a phone).
  var planTable = $('plan-table'), planFilter = $('plan-filter'), planSig = '';
  var STATUS_CHIP = {Done: ['ok', 'Done'], Upcoming: ['unknown', 'Upcoming'], Attention: ['warning', 'Attention'], Skipped: ['off', 'Skipped']};
  var STATUS_RANK = {Attention: 0, Upcoming: 1, Skipped: 2, Done: 3};
  function whoList(r) { return r.who.split(',').map(function (x) { return x.trim(); }).filter(Boolean); }
  function chipFor(r) { var c = document.createElement('ih-chip'), spec = STATUS_CHIP[r.status] || ['unknown', r.status]; c.setAttribute('status', spec[0]); c.setAttribute('label', spec[1]); return c; }
  planTable.columns = [
    {key: 'time', label: 'Time'},
    {key: 'what', label: 'Task', primary: true},
    {key: 'status', label: 'Status', chip: true, sortValue: function (r) { return STATUS_RANK[r.status] === undefined ? 9 : STATUS_RANK[r.status]; }, text: function (r) { return r.status; }, render: chipFor},
    {key: 'who', label: 'For'},
    {key: 'kind', label: 'Type'}
  ];
  planTable.rowId = function (r) { return r.time + '|' + r.what + '|' + r.who + '|' + r.kind; };
  planTable.matchers = {status: function (r, v) { return r.status === v; }, who: function (r, v) { return whoList(r).indexOf(v) >= 0; }, kind: function (r, v) { return r.kind === v; }};
  planTable.detail = function (r) { return window.IHElements.kv([['Time', r.time], ['Task', r.what], ['Status', r.status], ['For', r.who || '—'], ['Type', r.kind || '—']]); };
  function uniq(list) { return list.filter(function (v, i) { return v && list.indexOf(v) === i; }).sort(); }
  function planFields() {
    function opts(vals) { return vals.map(function (v) { return {value: v, label: v}; }); }
    planFilter.fields = [
      {key: 'status', label: 'Status', all: 'All statuses', options: opts(uniq(planRows.map(function (r) { return r.status; })))},
      {key: 'who', label: 'For', all: 'Everyone', options: opts(uniq([].concat.apply([], planRows.map(whoList))))},
      {key: 'kind', label: 'Type', all: 'All types', options: opts(uniq(planRows.map(function (r) { return r.kind; })))}
    ];
  }
  function updatePlan() {
    var source = state('sensor.claude_day_plan');
    if (!hass || !source || ['unknown','unavailable'].indexOf(source.state) >= 0 || !Array.isArray(source.attributes.rows)) {
      planRows = []; planTable.setAttribute('empty', 'Day plan unavailable in Home Assistant.'); planTable.rows = []; return;
    }
    var zone = hass.config && hass.config.time_zone, now = parts(Date.now(), zone);
    planRows = source.attributes.rows.filter(function (r) { return r && !(r.kind === 'check' && /\(overdue since [^)]+\)\s*$/.test(String(r.what || ''))) && (!r.auto || (state(r.auto) && state(r.auto).state === 'on')); }).map(function (r) {
      var time = r.time || (r.time_entity && state(r.time_entity) ? String(state(r.time_entity).state).slice(0,5) : ''), auto = r.auto && state(r.auto), last = auto && auto.attributes.last_triggered, done = r.done;
      if (done == null) { var t = last && !isNaN(Date.parse(last)) ? parts(last, zone) : null; done = !!t && t.date === now.date && t.time >= time; }
      return {time:time || 'today', what:String(r.what || ''), who:String(r.who || ''), kind:String(r.kind || ''), status:done ? 'Done' : (!time || time > now.time) ? 'Upcoming' : r.kind === 'backup' ? 'Attention' : 'Skipped'};
    });
    // The panel's fields setter rebuilds the selects (and so clears them): only call it when the choices changed.
    var sig = JSON.stringify([uniq(planRows.map(function (r) { return r.status; })), uniq([].concat.apply([], planRows.map(whoList))), uniq(planRows.map(function (r) { return r.kind; }))]);
    if (sig !== planSig) { planSig = sig; planFields(); }
    planTable.setAttribute('empty', 'No planned items.');
    planTable.rows = planRows;
  }
  function updateHass() { hass = getHA(); renderUsage(); updatePlan(); }
  function getJSON(path) { return fetch(path, {cache:'no-store'}).then(function (r) { if (!r.ok) throw new Error('request failed'); return r.json(); }); }
  function loadHistory() {
    if (!hass || typeof hass.callApi !== 'function' || !cfg || !cfg.week_entity) return;
    var start = new Date(Date.now() - 604800000).toISOString(), end = new Date().toISOString();
    function one(entity) {
      var path = 'history/period/' + encodeURIComponent(start) + '?end_time=' + encodeURIComponent(end) + '&filter_entity_id=' + encodeURIComponent(entity) + '&significant_changes_only=0&minimal_response&no_attributes';
      return hass.callApi('GET', path).then(function (result) {
        var rows = Array.isArray(result) && Array.isArray(result[0]) ? result[0] : [];
        return rows.map(function (r) { return {ts:Date.parse(r.last_changed || r.last_updated)/1000, value:number(r.state)}; }).filter(function (r) { return Number.isFinite(r.ts); });
      }).catch(function () { return []; });
    }
    Promise.all([one(cfg.week_entity), one('sensor.claude_week_target')]).then(function (result) {
      history = {week:result[0], target:result[1]}; drawPace();
    });
  }
  function load() {
    Promise.all([getJSON('api/dashboard-config').catch(function () { return null; }), getJSON('api/series?since=' + Math.floor(Date.now()/1000-604800)).catch(function () { return null; }), getJSON('api/countdown').catch(function () { return null; })]).then(function (r) {
      cfg = r[0]; samples = r[1] && r[1].series || []; countdown = r[2]; updateHass();
      if (r[1]) drawPace(); else $('pace-chart-status').textContent = 'Could not load usage data.';
      loadHistory();
    });
  }
  document.querySelector('ih-tools-menu').addEventListener('ih-action', function (e) { if (e.detail.action === 'check') { updateHass(); load(); } });
  updateHass(); load(); setInterval(load, 120000); setInterval(updateHass, 15000);
}());
