/* Agents dashboard: HA data and service calls use the signed-in frontend session. */
(function () {
  'use strict';
  var $ = function (id) { return document.getElementById(id); };
  var cfg = null, samples = [], countdown = null, hass = null;
  var planRows = [], NS = 'http://www.w3.org/2000/svg';
  var panels = ['usage', 'today', 'message', 'traces'].map(function (id) { return $('panel-' + id); });
  var tabs = window.IHUI.tabs($('dashboard-tabs'), panels);
  $('tab-traces').addEventListener('click', function () { window.dispatchEvent(new Event('resize')); });

  function getHA() {
    try { return window.top.document.querySelector('home-assistant').hass || null; } catch (_) { return null; }
  }
  function state(id) { return hass && hass.states && hass.states[id]; }
  function number(s) { if (s === null || s === undefined || s === '' || s === 'unknown' || s === 'unavailable') return null; var n = Number(s); return Number.isFinite(n) ? n : null; }
  function value(id) { var x = state(id); return x ? number(x.state) : null; }
  function metric(id, n, suffix) { $(id).textContent = n === null ? '—' : (Math.round(n * 10) / 10) + suffix; }
  function resetText(id, entity) {
    var item = state(entity), raw = item && item.state, date = raw && new Date(raw);
    $(id).textContent = !raw || raw === 'unknown' || raw === 'unavailable' ? 'Reset time unavailable' : 'Resets ' + (date && !isNaN(date.getTime()) ? date.toLocaleString(undefined, {dateStyle: 'medium', timeStyle: 'short'}) : raw);
  }
  function resetEntity(id, suffix, reset) { return id && id.endsWith(suffix) ? id.slice(0, -suffix.length) + reset : ''; }
  function renderUsage() {
    if (!cfg) return;
    var latest = samples.length ? samples[samples.length - 1] : {}, week = value(cfg.week_entity), session = value(cfg.session_entity), pace = value(cfg.pace_entity);
    var usingSample = week === null || session === null || pace === null;
    if (week === null) week = number(latest.week); if (session === null) session = number(latest.session); if (pace === null) pace = number(latest.pace);
    $('usage-note').textContent = usingSample && latest.ts ? 'Some values use the last recorded sample from ' + new Date(latest.ts * 1000).toLocaleString() + '.' : usingSample ? 'Some usage values are unavailable.' : 'Live values from Home Assistant.';
    metric('week-used', week, '%'); metric('session-used', session, '%'); metric('week-pace', pace, ' points');
    $('week-progress').value = Math.max(0, Math.min(100, week || 0)); $('session-progress').value = Math.max(0, Math.min(100, session || 0));
    $('week-progress').hidden = week === null; $('session-progress').hidden = session === null;
    metric('hours-pace', countdown && countdown.state !== 'no_data' ? number(countdown.hours_until_under) : null, ' h');
    resetText('week-reset', resetEntity(cfg.week_entity, '_week_usage', '_weekly_reset_time'));
    resetText('session-reset', resetEntity(cfg.session_entity, '_session_usage', '_session_reset_time'));
  }
  function svg(tag, attrs, txt) { var n = document.createElementNS(NS, tag); Object.keys(attrs || {}).forEach(function (k) { n.setAttribute(k, attrs[k]); }); if (txt !== undefined) n.textContent = txt; return n; }
  function drawPace() {
    var host = $('pace-plot'); host.textContent = '';
    var rows = samples.filter(function (r) { return number(r.week) !== null; });
    if (!rows.length) { $('pace-chart-status').textContent = 'No usage samples for the last seven days.'; return; }
    var W = 720, H = 220, left = 40, right = 12, top = 12, bottom = 30, end = Date.now() / 1000, start = end - 604800;
    var x = function (t) { return left + (t - start) / (end - start) * (W - left - right); };
    var y = function (n) { return top + (100 - Math.max(0, Math.min(100, n))) / 100 * (H - top - bottom); };
    var chart = svg('svg', {viewBox:'0 0 ' + W + ' ' + H, role:'img', 'aria-label':'Week usage and even pace over the last seven days'});
    [0,25,50,75,100].forEach(function (n) { chart.appendChild(svg('line', {'class':'u-grid',x1:left,x2:W-right,y1:y(n),y2:y(n)})); chart.appendChild(svg('text',{x:left-5,y:y(n)+4,'text-anchor':'end'}, n + '%')); });
    ['week', 'target'].forEach(function (key) {
      var path = '', pen = false, previous = null;
      samples.forEach(function (row) {
        var n = key === 'week' ? number(row.week) : (number(row.pace) === null ? null : number(row.week) - number(row.pace));
        if (n === null || row.ts < start) { pen = false; previous = null; return; }
        if (previous !== null && row.ts - previous > 900) pen = false;
        previous = row.ts;
        path += (pen ? 'L' : 'M') + x(row.ts).toFixed(1) + ' ' + y(n).toFixed(1); pen = true;
      });
      if (path) chart.appendChild(svg('path', {'class':'u-pace-line ' + (key === 'week' ? 'u-pace-used' : 'u-pace-target'),d:path}));
    });
    chart.appendChild(svg('text',{x:left,y:H-7},'7 days ago')); chart.appendChild(svg('text',{x:W-right,y:H-7,'text-anchor':'end'},'Now'));
    host.appendChild(chart); $('pace-chart-status').textContent = 'Solid line: week used. Dashed line: even pace. Gaps mean data was unavailable.';
  }
  function parts(ts, zone) {
    var f = new Intl.DateTimeFormat('en-GB', {timeZone:zone || 'UTC', year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}), o = {};
    f.formatToParts(new Date(ts)).forEach(function (p) { o[p.type] = p.value; });
    return {date:o.year+'-'+o.month+'-'+o.day, time:o.hour+':'+o.minute};
  }
  function updatePlan() {
    var source = state('sensor.claude_day_plan');
    if (!hass || !source || ['unknown','unavailable'].indexOf(source.state) >= 0 || !Array.isArray(source.attributes.rows)) {
      planRows = []; $('plan-message').textContent = 'Day plan unavailable in Home Assistant.'; $('plan-table').hidden = true; return;
    }
    var zone = hass.config && hass.config.time_zone, now = parts(Date.now(), zone);
    planRows = source.attributes.rows.filter(function (r) { return r && !(r.kind === 'check' && /\(overdue since [^)]+\)\s*$/.test(String(r.what || ''))) && (!r.auto || (state(r.auto) && state(r.auto).state === 'on')); }).map(function (r) {
      var time = r.time || (r.time_entity && state(r.time_entity) ? String(state(r.time_entity).state).slice(0,5) : ''), auto = r.auto && state(r.auto), last = auto && auto.attributes.last_triggered, done = r.done;
      if (done == null) { var t = last && !isNaN(Date.parse(last)) ? parts(last, zone) : null; done = !!t && t.date === now.date && t.time >= time; }
      return {time:time || 'today', what:String(r.what || ''), who:String(r.who || ''), kind:String(r.kind || ''), status:done ? 'Done' : (!time || time > now.time) ? 'Upcoming' : r.kind === 'backup' ? 'Attention' : 'Skipped'};
    }).sort(function (a,b) { return a.time.localeCompare(b.time); });
    [['plan-status','status','All statuses'], ['plan-who','who','Everyone'], ['plan-kind','kind','All types']].forEach(function (spec) {
      var select = $(spec[0]), current = select.value, values = [];
      planRows.forEach(function (r) { (spec[1] === 'who' ? r.who.split(',') : [r[spec[1]]]).forEach(function (v) { v = v.trim(); if (v && values.indexOf(v) < 0) values.push(v); }); });
      select.textContent = ''; var all = document.createElement('option'); all.value = ''; all.textContent = spec[2]; select.appendChild(all);
      values.sort().forEach(function (v) { var option = document.createElement('option'); option.value = v; option.textContent = v; select.appendChild(option); });
      if (values.indexOf(current) >= 0) select.value = current;
    });
    renderPlan();
  }
  function renderPlan() {
    var q = $('plan-search').value.trim().toLowerCase(), status = $('plan-status').value, who = $('plan-who').value, kind = $('plan-kind').value;
    var rows = planRows.filter(function (r) { return (!q || [r.time,r.what,r.who,r.status,r.kind].join(' ').toLowerCase().indexOf(q) >= 0) && (!status || r.status === status) && (!who || r.who.split(',').map(function(x){return x.trim();}).indexOf(who) >= 0) && (!kind || r.kind === kind); });
    var tbody = $('plan-table').tBodies[0]; tbody.textContent = '';
    rows.forEach(function (r) { var tr = document.createElement('tr'); [r.time,r.what,r.who,r.status,r.kind].forEach(function (v) { var td = document.createElement('td'); td.textContent = v; tr.appendChild(td); }); tbody.appendChild(tr); });
    $('plan-table').hidden = !rows.length; $('plan-message').textContent = rows.length ? rows.length + (rows.length === 1 ? ' item' : ' items') : 'No planned items match.';
  }
  function updateHass() { hass = getHA(); renderUsage(); updatePlan(); }
  function getJSON(path) { return fetch(path, {cache:'no-store'}).then(function (r) { if (!r.ok) throw new Error('request failed'); return r.json(); }); }
  function load() {
    Promise.all([getJSON('api/dashboard-config').catch(function () { return null; }), getJSON('api/series?since=' + Math.floor(Date.now()/1000-604800)).catch(function () { return null; }), getJSON('api/countdown').catch(function () { return null; })]).then(function (r) {
      cfg = r[0]; samples = r[1] && r[1].series || []; countdown = r[2]; updateHass();
      if (r[1]) drawPace(); else $('pace-chart-status').textContent = 'Could not load usage data.';
    });
  }
  ['plan-search','plan-status','plan-who','plan-kind'].forEach(function (id) { $(id).addEventListener(id === 'plan-search' ? 'input' : 'change', renderPlan); });
  $('plan-clear').addEventListener('click', function () { ['plan-search','plan-status','plan-who','plan-kind'].forEach(function (id) { $(id).value = ''; }); renderPlan(); });
  var text = $('message-text'), send = $('message-send'), status = $('message-status');
  function updateMessage() { $('message-count').textContent = text.value.length + ' / 4000'; send.disabled = !text.value.trim() || text.value.length > 4000; }
  text.addEventListener('input', updateMessage);
  send.addEventListener('click', async function () {
    var h = getHA(), message = text.value.trim(); if (!message || message.length > 4000) return;
    if (!h || !h.connection) { status.textContent = 'Home Assistant is unavailable. Your message is still here.'; return; }
    send.disabled = true; status.textContent = 'Sending…';
    try {
      var result = await h.connection.sendMessagePromise({type:'call_service',domain:'shell_command',service:'assistant_tell',service_data:{key:'clara',text:message},return_response:true});
      var response = result && result.response || {}, output = String(response.stdout || '').trim();
      if (response.returncode !== 0 || !/^OK/.test(output)) throw new Error('The message was not accepted.');
      if (text.value.trim() === message) text.value = ''; status.textContent = 'Sent.';
    } catch (e) { status.textContent = 'Could not send. Your message is still here.'; }
    updateMessage();
  });
  updateHass(); load(); setInterval(load, 120000); setInterval(updateHass, 15000); updateMessage();
}());
