/* Where Replay tab. Every value is rendered with textContent; relative URLs only (ingress-safe). */
(() => {
  const base = location.pathname.endsWith('/') ? location.pathname : location.pathname.replace(/[^/]*$/, '');
  const $ = (id) => document.getElementById(id);
  const NS = 'http://www.w3.org/2000/svg';
  const str = (v) => (typeof v === 'string' ? v : '');
  const nice = (s) => str(s).replace(/_/g, ' ');
  function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; }
  function sv(tag, attrs) { const e = document.createElementNS(NS, tag); for (const k in (attrs || {})) e.setAttribute(k, attrs[k]); return e; }
  let cfg = null, map = null, days = null, data = null, person = '', floor = 0, idx = 0, loaded = false;
  const offset = -new Date().getTimezoneOffset();   // minutes east of UTC, so days are the viewer's days

  async function api(path, body) {
    const opt = body === undefined ? { cache: 'no-store' } : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
    const r = await fetch(base + 'api/training/' + path, opt);
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(str(j.error) || ('HTTP ' + r.status));
    return j;
  }
  const nm = (r) => (map && map.rooms && map.rooms[r]) || nice(r);
  const clock = (sec) => { const d = new Date(sec * 1000); return isNaN(d) ? '' : d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }); };
  const dayname = (sec) => { const d = new Date(sec * 1000); return isNaN(d) ? '' : d.toLocaleDateString([], { weekday: 'short', day: 'numeric', month: 'short' }); };
  const pct = (s) => (s && s.score !== null && s.score !== undefined ? Math.round(s.score * 100) + '% (' + s.matched + ' of ' + s.windows + ' windows)' : 'no labelled windows');

  function renderPlan(point) {
    const box = $('rp-plan'); box.replaceChildren();
    const floors = map && Array.isArray(map.floors) ? map.floors : [];
    $('rp-plan-empty').hidden = floors.length > 0;
    $('rp-plan-empty').textContent = map && map.error ? 'No data: ' + str(map.error) : 'No data: no floors in the house map.';
    const tabs = $('rp-floors'); tabs.replaceChildren();
    floors.forEach((f, i) => {
      const b = el('button', 'wh-tab', str(f.title)); b.type = 'button'; b.setAttribute('role', 'tab'); b.setAttribute('aria-selected', String(i === floor));
      b.addEventListener('click', () => { floor = i; renderPlan(point); });
      tabs.appendChild(b);
    });
    if (!floors.length) return;
    const f = floors[Math.min(floor, floors.length - 1)];
    const svg = sv('svg', { viewBox: f.viewBox.join(' '), role: 'img', 'aria-label': str(f.title) + ' floor plan replay' });
    for (const s of f.stairs || []) svg.appendChild(sv('rect', { x: s[0], y: s[1], width: s[2], height: s[3], class: 'tr-stairs' }));
    for (const p of f.polygons) {
      let cls = 'tr-room';
      if (point) {
        if (point.label === p.room && point.pred === p.room) cls += ' rp-ok';
        else if (point.label === p.room) cls += ' rp-lab';
        else if (point.pred === p.room) cls += point.label ? ' rp-bad' : ' rp-guess';
      }
      const poly = sv('polygon', { points: p.points.map(q => q.join(',')).join(' '), class: cls });
      const t = sv('title'); t.textContent = nm(p.room); poly.appendChild(t);
      svg.appendChild(poly);
    }
    for (const d of f.doors || []) svg.appendChild(sv('line', { x1: d[0], y1: d[1], x2: d[2], y2: d[3], class: 'tr-door' }));
    for (const p of f.polygons) {
      const lp = (map.labels || {})[p.room] || [p.points.reduce((a, q) => a + q[0], 0) / p.points.length, p.points.reduce((a, q) => a + q[1], 0) / p.points.length];
      const tx = sv('text', { x: lp[0], y: lp[1], class: 'tr-label' }); tx.textContent = nm(p.room); svg.appendChild(tx);
    }
    box.appendChild(svg);
  }

  function renderBars(point) {
    const box = $('rp-bars'); box.replaceChildren();
    const boards = point ? Object.keys(point.dbm).sort() : [];
    $('rp-bars-empty').hidden = boards.length > 0;
    for (const b of (cfg ? cfg.boards : [])) {
      const v = point ? point.dbm[b] : undefined;
      const row = el('div', 'tr-bar-row' + (v === undefined ? ' none' : ''));
      row.appendChild(el('span', '', nice(b)));
      const bar = el('span', 'bar'); const fill = el('i');
      fill.style.width = v === undefined ? '0%' : Math.max(2, Math.min(100, (v + 100) / 70 * 100)) + '%';
      bar.appendChild(fill); row.appendChild(bar);
      row.appendChild(el('span', '', v === undefined ? 'no reading' : Math.round(v) + ' dBm'));
      box.appendChild(row);
    }
  }

  function renderEvents(point) {
    const ul = $('rp-events'); ul.replaceChildren();
    if (!data || !point) { $('rp-events-empty').hidden = false; return; }
    const near = 120;
    const rows = [];
    for (const c of data.cues) if (Math.abs(c[0] - point.t) <= near) rows.push([c[0], 'cue', nice(c[1].replace(/^[a-z_]+\./, '')) + ' ' + str(c[2])]);
    for (const l of data.labels) if (Math.abs(l.ts - point.t) <= near) rows.push([l.ts, 'label', 'Label: ' + nm(l.room)]);
    rows.sort((a, b) => a[0] - b[0]);
    $('rp-events-empty').hidden = rows.length > 0;
    for (const r of rows) { const li = el('li'); li.appendChild(el('span', 't', clock(r[0]))); li.appendChild(document.createTextNode(r[2])); ul.appendChild(li); }
  }

  function renderNow() {
    const point = data && data.points[idx];
    $('rp-time').textContent = point ? clock(point.t) : '';
    const p = $('rp-now'); p.replaceChildren();
    if (point) {
      p.appendChild(document.createTextNode('Guess: '));
      p.appendChild(el('b', '', point.pred ? nm(point.pred) : 'no guess (no signal or no clear room)'));
      if (point.label) {
        p.appendChild(document.createTextNode(' · Labelled: ' + nm(point.label) + ' · '));
        p.appendChild(el('b', point.match ? 'tr-ok' : 'tr-bad', point.match ? 'match' : 'no match'));
      } else p.appendChild(document.createTextNode(' · No label at this time, so nothing to compare.'));
    }
    renderPlan(point); renderBars(point); renderEvents(point);
  }

  function renderStrip() {
    const s = $('rp-strip'); s.replaceChildren();
    if (!data) return;
    for (const p of data.points) s.appendChild(el('i', p.match === true ? 'ok' : p.match === false ? 'bad' : (p.pred ? 'guess' : '')));
  }

  async function loadDay() {
    const sel = $('rp-day').value; if (!sel || !person) return;
    const d = days.days.find(x => String(x.from) === sel);
    const from = d ? d.from : Number(sel), to = d ? d.to : from + 86400;
    $('rp-status').textContent = 'Loading…';
    try {
      data = await api('replay?person=' + encodeURIComponent(person) + '&from=' + from + '&to=' + to);
      $('rp-status').textContent = '';
      $('rp-score').textContent = 'Match score for this day: ' + pct(data.score) + '. One point every ' + data.slot_s + ' s.';
      const sl = $('rp-slider'); sl.max = String(Math.max(0, data.points.length - 1));
      const firstHeard = data.points.findIndex(p => Object.keys(p.dbm).length);
      idx = firstHeard >= 0 ? firstHeard : 0; sl.value = String(idx);
      renderStrip(); renderNow();
    } catch (e) { data = null; $('rp-status').textContent = 'Could not load: ' + e.message; renderNow(); }
  }

  async function load() {
    const pill = $('rp-pill');
    try {
      cfg = await api('config');
      if (!cfg.configured) { pill.setAttribute('status', 'warn'); pill.textContent = 'Not set up'; $('rp-status').textContent = 'Not set up: add training_boards and training_devices in the add-on options (see DOCS).'; return; }
      map = await api('map');
      const sel = $('rp-person');
      if (!sel.options.length) { for (const p of cfg.people) { const o = el('option', '', nice(p)); o.value = p; sel.appendChild(o); } }
      person = sel.value;
      const rs = $('rp-room');
      if (!rs.options.length) for (const r of Object.keys(map.rooms || {})) { const o = el('option', '', nm(r)); o.value = r; rs.appendChild(o); }
      days = await api('replay_days?person=' + encodeURIComponent(person) + '&offset=' + offset);
      const ds = $('rp-day'); ds.replaceChildren();
      const list = new Map();
      for (const d of days.days) list.set(String(d.from), d);
      // today, and every day that has labels
      const now = Date.now() / 1000, today = Math.floor((now + offset * 60) / 86400) * 86400 - offset * 60;
      if (!list.has(String(today))) list.set(String(today), { from: today, to: today + 86400, score: null, labels: 0 });
      for (const [k, d] of [...list.entries()].sort((a, b) => b[1].from - a[1].from)) {
        const o = el('option', '', dayname(d.from) + (d.labels ? ' · ' + pct(d) : ' · no labels')); o.value = k; ds.appendChild(o);
      }
      pill.setAttribute('status', 'ok'); pill.textContent = 'Ready';
      loaded = true;
      await loadDay();
    } catch (e) { pill.setAttribute('status', 'error'); pill.textContent = 'Unavailable'; $('rp-status').textContent = 'Could not load: ' + e.message; }
  }

  $('rp-slider').addEventListener('input', () => { idx = Number($('rp-slider').value) || 0; renderNow(); });
  $('rp-person').addEventListener('change', () => { load(); });
  $('rp-day').addEventListener('change', () => { loadDay(); });
  $('rp-say').addEventListener('click', async () => {
    const room = $('rp-room').value, out = $('rp-say-status');
    if (!person || !room) { out.textContent = 'Pick who and the room first.'; return; }
    try { await api('label', { person, room }); out.textContent = 'Saved: ' + nice(person) + ' is in ' + nm(room) + '. Stay put about a minute.'; }
    catch (e) { out.textContent = 'Could not save the label: ' + e.message; }
  });
  document.addEventListener('wh-tab', (e) => { if (e.detail === 'replay') load(); });
})();
