/* ih_usage_trace page: chart of session % and week % with event lanes. Talks to api/ on the ingress server (read only).
   No markup is built from text: every node is made with createElement(NS) and textContent. */
(function () {
  'use strict';
  var NS = 'http://www.w3.org/2000/svg';
  var $ = function (id) { return document.getElementById(id); };
  var KNOWN = { 'assistant': 'var(--u-src-assistant)', 'worker': 'var(--u-src-worker)', 'task-channel': 'var(--u-src-task-channel)', 'inbox-sort': 'var(--u-src-inbox-sort)' };
  var SPARE = ['var(--u-src-other)', 'var(--u-src-other2)', 'var(--ih-muted)'];
  var st = { series: [], jumps: [], events: [], sources: [], threshold: 2, mode: '', view: null, geo: null, since: 0 };
  var Z = window.UsageZoom;

  function el(tag, attrs, kids) {
    var n = document.createElement(tag), k;
    for (k in (attrs || {})) { if (k === 'text') n.textContent = attrs[k]; else if (attrs[k] !== null && attrs[k] !== undefined) n.setAttribute(k, attrs[k]); }
    (kids || []).forEach(function (c) { if (c) n.appendChild(c); });
    return n;
  }
  function svg(tag, attrs, text) {
    var n = document.createElementNS(NS, tag), k;
    for (k in (attrs || {})) n.setAttribute(k, attrs[k]);
    if (text !== undefined) n.textContent = text;
    return n;
  }
  function clear(n) { while (n.firstChild) n.removeChild(n.firstChild); }
  function api(path) {
    return fetch('api' + path, { cache: 'no-store' }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (d) { if (!r.ok) throw new Error(d.error || ('Error ' + r.status)); return d; });
    });
  }
  function fmt(ts) { return new Date(ts * 1000).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }); }
  function len(s) {
    if (s < 90) return Math.round(s) + ' s';
    if (s < 5400) return Math.round(s / 60) + ' min';
    return (s / 3600).toFixed(1) + ' h';
  }
  function colour(source) {
    if (KNOWN[source]) return KNOWN[source];
    var others = st.sources.filter(function (s) { return !KNOWN[s]; });
    return SPARE[Math.min(others.indexOf(source), SPARE.length - 1)] || SPARE[0];
  }
  // Filters: the shared ih-filter-panel. Period is one of its selects; its neutral option is the default, "Last 24 hours".
  var PERIODS = [['3600', 'Last hour'], ['21600', 'Last 6 hours'], ['259200', 'Last 3 days'], ['604800', 'Last 7 days'], ['2592000', 'Last 30 days'], ['0', 'All kept']];
  var panel = $('events-filter'), fieldSig = '';
  function fv() { return panel.values ? panel.values() : { search: '', source: '', period: '' }; }
  function period() { var v = fv().period; return v === '' || v === undefined ? 86400 : (parseInt(v, 10) || 0); }
  function nowTs() { return Math.floor(Date.now() / 1000); }
  // Limits of the loaded data. Pan and zoom stay inside them.
  function bounds() {
    var now = nowTs(), min = st.since;
    if (!min) min = st.series.length ? st.series[0].ts : now - 86400;
    st.events.forEach(function (e) { if (!st.since && e.start < min) min = e.start; });
    return { min: Math.min(min, now - Z.MIN_SPAN), max: now };
  }
  // The visible window: the user's pan/zoom view, else the Period preset ending now.
  function win() {
    var b = bounds();
    if (st.view) return Z.clamp(st.view, b.min, b.max);
    return { from: period() ? Math.max(b.min, b.max - period()) : b.min, to: b.max };
  }
  function overlaps(e, w) { return e.shown_end >= w.from && e.start <= w.to; }
  function matches(e) {
    var v = fv(), q = v.search.trim().toLowerCase(), s = v.source;
    if (s && e.source !== s) return false;
    if (q && (e.label + ' ' + e.ref).toLowerCase().indexOf(q) < 0) return false;
    return true;
  }

  function showTip(html, x, y) {
    var tip = $('tip'), box = $('plot').getBoundingClientRect(), host = tip.offsetParent ? tip.offsetParent.getBoundingClientRect() : box;
    clear(tip);
    html.forEach(function (line) { tip.appendChild(el('div', { text: line })); });
    tip.hidden = false;
    var left = Math.min(Math.max(4, x - host.left + 12), Math.max(4, host.width - tip.offsetWidth - 4));
    tip.style.left = left + 'px';
    tip.style.top = Math.max(4, y - host.top + 12) + 'px';
  }
  function hideTip() { $('tip').hidden = true; }

  function legend(lanes) {
    var ul = $('legend');
    clear(ul);
    ul.appendChild(el('li', {}, [el('span', { 'class': 'u-swatch', 'data-k': 'session' }), el('span', { text: 'Session %' })]));
    ul.appendChild(el('li', {}, [el('span', { 'class': 'u-swatch', 'data-k': 'week' }), el('span', { text: 'Week %' })]));
    lanes.forEach(function (s) {
      var sw = el('span', { 'class': 'u-swatch' });
      sw.style.background = colour(s);
      ul.appendChild(el('li', {}, [sw, el('span', { text: s })]));
    });
    ul.appendChild(el('li', {}, [el('span', { 'class': 'u-swatch', 'data-k': 'jump' }), el('span', { text: 'Unattributed jump' })]));
  }

  function draw() {
    var host = $('plot'), w = win();
    var evs = st.events.filter(matches);
    var src = fv().source, lanes = st.sources.filter(function (s) { return !src || s === src; });
    var from = w.from, to = w.to;
    var W = Math.max(320, host.clientWidth || 640), small = W < 520;
    var m = { l: 36, r: 10, t: 10, b: 22 }, ph = small ? 170 : 220, lane = 22, H = m.t + ph + m.b + 8 + lanes.length * lane;
    var pw = W - m.l - m.r;
    st.geo = { W: W, l: m.l, pw: pw };
    var maxv = 10;
    st.series.forEach(function (p) { maxv = Math.max(maxv, p.session || 0, p.week || 0); });
    maxv = Math.min(100, Math.ceil(maxv / 10) * 10);
    var X = function (t) { return m.l + (t - from) / Math.max(1, to - from) * pw; };
    var Y = function (v) { return m.t + ph - v / maxv * ph; };
    var s = svg('svg', { viewBox: '0 0 ' + W + ' ' + H, role: 'img', 'aria-label': 'Claude session and week usage percent over time with event bands. The same data is in the tables below.' });
    var g;
    for (g = 0; g <= 4; g++) {
      var v = maxv / 4 * g;
      s.appendChild(svg('line', { 'class': 'u-grid', x1: m.l, x2: W - m.r, y1: Y(v), y2: Y(v) }));
      s.appendChild(svg('text', { x: m.l - 6, y: Y(v) + 4, 'text-anchor': 'end' }, Math.round(v) + '%'));
    }
    for (g = 0; g <= (small ? 3 : 5); g++) {
      var t = from + (to - from) / (small ? 3 : 5) * g;
      var span = to - from, opt = span < 259200 ? { hour: '2-digit', minute: '2-digit' } : { day: 'numeric', month: 'short' };
      if (span < 1200) opt.second = '2-digit';
      if (span >= 21600 && span < 259200) { opt.day = 'numeric'; opt.month = 'short'; }
      s.appendChild(svg('text', { x: Math.min(W - m.r - 30, Math.max(m.l, X(t) - 30)), y: m.t + ph + 15 }, new Date(t * 1000).toLocaleString(undefined, opt)));
    }
    // faint full-height shading so a band can be matched to the line; identity comes from the lane and the label
    evs.forEach(function (e) {
      var x1 = Math.max(m.l, X(e.start)), x2 = Math.min(W - m.r, X(e.shown_end));
      if (x2 < m.l || x1 > W - m.r) return;
      var r = svg('rect', { 'class': 'u-shade', x: x1, y: m.t, width: Math.max(2, x2 - x1), height: ph });
      r.style.fill = colour(e.source);
      s.appendChild(r);
    });
    var clipId = 'u-clip';
    var defs = svg('defs', {}), cp = svg('clipPath', { id: clipId });
    cp.appendChild(svg('rect', { x: m.l, y: m.t, width: pw, height: ph }));
    defs.appendChild(cp);
    s.appendChild(defs);
    ['week', 'session'].forEach(function (k) {
      var d = '', pen = false;
      st.series.forEach(function (p) {
        if (p[k] === null || p.ts < from - (to - from) || p.ts > to + (to - from)) return;
        d += (pen ? 'L' : 'M') + X(p.ts).toFixed(1) + ' ' + Y(p[k]).toFixed(1);
        pen = true;
      });
      if (d) s.appendChild(svg('path', { 'class': 'u-line', 'data-k': k, d: d, 'clip-path': 'url(#' + clipId + ')' }));
    });
    st.jumps.forEach(function (j) {
      if (j.ts < from || j.ts > to) return;
      var yv = (st.series.filter(function (p) { return p.ts === j.ts; })[0] || {})[j.metric];
      var c = svg('circle', { 'class': 'u-jump', cx: X(j.ts), cy: Y(yv === undefined || yv === null ? 0 : yv), r: 6 });
      c.appendChild(svg('title', {}, 'Unattributed ' + j.metric + ' rise of ' + j.rise + ' points at ' + fmt(j.ts)));
      s.appendChild(c);
    });
    // event lanes
    lanes.forEach(function (src, i) {
      var y = m.t + ph + m.b + 8 + i * lane - 14;
      evs.filter(function (e) { return e.source === src; }).forEach(function (e) {
        var x1 = Math.max(m.l, X(e.start)), x2 = Math.min(W - m.r, X(e.shown_end));
        if (x2 < m.l || x1 > W - m.r) return;
        var r = svg('rect', { 'class': 'u-band', x: x1, y: y, width: Math.max(6, x2 - x1), height: lane - 4, rx: 3, tabindex: 0,
          'aria-label': e.source + ': ' + e.label + ', ' + fmt(e.start) + ', ' + (e.end === null ? 'still open' : len(e.end - e.start)) });
        r.style.fill = colour(src);
        var lines = [e.source + ': ' + e.label, fmt(e.start) + ' for ' + (e.end === null ? 'unknown time (no end received)' : len(e.end - e.start))].concat(e.ref ? ['ref ' + e.ref] : []);
        r.addEventListener('mousemove', function (ev) { ev.stopPropagation(); showTip(lines, ev.clientX, ev.clientY); });
        r.addEventListener('mouseleave', hideTip);
        r.addEventListener('focus', function () { var b = r.getBoundingClientRect(); showTip(lines, b.left, b.bottom); });
        r.addEventListener('blur', hideTip);
        s.appendChild(r);
      });
    });
    // crosshair
    var cross = svg('line', { 'class': 'u-cross', y1: m.t, y2: m.t + ph, visibility: 'hidden' });
    s.appendChild(cross);
    var hit = svg('rect', { x: m.l, y: m.t, width: pw, height: ph, fill: 'transparent' });
    hit.addEventListener('mousemove', function (ev) {
      var box = s.getBoundingClientRect(), px = (ev.clientX - box.left) / box.width * W, t = from + (px - m.l) / pw * (to - from);
      var near = null;
      st.series.forEach(function (p) { if (p.ts >= from && p.ts <= to && (!near || Math.abs(p.ts - t) < Math.abs(near.ts - t))) near = p; });
      if (!near) return;
      cross.setAttribute('x1', X(near.ts)); cross.setAttribute('x2', X(near.ts)); cross.setAttribute('visibility', 'visible');
      showTip([fmt(near.ts), 'Session ' + (near.session === null ? 'n/a' : near.session + '%'), 'Week ' + (near.week === null ? 'n/a' : near.week + '%')], ev.clientX, ev.clientY);
    });
    hit.addEventListener('mouseleave', function () { cross.setAttribute('visibility', 'hidden'); hideTip(); });
    s.insertBefore(hit, cross);
    clear(host);
    host.appendChild(s);
    legend(lanes);
    $('chart-note').textContent = st.series.length ? 'Drag to pan, pinch or scroll to zoom (down to 10 minutes). Usage is sampled about every 5 minutes, so an event is matched to a rise by time window. Hover or focus a band for its label.' : 'No usage samples yet. The first one arrives within 5 minutes of the add-on starting.';
  }

  var evTable = $('events'), jumpTable = $('jumps');
  evTable.columns = [
    { key: 'start', label: 'Start', render: function (e) { return fmt(e.start); } },
    { key: 'source', label: 'Source' },
    { key: 'label', label: 'Label', primary: true },
    { key: 'ref', label: 'Reference' },
    { key: 'length', label: 'Length', sortValue: function (e) { return e.end === null ? 1e12 : e.end - e.start; }, render: function (e) { return e.end === null ? 'open' : len(e.end - e.start); } }
  ];
  evTable.rowId = function (e) { return e.id !== undefined ? e.id : e.source + '|' + e.ref + '|' + e.start; };
  jumpTable.columns = [
    { key: 'ts', label: 'Time', primary: true, render: function (j) { return fmt(j.ts); } },
    { key: 'measure', label: 'Measure', render: function (j) { return j.metric === 'session' ? 'Session' : 'Week'; } },
    { key: 'rise', label: 'Rise (points)', render: function (j) { return '+' + j.rise; } }
  ];
  jumpTable.rowId = function (j) { return j.metric + '|' + j.ts; };
  function fillTables() {
    var w = win(), from = w.from;
    evTable.rows = st.events.filter(matches).filter(function (e) { return overlaps(e, w); });
    jumpTable.rows = st.jumps.filter(function (j) { return j.ts >= from && j.ts <= w.to; });
  }

  function render() { fillTables(); draw(); }

  // Countdown tile. The server sends an absolute target time; the browser ticks it every second and corrects for a clock that is off
  // (offset = server time - browser time at the moment of the reply). Re-synced by load().
  var cd = null, offset = 0;
  function dhms(sec) {
    var d = Math.floor(sec / 86400), h = Math.floor(sec % 86400 / 3600), m = Math.floor(sec % 3600 / 60), s = Math.floor(sec % 60);
    return (d ? d + 'd ' : '') + (d || h ? h + 'h ' : '') + m + 'm ' + s + 's';
  }
  function tick() {
    var box = $('clock'), state = 'no_data', text = 'No data', hrs = null;
    if (cd && cd.state !== 'no_data') {
      var left = cd.target_ts - (Date.now() / 1000 + offset);
      if (cd.state === 'under' || left <= 0) { state = 'under'; text = 'Under pace'; hrs = 0; }
      else { state = 'counting'; text = dhms(left); hrs = left / 3600; }
    }
    if (box.getAttribute('value') !== text) { box.setAttribute('value', text); box.setAttribute('aria-label', text); }
    if (state === 'under') box.setAttribute('tone', 'ok'); else box.removeAttribute('tone');
    window.dispatchEvent(new CustomEvent('ih-clock', {detail: {hours: hrs}}));
  }
  function loadClock() {
    return api('/countdown').then(function (d) { cd = d; offset = d.server_ts - Date.now() / 1000; tick(); }).catch(function () { cd = null; tick(); });
  }

  function setHealth(status, label) { $('health').setAttribute('status', status); $('health').setAttribute('label', label); }
  // The panel's fields setter rebuilds the selects, so only call it when the sources changed, and put the user's choices back.
  function setSources() {
    var sig = st.sources.join('|');
    if (sig === fieldSig && panel.fields && panel.fields.length) return;
    var keep = panel.values ? fv() : {};
    fieldSig = sig;
    panel.fields = [
      { key: 'source', label: 'Source', options: st.sources.map(function (x) { return { value: x, label: x }; }) },
      { key: 'period', label: 'Period', all: 'Last 24 hours', options: PERIODS.map(function (p) { return { value: p[0], label: p[1] }; }) }
    ];
    var sels = panel.querySelectorAll('select');
    ['source', 'period'].forEach(function (k, i) {
      var ok = Array.prototype.some.call(sels[i].options, function (o) { return o.value === (keep[k] || ''); });
      if (keep[k] && ok) sels[i].value = keep[k];
    });
    sels[0].dispatchEvent(new Event('change'));
  }

  function load() {
    var since = period() ? nowTs() - Math.max(period(), 86400) : 0;
    st.since = since;
    return Promise.all([api('/series?since=' + since), api('/events?since=' + since), api('/status')]).then(function (r) {
      st.series = r[0].series; st.jumps = r[0].jumps; st.threshold = r[0].jump_threshold; st.events = r[1].events; st.mode = r[2].mode;
      var set = {};
      st.events.forEach(function (e) { set[e.source] = 1; });
      st.sources = Object.keys(KNOWN).filter(function (k) { return set[k]; }).concat(Object.keys(set).filter(function (k) { return !KNOWN[k]; }).sort());
      setSources();
      setHealth('ok', 'All healthy');
      $('mode-chip').setAttribute('mode', st.mode === 'live' ? 'live' : 'dry');
      $('mode-chip').setAttribute('explain', 'Test mode: usage is still recorded, but events sent by other add-ons are only logged, so the Events list stays empty until this is switched to live.');
      $('access').textContent = 'A rise of ' + st.threshold + ' points or more in one step with no event is flagged. Version ' + r[2].version + '.';
      render();
    }).catch(function (e) {
      setHealth('failed', 'Could not load: ' + e.message);
    });
  }

  // Pan and zoom. Pointer events on the plot box (it survives redraws): one pointer drags, two pointers pinch, the wheel zooms.
  var raf = 0, tbl = 0;
  function setView(v) {
    st.view = v;
    if (!raf) raf = requestAnimationFrame(function () { raf = 0; draw(); });
    clearTimeout(tbl); tbl = setTimeout(fillTables, 150);
  }
  function fracOf(clientX) {
    var host = $('plot'), box = host.getBoundingClientRect(), g = st.geo || { W: box.width, l: 0, pw: box.width };
    return Math.min(1, Math.max(0, ((clientX - box.left) / box.width * g.W - g.l) / g.pw));
  }
  function zoomBy(factor, frac, base) {
    var b = bounds(), v = base || win();
    setView(Z.zoomAnchor(v, factor, v.from + frac * (v.to - v.from), frac, b.min, b.max));
  }
  function initGestures() {
    var host = $('plot'), ptrs = {}, g = null;
    function ids() { return Object.keys(ptrs); }
    function begin() {
      var k = ids(), v = win();
      if (k.length === 1) g = { kind: 'pan', x: ptrs[k[0]].x, v: v };
      else if (k.length >= 2) {
        var a = ptrs[k[0]], c = ptrs[k[1]], mid = (a.x + c.x) / 2;
        g = { kind: 'pinch', d: Math.max(10, Math.abs(a.x - c.x)), v: v, frac: fracOf(mid) };
        g.t = v.from + g.frac * (v.to - v.from);
      } else g = null;
    }
    host.addEventListener('pointerdown', function (ev) {
      if (ev.pointerType === 'mouse' && ev.button !== 0) return;
      ptrs[ev.pointerId] = { x: ev.clientX };
      try { host.setPointerCapture(ev.pointerId); } catch (e) {}
      begin();
    });
    host.addEventListener('pointermove', function (ev) {
      if (!ptrs[ev.pointerId] || !g) return;
      ptrs[ev.pointerId].x = ev.clientX;
      var b = bounds(), box = host.getBoundingClientRect(), gg = st.geo;
      if (g.kind === 'pan') {
        var dt = -(ev.clientX - g.x) / box.width * gg.W / gg.pw * (g.v.to - g.v.from);
        if (dt) { hideTip(); setView(Z.pan(g.v, dt, b.min, b.max)); }
      } else {
        var k = ids(), a = ptrs[k[0]], c = ptrs[k[1]];
        if (!c) return;
        var f = g.d / Math.max(10, Math.abs(a.x - c.x)), mid = fracOf((a.x + c.x) / 2);
        setView(Z.zoomAnchor(g.v, f, g.t, mid, b.min, b.max));
      }
    });
    function end(ev) { delete ptrs[ev.pointerId]; begin(); }
    host.addEventListener('pointerup', end);
    host.addEventListener('pointercancel', end);
    host.addEventListener('wheel', function (ev) {
      ev.preventDefault();
      zoomBy(Math.exp(Math.max(-300, Math.min(300, ev.deltaY)) * 0.003), fracOf(ev.clientX));
    }, { passive: false });
    $('z-in').addEventListener('click', function () { zoomBy(0.5, 0.5); });
    $('z-out').addEventListener('click', function () { zoomBy(2, 0.5); });
    $('z-reset').addEventListener('click', function () { st.view = null; render(); });
  }

  function init() {
    initGestures();
    fetch('ui.json', { cache: 'no-store' }).then(function (r) { return r.json(); }).then(function (i) { if (i.purpose) $('heading').setAttribute('description', i.purpose); }).catch(function () {});
    panel.fields = [{ key: 'source', label: 'Source', options: [] }, { key: 'period', label: 'Period', all: 'Last 24 hours', options: PERIODS.map(function (p) { return { value: p[0], label: p[1] }; }) }];
    // A search or source change only redraws. A new period needs a new read from the server.
    var shown = period();
    panel.addEventListener('ih-filter', function () {
      if (period() !== shown) { shown = period(); st.view = null; load(); } else render();
    });
    var tm;
    window.addEventListener('resize', function () { clearTimeout(tm); tm = setTimeout(draw, 120); });
    load();
  document.querySelector('ih-tools-menu').addEventListener('ih-action', function (e) { if (e.detail.action === 'check') { load(); loadClock(); } });
    setInterval(load, 120000);
    loadClock();
    setInterval(loadClock, 60000);
    setInterval(tick, 1000);
  }
  init();
})();
