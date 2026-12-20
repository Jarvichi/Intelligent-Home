/* Where training page. Every value is rendered with textContent; relative URLs only (ingress-safe). */
(() => {
  const base = location.pathname.endsWith('/') ? location.pathname : location.pathname.replace(/[^/]*$/, '');
  const $ = (id) => document.getElementById(id);
  const NS = 'http://www.w3.org/2000/svg';
  const str = (v) => (typeof v === 'string' ? v : '');
  const nice = (s) => str(s).replace(/_/g, ' ');
  function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; }
  function sv(tag, attrs) { const e = document.createElementNS(NS, tag); for (const k in (attrs || {})) e.setAttribute(k, attrs[k]); return e; }
  let cfg = null, map = null, samples = null, floor = 0, person = '', pred = null;

  async function api(path, body) {
    const opt = body === undefined ? { cache: 'no-store' } : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
    const r = await fetch(base + 'api/training/' + path, opt);
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(str(j.error) || ('HTTP ' + r.status));
    return j;
  }
  function when(sec) { const d = new Date(sec * 1000); return isNaN(d) ? '' : d.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }); }
  function say(t) { $('status').textContent = t; }

  function centroid(pts) { const n = pts.length; return [pts.reduce((a, p) => a + p[0], 0) / n, pts.reduce((a, p) => a + p[1], 0) / n]; }

  function renderPlan() {
    const box = $('plan'); box.replaceChildren();
    const floors = map && Array.isArray(map.floors) ? map.floors : [];
    $('tr-plan-empty').hidden = floors.length > 0;
    $('tr-plan-empty').textContent = map && map.error ? 'No data: ' + str(map.error) : 'No data: no floors in the house map.';
    const tabs = $('floor-tabs'); tabs.replaceChildren();
    floors.forEach((f, i) => {
      const b = el('button', 'wh-tab', str(f.title)); b.type = 'button'; b.setAttribute('role', 'tab'); b.setAttribute('aria-selected', String(i === floor));
      b.addEventListener('click', () => { floor = i; renderPlan(); });
      tabs.appendChild(b);
    });
    if (!floors.length) return;
    const f = floors[Math.min(floor, floors.length - 1)];
    const few = new Set(samples ? samples.rooms.filter(r => r.walk_here_next).map(r => r.room) : []);
    const label = pred && pred.label && pred.label.age_s <= 600 ? pred.label.room : '';
    const svg = sv('svg', { viewBox: f.viewBox.join(' '), role: 'img', 'aria-label': str(f.title) + ' floor plan' });
    for (const s of f.stairs || []) svg.appendChild(sv('rect', { x: s[0], y: s[1], width: s[2], height: s[3], class: 'tr-stairs' }));
    for (const p of f.polygons) {
      const cls = 'tr-room' + (pred && pred.room === p.room ? ' pred' : '') + (label === p.room ? ' lab' : '') + (few.has(p.room) ? ' few' : '');
      const poly = sv('polygon', { points: p.points.map(q => q.join(',')).join(' '), class: cls, tabindex: '0', role: 'button' });
      const nm = (map.rooms || {})[p.room] || p.room;
      poly.setAttribute('aria-label', 'I am in ' + nm);
      const t = sv('title'); t.textContent = 'I am here: ' + nm; poly.appendChild(t);
      const go = () => label_(p.room);
      poly.addEventListener('click', go);
      poly.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } });
      svg.appendChild(poly);
    }
    for (const d of f.doors || []) svg.appendChild(sv('line', { x1: d[0], y1: d[1], x2: d[2], y2: d[3], class: 'tr-door' }));
    for (const p of f.polygons) {
      const lp = (map.labels || {})[p.room] || centroid(p.points);
      const tx = sv('text', { x: lp[0], y: lp[1], class: 'tr-label' }); tx.textContent = (map.rooms || {})[p.room] || nice(p.room); svg.appendChild(tx);
    }
    box.appendChild(svg);
  }

  async function label_(room) {
    if (!person) return say('Pick who you are first.');
    try { await api('label', { person, room }); say('Labelled ' + nice(room) + ' for ' + nice(person) + '. Stay put about a minute.'); await refresh(true); }
    catch (e) { say('Could not save the label: ' + e.message); }
  }

  function renderPred() {
    const box = $('pred'); box.replaceChildren();
    if (!pred) { box.appendChild(el('p', 'ih-empty-inline', 'No data')); return; }
    const nm = (r) => (map && map.rooms && map.rooms[r]) || nice(r);
    if (!pred.room) { box.appendChild(el('p', 'ih-empty-inline', 'No prediction: ' + str(pred.reason))); }
    else {
      const p = el('p'); p.appendChild(el('b', '', nm(pred.room)));
      p.appendChild(document.createTextNode(' · ' + (pred.calibrated ? Math.round((pred.confidence || 0) * 100) + '% (signal model tested on your labels)' : 'not calibrated yet, so no percentage') + (pred.held ? ' · held: the room model says ' + nice(pred.held.room) : '')));
      box.appendChild(p);
      if (Array.isArray(pred.scores) && pred.scores.length > 1) box.appendChild(el('p', 'ih-metadata', 'Next best: ' + pred.scores.slice(1).map(s => str(s.name) + ' ' + Math.round(s.share * 100) + '%').join(', ')));
    }
    const l = pred.label;
    if (!l) box.appendChild(el('p', 'ih-metadata', 'Labelled: nothing yet.'));
    else {
      const special = l.room === 'moving' || l.room === 'out';
      box.appendChild(el('p', '', 'Labelled: ' + (special ? l.room : nm(l.room)) + ' at ' + when(l.ts) + (l.age_s > 600 ? ' (too old to compare)' : '')));
      if (pred.match === true) box.appendChild(el('p', 'tr-ok', 'Prediction matches the label.'));
      else if (pred.match === false) box.appendChild(el('p', 'tr-bad', 'Prediction differs from the label.'));
      else if (special) box.appendChild(el('p', 'ih-metadata', 'Not compared: "' + l.room + '" is not a room.'));
    }
  }

  function renderBars(rs) {
    const box = $('bars'); box.replaceChildren();
    const any = rs.some(r => r.dbm !== null);
    $('bars-empty').hidden = any;
    const devs = [...new Set(rs.map(r => r.device))];
    for (const d of devs) {
      box.appendChild(el('div', 'tr-dev', nice(d)));
      for (const r of rs.filter(x => x.device === d)) {
        const row = el('div', 'tr-bar-row' + (r.dbm === null ? ' none' : ''));
        row.appendChild(el('span', '', nice(r.board)));
        const bar = el('span', 'bar'); const fill = el('i');
        fill.style.width = r.dbm === null ? '0%' : Math.max(2, Math.min(100, (r.dbm + 100) / 70 * 100)) + '%';
        bar.appendChild(fill); row.appendChild(bar);
        row.appendChild(el('span', '', r.dbm === null ? 'no reading' : Math.round(r.dbm) + ' dBm'));
        box.appendChild(row);
      }
    }
  }

  function renderSamples() {
    const tb = $('samples').querySelector('tbody'); tb.replaceChildren();
    const rows = samples ? samples.rooms : [];
    $('samples-empty').hidden = rows.length > 0;
    for (const r of rows) {
      const tr = el('tr');
      tr.appendChild(el('td', '', str(r.name)));
      tr.appendChild(el('td', '', String(r.stretches)));
      tr.appendChild(el('td', '', String(r.windows)));
      tr.appendChild(el('td', r.walk_here_next ? 'tr-flag' : '', r.walk_here_next ? 'walk here next' : 'ok'));
      tb.appendChild(tr);
    }
  }

  async function renderLabels() {
    const j = await api('labels?person=' + encodeURIComponent(person) + '&limit=15');
    const ul = $('labels'); ul.replaceChildren();
    $('labels-empty').hidden = j.labels.length > 0;
    for (const l of j.labels) {
      const li = el('li'); li.appendChild(el('span', 't', when(l.ts)));
      li.appendChild(document.createTextNode(nice(l.person) + ': ' + (map && map.rooms && map.rooms[l.room] || nice(l.room))));
      const b = el('button', 'tr-del', 'Delete'); b.type = 'button';
      b.addEventListener('click', async () => { try { await api('delete', { id: l.id }); say('Label deleted.'); await refresh(true); } catch (e) { say('Could not delete: ' + e.message); } });
      li.appendChild(b); ul.appendChild(li);
    }
  }

  function renderSources() {
    const ul = $('sources'); ul.replaceChildren();
    const s = cfg && cfg.sources || {};
    ul.appendChild(el('li', '', 'Signal: ' + str(s.rssi)));
    ul.appendChild(el('li', '', 'Cues: ' + str(s.cues)));
    ul.appendChild(el('li', '', 'Labels: ' + str(s.labels)));
    ul.appendChild(el('li', '', 'House map: ' + str(s.map)));
    const lg = cfg && cfg.logger || {};
    ul.appendChild(el('li', '', lg.last_sample ? 'Logger last sampled ' + when(lg.last_sample) + ' (' + lg.last_rows + ' rows)' : 'Logger has not sampled yet.' + (lg.error ? ' Last error: ' + str(lg.error) : '')));
  }

  async function refresh(full) {
    if ($('view-train').hidden) return;
    try {
      if (!cfg || full) { cfg = await api('config'); }
      const pill = $('tr-pill');
      if (!cfg.configured) {
        $('setup').hidden = false;
        $('setup').textContent = 'Not set up: add training_boards and training_devices in the add-on options (see DOCS).';
        pill.setAttribute('status', 'warn'); pill.textContent = 'Not set up';
      } else { $('setup').hidden = true; pill.setAttribute('status', 'ok'); pill.textContent = 'Live'; }
      const sel = $('person');
      if (!sel.options.length) {
        for (const p of cfg.people) { const o = el('option', '', nice(p)); o.value = p; sel.appendChild(o); }
        person = sel.value;
      }
      if (!map || full) map = await api('map');
      if (person) {
        const st = await api('state?person=' + encodeURIComponent(person));
        pred = st.prediction; renderBars(st.readings);
      } else { pred = null; renderBars([]); }
      samples = await api('samples');
      renderPlan(); renderPred(); renderSamples(); renderSources();
      if (person) await renderLabels();
    } catch (e) {
      $('tr-pill').setAttribute('status', 'error'); $('tr-pill').textContent = 'Unavailable'; say('Could not load: ' + e.message);
    }
  }
  $('person').addEventListener('change', () => { person = $('person').value; refresh(true); });
  $('btn-moving').addEventListener('click', () => label_('moving'));
  $('btn-out').addEventListener('click', () => label_('out'));
  document.addEventListener('wh-tab', (e) => { if (e.detail === 'train') refresh(true); });
  setInterval(() => refresh(false), 4000);
})();
