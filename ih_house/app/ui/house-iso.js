/* House floor plan, isometric (3D) view. Pure SVG, no WebGL, no canvas. Each room polygon of the shipped plan becomes a floor slab with walls.
   The geometry helpers at the top have no DOM and are tested from tests/test_house_iso.py (node). Drawing uses textContent / setAttribute only. */
(() => {
  'use strict';
  const C = Math.cos(Math.PI / 6), S = 0.5;   // 30 degree isometric: x runs down-right, y runs down-left, the viewer looks from +x,+y
  const WALL = 22, SLAB = 5, DOOR = 16;       // one wall height for every wall
  const project = (x, y, z) => [(x - y) * C, (x + y) * S - (z || 0)];
  const parsePoints = (s) => String(s || '').trim().split(/\s+/).map((p) => p.split(',').map(Number)).filter((p) => p.length === 2 && isFinite(p[0]) && isFinite(p[1]));
  const boundsOf = (pts) => { const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]); return { minX: Math.min.apply(null, xs), maxX: Math.max.apply(null, xs), minY: Math.min.apply(null, ys), maxY: Math.max.apply(null, ys) }; };
  // Edges with their outward unit normal. A wall faces the viewer when nx + ny > 0.
  function edgesOf(pts) {
    let a2 = 0; pts.forEach((p, i) => { const q = pts[(i + 1) % pts.length]; a2 += p[0] * q[1] - q[0] * p[1]; });
    const sg = a2 >= 0 ? 1 : -1;
    return pts.map((p, i) => { const q = pts[(i + 1) % pts.length], dx = q[0] - p[0], dy = q[1] - p[1], len = Math.hypot(dx, dy) || 1, nx = sg * dy / len, ny = -sg * dx / len;
      return { a: p, b: q, nx: nx, ny: ny, front: nx + ny > 1e-6 }; });
  }
  // Painter's order, farthest first. A room is behind another when it lies wholly at smaller x (or y) and the two overlap in the other axis;
  // ties and loops fall back to the centre's x + y.
  function orderRooms(rooms) {
    const n = rooms.length, E = 1e-6, ov = (a0, a1, b0, b1) => a0 < b1 - E && b0 < a1 - E;
    const key = (r) => (r.minX + r.maxX + r.minY + r.maxY) / 2;
    const behind = (a, b) => (a.maxX <= b.minX + E && ov(a.minY, a.maxY, b.minY, b.maxY)) || (a.maxY <= b.minY + E && ov(a.minX, a.maxX, b.minX, b.maxX));
    const before = rooms.map(() => []), deg = rooms.map(() => 0);
    for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) if (i !== j && behind(rooms[i], rooms[j])) { before[i].push(j); deg[j]++; }
    const out = [], done = new Array(n).fill(false);
    while (out.length < n) {
      let best = -1;
      for (let i = 0; i < n; i++) if (!done[i] && deg[i] === 0 && (best < 0 || key(rooms[i]) < key(rooms[best]))) best = i;
      if (best < 0) for (let i = 0; i < n; i++) if (!done[i] && (best < 0 || key(rooms[i]) < key(rooms[best]))) best = i;
      done[best] = true; out.push(rooms[best]); before[best].forEach((j) => { deg[j]--; });
    }
    return out;
  }
  const levelZ = (i, gap) => i * (WALL + SLAB + gap);
  // Extra height between floors that stops one floor's footprint overlapping the next on screen.
  function explodedGap(allPts) {
    const ys = allPts.map((p) => project(p[0], p[1], 0)[1]);
    return ys.length ? Math.ceil((Math.max.apply(null, ys) - Math.min.apply(null, ys)) * 0.86) : 0;
  }
  // The room edge a door or window line sits on (both ends within tol of the edge), else null.
  function edgeFor(seg, edges, tol) {
    const dist = (p, e) => { const dx = e.b[0] - e.a[0], dy = e.b[1] - e.a[1], l2 = dx * dx + dy * dy || 1, t = Math.max(0, Math.min(1, ((p[0] - e.a[0]) * dx + (p[1] - e.a[1]) * dy) / l2)); return Math.hypot(p[0] - e.a[0] - t * dx, p[1] - e.a[1] - t * dy); };
    let best = null, bd = 1e9;
    edges.forEach((e) => { const d = Math.max(dist(seg[0], e), dist(seg[1], e)); if (d <= (tol || 4) && d < bd) { best = e; bd = d; } });
    return best;
  }

  const NS = 'http://www.w3.org/2000/svg';
  const mk = (tag, attrs, text) => { const n = document.createElementNS(NS, tag); for (const k in (attrs || {})) n.setAttribute(k, attrs[k]); if (text !== undefined) n.textContent = String(text); return n; };
  const num = (n, k) => Number(n.getAttribute(k));
  const OPEN_ICON = { door: '🚪', window: '🪟', lock: '🔒' };

  /* o: { floors (parsed plan floors), data (api/house floor tab), floor ('all' or slug), explode (0..1), room (selected key), onSelect(key), fmt, initials, base }  ->  <svg> */
  function render(o) {
    const d = o.data || {}, rooms = d.rooms || {}, notes = d.notes || [];
    const shown = o.floor === 'all' ? o.floors : o.floors.filter((f) => f.slug === o.floor);
    const allPts = []; o.floors.forEach((f) => f.rooms.forEach((r) => parsePoints(r.points).forEach((p) => allPts.push(p))));
    const gap = shown.length > 1 ? explodedGap(allPts) * (o.explode || 0) : 0;
    const svg = mk('svg', { class: 'iso-svg', role: 'group', 'aria-label': 'Isometric floor plan' });
    let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
    const pt = (x, y, z) => { const p = project(x, y, z); if (p[0] < x0) x0 = p[0]; if (p[0] > x1) x1 = p[0]; if (p[1] < y0) y0 = p[1]; if (p[1] > y1) y1 = p[1]; return p; };
    const poly = (cls, pts3, host) => { const n = mk('polygon', { class: cls, points: pts3.map((q) => pt(q[0], q[1], q[2]).map((v) => Math.round(v * 10) / 10).join(',')).join(' ') }); host.append(n); return n; };
    const quad = (cls, a, b, z0, z1, host) => poly(cls, [[a[0], a[1], z0], [b[0], b[1], z0], [b[0], b[1], z1], [a[0], a[1], z1]], host);
    const labels = [];
    shown.forEach((f, li) => {
      const z0 = levelZ(li, gap), zt = z0 + SLAB, fg = mk('g', { class: 'iso-floor' });
      const rs = orderRooms(f.rooms.map((r) => { const pts = parsePoints(r.points); return Object.assign({ pts: pts, edges: edgesOf(pts), room: r }, boundsOf(pts)); })).filter((r) => r.pts.length >= 3);
      const groups = new Map();
      rs.forEach((r) => {
        const info = rooms[r.room.key] || {}, g = mk('g', { class: 'iso-room ' + (info.heat || 'none') + (o.room === r.room.key ? ' sel' : ''), 'data-room': r.room.key, tabindex: 0, role: 'button' });
        g.setAttribute('aria-label', r.room.name + (info.temp !== null && info.temp !== undefined ? ', ' + o.fmt(info.temp, ' degrees') : ', no temperature'));
        const pick = () => o.onSelect(r.room.key); g.addEventListener('click', pick); g.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pick(); } });
        g.append(mk('title', {}, r.room.name));
        r.edges.filter((e) => e.front).forEach((e) => quad('iso-side', e.a, e.b, z0, zt, g));
        r.edges.filter((e) => !e.front).forEach((e) => quad('iso-wall ' + (Math.abs(e.nx) > Math.abs(e.ny) ? 'wx' : 'wy'), e.a, e.b, zt, zt + WALL, g));
        poly('iso-top', r.pts.map((p) => [p[0], p[1], zt]), g);
        r.edges.filter((e) => e.front).forEach((e) => quad('iso-wall front ' + (Math.abs(e.nx) > Math.abs(e.ny) ? 'wx' : 'wy'), e.a, e.b, zt, zt + WALL, g));
        groups.set(r, g);
      });
      // stairs: outline with treads
      (f.stairs || []).forEach((st) => { const sg = mk('g', { class: 'iso-stairs' }); for (let k = 0; k <= 6; k++) { const y = st[1] + st[3] * k / 6; sg.append(mk('polyline', { points: [pt(st[0], y, zt), pt(st[0] + st[2], y, zt)].map((p) => p.join(',')).join(' ') })); } poly('iso-stairs-box', [[st[0], st[1], zt], [st[0] + st[2], st[1], zt], [st[0] + st[2], st[1] + st[3], zt], [st[0], st[1] + st[3], zt]], sg); fg.append(sg); });
      // doors and windows go on the nearest room's wall, drawn with the room so nearer rooms cover them
      (f.marks || []).forEach((m) => {
        const nd = m.node, seg = m.win ? [[num(nd, 'x1'), num(nd, 'y1')], [num(nd, 'x2'), num(nd, 'y2')]] : (() => { const c = nd.querySelector('.dclosed'); return c ? [[num(c, 'x1'), num(c, 'y1')], [num(c, 'x2'), num(c, 'y2')]] : null; })();
        if (!seg || seg.flat().some((v) => !isFinite(v))) return;
        let host = null; for (let i = rs.length - 1; i >= 0 && !host; i--) if (edgeFor(seg, rs[i].edges, 4)) host = groups.get(rs[i]);
        if (!host) return;
        const st = (d.openings || {})[m.id] || {}, bad = !!(st.open || st.unlocked), name = m.id.replace(/^door_/, '').replace(/_/g, ' '), mg = mk('g', { class: 'iso-mark ' + (m.win ? 'win' : 'door') + (st.known ? ' sensed' : '') + (bad ? ' bad' : '') });
        mg.append(mk('title', {}, name + (bad ? (st.open ? ' (open)' : ' (unlocked)') : '')));
        if (m.win) { quad('iso-pane', seg[0], seg[1], zt + 6, zt + WALL - 5, mg); const mid = [(seg[0][0] + seg[1][0]) / 2, (seg[0][1] + seg[1][1]) / 2]; quad('iso-bar', mid, mid, zt + 6, zt + WALL - 5, mg); }
        else if (bad) { quad('iso-gap', seg[0], seg[1], zt, zt + DOOR, mg); const lf = nd.querySelector('.dleaf'); if (lf) quad('iso-leaf', [num(lf, 'x1'), num(lf, 'y1')], [num(lf, 'x2'), num(lf, 'y2')], zt, zt + DOOR, mg); }
        else quad('iso-leaf-shut', seg[0], seg[1], zt, zt + DOOR, mg);
        host.append(mg);
      });
      rs.forEach((r) => fg.append(groups.get(r)));
      svg.append(fg);
      // flat labels on top of the whole floor: name, temperature, flags, people, door and lock icons
      const lab = mk('g', { class: 'iso-labels' });
      rs.forEach((r) => {
        const key = r.room.key, info = rooms[key] || {}, p = pt(r.room.cx, r.room.cy, zt), people = (info.people || []).slice(0, 3), hasTemp = info.temp !== null && info.temp !== undefined;
        const flags = [info.heating ? '♨️' : '', info.fire ? '🔥' : '', info.motion ? '🚶' : '', (info.batteries || []).length ? '🔋' : '', notes.some((n) => n.room === key && n.kind === 'valve') ? '⚠️' : ''].filter(Boolean);
        const g = mk('g', { class: 'iso-lab' }), small = r.maxX - r.minX < 110;
        let y = p[1] - (people.length ? 12 : 4);
        if (flags.length) g.append(mk('text', { class: 'iso-flags', x: p[0], y: y - 20, 'text-anchor': 'middle' }, flags.join(' ')));
        g.append(mk('text', { class: 'iso-name' + (small ? ' sm' : ''), x: p[0], y: y - 8, 'text-anchor': 'middle' }, r.room.name));
        g.append(mk('text', { class: 'iso-temp' + (hasTemp ? '' : ' none'), x: p[0], y: y + 6, 'text-anchor': 'middle' }, hasTemp ? o.fmt(info.temp, '°') : 'No data'));
        people.forEach((q, i, a) => { const x = p[0] + (i - (a.length - 1) / 2) * 20, cy = y + 22, id = 'iso-' + f.slug + '-' + key + '-' + i, pg = mk('g', { class: 'iso-person' + (q.confidence && q.confidence !== 'high' ? ' likely' : '') });
          pg.append(mk('circle', { cx: x, cy: cy, r: 9 }));
          if (q.picture) { const cp = mk('clipPath', { id: id }); cp.append(mk('circle', { cx: x, cy: cy, r: 9 })); pg.append(cp, mk('image', { href: o.base + q.picture, x: x - 9, y: cy - 9, width: 18, height: 18, 'clip-path': 'url(#' + id + ')', preserveAspectRatio: 'xMidYMid slice' })); }
          else pg.append(mk('text', { x: x, y: cy + 3, 'text-anchor': 'middle' }, o.initials(q.name)));
          pg.append(mk('circle', { class: 'ring', cx: x, cy: cy, r: 9 })); g.append(pg); });
        const ops = (info.openings || []).slice(0, 5);
        ops.forEach((op, i, a) => { const bad = op.open || op.unlocked, x = p[0] + (i - (a.length - 1) / 2) * 13, cy = y + (people.length ? 41 : 26);
          if (bad) g.append(mk('circle', { class: 'iso-bad', cx: x, cy: cy - 3, r: 6 }));
          g.append(mk('text', { class: 'iso-open', x: x, y: cy, 'text-anchor': 'middle' }, op.kind === 'lock' ? (op.unlocked ? '🔓' : '🔒') : OPEN_ICON[op.kind] || '🚪')); });
        lab.append(g);
      });
      svg.append(lab);
      if (shown.length > 1) { const lp = pt(Math.min.apply(null, f.rooms.map((r) => boundsOf(parsePoints(r.points)).minX)), Math.max.apply(null, f.rooms.map((r) => boundsOf(parsePoints(r.points)).maxY)), z0); svg.append(mk('text', { class: 'iso-floor-title', x: lp[0] - 6, y: lp[1] + 4, 'text-anchor': 'end' }, f.title)); }
    });
    const m = 22; x0 -= m + (shown.length > 1 ? 70 : 0); y0 -= m; x1 += m; y1 += m;
    svg.setAttribute('viewBox', [x0, y0, x1 - x0, y1 - y0].map((v) => Math.round(v)).join(' '));
    return svg;
  }

  const api = { project: project, parsePoints: parsePoints, boundsOf: boundsOf, edgesOf: edgesOf, orderRooms: orderRooms, levelZ: levelZ, explodedGap: explodedGap, edgeFor: edgeFor, WALL: WALL, SLAB: SLAB, render: render };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else window.HouseIso = api;
})();
