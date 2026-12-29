/* House page. Tabs come from api/house `tabs` (one registry in house.py); RENDER below maps a tab slug to a drawing function.
   Every value is rendered with textContent. */
(() => {
  'use strict';
  const base = location.pathname.endsWith('/') ? location.pathname : location.pathname.replace(/[^/]*$/, '');
  const $ = (id) => document.getElementById(id);
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined && text !== null) n.textContent = String(text); return n; };
  const tagIcon = (n) => { const m = /(?:^| )(ok|warn|bad)(?: |$)/.exec(n.className.replace('hs-tag', '')); if (m && n.classList.contains('hs-tag')) n.textContent = ({ ok: '\u2713 ', warn: '\u26A0 ', bad: '\u2715 ' })[m[1]] + n.textContent; return n; };
  const card = (title, sub) => { const c = el('div', 'hs-card'); if (title) c.append(el('h2', '', title)); if (sub) c.append(el('p', 'hs-sub', sub)); return c; };
  const unavailable = (what) => el('div', 'hs-placeholder', what + ' is not available yet. Nothing is wrong with this page; the data was not found in Home Assistant.');
  const day = (iso) => { const t = Date.parse(iso + 'T12:00:00'); return isNaN(t) ? iso : new Date(t).toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' }); };
  const fmt = (n, u) => (n === null || n === undefined ? '-' : (Math.round(n * 10) / 10) + (u || ''));
  let model = null, current = 'today';
  const open = new Set();
  const view = $('view');
  // the status pill lives in the top bar (the bar draws itself once; put the pill in after it is defined)
  customElements.whenDefined('ih-nav').then(() => { const nav = document.querySelector('ih-nav'), pl = $('pill'), menu = document.querySelector('ih-tools-menu'); if (nav && pl) nav.append(pl); if (nav && menu) nav.append(menu); });
  { const pl = $('pill'), go = () => { if (model) select('status'); window.scrollTo(0, 0); };   // tap the pill: the Status tab lists what needs checking
    pl.setAttribute('role', 'button'); pl.tabIndex = 0; pl.setAttribute('aria-label', 'Show what needs checking'); pl.addEventListener('click', go); pl.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } }); }

  const ISSUE_TAB = (t) => /valve|heating room|mould/i.test(t) ? ['heating', 'Heating'] : /Zigbee/i.test(t) ? ['networks', 'Networks'] : /lock/i.test(t) ? ['security', 'Security'] : /batter/i.test(t) ? ['batteries', 'Batteries'] : /Where/i.test(t) ? ['where', 'Where'] : null;
  /* ---- Status ---- */
  function status(d) {
    const wrap = el('div', 'hs-view'), c = d.cards || {};
    const iss = card('Needs a look');
    if ((d.issues || []).length) { const ul = el('ul', 'hs-issues'); d.issues.forEach((t) => { const li = el('li', 'hs-issue'); li.append(el('span', '', t)); const slug = ISSUE_TAB(t); if (slug) { const b = el('button', 'hs-btn hs-btn-text', 'Open ' + slug[1]); b.type = 'button'; b.addEventListener('click', () => select(slug[0])); li.append(b); } ul.append(li); }); iss.append(ul); }
    else iss.append(el('p', 'hs-sub', 'Nothing is failing.'));
    wrap.append(iss);
    const grid = el('div', 'hs-grid');
    const tile = (slug, title, big, cls, line) => { const t = card(title); t.classList.add('hs-link'); t.tabIndex = 0; t.append(el('span', 'hs-big ' + (cls || ''), big), el('span', 'hs-muted', line || ''));
      const go = () => select(slug); t.addEventListener('click', go); t.addEventListener('keydown', (e) => { if (e.key === 'Enter') go(); }); grid.append(t); };
    const w = c.where;
    if (w) tile('where', 'Who is home', w.available ? w.home + ' of ' + w.total : 'n/a', w.available ? 'ok' : '', w.available ? (w.names.join(', ') || 'Nobody home') : 'Not available');
    const h = c.heating;
    if (h) tile('heating', 'Heating', h.available ? h.heating + ' heating' : 'n/a', h.available && h.cold ? 'warn' : '', h.available ? (h.cold + ' room(s) below target' + (h.coldest ? '; coldest ' + h.coldest.name + ' ' + fmt(h.coldest.temp, '°') : '') + (h.mould ? '; mould ' + h.mould : '')) : 'Not available');
    const b = c.batteries;
    if (b) tile('batteries', 'Batteries due soon', b.available ? String(b.due) : 'n/a', b.available && b.due ? 'warn' : '', b.available ? (b.next ? 'Next: ' + b.next.name + ' by ' + day(b.next.change) : 'None due') + (b.buy.length ? '; buy ' + b.buy.join(', ') : '') : 'Not available');
    const s = c.security;
    if (s) tile('security', 'Security', s.available ? (s.unlocked + s.open === 0 ? 'All secure' : (s.unlocked + ' unlocked, ' + s.open + ' open')) : 'n/a', s.available ? (s.unlocked + s.open ? 'warn' : 'ok') : '', s.available ? s.locks + ' locks, ' + s.contacts + ' contacts' : 'Not available');
    const n = c.networks;
    if (n) tile('networks', 'Networks', n.available && n.zigbee ? (n.offline ? n.offline + ' offline' : 'All up') : 'No data', n.available && n.zigbee ? (n.offline ? 'warn' : 'ok') : '', n.zigbee ? n.zigbee + ' Zigbee devices' : 'No Zigbee devices found');
    const e = c.energy;
    if (e) tile('energy', 'Energy', e.available && e.power ? Math.round(e.power.value) + ' W' : 'n/a', '', e.available ? 'Electricity using now' : 'Not available');
    wrap.append(grid); return wrap;
  }

  /* ---- Heating ---- */
  const STATUS_TAG = { heating: ['Heating', 'warn'], cold: ['Below target', ''], check: ['Check valve', 'bad'], unavailable: ['Unavailable', 'bad'], off: ['Off', ''], ok: ['At target', 'ok'] };
  function raceCard(r) {
    const c = card('Warm-up race');
    if (!r.rooms.length) { c.append(el('p', 'hs-sub', 'No warm-up yet: the race shows once the boiler has run and a room has reached its target.')); return c; }
    c.append(el('p', 'hs-sub', 'Boiler on ' + r.day + ' ' + r.start + ': minutes until each radiator closed (room at target).'));
    let place = 0;
    for (const x of r.rooms.filter((x) => x.result !== 'warm')) {
      const row = el('div', 'hs-row'), done = x.result === 'done';
      row.append(el('b', '', done ? (++place) + '. ' + x.name : x.name));
      row.append(done ? el('span', '', Math.round(x.minutes) + ' min' + (x.usual !== null ? ' \u00b7 usual ' + Math.round(x.usual) : '')) : tagIcon(el('span', 'hs-tag warn', 'Still heating')));
      c.append(row);
    }
    const warm = r.rooms.filter((x) => x.result === 'warm').map((x) => x.name);
    if (warm.length) c.append(el('p', 'hs-muted', 'Already warm: ' + warm.join(', ')));
    if (r.days) c.append(el('p', 'ih-metadata', 'Usual = average over the last ' + Math.round(r.days) + ' days. Source: sensor.heating_race.'));
    return c;
  }
  function heating(d) {
    if (!d.available) return unavailable('Heating');
    const wrap = el('div', 'hs-view');
    if (d.mould || d.frozen_count) { const c = card('Room Insights');
      c.append(el('p', 'hs-sub', (d.mould ? 'Mould risk: ' + d.mould + '. ' : '') + (d.frozen_count ? d.frozen_count + ' valve(s) look stuck.' : '')), el('p', 'ih-metadata', 'From the Room Insights add-on.')); wrap.append(c); }
    const grid = el('div', 'hs-grid');
    for (const r of d.rooms) {
      const c = el('div', 'hs-card hs-room ' + r.status); const tag = STATUS_TAG[r.status] || ['', ''];
      c.append(el('span', 'nm', r.name));
      const t = el('div', 'temps'); t.append(el('b', '', fmt(r.current, '°')), el('span', 'hs-muted', 'target ' + fmt(r.target, '°'))); c.append(t);
      c.append(tagIcon(el('span', 'hs-tag ' + tag[1], tag[0])));
      if (r.warmup_min !== null && r.warmup_min !== undefined) c.append(el('span', 'hs-muted', r.warmup_min > 0 ? 'About ' + Math.round(r.warmup_min) + ' min to reach target' : 'Target reached'));
      grid.append(c);
    }
    wrap.append(grid, el('p', 'ih-metadata', 'Source: climate entities and Room Insights sensors. Read-only.'));
    if (d.race) wrap.append(raceCard(d.race));
    return wrap;
  }

  /* ---- Where ---- */
  function oddsBox(p) {
    const det = el('details', 'hs-odds'); det.open = true; det.append(el('summary', '', 'Where might ' + (p.person || p.name) + ' be? (rough odds)'));
    p.odds.forEach((o) => { const r = el('div', 'hs-odds-row'), bar = el('span', 'hs-odds-bar'), fill = el('i'), pct = Math.round(o.p * 100);
      fill.style.width = pct + '%'; bar.append(fill); r.append(el('span', 'hs-odds-name', o.room.replace(/_/g, ' ')), bar, el('span', 'hs-odds-pct', pct + '%')); det.append(r); });
    if (p.moving) det.append(el('p', 'hs-muted', '→ ' + p.moving));
    return det;
  }
  function where(d) {
    if (!d.available) return unavailable('Where');
    const c = card('Who is home', d.source === 'where' ? 'Best guess from the house sensors; never certain.' : 'Home or away only. Rooms are not known yet.');
    if (d.stale) c.append(el('p', 'ih-metadata', 'The Where answer is stale.'));
    for (const p of d.people) {
      const row = el('div', 'hs-row'), l = el('div'); l.append(el('b', '', p.person), el('div', 'hs-muted', p.text || (p.home === false ? 'Away' : '')));
      const tag = p.home === true ? (p.room ? p.room.replace(/_/g, ' ') + (p.confidence ? ' (' + p.confidence + ')' : '') : 'Home') : p.home === false ? 'Away' : 'Unknown';
      row.append(l, tagIcon(el('span', 'hs-tag ' + (p.home ? 'ok' : ''), tag))); c.append(row);
      if (p.home !== false && (p.odds || []).length) c.append(oddsBox(p));
    }
    c.append(storyBox(d.story || []));
    return c;
  }
  const hhmm = (t) => new Date(t * 1000).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });
  function storyBox(story) {
    const box = el('div', 'hs-story'); box.append(el('h3', 'hs-story-title', 'Movement story'));
    if (!story.length) box.append(el('p', 'hs-muted', 'No movement yet'));
    else { const ul = el('ul', 'hs-story-list'); story.forEach((s) => { const li = el('li', 'hs-story-' + (s.kind || 'seen')), t = el('span', 'hs-story-time', hhmm(s.at));
      li.append(t, el('span', 'hs-story-text', s.text)); if (s.was) li.append(el('span', 'hs-muted hs-story-was', 'Was: ' + s.was)); ul.append(li); }); box.append(ul); }
    box.append(el('p', 'ih-metadata', 'Source: Where add-on (motion, Wi-Fi nodes and the room links). Newest first; a guess is rewritten when later evidence settles it.'));
    return box;
  }

  /* ---- Batteries ---- */
  const FLAG = { BUY: 'error', Low: 'warn', OK: 'ok', Spare: '', Check: '' };
  function batteries(d) {
    if (!d.available) return unavailable('Battery data');
    const wrap = el('div', 'hs-view');
    const rows = d.forecast;
    const c1 = card('All batteries', 'Soonest change first. Highlighted: change by within 21 days, or 25% or less.');
    const host = el('div'); c1.append(host);
    const state = el('p', 'hs-sub'), tbl = el('table', 'table bt-table bt-cards'), body = el('tbody'), head = el('div', 'ih-list-head');
    const cols = [['Name', 'name'], ['Area', 'area'], ['Kind', 'kind'], ['Battery type', 'type'], ['% now', 'pct'], ['Change by', 'change_ts'], ['Empty on', 'empty_ts']];
    let sortKey = 'change_ts', sortDir = 1;
    const th = el('tr'); cols.forEach(([t, k]) => { const h = el('th', '', t); h.tabIndex = 0; h.setAttribute('role', 'columnheader'); h.dataset.k = k;
      const go = () => { if (sortKey === k) sortDir = -sortDir; else { sortKey = k; sortDir = 1; } draw(); };
      h.addEventListener('click', go); h.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); go(); } }); th.append(h); });
    const thead = el('thead'); thead.append(th); tbl.append(thead, body);
    const w = el('div', 'hs-wrap'); w.append(tbl); c1.append(head, state, w);
    const uniq = (k) => Array.from(new Set(rows.map((r) => r[k]).filter(Boolean))).sort();
    const filter = window.IHUI.ihFilter(host, { search: 'Search batteries', fields: [{ key: 'area', label: 'Area', options: [] }, { key: 'kind', label: 'Kind', options: [] }], onChange: () => draw() });
    const clearBtn = filter.panel.querySelector('.ih-filter-clear'); if (clearBtn) clearBtn.textContent = 'Reset filters';
    ['area', 'kind'].forEach((k, i) => { const sel = filter.panel.querySelectorAll('select')[i]; sel.replaceChildren(); const a = el('option', '', 'All'); a.value = ''; sel.append(a); uniq(k).forEach((v) => { const o = el('option', '', v); o.value = v; sel.append(o); }); });
    const keyOf = (r, k) => k === 'pct' ? (r.pct === null ? Infinity : r.pct) : k === 'change_ts' ? (r.change ? Date.parse(r.change) || Infinity : Infinity) : k === 'empty_ts' ? (r.empty ? Date.parse(r.empty) || Infinity : Infinity) : String(r[k] || '').toLowerCase();
    function draw() {
      const fv = filter.values(), q = (fv.search || '').trim().toLowerCase();
      const shown = rows.filter((r) => (!fv.area || r.area === fv.area) && (!fv.kind || r.kind === fv.kind) && (!q || [r.name, r.area, r.kind, r.type].join(' ').toLowerCase().indexOf(q) >= 0));
      shown.sort((a, b) => { const x = keyOf(a, sortKey), y = keyOf(b, sortKey); return (x < y ? -1 : x > y ? 1 : 0) * sortDir; });
      th.querySelectorAll('th').forEach((h) => { h.setAttribute('aria-sort', h.dataset.k === sortKey ? (sortDir > 0 ? 'ascending' : 'descending') : 'none'); });
      body.replaceChildren();
      for (const r of shown) { const tr = el('tr', r.due ? 'bt-due' : ''); const cells = [r.name, r.area || '-', r.kind || '-', r.type || '-', r.pct === null ? '-' : Math.round(r.pct) + '%', (r.change ? day(r.change) : '-') + (r.due ? ' (due soon)' : ''), r.empty ? day(r.empty) : '-'];
        cells.forEach((v, i) => { const td = el('td', '', v); td.dataset.label = cols[i][0]; tr.append(td); }); body.append(tr); }
      tbl.hidden = !shown.length; head.textContent = shown.length === rows.length ? rows.length + ' batteries' : 'Showing ' + shown.length + ' of ' + rows.length + ' batteries';
      state.hidden = !!shown.length; if (!shown.length) state.textContent = rows.length ? 'No batteries match. Choose Reset filters.' : 'No battery forecast is published yet.';
    }
    draw(); wrap.append(c1);

    const c2 = card('Batteries in use, spares and needed soon', 'Tap a row to see its devices (days or % left).');
    const t2 = el('table', 'table bt-table'), b2 = el('tbody'), h2 = el('tr'); ['Type', 'Devices', 'In use', 'Spares', 'Soon', 'Flag', 'Buy at least'].forEach((t) => h2.append(el('th', '', t)));
    const th2 = el('thead'); th2.append(h2); t2.append(th2, b2); const w2 = el('div', 'hs-wrap'); w2.append(t2); c2.append(w2);
    function drawAudit() {
      b2.replaceChildren();
      for (const a of d.audit) {
        const tr = el('tr', 'bt-click' + (a.status === 'BUY' ? ' bt-due' : '')); tr.tabIndex = 0; tr.setAttribute('aria-expanded', open.has(a.type) ? 'true' : 'false');
        const f = el('td'); f.append(el('span', 'bt-flag bt-' + (FLAG[a.status] || 'muted'), a.status || '-'));
        tr.append(el('td', '', a.type), el('td', '', a.devices), el('td', '', a.cells), el('td', '', a.stock), el('td', '', a.soon), f, el('td', '', a.buy || '-'));
        const toggle = () => { if (open.has(a.type)) open.delete(a.type); else open.add(a.type); drawAudit(); };
        tr.addEventListener('click', toggle); tr.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); toggle(); } });
        b2.append(tr);
        if (open.has(a.type)) { const dt = el('tr', 'bt-detail'), td = el('td'); td.colSpan = 7; td.append(el('div', '', 'Devices: ' + (a.list || '-')), el('div', '', 'Needed within 30 days: ' + (a.soon_list || '-'))); dt.append(td); b2.append(dt); }
      }
    }
    drawAudit(); if (!d.audit.length) c2.append(el('p', 'hs-sub', 'No battery audit is published yet.')); wrap.append(c2);

    const c3 = card('Spare stock', isAdmin() ? 'Tap - or + to change the number of spares. A swap lowers it automatically; tap + to undo.' : 'Only an admin can change the spare stock. A swap lowers it automatically.');
    const grid = el('div', 'bt-stock'), msg = el('p', 'ih-metadata'); msg.setAttribute('role', 'status');
    for (const a of d.audit) {
      const box = el('div', 'bt-step'), num = el('strong', '', a.stock);
      const mk = (label, delta) => { const b = el('button', 'hs-btn', label); b.type = 'button'; if (!isAdmin()) { b.disabled = true; b.title = 'Only an admin can change this'; } b.setAttribute('aria-label', (delta > 0 ? 'Add one ' : 'Remove one ') + a.type); b.addEventListener('click', () => step(a, delta, num, box, msg)); return b; };
      box.append(el('span', '', a.type), mk('-', -1), num, mk('+', 1)); grid.append(box);
    }
    c3.append(grid, msg); wrap.append(c3);
    const c4 = card('Recent battery swaps');
    if (d.swap_log.length) { const ul = el('ul', 'bt-log'); d.swap_log.forEach((t) => ul.append(el('li', '', t))); c4.append(ul); } else c4.append(el('p', 'ih-metadata', 'No swaps logged yet.'));
    wrap.append(c4); return wrap;
  }
  const isAdmin = () => !!(model && model.me && model.me.admin);   // the server decides; the page only greys the buttons out
  async function step(a, delta, num, box, msg) {
    const btns = box.querySelectorAll('button'); btns.forEach((b) => { b.disabled = true; }); msg.textContent = '';
    try {
      const r = await fetch(base + 'api/battery/stock', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ type: a.type.toLowerCase(), delta }) });
      const j = await r.json(); if (!r.ok || !j.ok) throw new Error(j.error || 'failed');
      a.stock = j.stock; num.textContent = j.stock;
    } catch (e) { msg.textContent = 'Could not change ' + a.type + ' stock.'; }
    btns.forEach((b) => { b.disabled = !isAdmin(); });
  }

  /* ---- Floor plan (outlines in floorplan-data.js; overlay from api/house `floor`) ---- */
  const NS = 'http://www.w3.org/2000/svg';
  const svg = (tag, attrs, text) => { const n = document.createElementNS(NS, tag); for (const k in (attrs || {})) n.setAttribute(k, attrs[k]); if (text !== undefined) n.textContent = String(text); return n; };
  const initials = (n) => String(n || '?').trim().split(/\s+/).map((w) => w[0]).join('').slice(0, 2).toUpperCase();
  const bbox = (points) => { const xs = [], ys = []; points.split(' ').forEach((q) => { const a = q.split(','); xs.push(+a[0]); ys.push(+a[1]); }); return [Math.min.apply(null, xs), Math.min.apply(null, ys), Math.max.apply(null, xs), Math.max.apply(null, ys)]; };
  const OPEN_ICON = { door: '🚪', window: '🪟', lock: '🔒' };
  let floorSlug = 'ground', planMode = '2d', isoFloor = 'all', isoRoom = null, isoSpread = true, isoT = 1, isoYaw = 0, isoYawGoal = 0, isoWall = 44, isoCut = 'clear', isoDetails = false;
  // remember the last used floor-plan view on this device (2D/3D, floors, turn, exploded, wall cutaway and height)
  const VIEW_KEY = 'ih_house_floor_view';
  let pendingView = null, viewMemo = { z: 1, fx: 0, fy: 0 }, lastSaved = '';
  (() => { try { const v = JSON.parse(localStorage.getItem(VIEW_KEY) || 'null'); if (!v || typeof v !== 'object') return;
    if (v.mode === '2d' || v.mode === '3d') planMode = v.mode;
    if (typeof v.floor === 'string' && v.floor.length < 40) floorSlug = v.floor;
    if (typeof v.isoFloor === 'string' && v.isoFloor.length < 40) isoFloor = v.isoFloor;
    if (typeof v.spread === 'boolean') isoSpread = v.spread, isoT = v.spread ? 1 : 0;
    if (isFinite(v.yaw)) isoYaw = isoYawGoal = Math.max(-100, Math.min(100, +v.yaw));
    if (isFinite(v.wall)) isoWall = Math.max(16, Math.min(80, +v.wall));
    if (typeof v.details === 'boolean') isoDetails = v.details;
    if (['clear', 'low', 'full'].indexOf(v.cut) >= 0) isoCut = v.cut;
    if (typeof v.room === 'string' && v.room.length < 60) isoRoom = v.room;
    if (isFinite(v.z) && +v.z > 1.001) pendingView = { z: Math.min(8, +v.z), fx: isFinite(v.fx) ? +v.fx : 0, fy: isFinite(v.fy) ? +v.fy : 0 }; } catch (_) {} })();
  const saveView = () => { try { const j = JSON.stringify({ mode: planMode, floor: floorSlug, isoFloor: isoFloor, spread: isoSpread, yaw: Math.round(isoYawGoal * 1000) / 1000, wall: isoWall, cut: isoCut, details: isoDetails, room: isoRoom, z: Math.round(viewMemo.z * 100) / 100, fx: Math.round(viewMemo.fx * 1000) / 1000, fy: Math.round(viewMemo.fy * 1000) / 1000 }); if (j !== lastSaved) { lastSaved = j; localStorage.setItem(VIEW_KEY, j); } } catch (_) {} };
  const MAXZ = 8, QUARTER = Math.PI / 2;
  const calm = () => !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  function floor(d) {
    const plan = window.HouseIso ? window.HouseIso.parsePlan(d) : [];
    if (!plan.length) return unavailable('The floor plan');
    const wrap = el('div', 'hs-view'), c = card();
    const rooms = d.rooms || {}, notes = d.notes || [];
    const bar = el('div', 'fp-floors'); bar.setAttribute('role', 'group'); bar.setAttribute('aria-label', 'Floor');
    const holder = el('div', 'fp-holder'), list = el('div', 'fp-notes');
    plan.forEach((f) => { const b = el('button', 'hs-btn hs-btn-text fp-floor', f.title); b.type = 'button'; b.setAttribute('aria-pressed', f.slug === floorSlug ? 'true' : 'false');
      b.addEventListener('click', () => { floorSlug = f.slug; bar.querySelectorAll('button').forEach((x, i) => x.setAttribute('aria-pressed', plan[i].slug === floorSlug ? 'true' : 'false')); drawFloor(); }); bar.append(b); });
    // 2D / 3D switch. The 2D drawing below is unchanged and is the default; 3D (house-iso.js) only replaces what is inside `holder`.
    const modes = el('div', 'fp-modes fp-seg'); modes.setAttribute('role', 'group'); modes.setAttribute('aria-label', 'View');
    const bar3 = el('div', 'fp-floors fp-seg'), detail = el('div', 'fp-detail');
    bar3.setAttribute('role', 'group'); bar3.setAttribute('aria-label', 'Floors shown in 3D'); detail.setAttribute('aria-live', 'polite');
    const setMode = (m) => { planMode = m; modes.querySelectorAll('button').forEach((x) => x.setAttribute('aria-pressed', x.dataset.mode === m ? 'true' : 'false')); drawFloor(); };
    ['2d', '3d'].forEach((m) => { const b = el('button', 'hs-btn hs-btn-text fp-floor', m.toUpperCase()); b.type = 'button'; b.dataset.mode = m; b.setAttribute('aria-pressed', m === planMode ? 'true' : 'false'); b.addEventListener('click', () => setMode(m)); modes.append(b); });
    const drawBar3 = () => { bar3.replaceChildren();
      const short = (slug, t) => slug === 'all' ? 'All' : /^first/i.test(t) ? '1st' : /^second/i.test(t) ? '2nd' : /^third/i.test(t) ? '3rd' : t.replace(/ floor$/i, '');
      [['all', 'All floors']].concat(plan.map((f) => [f.slug, f.title])).forEach(([slug, t]) => { const b = el('button', 'hs-btn hs-btn-text fp-floor', short(slug, t)); b.title = t; b.setAttribute('aria-label', t); b.type = 'button'; b.setAttribute('aria-pressed', slug === isoFloor ? 'true' : 'false'); b.addEventListener('click', () => { isoFloor = slug; isoRoom = null; lock = false; view = { z: 1, dx: 0, dy: 0 }; drawFloor(); }); bar3.append(b); });
      spreadBtn.hidden = !(isoFloor === 'all' && plan.length > 1); spreadBtn.setAttribute('aria-pressed', isoSpread ? 'true' : 'false'); };
    const spreadBtn = el('button', 'hs-btn hs-btn-text fp-floor', 'Exploded'); spreadBtn.type = 'button'; spreadBtn.addEventListener('click', () => spread(!isoSpread));
    const emo = el('p', 'fp-emoji'), EMO2 = '♨️ heating   🔥 fire lit   🚶 motion   ⚠️ needs a look   🚪 door   🪟 window   🔓 unlocked   Red circle = open or unlocked', EMO3 = '♨️ heating   🔥 fire lit   🚶 motion   💡 lights on (room glows yellow)   🔋 battery   ⚠️ stuck valve   🚪 door   🪟 window   🔓 unlocked   Red circle = open or unlocked';
    let viewOpen = false; const viewBtn = el('button', 'hs-btn hs-btn-text fp-floor fp-viewbtn', 'View'); viewBtn.type = 'button'; viewBtn.setAttribute('aria-expanded', 'false'); viewBtn.title = 'Rotate, zoom, exploded, walls';
    viewBtn.addEventListener('click', () => { viewOpen = !viewOpen; viewBtn.setAttribute('aria-expanded', String(viewOpen)); viewBtn.setAttribute('aria-pressed', String(viewOpen)); ctl.hidden = !viewOpen; });
    const ctl = el('div', 'fp-viewctl'); ctl.setAttribute('role', 'group'); ctl.setAttribute('aria-label', 'Move the 3D view');
    let view = { z: 1, dx: 0, dy: 0 }, lock = false, curSvg = null, vraf = 0, yraf = 0, suppressUntil = 0;
    const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
    const applyView = () => { const f = curSvg && curSvg.fit; if (!f) return;
      view.z = clamp(view.z, 1, MAXZ); if (view.z <= 1.001) view = { z: 1, dx: 0, dy: 0 };
      const w = f[2] / view.z, h = f[3] / view.z, lx = (f[2] - w) / 2 + 0.3 * w, ly = (f[3] - h) / 2 + 0.3 * h; view.dx = clamp(view.dx, -lx, lx); view.dy = clamp(view.dy, -ly, ly);
      curSvg.setAttribute('viewBox', [f[0] + f[2] / 2 + view.dx - w / 2, f[1] + f[3] / 2 + view.dy - h / 2, w, h].map((v) => Math.round(v * 100) / 100).join(' ')); holder.classList.toggle('zoomed', view.z > 1.001); viewMemo = { z: view.z, fx: view.dx / f[2], fy: view.dy / f[3] }; saveView(); };
    const focusTarget = () => { const f = curSvg && curSvg.fit, b = curSvg && curSvg.boxes && curSvg.boxes[isoRoom]; if (!f || !b) return null;
      const bw = Math.max(b[2] - b[0], 1) + 24, bh = Math.max(b[3] - b[1], 1) + 24;
      return { z: clamp(Math.min(0.7 * f[2] / bw, 0.7 * f[3] / bh), 1.3, MAXZ), dx: (b[0] + b[2]) / 2 - (f[0] + f[2] / 2), dy: (b[1] + b[3]) / 2 - (f[1] + f[3] / 2) }; };
    function animateView(to) { cancelAnimationFrame(vraf); lock = false; if (!to) return; const done = () => { lock = !!isoRoom; };
      if (calm()) { view = Object.assign({}, to); applyView(); done(); return; }
      const from = Object.assign({}, view), t0 = performance.now();
      const tick = (t) => { const k = Math.min(1, (t - t0) / 300), e = k * k * (3 - 2 * k); view = { z: from.z + (to.z - from.z) * e, dx: from.dx + (to.dx - from.dx) * e, dy: from.dy + (to.dy - from.dy) * e }; applyView(); if (k < 1) vraf = requestAnimationFrame(tick); else done(); }; vraf = requestAnimationFrame(tick); }
    function zoomAt(factor, cx, cy) { if (!curSvg || !curSvg.fit) return; cancelAnimationFrame(vraf); lock = false;
      const f = curSvg.fit, r = curSvg.getBoundingClientRect(), vb = curSvg.viewBox.baseVal; if (!r.width) return;
      const px = clamp((cx - r.left) / r.width, 0, 1), py = clamp((cy - r.top) / r.height, 0, 1), ux = vb.x + px * vb.width, uy = vb.y + py * vb.height, z = clamp(view.z * factor, 1, MAXZ), w = f[2] / z, h = f[3] / z;
      view = { z: z, dx: ux - px * w + w / 2 - (f[0] + f[2] / 2), dy: uy - py * h + h / 2 - (f[1] + f[3] / 2) }; applyView(); }
    function zoomCentre(factor) { const r = holder.getBoundingClientRect(); zoomAt(factor, r.left + r.width / 2, r.top + r.height / 2); }
    function panPx(dxp, dyp) { if (!curSvg || !curSvg.fit || view.z <= 1.001) return; const r = curSvg.getBoundingClientRect(), vb = curSvg.viewBox.baseVal; if (!r.width) return; cancelAnimationFrame(vraf); lock = false; view.dx -= dxp * vb.width / r.width; view.dy -= dyp * vb.height / r.height; applyView(); }
    function rotateTo(goal) { isoYawGoal = goal; cancelAnimationFrame(yraf);
      if (calm()) { isoYaw = goal; drawIso(); return; }
      const from = isoYaw, t0 = performance.now(); const tick = (t) => { const k = Math.min(1, (t - t0) / 350); isoYaw = from + (goal - from) * (k * k * (3 - 2 * k)); drawIso(); if (k < 1) yraf = requestAnimationFrame(tick); }; yraf = requestAnimationFrame(tick); }
    const turn = (dir, fine) => { const st = fine ? Math.PI / 12 : QUARTER; rotateTo(fine ? isoYawGoal + dir * st : Math.round(isoYawGoal / QUARTER) * QUARTER + dir * st); };
    function resetView() { isoRoom = null; cancelAnimationFrame(vraf); lock = false; rotateTo(Math.round(isoYawGoal / (4 * QUARTER)) * 4 * QUARTER); animateView({ z: 1, dx: 0, dy: 0 }); roomDetail(); }
    function selectRoom(k) { isoRoom = k && isoRoom !== k ? k : null; drawIso(); roomDetail(); animateView(isoRoom ? focusTarget() : { z: 1, dx: 0, dy: 0 }); }
    [['Turn left', 'Rotate left (Q)', () => turn(-1)], ['Turn right', 'Rotate right (E)', () => turn(1)], ['−', 'Zoom out (minus)', () => zoomCentre(1 / 1.4)], ['+', 'Zoom in (plus)', () => zoomCentre(1.4)], ['Reset view', 'Reset zoom, position, rotation and focus', resetView]].forEach(([t, tip, fn]) => {
      const b = el('button', 'hs-btn hs-btn-text fp-floor', t); b.type = 'button'; b.title = tip; b.setAttribute('aria-label', tip); b.addEventListener('click', fn); ctl.append(b); });
    const cutBtns = {}, cutGroup = el('span', 'fp-cut fp-seg'); cutGroup.setAttribute('role', 'group'); cutGroup.setAttribute('aria-label', 'Walls facing you');
    [['clear', 'See-through'], ['low', 'Low'], ['full', 'Full']].forEach(([k, t]) => { const b = el('button', 'hs-btn hs-btn-text fp-floor', t); b.type = 'button'; b.setAttribute('aria-pressed', k === isoCut ? 'true' : 'false'); b.title = 'Walls facing you: ' + t.toLowerCase();
      b.addEventListener('click', () => { isoCut = k; Object.keys(cutBtns).forEach((x) => cutBtns[x].setAttribute('aria-pressed', x === k ? 'true' : 'false')); drawIso(); }); cutBtns[k] = b; cutGroup.append(b); });
    const wl = el('label', 'fp-wall'), wr = el('input'); wr.type = 'range'; wr.min = '16'; wr.max = '80'; wr.step = '2'; wr.value = String(isoWall); wr.setAttribute('aria-label', 'Wall height');
    wr.addEventListener('input', () => { isoWall = +wr.value; drawIso(); }); wl.append(el('span', '', 'Wall height'), wr);
    const detBtn = el('button', 'hs-btn hs-btn-text fp-floor', 'Details'); detBtn.type = 'button'; detBtn.title = 'Show lights, furniture and interior doors'; detBtn.setAttribute('aria-pressed', isoDetails ? 'true' : 'false');
    detBtn.addEventListener('click', () => { isoDetails = !isoDetails; detBtn.setAttribute('aria-pressed', String(isoDetails)); drawIso(); });
    ctl.append(spreadBtn, detBtn, cutGroup, wl);
    holder.setAttribute('aria-label', '3D floor plan. Arrow keys move, plus and minus zoom, Q and E rotate, zero resets.');
    // pointers: one finger or the left button moves, two fingers pinch, the right button turns
    const ptrs = new Map(); let moved = 0, pinch = null;
    const onMove = (e) => { const p = ptrs.get(e.pointerId); if (!p) return; const ddx = e.clientX - p.x, ddy = e.clientY - p.y; p.x = e.clientX; p.y = e.clientY;
      if (ptrs.size >= 2) { const [a, b] = Array.from(ptrs.values()), d = Math.hypot(a.x - b.x, a.y - b.y) || 1, mx = (a.x + b.x) / 2, my = (a.y + b.y) / 2;
        if (pinch) { moved += 99; zoomAt(d / pinch.d, mx, my); panPx(mx - pinch.x, my - pinch.y); } pinch = { d: d, x: mx, y: my }; return; }
      moved += Math.abs(ddx) + Math.abs(ddy); if (moved <= 5) return; holder.classList.add('dragging');
      if (p.b === 2) { isoYaw += ddx * 0.01; isoYawGoal = isoYaw; cancelAnimationFrame(yraf); drawIso(); } else panPx(ddx, ddy); };
    const onUp = (e) => { ptrs.delete(e.pointerId); pinch = null; if (!ptrs.size) { if (moved > 5) suppressUntil = performance.now() + 120; holder.classList.remove('dragging'); window.removeEventListener('pointermove', onMove); window.removeEventListener('pointerup', onUp); window.removeEventListener('pointercancel', onUp); } };
    holder.addEventListener('pointerdown', (e) => { if (planMode !== '3d' || (e.pointerType === 'mouse' && e.button === 1)) return;
      if (!ptrs.size) { moved = 0; pinch = null; window.addEventListener('pointermove', onMove); window.addEventListener('pointerup', onUp); window.addEventListener('pointercancel', onUp); } ptrs.set(e.pointerId, { x: e.clientX, y: e.clientY, b: e.button }); });
    holder.addEventListener('click', (e) => { if (performance.now() < suppressUntil) { e.stopPropagation(); e.preventDefault(); } }, true);
    holder.addEventListener('contextmenu', (e) => { if (planMode === '3d') e.preventDefault(); });
    holder.addEventListener('wheel', (e) => { if (planMode !== '3d') return; e.preventDefault(); zoomAt(Math.exp(-e.deltaY * (e.deltaMode === 1 ? 0.05 : 0.0015)), e.clientX, e.clientY); }, { passive: false });
    holder.addEventListener('keydown', (e) => { if (planMode !== '3d' || e.ctrlKey || e.metaKey || e.altKey) return; const k = e.key, st = 60; let hit = true;
      if (k === 'ArrowLeft') panPx(st, 0); else if (k === 'ArrowRight') panPx(-st, 0); else if (k === 'ArrowUp') panPx(0, st); else if (k === 'ArrowDown') panPx(0, -st);
      else if (k === '+' || k === '=') zoomCentre(1.4); else if (k === '-' || k === '_') zoomCentre(1 / 1.4);
      else if (k === 'q' || k === 'Q') turn(-1, e.shiftKey); else if (k === 'e' || k === 'E') turn(1, e.shiftKey);
      else if (k === '0' || k === 'Escape') resetView(); else hit = false;
      if (hit) e.preventDefault(); });
    let lastW = 0; if (window.ResizeObserver) new ResizeObserver(() => { const w = holder.clientWidth; if (planMode === '3d' && w && Math.abs(w - lastW) > 2) { lastW = w; drawIso(); } }).observe(holder);
    let raf = 0;
    function spread(on) { isoSpread = on; const goal = on ? 1 : 0; cancelAnimationFrame(raf); drawBar3();
      if (calm()) { isoT = goal; drawIso(); return; }
      const from = isoT, t0 = performance.now(); const tick = (t) => { const k = Math.min(1, (t - t0) / 350); isoT = from + (goal - from) * (k * k * (3 - 2 * k)); drawIso(); if (k < 1) raf = requestAnimationFrame(tick); }; raf = requestAnimationFrame(tick); }
    function roomDetail() {
      detail.replaceChildren(); if (!isoRoom) return;
      const nm = {}; plan.forEach((f) => f.rooms.forEach((r) => { nm[r.key] = r.name; })); const o = rooms[isoRoom];
      const box = el('div', 'fp-detail-box'); box.append(el('h3', '', nm[isoRoom] || isoRoom));
      if (!o) { box.append(el('p', 'hs-muted', 'No data for this room.')); detail.append(box); return; }
      const HEAT = { cold: 'Cold', warm: 'Warm', hot: 'Hot' }, row = (k, v) => { const r = el('div', 'hs-row'); r.append(el('span', '', k), el('b', '', v)); box.append(r); };
      row('Temperature', o.temp === null || o.temp === undefined ? 'No data' : fmt(o.temp, '°') + (HEAT[o.heat] ? ' (' + HEAT[o.heat].toLowerCase() + ')' : ''));
      if (o.target !== null && o.target !== undefined) row('Target', fmt(o.target, '°'));
      row('Heating', o.heating ? 'On' : 'Not heating'); if (o.fire) row('Fire', 'Lit'); if (o.motion) row('Motion', 'Seen now');
      (o.people || []).forEach((p) => { if ((p.odds || []).length) box.append(oddsBox(p)); });
      row('People', (o.people || []).length ? o.people.map((p) => p.name + (p.confidence && p.confidence !== 'high' ? ' (likely)' : '')).join(', ') : 'None placed here');
      (o.batteries || []).forEach((b) => row('Battery', b.name + (b.pct === null || b.pct === undefined ? '' : ' ' + Math.round(b.pct) + '%')));
      (o.openings || []).forEach((op) => row(op.name, op.kind === 'lock' ? (op.unlocked ? 'Unlocked' : 'Locked') : op.open ? 'Open' : 'Closed'));
      notes.filter((n) => n.room === isoRoom).forEach((n) => box.append(el('p', 'fp-note', n.text)));
      detail.append(box);
    }
    function drawList() {
      const shownFloors = isoFloor === 'all' ? plan : plan.filter((x) => x.slug === isoFloor), keys = {}; shownFloors.forEach((f) => f.rooms.forEach((r) => { keys[r.key] = r.name; }));
      const here = notes.filter((n) => keys[n.room]);
      list.replaceChildren(); if (here.length) { list.append(el('h3', '', 'To look at')); here.forEach((n) => { const b = el('button', 'fp-note fp-note-btn', (n.kind === 'battery' ? '🔋 ' : n.kind === 'valve' ? '♨️ ' : n.kind === 'unlocked' ? '🔓 ' : '🚪 ') + keys[n.room] + ': ' + n.text); b.type = 'button'; b.addEventListener('click', () => { if (isoRoom !== n.room) selectRoom(n.room); }); list.append(b); }); }
    }
    function drawIso() {
      saveView();
      if (!window.HouseIso) { holder.replaceChildren(el('p', 'hs-placeholder', 'The 3D view could not load. Use 2D.')); return; }
      const ae = document.activeElement, again = ae && holder.contains(ae) && ae.getAttribute && ae.getAttribute('data-room');
      const opts = { floors: plan, data: d, floor: isoFloor, explode: isoT, yaw: isoYaw, wall: isoWall, cut: isoCut, details: isoDetails, room: isoRoom, fmt: fmt, initials: initials, base: base, k: 1, onSelect: selectRoom };
      const W = Math.min(holder.clientWidth || 360, 820); let s = window.HouseIso.render(opts);
      // keep labels about 10 px tall on screen: scale label sizes (in plan units) by how much the drawing is shrunk to fit
      const K = clamp(10 / (9 * (W / s.fit[2])), s.unit, s.unit * 4); if (K > s.kEff * 1.02) { opts.k = K; s = window.HouseIso.render(opts); }
      s.style.setProperty('--k', String(Math.round(s.kEff * 100) / 100)); if (isoRoom) s.classList.add('iso-focus');
      holder.replaceChildren(s); curSvg = s; lastW = holder.clientWidth;
      if (isoRoom && !plan.some((x) => x.rooms.some((r) => r.key === isoRoom))) { isoRoom = null; s.classList.remove('iso-focus'); }
      if (pendingView) { view = { z: pendingView.z, dx: pendingView.fx * s.fit[2], dy: pendingView.fy * s.fit[3] }; pendingView = null; if (isoRoom) lock = true; }
      if (lock && isoRoom) { const t = focusTarget(); if (t) view = t; }
      applyView();
      if (again) { const n = holder.querySelector('[data-room="' + again + '"]'); if (n && n.focus) n.focus({ preventScroll: true }); }
    }
    function drawFloor() {
      saveView();
      const three = planMode === '3d'; bar.hidden = three; bar3.hidden = !three; ctl.hidden = !(three && viewOpen); viewBtn.hidden = !three; emo.textContent = three ? EMO3 : EMO2; if (three) { holder.tabIndex = 0; holder.setAttribute('role', 'group'); } else { holder.removeAttribute('tabindex'); holder.removeAttribute('role'); } detail.hidden = !three; holder.classList.toggle('iso', three);
      if (three) { drawBar3(); if (isoFloor !== 'all' && !plan.some((x) => x.slug === isoFloor)) isoFloor = 'all'; if (isoFloor === 'all') isoT = isoSpread ? 1 : 0; drawIso(); drawList(); roomDetail(); return; }
      const f = plan.find((x) => x.slug === floorSlug) || plan[0];
      const all = f.rooms.map((r) => bbox(r.points)), x0 = Math.min.apply(null, all.map((b) => b[0])) - 8, y0 = Math.min.apply(null, all.map((b) => b[1])) - 8;
      const s = svg('svg', { viewBox: [x0, y0, Math.max.apply(null, all.map((b) => b[2])) - x0 + 8, Math.max.apply(null, all.map((b) => b[3])) - y0 + 8].join(' '), class: 'fp-svg', role: 'img', 'aria-label': f.title + ' plan' });
      f.stairs.forEach((st) => s.append(svg('rect', { class: 'fp-stairs', x: st[0], y: st[1], width: st[2], height: st[3] })));
      f.rooms.forEach((r, ri) => {
        const o = rooms[r.key] || {}, g = svg('g', { class: 'fp-room ' + (o.heat || 'none') }), bb = all[ri];
        g.append(svg('polygon', { points: r.points }));
        const small = r.w < 110, hasTemp = o.temp !== null && o.temp !== undefined, people = (o.people || []).slice(0, 3);
        const flags = [o.heating ? '♨️' : '', o.fire ? '🔥' : '', o.motion ? '🚶' : '', ((o.batteries || []).length || (notes.some((n) => n.room === r.key && n.kind === 'valve'))) ? '⚠️' : ''].filter(Boolean);
        const top = r.cy - (people.length ? 50 : 20);
        if (flags.length) g.append(svg('text', { class: 'fp-flags', x: r.cx, y: top - 22, 'text-anchor': 'middle' }, flags.join(' ')));
        g.append(svg('text', { class: 'fp-name' + (small ? ' sm' : ''), x: r.cx, y: hasTemp || people.length ? top : r.cy + 6, 'text-anchor': 'middle' }, r.name));
        if (hasTemp) g.append(svg('text', { class: 'fp-temp', x: r.cx, y: top + 26, 'text-anchor': 'middle' }, fmt(o.temp, '°')));
        people.forEach((p, i, a) => { const x = r.cx + (i - (a.length - 1) / 2) * 46, y = top + 70, id = 'fp-' + f.slug + '-' + ri + '-' + i;
          const pg = svg('g', { class: 'fp-person' + (p.confidence && p.confidence !== 'high' ? ' likely' : '') });
          pg.append(svg('circle', { cx: x, cy: y, r: 22 }));
          if (p.picture) { const cp = svg('clipPath', { id: id }); cp.append(svg('circle', { cx: x, cy: y, r: 22 })); pg.append(cp); const im = svg('image', { href: base + p.picture, x: x - 22, y: y - 22, width: 44, height: 44, 'clip-path': 'url(#' + id + ')', preserveAspectRatio: 'xMidYMid slice' }); pg.append(im); }
          else pg.append(svg('text', { x: x, y: y + 5, 'text-anchor': 'middle' }, initials(p.name)));
          pg.append(svg('circle', { class: 'ring', cx: x, cy: y, r: 22 }), svg('title', {}, p.name + ' (likely)')); g.append(pg); });
        const ops = (o.openings || []).slice(0, 6);
        ops.forEach((op, i, a) => { const x = r.cx + (i - (a.length - 1) / 2) * 26, y = bb[3] - 14, bad = op.open || op.unlocked;
          const og = svg('g', { class: 'fp-open' + (bad ? ' bad' : '') }); if (bad) og.append(svg('circle', { cx: x, cy: y - 5, r: 13 }));
          og.append(svg('text', { x: x, y: y, 'text-anchor': 'middle' }, op.kind === 'lock' ? (op.unlocked ? '🔓' : '🔒') : OPEN_ICON[op.kind] || '🚪'), svg('title', {}, op.name + (op.open ? ' (open)' : op.unlocked ? ' (unlocked)' : ' (closed)'))); g.append(og); });
        s.append(g);
      });
      (f.marks || []).forEach((m) => {
        if (m.way) { const wg = svg('g', { class: 'fp-mark way' }), a = m.node; ['gp', 'wd'].forEach((c) => wg.append(svg('line', { x1: a.getAttribute('x1'), y1: a.getAttribute('y1'), x2: a.getAttribute('x2'), y2: a.getAttribute('y2'), class: c }))); wg.append(svg('title', {}, 'doorway (no door)')); s.append(wg); return; }
        const st = (d.openings || {})[m.id] || {}, bad = st.open || st.unlocked, g = svg('g', { class: 'fp-mark ' + (m.win ? 'win' : 'door') + (st.known ? ' sensed' : '') + (bad ? ' bad' : '') });
        if (m.win) { g.append(svg('line', { x1: m.node.getAttribute('x1'), y1: m.node.getAttribute('y1'), x2: m.node.getAttribute('x2'), y2: m.node.getAttribute('y2'), class: 'wl' })); }
        else { const ln = (sel) => m.node.querySelector(sel);
          const leaf = ln('.dleaf'), arc = ln('.darc'), closed = ln('.dclosed');
          if (bad) { if (leaf) g.append(svg('line', { x1: leaf.getAttribute('x1'), y1: leaf.getAttribute('y1'), x2: leaf.getAttribute('x2'), y2: leaf.getAttribute('y2'), class: 'dl' })); if (arc) g.append(svg('path', { d: arc.getAttribute('d'), class: 'da' })); }
          else if (closed) g.append(svg('line', { x1: closed.getAttribute('x1'), y1: closed.getAttribute('y1'), x2: closed.getAttribute('x2'), y2: closed.getAttribute('y2'), class: 'dc' })); }
        g.append(svg('title', {}, m.id.replace(/^door_/, '').replace(/_/g, ' ') + (bad ? (st.open ? ' (open)' : ' (unlocked)') : '')));
        s.append(g);
      });
      holder.replaceChildren(s);
      const keys = f.rooms.map((r) => r.key), names = {}; f.rooms.forEach((r) => { names[r.key] = r.name; });
      const here = notes.filter((n) => keys.indexOf(n.room) >= 0);
      list.replaceChildren();
      if (here.length) { list.append(el('h3', '', 'To look at on this floor')); here.forEach((n) => list.append(el('p', 'fp-note', (n.kind === 'battery' ? '🔋 ' : n.kind === 'valve' ? '♨️ ' : n.kind === 'unlocked' ? '🔓 ' : '🚪 ') + names[n.room] + ': ' + n.text))); }
    }
    drawFloor();
    const row2 = el('div', 'fp-row'); row2.append(bar, bar3, modes, viewBtn);
    c.append(row2, ctl, holder, detail, list);
    const legend = el('div', 'fp-legend'); [['cold', 'Cold'], ['warm', 'Warm'], ['hot', 'Hot'], ['none', 'No reading']].forEach(([k, t]) => { const i = el('span', 'fp-key'); i.append(el('i', 'fp-sw ' + k), document.createTextNode(t)); legend.append(i); });
    c.append(legend, emo);
    const miss = (d.people_home || 0) - (d.people_placed || 0);
    if (miss > 0) c.append(el('p', 'ih-metadata', miss + ' ' + (miss === 1 ? 'person is' : 'people are') + ' home but not placed in a room.'));
    c.append(el('p', 'ih-metadata', 'Rooms come from Home Assistant areas, climate, door, lock and motion sensors, the Where add-on and the battery forecast. Read-only.'));
    wrap.append(c); return wrap;
  }

  /* ---- Household actions: the server has the fixed list; the page only sends a name ---- */
  let asking = null;   // the action waiting for "Yes" (kept across the refresh)
  async function act(name, extra) {
    let out = null;
    try {
      const r = await fetch(base + 'api/action', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(Object.assign({ action: name }, extra || {})) });
      out = await r.json();
    } catch (e) { out = null; }
    if (window.IHToast) window.IHToast.show(out && out.ok ? 'Sent to the house' : (out && out.error) || 'That did not work');
    if (document.activeElement) document.activeElement.blur();
    refresh(); setTimeout(refresh, 4000);   // the house takes a moment to change
  }
  function button(label, onClick) { const b = el('button', 'hs-btn hs-btn-text', label); b.type = 'button'; b.addEventListener('click', onClick); return b; }
  function actionRow(text, label, onClick) { const row = el('div', 'hs-row'); row.append(el('span', '', text), button(label, onClick)); return row; }
  function confirmRow(name, text, label, question) {
    if (asking !== name) return actionRow(text, label, () => { asking = name; drawView(); });
    const row = el('div', 'hs-row'), yes = button('Yes, ' + label.toLowerCase(), () => { asking = null; drawView(); act(name, { confirm: true }); }), no = button('Cancel', () => { asking = null; drawView(); });
    row.append(el('span', '', question), yes, no); return row;
  }

  /* ---- Bedtime ---- */
  function bedtime(d) {
    if (!d || !d.available) return unavailable('The bedtime check');
    const wrap = el('div', 'hs-view');
    if (d.fire) wrap.append(tagIcon(el('span', 'hs-tag bad', 'Smoke or CO alarm is on')));
    const check = card('House check');
    if (!d.checks.length) check.append(el('p', 'hs-muted', 'The check is not available.'));
    for (const x of d.checks) { const row = el('div', 'hs-row'); row.append(el('span', '', x.name), tagIcon(el('span', 'hs-tag ' + (x.ok === null ? 'bad' : x.ok ? 'ok' : 'warn'), x.text))); check.append(row); }
    wrap.append(check);
    const k = d.controls, c = card('Controls');
    if (k.lock_up.available) c.append(confirmRow('lock_up', 'Downstairs and doors', 'Lights off and lock up', 'Turn off the downstairs and outside lights, the snug plug and TVs, pause downstairs music, and lock the kitchen and utility doors (only if they are shut)?'));
    if (k.alarm.available) c.append(confirmRow('alarm_night', 'Alarm: ' + k.alarm.state.replace(/_/g, ' '), 'Set alarm night', 'Arm the alarm in Partial protection?'));
    if (k.wake_time.available) {
      const row = el('div', 'hs-row'), input = el('input'); input.type = 'time'; input.value = k.wake_time.time; input.setAttribute('aria-label', 'Wake-up time');
      row.append(el('span', '', 'Wake-up time'), input, button('Save', () => { if (input.value) act('wake_time', { value: input.value.slice(0, 5) }); })); c.append(row);
    }
    if (k.wake_on.available) c.append(actionRow('Wake-up light is ' + (k.wake_on.on ? 'on' : 'off'), k.wake_on.on ? 'Turn off' : 'Turn on', () => act(k.wake_on.on ? 'wake_off' : 'wake_on')));
    if (k.pause_ads.available) c.append(actionRow(k.pause_ads.paused ? 'Ad blocking is paused' : 'Ad blocking is on', k.pause_ads.paused ? 'Resume' : 'Pause ads 10 min', () => act('pause_ads')));
    if (k.halloween.available) c.append(actionRow('Halloween mode is ' + (k.halloween.on ? 'on' : 'off'), k.halloween.on ? 'Turn off' : 'Turn on', () => act(k.halloween.on ? 'halloween_off' : 'halloween_on')));
    wrap.append(c);
    return wrap;
  }

  function awayCard(list) {
    const c = card('Motion while you were out');
    for (const x of list) { const row = el('div', 'hs-row'), t = x.when.split(' '); row.append(el('span', '', x.room), tagIcon(el('span', 'hs-tag warn', day(new Date().getFullYear() + '-' + t[0]) + ' ' + (t[1] || '')))); c.append(row); }
    c.append(button('Dismiss', () => act('dismiss_motion')));
    return c;
  }

  /* ---- Security ---- */
  const RECENT = { active: ['Now', 'warn'], recent: ['Recent', 'warn'], fading: ['Earlier', ''], idle: ['Quiet', 'ok'] };
  function activity(a, wrap) {
    const head = card('Activity', a.total + ' motion event' + (a.total === 1 ? '' : 's') + ' in the last 3 hours. ' + (a.now.length ? 'Now: ' + a.now.join(', ') + '.' : 'Quiet right now.'));
    for (const f of a.floors) {
      head.append(el('h3', '', f.title));
      for (const r of f.rooms) {
        const row = el('div', 'hs-row'), l = el('div'); l.append(el('span', '', r.name));
        if (r.count !== null) l.append(el('div', 'hs-muted', r.count + ' in 3 hours'));
        r.doors.forEach((x) => l.append(el('div', 'hs-muted', x.name + ': ' + (x.open ? 'open' : 'closed'))));
        row.append(l);
        const t = r.now ? RECENT.active : RECENT[r.recency];
        if (t) row.append(tagIcon(el('span', 'hs-tag ' + t[1], t[0])));
        head.append(row);
      }
    }
    wrap.append(head);
  }
  function security(d) {
    const a = d.activity && d.activity.available ? d.activity : null;
    if (!d.available && !a) return unavailable('Security');
    const wrap = el('div', 'hs-view');
    const list = (title, items, good) => { if (!items.length) return; const c = card(title);
      for (const x of items) { const row = el('div', 'hs-row'); row.append(el('span', '', x.name), tagIcon(el('span', 'hs-tag ' + (!x.available ? 'bad' : x.ok === undefined ? '' : x.ok ? 'ok' : 'warn'), x.available ? x.state : 'unavailable'))); c.append(row); } wrap.append(c); };
    if ((d.away || []).length) wrap.append(awayCard(d.away));
    list('Alarm', d.alarms); list('Locks', d.locks); list('Doors and windows', d.contacts);
    if (a) activity(a, wrap);
    wrap.append(el('p', 'ih-metadata', 'Found by entity type (lock, alarm panel, door/window sensors).')); return wrap;
  }

  /* ---- Energy (named Octopus sources, see ENERGY_GROUPS in house.py) ---- */
  const EF = { w: (v) => Math.round(v) + ' W', kwh: (v) => fmt(v, ' kWh'), gbp: (v) => '\u00A3' + v.toFixed(2), rate: (v) => fmt(v * 100, 'p/kWh') };
  function energy(d) {
    if (!d.available) return unavailable('Energy');
    const wrap = el('div', 'hs-view'), ap = d.appliances || { cards: [] };
    ap.cards.forEach((a) => wrap.append(applianceCard(a)));
    if (ap.wash && isAdmin()) wrap.append(washCard());
    for (const g of d.groups) {
      const c = card(g.title);
      g.rows.forEach((r) => { const row = el('div', 'hs-row'); row.append(el('span', '', r.name), el('b', '', r.value === null ? '-' : EF[r.fmt](r.value))); c.append(row); });
      wrap.append(c);
    }
    if ((d.sessions || []).length) wrap.append(sessionsCard(d.sessions));
    if (d.prices && d.prices.slots.length) wrap.append(pricesCard(d.prices));
    (d.graphs || []).forEach((g) => wrap.append(graphCard(g)));
    return wrap;
  }
  function applianceCard(a) {
    const c = card(a.title);
    const add = (k, v) => { const row = el('div', 'hs-row'); row.append(el('span', '', k), el('b', '', v)); c.append(row); };
    const temp = (v) => (v === null ? '-' : v + ' \u00b0C');
    add('State', a.state || 'Not available');
    if (a.program) add('Programme', a.program);
    if (a.progress !== null) add('Progress', a.progress + '%');
    if (a.left_min !== null) add('Time left', (a.left_min >= 60 ? Math.floor(a.left_min / 60) + ' h ' : '') + (a.left_min % 60) + ' min, ends ' + clock(a.finish));
    add('Door', a.door || 'Not available');
    if (a.kind === 'oven') { add('Oven temperature', temp(a.temp)); if (a.target !== null) add('Set to', temp(a.target)); }
    return c;
  }
  function washCard() {
    const c = card('Overnight wash'), b = el('button', 'hs-btn hs-btn-text', 'Start overnight wash'), msg = el('p', 'hs-muted', '');
    b.type = 'button'; msg.setAttribute('aria-live', 'polite');
    b.addEventListener('click', async () => {
      if (!window.confirm('Start the overnight wash on the dishwasher?')) return;
      b.disabled = true; msg.textContent = '';
      try {
        const r = await fetch(base + 'api/overnight_wash', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ confirm: true }) });
        const j = await r.json(); if (!r.ok || !j.ok) throw new Error(j.error || 'failed');
        msg.textContent = 'Sent. Check the dishwasher state above.';
      } catch (e) { msg.textContent = 'Could not start the overnight wash.'; b.disabled = false; }
    });
    c.append(b, msg);
    return c;
  }
  const clock = (t) => new Date(t * 1000).toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });
  const when = (s) => new Date(s.start * 1000).toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' }) + ', ' + clock(s.start) + ' to ' + clock(s.end);
  const openTables = new Set();   // the page redraws every minute: keep opened lists open
  function sessionsCard(list) {
    const c = card('Saving and free electricity sessions');
    for (const s of list) {
      const row = el('div', 'hs-row');
      const text = s.now ? 'On now until ' + clock(s.now.end) : s.next ? when(s.next) : s.known ? 'None coming up' : 'Not available';
      row.append(el('span', '', s.title), el('b', '', text)); c.append(row);
    }
    return c;
  }
  function pricesCard(p) {
    const cheap = p.cheap, isCheap = (s) => !!cheap && s.start >= cheap.start && s.end <= cheap.end;
    const c = card('Electricity price, next 24 hours', cheap ? 'Cheap slot: ' + clock(cheap.start) + ' to ' + clock(cheap.end) + ' at ' + EF.rate(cheap.price) : 'The same price all the time.');
    const top = Math.max.apply(null, p.slots.map((s) => s.price).concat(0.01)), W = 480, H = 120, step = W / p.slots.length;
    const g = svg('svg', { viewBox: '0 0 ' + W + ' ' + H, class: 'en-chart', preserveAspectRatio: 'none', role: 'img', 'aria-label': 'Electricity price for each slot in the next 24 hours' });
    p.slots.forEach((s, i) => { const h = Math.max(2, Math.max(0, s.price) / top * (H - 4));
      const r = svg('rect', { class: 'en-bar' + (isCheap(s) ? ' cheap' : ''), x: i * step + 1, y: H - h, width: Math.max(1, step - 2), height: h });
      r.append(svg('title', {}, clock(s.start) + ': ' + EF.rate(s.price) + (isCheap(s) ? ' (cheap slot)' : ''))); g.append(r); });
    c.append(g, axis(p.slots[0].start, p.slots[p.slots.length - 1].end, '0 to ' + EF.rate(top)));
    c.append(listBox('Prices as a list', 'Price', p.slots.map((s) => [clock(s.start), EF.rate(s.price) + (isCheap(s) ? ' (cheap)' : '')])));
    return c;
  }
  function graphCard(g) {
    const show = (v) => (g.unit === 'W' ? Math.round(v) + ' W' : fmt(v, ' ' + g.unit));
    const now = typeof g.latest === 'number' ? g.latest : null;   // the sensor now, newer than the last 15 minute bucket
    const vals = g.points.map((p) => p[1]).concat(now === null ? [] : [now]), high = Math.max.apply(null, vals), top = Math.max(high, 1), W = 480, H = 120;
    const x = (t) => (t - g.from) / (g.to - g.from) * W, y = (v) => H - 2 - Math.max(0, v) / top * (H - 4);
    const c = card(g.title, 'Latest ' + show(vals[vals.length - 1]) + ', highest ' + show(high));
    const s = svg('svg', { viewBox: '0 0 ' + W + ' ' + H, class: 'en-chart', preserveAspectRatio: 'none', role: 'img', 'aria-label': g.title });
    const line = g.points.map((p) => [x(p[0] + 450), y(p[1])]).concat(now === null ? [] : [[W, y(now)]]);
    s.append(svg('polyline', { class: 'en-line', points: line.map((p) => p[0].toFixed(1) + ',' + p[1].toFixed(1)).join(' ') }));
    g.points.forEach((p) => { const r = svg('rect', { class: 'en-hit', x: x(p[0]), y: 0, width: W / 96, height: H }); r.append(svg('title', {}, clock(p[0]) + ': ' + show(p[1]))); s.append(r); });
    c.append(s, axis(g.from, g.to, '0 to ' + show(top)));
    c.append(listBox(g.title + ' as a list', g.unit, g.points.map((p) => [clock(p[0]), show(p[1])]).concat(now === null ? [] : [['Now', show(now)]])));
    return c;
  }
  function axis(from, to, scale) { const a = el('div', 'en-axis'); a.append(el('span', '', clock(from)), el('span', '', scale), el('span', '', clock(to))); return a; }
  function listBox(title, head, rows) {
    const det = el('details', 'en-table'), t = el('table', 'table'), hr = el('tr'), th = el('thead'), body = el('tbody');
    det.open = openTables.has(title);
    det.addEventListener('toggle', () => { if (det.open) openTables.add(title); else openTables.delete(title); });
    hr.append(el('th', '', 'From'), el('th', '', head)); th.append(hr);
    rows.forEach((r) => { const tr = el('tr'); r.forEach((v) => tr.append(el('td', '', v))); body.append(tr); });
    t.append(th, body); det.append(el('summary', '', title), t); return det;
  }

  /* ---- Networks (Zigbee, Wi-Fi, Matter, Thread) ---- */
  function networks(d) {
    const wrap = el('div', 'hs-view'), z = d.zigbee || {};
    const c = card('Zigbee', z.found ? z.count + ' devices found by link quality.' : 'No Zigbee link-quality entities found.');
    if (z.found) {
      c.append(el('p', 'hs-sub', (z.offline.length ? z.offline.length + ' offline' : 'None offline')));
      z.offline.forEach((x) => { const row = el('div', 'hs-row'); row.append(el('span', '', x.name), tagIcon(el('span', 'hs-tag bad', 'offline'))); c.append(row); });
      if (z.weakest.length) { c.append(el('p', 'ih-metadata', 'Weakest signal')); z.weakest.forEach((x) => { const row = el('div', 'hs-row'); row.append(el('span', '', x.name), el('b', '', fmt(x.quality))); c.append(row); }); }
    }
    wrap.append(c);
    if ((d.connectivity || []).length) { const k = card('Connectivity'); d.connectivity.forEach((x) => { const row = el('div', 'hs-row'); row.append(el('span', '', x.name), tagIcon(el('span', 'hs-tag ' + (!x.available ? 'bad' : x.online ? 'ok' : 'warn'), !x.available ? 'unavailable' : x.online ? 'online' : 'offline'))); k.append(row); }); wrap.append(k); }
    const w = d.wifi || {}, wc = card('Wi-Fi', w.found ? (w.nodes.length + ' mesh points; ' + (w.clients.total !== undefined ? w.clients.total + ' devices connected' : 'client count not available')) : 'No Wi-Fi data found.');
    if (w.found) {
      w.nodes.forEach((x) => { const row = el('div', 'hs-row'); row.append(el('span', '', x.name), tagIcon(el('span', 'hs-tag ' + (!x.available ? 'bad' : x.online ? 'ok' : 'warn'), !x.available ? 'unavailable' : x.online ? 'online' : 'offline'))); wc.append(row); });
      const parts = ['wifi', 'wired', 'iot', 'guest'].filter((k) => w.clients[k] !== undefined).map((k) => w.clients[k] + ' ' + k); if (parts.length) wc.append(el('p', 'ih-metadata', 'Connected: ' + parts.join(', ') + '.'));
    }
    wrap.append(wc);
    const m = d.matter || {}, mc = card('Matter', m.found ? m.count + ' devices' + (m.offline.length ? ', ' + m.offline.length + ' offline' : ', all online') : 'No Matter devices found.');
    (m.devices || []).forEach((x) => { const row = el('div', 'hs-row'); row.append(el('span', '', x.name), tagIcon(el('span', 'hs-tag ' + (x.online ? 'ok' : 'warn'), x.online ? 'online' : 'offline'))); mc.append(row); });
    wrap.append(mc);
    const t = d.thread || {}, tc = card('Thread', t.found ? 'Thread network set up.' : 'No Thread network found.');
    (t.networks || []).forEach((x) => { const row = el('div', 'hs-row'); row.append(el('span', '', x.name || 'Thread network'), el('span', 'hs-muted', 'channel ' + (x.channel === undefined || x.channel === null ? '-' : x.channel) + (x.preferred ? ', preferred' : ''))); tc.append(row); });
    wrap.append(tc);
    return wrap;
  }

  // Today: date, weather, birthdays, lights on and links, around one to-do list
  const WEATHER = { 'clear-night': ['\u{1F319}', 'Clear'], cloudy: ['\u2601\uFE0F', 'Cloudy'], fog: ['\u{1F32B}\uFE0F', 'Fog'], hail: ['\u{1F328}\uFE0F', 'Hail'], lightning: ['\u{1F329}\uFE0F', 'Lightning'],
    'lightning-rainy': ['\u26C8\uFE0F', 'Thunder and rain'], partlycloudy: ['\u26C5', 'Partly cloudy'], pouring: ['\u{1F327}\uFE0F', 'Pouring'], rainy: ['\u{1F327}\uFE0F', 'Rain'], snowy: ['\u2744\uFE0F', 'Snow'],
    'snowy-rainy': ['\u{1F328}\uFE0F', 'Sleet'], sunny: ['\u2600\uFE0F', 'Sunny'], windy: ['\u{1F32C}\uFE0F', 'Windy'], 'windy-variant': ['\u{1F32C}\uFE0F', 'Windy'], exceptional: ['\u26A0\uFE0F', 'Severe'] };
  const sky = (c) => WEATHER[c] || ['', String(c || '')];
  const degrees = (n) => (n === null || n === undefined ? '-' : Math.round(n) + '\u00b0');
  const plainRow = (left, right) => { const r = el('div', 'hs-row'); r.append(el('span', '', left), el('span', 'hs-muted', right)); return r; };
  const topLink = (cls, href, text) => { const a = el('a', cls, text); a.href = href; a.target = '_top'; return a; };
  function weatherCard(w) {
    const c = card('Weather');
    if (!w.available) { c.append(el('p', 'hs-sub', 'Not available.')); return c; }
    if (w.now) c.append(el('span', 'hs-big', sky(w.now.condition)[0] + ' ' + degrees(w.now.temp)), el('span', 'hs-muted', sky(w.now.condition)[1]));
    if (w.hours.length) { const g = el('div', 'td-hours'); for (const h of w.hours) { const b = el('div'); b.title = sky(h.condition)[1]; b.append(el('span', 'hs-muted', h.time), el('span', '', sky(h.condition)[0]), el('b', '', degrees(h.temp))); g.append(b); } c.append(g); }
    for (const x of w.days) c.append(plainRow(x.day + ' ' + sky(x.condition)[0] + ' ' + sky(x.condition)[1], degrees(x.high) + ' / ' + degrees(x.low)));
    return c;
  }
  function birthdayCard(b) {
    const c = card('Birthdays');
    if (!b.available) c.append(el('p', 'hs-sub', 'Birthdays are not available.'));
    else if (!b.rows.length) c.append(el('p', 'hs-sub', 'None in the next two weeks.'));
    else for (const r of b.rows) c.append(plainRow(r.name + (r.age === null ? '' : ' (' + r.age + ')'), r.days === 0 ? 'Today' : r.days === 1 ? 'Tomorrow' : r.date + ', in ' + r.days + ' days'));
    return c;
  }
  function lightsCard(l) {
    const c = card('Lights on', l.available ? (l.total ? 'Tap a floor to open it.' : 'All off.') : 'Not available.');
    if (l.available) for (const f of l.floors) { const a = topLink('hs-row td-link', f.href, ''); a.append(el('span', '', f.floor), el('b', f.on ? '' : 'hs-muted', f.on)); c.append(a); }
    return c;
  }
  function today(d) {
    const g = d && d.glance;
    if (!g) return unavailable('Today');
    const wrap = el('div', 'hs-view'), head = card(g.date, g.festive), grid = el('div', 'hs-grid');
    grid.append(weatherCard(g.weather), birthdayCard(g.birthdays), lightsCard(g.lights));
    wrap.append(head, todoCard(d), grid);
    if (g.links.length) { const c = card('More'); for (const l of g.links) c.append(topLink('hs-row td-link', l.href, l.title)); wrap.append(c); }
    return wrap;
  }
  function todoCard(d) {
    if (!d.available) return unavailable('The to-do list');
    const c = card('To do', d.rows.length ? 'Tap a row for its detail.' : 'Nothing to do.');
    for (const r of d.rows) {
      const key = 'today:' + r.kind + ':' + r.title, box = el('details'), head = el('summary'), tag = el('span', r.urgent ? 'hs-tag warn' : 'hs-tag', r.urgent ? 'Now' : 'To do');
      tagIcon(tag); head.append(tag, el('b', '', ' ' + r.title));
      if (r.detail) head.append(el('span', 'hs-muted', ' · ' + r.detail));
      box.open = open.has(key); box.append(head);
      box.addEventListener('toggle', () => { if (box.open) open.add(key); else open.delete(key); });
      for (const line of r.more) box.append(el('p', 'hs-sub', line));
      c.append(box);
    }
    for (const i of d.issues) c.append(el('p', 'hs-muted', i));
    return c;
  }

  const RENDER = { today, bedtime, floor, networks, status, heating, where, batteries, security, energy, editor: () => (window.HouseEditor ? window.HouseEditor.render({ base }) : unavailable('The editor')) };

  function drawTabs() {
    const nav = $('tabs'); nav.replaceChildren();
    for (const t of model.tabs) {
      const b = el('button', 'hs-tab', t.title); b.type = 'button'; b.setAttribute('aria-selected', t.slug === current ? 'true' : 'false'); b.addEventListener('click', () => select(t.slug)); nav.append(b);
    }
  }
  function select(slug) { current = slug; history.replaceState(null, '', '#' + slug); drawTabs(); drawView(); }
  function drawView() {
    view.replaceChildren(); const d = model.data[current], fn = RENDER[current];
    view.append(!d ? unavailable('This tab') : !fn ? el('div', 'hs-placeholder', 'This tab has no page yet.') : fn(d));
  }
  async function refresh() {
    let j = null;
    try { const r = await fetch(base + 'api/house', { cache: 'no-store' }); if (r.ok) j = await r.json(); } catch (e) { j = null; }
    const pill = $('pill');
    if (!j || !Array.isArray(j.tabs)) { pill.hidden = false; pill.setAttribute('status', 'error'); pill.textContent = 'Unavailable'; if (!model) view.append(unavailable('The house data')); return; }
    const issues = ((j.data.status || {}).issues || []).length;
    pill.setAttribute('status', !j.ha_ok ? 'error' : issues ? 'warn' : 'ok'); pill.hidden = !!(j.ha_ok && !issues); pill.textContent = !j.ha_ok ? 'Home Assistant not reachable' : issues + ' to check';
    const first = !model; model = j; $('stamp').textContent = 'Updated ' + new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
    if (first) { const h = location.hash.slice(1); if (j.tabs.some((t) => t.slug === h)) current = h; }
    if (!j.tabs.some((t) => t.slug === current)) current = j.tabs[0].slug;
    drawTabs();
    // do not rebuild the battery page under a finger (open filters / pressed stepper); everything else refreshes quietly
    const busy = current === 'batteries' && view.contains(document.activeElement) && document.activeElement !== document.body;
    // the editor holds unsaved work: never rebuild it from the timer (that was the "page refreshes by itself" bug)
    const typing = current === 'bedtime' && view.contains(document.activeElement) && document.activeElement.tagName === 'INPUT';   // do not reset a half-picked wake-up time
    if (first || (!busy && !typing && current !== 'editor')) drawView();
  }
  document.querySelector('ih-tools-menu').addEventListener('ih-action', (e) => { if (e.detail.action === 'check') refresh(); });
  refresh(); setInterval(() => { if (!document.hidden) refresh(); }, 60000);
})();
