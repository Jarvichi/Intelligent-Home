/* House Kindle page: one floor of the isometric plan as a still, high-contrast picture plus one summary row per room.
   Reuses HouseIso.render (house-iso.js) in kiosk mode: no handlers, no people pictures, no emoji. Read-only. Every value is rendered with textContent.
   /kindle?mode=alarm|doors|heat&floor=<plan floor slug>|all */
(() => {
  'use strict';
  const q = new URLSearchParams(location.search), tq = q.has('t') ? '?t=' + encodeURIComponent(q.get('t')) : '';
  const MODES = ['heat', 'doors', 'alarm'], mode = MODES.indexOf(q.get('mode')) >= 0 ? q.get('mode') : 'heat', floorWant = q.get('floor') || '';
  const W = 1072, rows = document.getElementById('kz-rows'), host = document.getElementById('kz-draw');
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined) n.textContent = String(text); return n; };
  const fmt = (n, u) => (n === null || n === undefined ? '-' : (Math.round(n * 10) / 10) + (u || ''));
  const kind = (list, k) => list.filter((x) => x.kind === k);
  const word = (list, k, shut, open) => { const a = kind(list, k); return !a.length ? null : a.some((x) => x.open) ? open : shut; };

  // the words after the room name, per mode; `bad` rows are drawn inverted so they survive greyscale
  function summary(info, m) {
    const ops = info.openings || [], out = [];
    if (m === 'heat') {
      if (info.temp === null || info.temp === undefined) return { bad: false, none: true, parts: [] };
      out.push(fmt(info.temp, '°')); if (info.target !== null && info.target !== undefined) out.push('target ' + fmt(info.target, '°'));
      out.push(info.heating ? 'heating' : 'not heating'); if (info.status === 'check') out.push('valve may be stuck');
      return { bad: false, parts: out };
    }
    const door = word(ops, 'door', 'door shut', 'DOOR OPEN'), win = word(ops, 'window', 'window shut', 'WINDOW OPEN'), lock = kind(ops, 'lock').length ? (kind(ops, 'lock').some((x) => x.unlocked) ? 'UNLOCKED' : 'locked') : null;
    if (m === 'doors') { [door, lock].forEach((v) => { if (v) out.push(v); }); }
    else if (!ops.length && !info.motion && !info.fire) return { bad: false, none: true, parts: [] };
    else { if (info.fire) out.push('FIRE'); out.push(info.motion ? 'MOTION' : 'no motion'); [door, win].forEach((v) => { if (v) out.push(v); }); }
    if (m === 'doors' && !out.length) return { bad: false, none: true, parts: [] };
    return { bad: window.HouseIso.kioskAlert(info, m), parts: out };
  }
  const alarmText = (s) => { const a = (((s || {}).data || {}).security || {}).alarms || []; return a.length ? a.map((x) => (x.name || 'Alarm') + ': ' + (x.available === false ? 'No data' : String(x.state || 'No data').replace(/_/g, ' '))).join(' · ') : 'Alarm: No data'; };

  function draw(j) {
    const d = ((j || {}).data || {}).floor, plan = d && window.HouseIso ? window.HouseIso.parsePlan(d) : [];
    rows.replaceChildren(); host.replaceChildren();
    if (!plan.length) { rows.append(el('p', 'kz-empty', 'No data')); return done(); }
    const pick = floorWant === 'all' ? 'all' : (plan.find((f) => f.slug === floorWant) || plan[0]).slug, shown = pick === 'all' ? plan : plan.filter((f) => f.slug === pick);
    const opts = { kiosk: true, mode: mode, floors: plan, data: d, floor: pick, explode: 1, yaw: 0, wall: 80, cut: 'clear', fmt: fmt, initials: () => '', base: '', k: 1, onSelect: () => {} };
    let s = window.HouseIso.render(opts);
    // label text about 17 px tall on the 1072 px wide screen
    const H = 800, w = Math.min(W, Math.round(H * s.fit[2] / s.fit[3])), K = Math.max(s.unit, Math.min(s.unit * 4, 17 / (9 * (w / s.fit[2])))); if (K > s.kEff * 1.02) { opts.k = K; s = window.HouseIso.render(opts); }
    s.style.setProperty('--k', String(Math.round(s.kEff * 100) / 100));
    { const w2 = Math.min(W, Math.round(H * s.fit[2] / s.fit[3])); s.setAttribute('width', w2); s.setAttribute('height', Math.round(w2 * s.fit[3] / s.fit[2])); }   // fixed-height drawing area (css .kz-draw): rows below always start at the same y
    host.append(s);
    const rooms = d.rooms || {};
    if (mode === 'alarm') rows.append(el('p', 'kz-alarm', alarmText(j)));
    shown.forEach((f) => {
      if (shown.length > 1) rows.append(el('h2', 'kz-floor', f.title));
      f.rooms.forEach((r) => { const sm = summary(rooms[r.key] || {}, mode); if (sm.none) return; const row = el('p', 'kz-row' + (sm.bad ? ' bad' : ''));
        row.append(el('b', '', r.name), el('span', '', ' · ' + sm.parts.join(' · '))); rows.append(row); });
    });
    done();
  }
  function done() { document.documentElement.setAttribute('data-ready', '1'); window.__kindleReady = true; }
  async function refresh() {
    let j = null;
    try { const r = await fetch('/api/house' + tq, { cache: 'no-store' }); if (r.ok) j = await r.json(); } catch (e) { j = null; }
    if (j || !window.__kindleReady) draw(j);   // a failed refresh keeps the last picture
  }
  refresh(); setInterval(refresh, 60000);
})();
