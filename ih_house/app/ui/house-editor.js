/* House floor plan editor (admin only). Draw rooms, name them, map HA areas and sensors, place doors and windows, preview, save floorplan.json.
   The draft lives in this page only; nothing is written until Save, and the server checks the file again before it writes it.
   Every value is rendered with textContent / setAttribute (never innerHTML). */
(() => {
  'use strict';
  const NS = 'http://www.w3.org/2000/svg', ALLOWED = ['g', 'polygon', 'rect', 'line', 'path', 'polyline', 'circle', 'text'];
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined && text !== null) n.textContent = String(text); return n; };
  const sv = (tag, attrs, cls) => { const n = document.createElementNS(NS, tag); for (const k in attrs || {}) n.setAttribute(k, attrs[k]); if (cls) n.setAttribute('class', cls); return n; };
  const r1 = (v) => Math.round(v * 10) / 10;
  const norm = (t) => String(t || '').toLowerCase().replace(/[^a-z0-9]+/g, '_').replace(/^_+|_+$/g, '').slice(0, 40);
  const nums = (s) => (String(s || '').match(/-?\d+(?:\.\d+)?/g) || []).map(Number);

  // ---- plan <-> draft (rooms as point lists; doors and windows as plain numbers; anything else in the drawing is kept as it is)
  function parseFloor(f) {
    const out = { f, rooms: [], doors: [], windows: [], raw: [] };
    let root = null;
    try { const d = new DOMParser().parseFromString(f.svg, 'image/svg+xml'); root = d.documentElement; if (root.nodeName === 'parsererror' || root.querySelector('parsererror')) root = null; } catch (e) { root = null; }
    if (!root) return out;
    for (const c of Array.from(root.children)) {
      const name = c.localName;
      if (name === 'polygon' && c.getAttribute('data-room')) { const n = nums(c.getAttribute('points')), pts = []; for (let i = 0; i + 1 < n.length; i += 2) pts.push([n[i], n[i + 1]]); out.rooms.push({ key: c.getAttribute('data-room'), pts }); }
      else if (name === 'line' && c.getAttribute('data-window')) out.windows.push({ id: c.getAttribute('data-window'), x1: +c.getAttribute('x1'), y1: +c.getAttribute('y1'), x2: +c.getAttribute('x2'), y2: +c.getAttribute('y2') });
      else if (name === 'g' && c.getAttribute('data-door') && c.querySelector('.dclosed')) {
        const cl = c.querySelector('.dclosed'), lf = c.querySelector('.dleaf'), hx = +cl.getAttribute('x1'), hy = +cl.getAttribute('y1'), ex = +cl.getAttribute('x2'), ey = +cl.getAttribute('y2');
        const nx = hx + (ey - hy), ny = hy - (ex - hx), flip = lf ? Math.abs(+lf.getAttribute('x2') - nx) + Math.abs(+lf.getAttribute('y2') - ny) > 1 : false;
        out.doors.push({ id: c.getAttribute('data-door'), hx, hy, ex, ey, flip });
      } else out.raw.push(new XMLSerializer().serializeToString(c));
    }
    return out;
  }
  function doorSvg(d) {
    const dx = d.ex - d.hx, dy = d.ey - d.hy, s = d.flip ? -1 : 1, lx = r1(d.hx + s * dy), ly = r1(d.hy - s * dx);
    return '<g data-door="' + d.id + '"><line class="dleaf" x1="' + r1(d.hx) + '" y1="' + r1(d.hy) + '" x2="' + lx + '" y2="' + ly + '"/><path class="darc" d="M' + lx + ',' + ly + ' A' + r1(Math.hypot(dx, dy)) + ',' + r1(Math.hypot(dx, dy)) + ' 0 0,' + (d.flip ? 1 : 0) + ' ' + r1(d.ex) + ',' + r1(d.ey) + '"/><line class="dclosed" x1="' + r1(d.hx) + '" y1="' + r1(d.hy) + '" x2="' + r1(d.ex) + '" y2="' + r1(d.ey) + '"/></g>';
  }
  function floorSvg(fl) {
    return '<svg xmlns="http://www.w3.org/2000/svg">' + fl.rooms.map((r) => '<polygon data-room="' + r.key + '" points="' + r.pts.map((p) => r1(p[0]) + ',' + r1(p[1])).join(' ') + '"/>').join('')
      + fl.raw.join('') + fl.doors.map(doorSvg).join('') + fl.windows.map((w) => '<line data-window="' + w.id + '" x1="' + r1(w.x1) + '" y1="' + r1(w.y1) + '" x2="' + r1(w.x2) + '" y2="' + r1(w.y2) + '"/>').join('') + '</svg>';
  }
  function toPlan(S) {
    const plan = JSON.parse(JSON.stringify(S.base)); plan.rooms = S.rooms;
    plan.floors = S.floors.map((fl) => { const f = Object.assign({}, fl.f); f.svg = floorSvg(fl); f.openings = fl.doors.map((d) => Object.assign({ name: d.id, room: '', entity: '', lock: '' }, (fl.f.openings || []).find((o) => o.id === d.id) || {}, fl.meta && fl.meta[d.id] || {}, { id: d.id })); return f; });
    return plan;
  }

  function render(ctx) {
    const wrap = el('div', 'hs-view'), card = el('div', 'hs-card'); wrap.append(card);
    card.append(el('h2', '', 'Floor plan editor'), el('p', 'hs-sub', 'Loading the plan…'));
    fetch(ctx.base + 'api/editor', { cache: 'no-store' }).then((r) => r.ok ? r.json() : Promise.reject(r.status)).then((j) => { card.replaceWith(editor(ctx, j)); }, (e) => { card.querySelector('p').textContent = e === 403 ? 'Only an admin can use the editor.' : 'The editor data could not be loaded.'; });
    return wrap;
  }

  function editor(ctx, data) {
    const S = { base: data.plan, rooms: JSON.parse(JSON.stringify(data.plan.rooms || {})), floors: (data.plan.floors || []).map(parseFloor), fi: 0, tool: 'select', sel: null, pend: [], snap: true, preview: false, dirty: false };
    S.floors.forEach((fl) => { fl.meta = {}; });
    const ent = data.entities || {}, areas = data.areas || [];
    const wrap = el('div', 'hs-card'), msg = el('p', 'hs-sub', data.from_file ? 'Editing the saved plan. Nothing is saved until you press Save.' : 'No saved plan yet: this starts from the example house. Nothing is saved until you press Save.');
    const bar = el('div', 'fp-floors'), svgBox = el('div', 'fp-holder'), side = el('div', 'hs-view');
    wrap.append(el('h2', '', 'Floor plan editor'), msg, bar, svgBox, side);
    const fl = () => S.floors[S.fi];
    const btn = (t, f, pressed) => { const b = el('button', 'ih-button fp-floor', t); b.type = 'button'; if (pressed !== undefined) b.setAttribute('aria-pressed', pressed ? 'true' : 'false'); b.addEventListener('click', f); return b; };
    const touch = () => { S.dirty = true; };
    function bounds() { const xs = [0, 400], ys = [0, 300]; fl().rooms.forEach((r) => r.pts.forEach((p) => { xs.push(p[0]); ys.push(p[1]); })); return [Math.min(...xs) - 30, Math.min(...ys) - 30, Math.max(...xs) + 30, Math.max(...ys) + 30]; }
    function centroid(pts) { const n = pts.length || 1; return [r1(pts.reduce((a, p) => a + p[0], 0) / n), r1(pts.reduce((a, p) => a + p[1], 0) / n)]; }
    function uniq(base, taken) { let k = base || 'room', i = 2; while (taken.includes(k)) k = (base || 'room') + '_' + i++; return k; }

    function drawBar() {
      bar.replaceChildren();
      S.floors.forEach((f, i) => bar.append(btn(f.f.title, () => { S.fi = i; S.sel = null; S.pend = []; draw(); }, i === S.fi)));
      bar.append(btn('+ Floor', () => { const t = 'Floor ' + (S.floors.length + 1); S.floors.push({ f: { slug: uniq('floor_' + (S.floors.length + 1), S.floors.map((x) => x.f.slug)), title: t, svg: '' }, rooms: [], doors: [], windows: [], raw: [], meta: {} }); S.fi = S.floors.length - 1; touch(); draw(); }));
      [['select', 'Move corners'], ['room', 'Draw room'], ['door', 'Add door'], ['window', 'Add window']].forEach(([k, t]) => bar.append(btn(t, () => { S.tool = k; S.pend = []; S.preview = false; draw(); }, S.tool === k && !S.preview)));
      bar.append(btn('Preview', () => { S.preview = !S.preview; S.pend = []; draw(); }, S.preview));
      const sn = el('label', 'hs-muted'), cb = el('input'); cb.type = 'checkbox'; cb.checked = S.snap; cb.addEventListener('change', () => { S.snap = cb.checked; }); sn.append(cb, ' Snap to grid'); bar.append(sn);
    }
    function pt(ev, svg) { const p = svg.createSVGPoint(); p.x = ev.clientX; p.y = ev.clientY; const q = p.matrixTransform(svg.getScreenCTM().inverse()); return S.snap ? [Math.round(q.x / 10) * 10, Math.round(q.y / 10) * 10] : [r1(q.x), r1(q.y)]; }

    function drawCanvas() {
      svgBox.replaceChildren();
      const [x0, y0, x1, y1] = bounds(), svg = sv('svg', { viewBox: [x0, y0, x1 - x0, y1 - y0].join(' '), class: 'fp-svg', role: 'img', 'aria-label': 'Floor plan editor drawing' });
      svg.style.width = 'min(100%,760px)'; svg.style.maxHeight = '70vh'; svg.style.touchAction = 'none'; svg.style.background = 'var(--ih-surface)'; svg.style.border = '1px solid var(--ih-line)';
      if (!S.preview) { for (let x = Math.ceil(x0 / 50) * 50; x < x1; x += 50) svg.append(sv('line', { x1: x, y1: y0, x2: x, y2: y1, stroke: 'currentColor', 'stroke-opacity': .1 })); for (let y = Math.ceil(y0 / 50) * 50; y < y1; y += 50) svg.append(sv('line', { x1: x0, y1: y, x2: x1, y2: y, stroke: 'currentColor', 'stroke-opacity': .1 })); }
      fl().rooms.forEach((r) => {
        const sel = S.sel && S.sel.type === 'room' && S.sel.key === r.key, g = sv('g', {}, 'fp-room'), poly = sv('polygon', { points: r.pts.map((p) => p.join(',')).join(' ') });
        if (sel && !S.preview) poly.setAttribute('style', 'stroke:var(--ih-link)');
        g.append(poly);
        const rc = S.rooms[r.key] || {}, lab = rc.label && rc.label.length === 2 ? rc.label : centroid(r.pts), t = sv('text', { x: lab[0], y: lab[1], 'text-anchor': 'middle' }, 'fp-name sm'); t.textContent = rc.name || r.key; t.style.pointerEvents = 'none'; g.append(t);
        poly.addEventListener('pointerdown', (ev) => { if (S.preview || S.tool !== 'select') return; ev.stopPropagation(); S.sel = { type: 'room', key: r.key }; draw(); });
        svg.append(g);
      });
      fl().raw.forEach((s) => { try { const n = new DOMParser().parseFromString(s, 'image/svg+xml').documentElement; if (ALLOWED.includes(n.localName)) { const im = document.importNode(n, true); im.querySelectorAll('*').forEach((c) => { Array.from(c.attributes).forEach((a) => { if (/^on/i.test(a.name)) c.removeAttribute(a.name); }); }); im.setAttribute('class', (im.getAttribute('class') || '') + ' fp-stairs'); svg.append(im); } } catch (e) { /* skip */ } });
      fl().doors.forEach((d) => { const tmp = new DOMParser().parseFromString('<svg xmlns="' + NS + '">' + doorSvg(d) + '</svg>', 'image/svg+xml').documentElement.firstChild, g = document.importNode(tmp, true), on = S.sel && S.sel.type === 'door' && S.sel.id === d.id; g.querySelectorAll('line,path').forEach((n) => { n.setAttribute('stroke', on ? 'var(--ih-link)' : 'currentColor'); n.setAttribute('fill', 'none'); n.setAttribute('stroke-width', 3); if (n.classList.contains('darc')) n.setAttribute('stroke-dasharray', '4 3'); }); g.addEventListener('pointerdown', (ev) => { if (S.preview || S.tool !== 'select') return; ev.stopPropagation(); S.sel = { type: 'door', id: d.id }; draw(); }); svg.append(g); });
      fl().windows.forEach((w) => { const l = sv('line', { x1: w.x1, y1: w.y1, x2: w.x2, y2: w.y2, stroke: '#3b82f6', 'stroke-width': 6 }); l.addEventListener('pointerdown', (ev) => { if (S.preview || S.tool !== 'select') return; ev.stopPropagation(); S.sel = { type: 'window', id: w.id }; draw(); }); svg.append(l); });
      if (!S.preview) {
        const room = S.sel && S.sel.type === 'room' && fl().rooms.find((r) => r.key === S.sel.key);
        if (room && S.tool === 'select') room.pts.forEach((p, i) => handle(svg, p, (q) => { room.pts[i] = q; }));
        const sw = S.sel && S.sel.type === 'window' && fl().windows.find((w) => w.id === S.sel.id); if (sw && S.tool === 'select') { handle(svg, [sw.x1, sw.y1], (q) => { sw.x1 = q[0]; sw.y1 = q[1]; }); handle(svg, [sw.x2, sw.y2], (q) => { sw.x2 = q[0]; sw.y2 = q[1]; }); }
        const sd = S.sel && S.sel.type === 'door' && fl().doors.find((d) => d.id === S.sel.id); if (sd && S.tool === 'select') { handle(svg, [sd.hx, sd.hy], (q) => { sd.hx = q[0]; sd.hy = q[1]; }); handle(svg, [sd.ex, sd.ey], (q) => { sd.ex = q[0]; sd.ey = q[1]; }); }
        if (S.pend.length) { svg.append(sv('polyline', { points: S.pend.map((p) => p.join(',')).join(' '), fill: 'none', stroke: 'var(--ih-link)', 'stroke-width': 3, 'stroke-dasharray': '5 4' })); S.pend.forEach((p) => svg.append(sv('circle', { cx: p[0], cy: p[1], r: 5, fill: 'var(--ih-link)' }))); }
      }
      svg.addEventListener('pointerdown', (ev) => {
        if (S.preview) return; const p = pt(ev, svg);
        if (S.tool === 'room') { S.pend.push(p); S.sel = null; draw(); }
        else if (S.tool === 'door' || S.tool === 'window') { S.pend.push(p); if (S.pend.length === 2) { const [a, b] = S.pend, all = S.floors.flatMap((f) => f.doors.concat(f.windows).map((o) => o.id)); S.pend = []; if (a[0] === b[0] && a[1] === b[1]) return draw();
            if (S.tool === 'door') { const id = uniq('door', all); fl().doors.push({ id, hx: a[0], hy: a[1], ex: b[0], ey: b[1], flip: false }); S.sel = { type: 'door', id }; } else { const id = uniq('window', all); fl().windows.push({ id, x1: a[0], y1: a[1], x2: b[0], y2: b[1] }); S.sel = { type: 'window', id }; } S.tool = 'select'; touch(); } draw(); }
        else if (S.sel) { S.sel = null; draw(); }
      });
      svg.addEventListener('dblclick', () => { if (S.tool === 'room') finishRoom(); });
      svgBox.append(svg);
    }
    function handle(svg, p, set) {
      const c = sv('circle', { cx: p[0], cy: p[1], r: 7, fill: 'var(--ih-link)', stroke: '#fff', 'stroke-width': 2 }); c.style.cursor = 'move';
      c.addEventListener('pointerdown', (ev) => { ev.stopPropagation(); c.setPointerCapture(ev.pointerId);
        const mv = (e) => { const q = pt(e, svg); set(q); c.setAttribute('cx', q[0]); c.setAttribute('cy', q[1]); touch(); }, up = () => { c.removeEventListener('pointermove', mv); c.removeEventListener('pointerup', up); draw(); };
        c.addEventListener('pointermove', mv); c.addEventListener('pointerup', up); });
      svg.append(c);
    }
    function finishRoom() {
      if (S.pend.length < 3) { msg.textContent = 'A room needs at least three corners.'; return; }
      const keys = S.floors.flatMap((f) => f.rooms.map((r) => r.key)).concat(Object.keys(S.rooms)), key = uniq('room', keys);
      fl().rooms.push({ key, pts: S.pend.slice() }); S.rooms[key] = { name: 'New room', label: centroid(S.pend), areas: [], entities: {} }; S.pend = []; S.tool = 'select'; S.sel = { type: 'room', key }; touch(); draw();
    }

    // ---- side panel
    function field(label, input) { const l = el('label', 'hs-muted'); l.append(label + ' ', input); l.style.display = 'block'; return l; }
    function text(val, on, w) { const i = el('input'); i.type = 'text'; i.value = val || ''; i.maxLength = 80; if (w) i.style.width = w; i.addEventListener('change', () => { on(i.value.trim()); touch(); }); return i; }
    function chips(title, opts, get, set, max) {
      const box = el('div'); box.append(el('div', 'hs-muted', title));
      const row = el('div', 'fp-floors'); get().forEach((v) => { const b = el('button', 'ih-button', (opts.find((o) => o.id === v) || { name: v }).name + ' ✕'); b.type = 'button'; b.title = v; b.addEventListener('click', () => { set(get().filter((x) => x !== v)); touch(); drawSide(); }); row.append(b); });
      box.append(row);
      if (!max || get().length < max) { const s = el('select'); s.append(el('option', '', 'Add…')); opts.filter((o) => !get().includes(o.id)).forEach((o) => { const op = el('option', '', o.name === o.id ? o.id : o.name + ' (' + o.id + ')'); op.value = o.id; s.append(op); }); s.addEventListener('change', () => { if (s.selectedIndex > 0) { set(get().concat([s.value])); touch(); drawSide(); } }); box.append(s); }
      return box;
    }
    const arr = (o, k) => Array.isArray(o[k]) ? o[k] : [];
    function drawSide() {
      side.replaceChildren(); const s = S.sel, c = el('div', 'hs-card');
      if (S.tool === 'room') { c.append(el('p', 'hs-sub', 'Click to place corners (' + S.pend.length + ' so far).')); const b = btn('Finish room', finishRoom); const u = btn('Undo corner', () => { S.pend.pop(); draw(); }); c.append(b, u); side.append(c); return; }
      if (S.tool === 'door' || S.tool === 'window') { c.append(el('p', 'hs-sub', S.tool === 'door' ? 'Click the hinge, then the other end of the door along the wall.' : 'Click both ends of the window along the wall.')); side.append(c); return; }
      if (!s) { c.append(el('p', 'hs-sub', 'Pick a room, door or window in the drawing to edit it, or choose Draw room, Add door or Add window.')); side.append(c); return; }
      if (s.type === 'room') {
        const rc = S.rooms[s.key] = S.rooms[s.key] || {}; rc.entities = rc.entities && typeof rc.entities === 'object' ? rc.entities : {}; const e = rc.entities;
        c.append(el('h2', '', 'Room: ' + (rc.name || s.key)));
        c.append(field('Name', text(rc.name, (v) => { rc.name = v; draw(); })));
        c.append(field('Key', text(s.key, (v) => { const k = norm(v); if (!k || k === s.key || S.rooms[k]) { drawSide(); return; } S.rooms[k] = rc; delete S.rooms[s.key]; fl().rooms.find((r) => r.key === s.key).key = k; S.floors.forEach((f) => f.doors.forEach((d) => { if (f.meta[d.id] && f.meta[d.id].room === s.key) f.meta[d.id].room = k; })); S.sel = { type: 'room', key: k }; draw(); }, '12em')));
        const lab = el('div'); lab.append(btn('Label to middle', () => { rc.label = centroid(fl().rooms.find((r) => r.key === s.key).pts); touch(); draw(); }), btn('Delete room', () => { fl().rooms = fl().rooms.filter((r) => r.key !== s.key); delete S.rooms[s.key]; S.sel = null; touch(); draw(); })); c.append(lab);
        c.append(chips('Home Assistant areas', areas.map((a) => ({ id: a, name: a })), () => arr(rc, 'areas'), (v) => { rc.areas = v; }));
        c.append(chips('Motion sensors', ent.motion || [], () => arr(e, 'motion'), (v) => { e.motion = v; }));
        c.append(chips('Room temperature sensor', ent.temperature || [], () => e.temperature ? [e.temperature] : [], (v) => { if (v.length) e.temperature = v[0]; else delete e.temperature; }, 1));
        c.append(chips('Fire (smoke / heat or the fire itself)', (ent.fire || []).concat(ent.climate || []), () => e.fire ? [e.fire] : [], (v) => { if (v.length) e.fire = v[0]; else delete e.fire; }, 1));
        c.append(chips('Heating (climate)', ent.climate || [], () => arr(e, 'climate'), (v) => { e.climate = v; }));
        const kindOf = (id) => (ent.window || []).some((o) => o.id === id) ? 'window' : 'door';
        c.append(chips('Door and window sensors', (ent.door || []).concat(ent.window || []), () => arr(e, 'openings').map((o) => o && o.entity || o), (v) => { e.openings = v.map((id) => ({ entity: id, kind: kindOf(id) })); }));
      } else if (s.type === 'door') {
        const d = fl().doors.find((x) => x.id === s.id); if (!d) return; const m = fl().meta[d.id] = fl().meta[d.id] || {}, ex = (fl().f.openings || []).find((o) => o.id === d.id) || {};
        c.append(el('h2', '', 'Door: ' + (m.name || ex.name || d.id)));
        c.append(field('Name', text(m.name || ex.name || d.id, (v) => { m.name = v; drawSide(); })));
        const sel = el('select'); sel.append(el('option', '', '(none)')); Object.keys(S.rooms).forEach((k) => { const o = el('option', '', S.rooms[k].name || k); o.value = k; sel.append(o); }); sel.value = m.room !== undefined ? m.room : (ex.room || ''); sel.addEventListener('change', () => { m.room = sel.value; touch(); }); c.append(field('Room', sel));
        c.append(chips('Door sensor', ent.door || [], () => (m.entity !== undefined ? m.entity : ex.entity) ? [m.entity !== undefined ? m.entity : ex.entity] : [], (v) => { m.entity = v[0] || ''; }, 1));
        c.append(chips('Lock', ent.lock || [], () => (m.lock !== undefined ? m.lock : ex.lock) ? [m.lock !== undefined ? m.lock : ex.lock] : [], (v) => { m.lock = v[0] || ''; }, 1));
        c.append(btn('Flip swing', () => { d.flip = !d.flip; touch(); draw(); }), btn('Delete door', () => { fl().doors = fl().doors.filter((x) => x !== d); S.sel = null; touch(); draw(); }));
      } else {
        c.append(el('h2', '', 'Window'), el('p', 'hs-sub', 'Window sensors are picked on the room (Door and window sensors).'), btn('Delete window', () => { fl().windows = fl().windows.filter((x) => x.id !== s.id); S.sel = null; touch(); draw(); }));
      }
      side.append(c);
      const fc = el('div', 'hs-card'); fc.append(el('h2', '', 'This floor'), field('Title', text(fl().f.title, (v) => { if (v) fl().f.title = v; drawBar(); })));
      if (S.floors.length > 1) fc.append(btn('Delete floor', () => { S.floors.splice(S.fi, 1); S.fi = 0; S.sel = null; touch(); draw(); })); side.append(fc);
    }

    // ---- check and save
    async function send(dry) {
      msg.textContent = dry ? 'Checking…' : 'Saving…';
      try {
        const r = await fetch(ctx.base + 'api/floorplan', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ plan: toPlan(S), dry: !!dry }) }), j = await r.json().catch(() => ({}));
        msg.textContent = r.ok ? (dry ? 'The draft is valid.' : 'Saved. The Floor plan tab uses it now; the old file was kept as a dated backup.') : (j.message || j.error || 'Not accepted.'); if (r.ok && !dry) S.dirty = false;
      } catch (e) { msg.textContent = 'Could not reach the add-on.'; }
    }
    const act = el('div', 'fp-floors'); act.append(btn('Check', () => send(true)), btn('Save', () => { if (confirm('Save this plan as floorplan.json? The old file is kept as a backup.')) send(false); })); wrap.append(act);
    function draw() { drawBar(); drawCanvas(); drawSide(); }
    draw();
    return wrap;
  }
  window.HouseEditor = { render, parseFloor, floorSvg, doorSvg };
})();
