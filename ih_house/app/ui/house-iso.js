/* House floor plan, isometric (3D) view. Pure SVG, no WebGL, no canvas. Each room polygon of the shipped plan becomes a floor slab with walls.
   The geometry helpers at the top have no DOM and are tested from tests/test_house_iso.py (node). Drawing uses textContent / setAttribute only. */
(() => {
  'use strict';
  const C = Math.cos(Math.PI / 6), S = 0.5;   // 30 degree isometric: x runs down-right, y runs down-left, the viewer looks from +x,+y
  const WALL = 44, SLAB = 5, SILL = 9;       // default wall height (a room, about twice the first version); the cutaway sill height
  // yaw (radians) turns the plan about (cx, cy) before projecting; yaw 0 is the original view, the viewer looks from +x,+y of the turned plan.
  const project = (x, y, z, yaw, cx, cy) => {
    let u = x, v = y;
    if (yaw) { const c = Math.cos(yaw), s = Math.sin(yaw), dx = x - (cx || 0), dy = y - (cy || 0); u = (cx || 0) + dx * c - dy * s; v = (cy || 0) + dx * s + dy * c; }
    return [(u - v) * C, (u + v) * S - (z || 0)];
  };
  // Direction (in plan coordinates) that points at the viewer for this yaw.
  const viewDir = (yaw) => { const c = Math.cos(yaw || 0), s = Math.sin(yaw || 0); return [c + s, c - s]; };
  const parsePoints = (s) => String(s || '').trim().split(/\s+/).map((p) => p.split(',').map(Number)).filter((p) => p.length === 2 && isFinite(p[0]) && isFinite(p[1]));
  const boundsOf = (pts) => { const xs = pts.map((p) => p[0]), ys = pts.map((p) => p[1]); return { minX: Math.min.apply(null, xs), maxX: Math.max.apply(null, xs), minY: Math.min.apply(null, ys), maxY: Math.max.apply(null, ys) }; };
  // Edges with their outward unit normal. A wall faces the viewer when nx + ny > 0.
  function edgesOf(pts, yaw) {
    const v = viewDir(yaw);
    let a2 = 0; pts.forEach((p, i) => { const q = pts[(i + 1) % pts.length]; a2 += p[0] * q[1] - q[0] * p[1]; });
    const sg = a2 >= 0 ? 1 : -1;
    return pts.map((p, i) => { const q = pts[(i + 1) % pts.length], dx = q[0] - p[0], dy = q[1] - p[1], len = Math.hypot(dx, dy) || 1, nx = sg * dy / len, ny = -sg * dx / len;
      return { a: p, b: q, nx: nx, ny: ny, front: nx * v[0] + ny * v[1] > 1e-6 }; });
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
  // Painter's order for any yaw. A must be drawn before B when a wall line of either room separates them with B on the viewer's side.
  // Rooms with no separating wall line (odd shapes) and loops fall back to the distance along the view direction.
  function precedes(a, b, yaw) {
    const v = viewDir(yaw), E = 1e-6;
    let pos = false, neg = false;
    const side = (A, B, sgn) => A.edges.forEach((e) => { if (B.pts.every((p) => e.nx * (p[0] - e.a[0]) + e.ny * (p[1] - e.a[1]) >= -1e-6)) { const d = sgn * (e.nx * v[0] + e.ny * v[1]); if (d > E) pos = true; else if (d < -E) neg = true; } });
    side(a, b, 1); side(b, a, -1);
    // two separating lines that disagree mean the rooms only touch at a corner (they do not overlap on screen), so either order is fine
    return pos && !neg ? 1 : neg && !pos ? -1 : 0;   // 1: a before b, -1: b before a, 0: unknown or free
  }
  function orderRoomsYaw(rooms, yaw) {
    const n = rooms.length, v = viewDir(yaw), key = (r) => ((r.minX + r.maxX) / 2) * v[0] + ((r.minY + r.maxY) / 2) * v[1];
    const before = rooms.map(() => []), deg = rooms.map(() => 0);
    for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) { const r = precedes(rooms[i], rooms[j], yaw); if (r === 1) { before[i].push(j); deg[j]++; } else if (r === -1) { before[j].push(i); deg[i]++; } }
    const out = [], done = new Array(n).fill(false);
    while (out.length < n) {
      let best = -1;
      for (let i = 0; i < n; i++) if (!done[i] && deg[i] === 0 && (best < 0 || key(rooms[i]) < key(rooms[best]))) best = i;
      if (best < 0) for (let i = 0; i < n; i++) if (!done[i] && (best < 0 || key(rooms[i]) < key(rooms[best]))) best = i;
      done[best] = true; out.push(rooms[best]); before[best].forEach((j) => { deg[j]--; });
    }
    return out;
  }
  // Painter's order for single wall segments ({a, b} in plan units), farthest first. Whole-room sorting cannot order the walls of an L-shaped
  // or otherwise concave room (one room's wall can be in front of one part of another room and behind another part), so walls are sorted one by one.
  // A is drawn before B when B lies wholly on the viewer's side of A's line (or A wholly behind B's line); ties and loops fall back to the distance along the view direction.
  function wallPrecedes(A, B, yaw) {
    const v = viewDir(yaw), E = 1e-6;
    const test = (X, Y) => {   // 1: X's line puts Y in front of X; -1: Y behind X; 0: Y straddles the line or is collinear with it
      const dx = X.b[0] - X.a[0], dy = X.b[1] - X.a[1], l = Math.hypot(dx, dy) || 1; let nx = -dy / l, ny = dx / l;
      if (nx * v[0] + ny * v[1] < 0) { nx = -nx; ny = -ny; }
      const d = [Y.a, Y.b].map((p) => nx * (p[0] - X.a[0]) + ny * (p[1] - X.a[1]));
      if (d.every((q) => q >= -E) && d.some((q) => q > E)) return 1;
      if (d.every((q) => q <= E) && d.some((q) => q < -E)) return -1;
      return 0;
    };
    const r = test(A, B); if (r) return r;
    const q = test(B, A); return q ? -q : 0;   // A in front of B means B first
  }
  function orderWalls(segs, yaw) {
    const n = segs.length, v = viewDir(yaw), key = (w) => ((w.a[0] + w.b[0]) / 2) * v[0] + ((w.a[1] + w.b[1]) / 2) * v[1] + (w.front ? 1e-3 : 0);
    const before = segs.map(() => []), deg = segs.map(() => 0);
    for (let i = 0; i < n; i++) for (let j = i + 1; j < n; j++) { const r = wallPrecedes(segs[i], segs[j], yaw); if (r === 1) { before[i].push(j); deg[j]++; } else if (r === -1) { before[j].push(i); deg[i]++; } }
    const out = [], done = new Array(n).fill(false);
    while (out.length < n) {
      let best = -1;
      for (let i = 0; i < n; i++) if (!done[i] && deg[i] === 0 && (best < 0 || key(segs[i]) < key(segs[best]))) best = i;
      if (best < 0) for (let i = 0; i < n; i++) if (!done[i] && (best < 0 || key(segs[i]) < key(segs[best]))) best = i;
      done[best] = true; out.push(segs[best]); before[best].forEach((j) => { deg[j]--; });
    }
    return out;
  }
  const levelZ = (i, gap, wall, slab) => i * ((wall || WALL) + (slab === undefined ? SLAB : slab) + gap);
  // Extra height between floors that stops one floor's footprint overlapping the next on screen.
  function explodedGap(allPts, yaw, cx, cy) {
    const ys = allPts.map((p) => project(p[0], p[1], 0, yaw, cx, cy)[1]);
    return ys.length ? Math.ceil((Math.max.apply(null, ys) - Math.min.apply(null, ys)) * 0.86) : 0;
  }
  // The room edge a door or window line sits on (both ends within tol of the edge), else null.
  function edgeFor(seg, edges, tol) {
    const dist = (p, e) => { const dx = e.b[0] - e.a[0], dy = e.b[1] - e.a[1], l2 = dx * dx + dy * dy || 1, t = Math.max(0, Math.min(1, ((p[0] - e.a[0]) * dx + (p[1] - e.a[1]) * dy) / l2)); return Math.hypot(p[0] - e.a[0] - t * dx, p[1] - e.a[1] - t * dy); };
    let best = null, bd = 1e9;
    edges.forEach((e) => { const d = Math.max(dist(seg[0], e), dist(seg[1], e)); if (d <= (tol || 4) && d < bd) { best = e; bd = d; } });
    return best;
  }

  // Details layer (furniture, lights, interior doors) as flat plan-coordinate geometry. Pure, tested under node.
  // Returns [{kind, pts}] for furniture (closed outline), [{kind:'light', c}] and [{kind:'door', hinge, tip, arc, leaf}] (arc = points of the swing, leaf = hinge to open end).
  function detailShapes(items) {
    const ok = (v) => typeof v === 'number' && isFinite(v), out = [];
    (Array.isArray(items) ? items : []).forEach((it) => {
      if (!it || typeof it !== 'object') return;
      if (it.kind === 'furniture') {
        if (Array.isArray(it.points)) { const pts = it.points.filter((q) => Array.isArray(q) && ok(q[0]) && ok(q[1])); if (pts.length >= 3 && pts.length === it.points.length) out.push({ kind: 'furniture', pts: pts }); }
        else if ([it.x, it.y, it.w, it.h].every(ok) && it.w > 0 && it.h > 0) out.push({ kind: 'furniture', pts: [[it.x, it.y], [it.x + it.w, it.y], [it.x + it.w, it.y + it.h], [it.x, it.y + it.h]] });
      } else if (it.kind === 'light') { if (ok(it.x) && ok(it.y)) out.push({ kind: 'light', c: [it.x, it.y], room: it.room || '' }); }
      else if (it.kind === 'door') {
        if (![it.x1, it.y1, it.x2, it.y2].every(ok)) return;
        const dx = it.x2 - it.x1, dy = it.y2 - it.y1, r = Math.hypot(dx, dy); if (!r) return;
        const sw = it.swing === -1 ? -1 : 1, a0 = Math.atan2(dy, dx), arc = [];
        for (let i = 0; i <= 8; i++) { const a = a0 + sw * (Math.PI / 2) * i / 8; arc.push([it.x1 + r * Math.cos(a), it.y1 + r * Math.sin(a)]); }
        out.push({ kind: 'door', hinge: [it.x1, it.y1], tip: [it.x2, it.y2], arc: arc, leaf: arc[arc.length - 1] });
      }
    });
    return out;
  }

  const NS = 'http://www.w3.org/2000/svg';
  const mk = (tag, attrs, text) => { const n = document.createElementNS(NS, tag); for (const k in (attrs || {})) n.setAttribute(k, attrs[k]); if (text !== undefined) n.textContent = String(text); return n; };
  const num = (n, k) => Number(n.getAttribute(k));
  const OPEN_ICON = { door: '🚪', window: '🪟', lock: '🔒' };

  // ---- Kindle (kiosk) drawing: still picture for greyscale e-ink; text only (no emoji, no people pictures), emphasis depends on o.mode (heat | doors | alarm).
  const bads = (info) => (info.openings || []).filter((x) => x.open || x.unlocked);
  const kioskAlert = (info, mode) => mode === 'heat' ? false : mode === 'alarm' ? !!(bads(info).length || info.motion || info.fire) : bads(info).length > 0;
  // one short line for the room label on the drawing
  function kioskText(info, mode) {
    const b = bads(info), has = (info.openings || []).length > 0;
    if (mode === 'doors') return b.length ? b.map((x) => (x.unlocked ? 'UNLOCKED' : 'OPEN')).filter((v, i, a) => a.indexOf(v) === i).join(' ') : has ? 'shut' : 'No data';
    if (mode === 'alarm') return info.fire ? 'FIRE' : b.length ? 'OPEN' : info.motion ? 'MOTION' : has ? 'quiet' : 'No data';
    return info.temp !== null && info.temp !== undefined ? null : 'No data';
  }
  function kioskLabel(lab, info, name, p, o, K, small) {
    const mode = o.mode || 'heat', hot = kioskAlert(info, mode), txt = kioskText(info, mode), g = mk('g', { class: 'iso-lab kz-lab' + (hot ? ' kz-alert' : '') });
    g.append(mk('text', { class: 'iso-name' + (small ? ' sm' : ''), x: p[0], y: p[1] - 6 * K, 'text-anchor': 'middle' }, name));
    if (txt === null) g.append(mk('text', { class: 'iso-temp', x: p[0], y: p[1] + 9 * K, 'text-anchor': 'middle' }, o.fmt(info.temp, '°') + (info.heating ? ' ▲' : '')));
    else if (txt !== 'No data') g.append(mk('text', { class: 'iso-temp kz-val' + (txt === 'No data' ? ' none' : ''), x: p[0], y: p[1] + 8 * K, 'text-anchor': 'middle' }, txt));
    lab.append(g);
  }
  // Floors of api/house `floor` as drawable data (rooms with polygon + label point, door/window nodes, stairs). Needs a DOM; used by the page and the Kindle page.
  function parsePlan(d) {
    return ((d.plan || {}).floors || []).map((f) => {
      const doc = new DOMParser().parseFromString(f.svg, 'image/svg+xml'), names = d.plan.rooms || {};
      const rooms = Array.from(doc.querySelectorAll('polygon[data-room]')).map((p) => { const key = p.getAttribute('data-room'), pts = p.getAttribute('points') || '', b = boundsOf(parsePoints(pts)), cfg = names[key] || {};
        return { key: key, name: cfg.name || key, points: pts, cx: cfg.label ? cfg.label[0] : Math.round((b.minX + b.maxX) / 2), cy: cfg.label ? cfg.label[1] : Math.round((b.minY + b.maxY) / 2), w: b.maxX - b.minX }; });
      const marks = Array.from(doc.querySelectorAll('g[data-door], line[data-window], line[data-doorway]')).map((n) => ({ id: n.getAttribute('data-door') || n.getAttribute('data-window') || n.getAttribute('data-doorway'), win: n.localName === 'line' && !n.hasAttribute('data-doorway'), way: n.hasAttribute('data-doorway'), node: n }));
      const stairs = Array.from(doc.querySelectorAll('rect.stairs')).map((r) => ['x', 'y', 'width', 'height'].map((k) => +r.getAttribute(k)));
      return { slug: f.slug, title: f.title, rooms: rooms, stairs: stairs, marks: marks, details: detailShapes(f.details) };
    }).filter((f) => f.rooms.length);
  }

  /* o: { floors (parsed plan floors), data (api/house floor tab), floor ('all' or slug), explode (0..1), room (selected key), onSelect(key), fmt, initials, base }  ->  <svg> */
  function render(o) {
    const d = o.data || {}, rooms = d.rooms || {}, notes = d.notes || [];
    const shown = o.floor === 'all' ? o.floors : o.floors.filter((f) => f.slug === o.floor);
    const allPts = []; o.floors.forEach((f) => f.rooms.forEach((r) => parsePoints(r.points).forEach((p) => allPts.push(p))));
    // every size below is in plan units; P is how big this plan's rooms are compared with the shipped example (rooms about 125 across)
    const areas = []; o.floors.forEach((f) => f.rooms.forEach((r) => { const b = boundsOf(parsePoints(r.points).concat([[0, 0]]).slice(0, -1)); if (isFinite(b.minX)) areas.push((b.maxX - b.minX) * (b.maxY - b.minY)); }));
    areas.sort((a, b) => a - b); const P = areas.length ? Math.max(0.5, Math.min(8, Math.sqrt(areas[areas.length >> 1]) / 125)) : 1, SL = SLAB * P;
    const yaw = o.yaw || 0, K = Math.max(o.k || 1, P), bb = allPts.length ? boundsOf(allPts) : { minX: 0, maxX: 0, minY: 0, maxY: 0 }, cx = (bb.minX + bb.maxX) / 2, cy = (bb.minY + bb.maxY) / 2;
    const gap = shown.length > 1 ? explodedGap(allPts, yaw, cx, cy) * (o.explode || 0) : 0;
    const boxes = {}; let cur = null;
    // cutaway: walls facing the viewer are 'clear' (faint, with a crisp top line), 'low' (cut to a sill) or 'full'
    const WH = Math.max(12, o.wall || WALL) * P, cut = o.cut === 'low' || o.cut === 'full' ? o.cut : 'clear', DOOR = WH * 0.84, FH = cut === 'low' ? Math.min(SILL * P, WH) : WH;
    const kiosk = !!o.kiosk, svg = mk('svg', { class: 'iso-svg' + (kiosk ? ' kz mode-' + (o.mode || 'heat') : ''), role: kiosk ? 'img' : 'group', 'aria-label': 'Isometric floor plan' });
    let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
    const pt = (x, y, z) => { const p = project(x, y, z, yaw, cx, cy); if (cur) { if (p[0] < cur[0]) cur[0] = p[0]; if (p[0] > cur[2]) cur[2] = p[0]; if (p[1] < cur[1]) cur[1] = p[1]; if (p[1] > cur[3]) cur[3] = p[1]; } if (p[0] < x0) x0 = p[0]; if (p[0] > x1) x1 = p[0]; if (p[1] < y0) y0 = p[1]; if (p[1] > y1) y1 = p[1]; return p; };
    const poly = (cls, pts3, host) => { const n = mk('polygon', { class: cls, points: pts3.map((q) => pt(q[0], q[1], q[2]).map((v) => Math.round(v * 10) / 10).join(',')).join(' ') }); host.append(n); return n; };
    const quad = (cls, a, b, z0, z1, host) => poly(cls, [[a[0], a[1], z0], [b[0], b[1], z0], [b[0], b[1], z1], [a[0], a[1], z1]], host);
    const labels = [];
    shown.forEach((f, li) => {
      const z0 = levelZ(li, gap, WH, SL), zt = z0 + SL, fg = mk('g', { class: 'iso-floor' });
      const rs = orderRoomsYaw(f.rooms.map((r) => { const pts = parsePoints(r.points); return Object.assign({ pts: pts, edges: edgesOf(pts, yaw), room: r }, boundsOf(pts)); }).filter((r) => r.pts.length >= 3), yaw);
      const groups = new Map(), wallsOut = [];
      rs.forEach((r) => {
        const info = rooms[r.room.key] || {}, g = mk('g', { class: 'iso-room ' + (info.heat || 'none') + (o.room === r.room.key ? ' sel' : '') + (!kiosk && (info.lights || 0) > 0 ? ' lit' : '') + (kiosk && kioskAlert(info, o.mode) ? ' kz-alert' : ''), 'data-room': r.room.key });
        if (!kiosk) {   // the Kindle page is a still picture: no focus, no click, no tooltip
          g.setAttribute('tabindex', 0); g.setAttribute('role', 'button');
          g.setAttribute('aria-label', r.room.name + (info.temp !== null && info.temp !== undefined ? ', ' + o.fmt(info.temp, ' degrees') : ', no temperature'));
          const pick = () => o.onSelect(r.room.key); g.addEventListener('click', pick); g.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); pick(); } });
          g.append(mk('title', {}, r.room.name));
        }
        cur = boxes[r.room.key] = [1e9, 1e9, -1e9, -1e9];
        r.edges.filter((e) => e.front).forEach((e) => quad('iso-side', e.a, e.b, z0, zt, g));
        poly('iso-top', r.pts.map((p) => [p[0], p[1], zt]), g);
        groups.set(r, g); cur = null;
      });
      // walls: every wall of every room on this floor is one piece, sorted back to front across the whole floor (after all the floor slabs).
      // Each sits in its own room-classed wrapper so heat colour, hover, selection, click and focus dimming still work.
      const wallG = new Map(), pieces = [];
      rs.forEach((r) => r.edges.forEach((e) => { pieces.push({ a: e.a, b: e.b, front: e.front, e: e, r: r }); }));
      orderWalls(pieces, yaw).forEach((w) => {
        const r = w.r, e = w.e, key = r.room.key, info = rooms[key] || {}, wg = mk('g', { class: 'iso-room iso-wallpiece ' + (info.heat || 'none') + (o.room === key ? ' sel' : '') + (!kiosk && (info.lights || 0) > 0 ? ' lit' : '') + (kiosk && kioskAlert(info, o.mode) ? ' kz-alert' : ''), 'data-room': key });
        if (!kiosk) wg.addEventListener('click', () => o.onSelect(key));
        cur = boxes[key];
        const dir = Math.abs(e.nx) > Math.abs(e.ny) ? 'wx' : 'wy';
        if (e.front) { quad('iso-wall front ' + cut + ' ' + dir, e.a, e.b, zt, zt + FH, wg);
          if (cut !== 'full') wg.append(mk('polyline', { class: 'iso-edge', points: [pt(e.a[0], e.a[1], zt + FH), pt(e.b[0], e.b[1], zt + FH)].map((q) => q.map((v) => Math.round(v * 10) / 10).join(',')).join(' ') })); }
        else quad('iso-wall ' + dir, e.a, e.b, zt, zt + WH, wg);
        wallG.set(e, wg); cur = null; wallsOut.push(wg);
      });
      // stairs: outline with treads
      (f.stairs || []).forEach((st) => { const sg = mk('g', { class: 'iso-stairs' }); for (let k = 0; k <= 6; k++) { const y = st[1] + st[3] * k / 6; sg.append(mk('polyline', { points: [pt(st[0], y, zt), pt(st[0] + st[2], y, zt)].map((p) => p.join(',')).join(' ') })); } poly('iso-stairs-box', [[st[0], st[1], zt], [st[0] + st[2], st[1], zt], [st[0] + st[2], st[1] + st[3], zt], [st[0], st[1] + st[3], zt]], sg); fg.append(sg); });
      // doors and windows go on the nearest room's wall, drawn with the room so nearer rooms cover them
      (f.marks || []).forEach((m) => {
        if (m.way) return;   // a doorway is only an opening in the wall; the 3D walls stay as they are
        const nd = m.node, seg = m.win ? [[num(nd, 'x1'), num(nd, 'y1')], [num(nd, 'x2'), num(nd, 'y2')]] : (() => { const c = nd.querySelector('.dclosed'); return c ? [[num(c, 'x1'), num(c, 'y1')], [num(c, 'x2'), num(c, 'y2')]] : null; })();
        if (!seg || seg.flat().some((v) => !isFinite(v))) return;
        let host = null, hedge = null; for (let i = rs.length - 1; i >= 0 && !host; i--) { const he = edgeFor(seg, rs[i].edges, 4); if (he) { host = wallG.get(he); hedge = he; } }
        if (!host) return;
        const cutH = hedge.front && cut === 'low' ? FH : WH, dH = Math.min(DOOR, cutH);
        const st = (d.openings || {})[m.id] || {}, bad = !!(st.open || st.unlocked), name = m.id.replace(/^door_/, '').replace(/_/g, ' '), mg = mk('g', { class: 'iso-mark ' + (m.win ? 'win' : 'door') + (st.known ? ' sensed' : '') + (bad ? ' bad' : '') });
        if (!kiosk) mg.append(mk('title', {}, name + (bad ? (st.open ? ' (open)' : ' (unlocked)') : '')));
        if (m.win) { quad('iso-pane', seg[0], seg[1], zt + Math.min(WH * 0.3, cutH - 1), zt + Math.min(WH * 0.78, cutH), mg); const mid = [(seg[0][0] + seg[1][0]) / 2, (seg[0][1] + seg[1][1]) / 2]; quad('iso-bar', mid, mid, zt + Math.min(WH * 0.3, cutH - 1), zt + Math.min(WH * 0.78, cutH), mg); }
        else if (bad) { quad('iso-gap', seg[0], seg[1], zt, zt + dH, mg); const lf = nd.querySelector('.dleaf'); if (lf) quad('iso-leaf', [num(lf, 'x1'), num(lf, 'y1')], [num(lf, 'x2'), num(lf, 'y2')], zt, zt + dH, mg); }
        else quad('iso-leaf-shut', seg[0], seg[1], zt, zt + dH, mg);
        host.append(mg);
      });
      rs.forEach((r) => fg.append(groups.get(r)));
      // details (off unless o.details): flat furniture outlines, light dots and interior door swings on the slab, under the walls and labels
      if (o.details && !kiosk && (f.details || []).length) {
        const dg = mk('g', { class: 'iso-details' }), pl = (pts) => pts.map((q) => pt(q[0], q[1], zt + 0.5).map((v) => Math.round(v * 10) / 10).join(',')).join(' ');
        f.details.forEach((s) => {
          if (s.kind === 'furniture') dg.append(mk('polygon', { class: 'iso-furn', points: pl(s.pts) }));
          else if (s.kind === 'door') { dg.append(mk('polyline', { class: 'iso-darc', points: pl(s.arc) }), mk('polyline', { class: 'iso-dleaf', points: pl([s.hinge, s.leaf]) })); }
          else if (s.kind === 'light') { const q = pt(s.c[0], s.c[1], zt + 0.5), on = !!s.room && ((rooms[s.room] || {}).lights || 0) > 0; dg.append(mk('circle', { class: 'iso-dlight' + (on ? ' on' : ''), cx: q[0], cy: q[1], r: 3.2 * K })); }
        });
        fg.append(dg);
      }
      wallsOut.forEach((wg) => fg.append(wg));
      svg.append(fg);
      // flat labels on top of the whole floor: name, temperature, flags, people, door and lock icons
      const lab = mk('g', { class: 'iso-labels' });
      rs.forEach((r) => {
        const key = r.room.key; cur = boxes[key];
        if (kiosk) { const kp = pt(r.room.cx, r.room.cy, zt); kioskLabel(lab, rooms[key] || {}, r.room.name, kp, o, K, r.maxX - r.minX < 110); cur = null; return; }
        const info = rooms[key] || {}, p = pt(r.room.cx, r.room.cy, zt), people = (info.people || []).slice(0, 3), hasTemp = info.temp !== null && info.temp !== undefined;
        const flags = [info.heating ? '♨️' : '', info.fire ? '🔥' : '', info.motion ? '🚶' : '', (info.lights || 0) > 0 ? '💡' : '', (info.batteries || []).length ? '🔋' : '', notes.some((n) => n.room === key && n.kind === 'valve') ? '⚠️' : ''].filter(Boolean);
        const g = mk('g', { class: 'iso-lab' + (o.room === key ? ' sel' : ''), 'data-room': key }), small = r.maxX - r.minX < 110, R = 9 * K;
        let y = p[1] - (people.length ? 12 * K : 4 * K);
        if (flags.length) g.append(mk('text', { class: 'iso-flags', x: p[0], y: y - 20 * K, 'text-anchor': 'middle' }, flags.join(' ')));
        g.append(mk('text', { class: 'iso-name' + (small ? ' sm' : ''), x: p[0], y: y - 8 * K, 'text-anchor': 'middle' }, r.room.name));
        g.append(mk('text', { class: 'iso-temp' + (hasTemp ? '' : ' none'), x: p[0], y: y + 6 * K, 'text-anchor': 'middle' }, hasTemp ? o.fmt(info.temp, '°') : 'No data'));
        people.forEach((q, i, a) => { const x = p[0] + (i - (a.length - 1) / 2) * 20 * K, cy = y + 22 * K, id = 'iso-' + f.slug + '-' + key + '-' + i, pg = mk('g', { class: 'iso-person' + (q.confidence && q.confidence !== 'high' ? ' likely' : '') });
          const spr = (window.IH_SPRITES || {})[String(q.name || '').trim().split(/\s+/)[0].toLowerCase()];
          if (spr) { pg.setAttribute('class', pg.getAttribute('class') + ' sprite'); pg.append(mk('ellipse', { class: 'shadow', cx: x, cy: cy + 25 * K, rx: 8 * K, ry: 2.5 * K }), mk('image', { href: spr, x: x - 8.5 * K, y: cy - 9 * K, width: 17 * K, height: 34 * K, preserveAspectRatio: 'xMidYMid meet', style: 'image-rendering:pixelated' })); g.append(pg); return; }
          pg.append(mk('circle', { cx: x, cy: cy, r: R }));
          if (q.picture) { const cp = mk('clipPath', { id: id }); cp.append(mk('circle', { cx: x, cy: cy, r: R })); const im = mk('image', { href: o.base + q.picture, x: x - R, y: cy - R, width: 2 * R, height: 2 * R, 'clip-path': 'url(#' + id + ')', preserveAspectRatio: 'xMidYMid slice' });
            im.addEventListener('error', () => { im.remove(); pg.insertBefore(mk('text', { x: x, y: cy + 3 * K, 'text-anchor': 'middle' }, o.initials(q.name)), pg.lastChild); }); pg.append(cp, im); }
          else pg.append(mk('text', { x: x, y: cy + 3 * K, 'text-anchor': 'middle' }, o.initials(q.name)));
          pg.append(mk('circle', { class: 'ring', cx: x, cy: cy, r: R })); g.append(pg); });
        const ops = (info.openings || []).slice(0, 5);
        ops.forEach((op, i, a) => { const bad = op.open || op.unlocked, x = p[0] + (i - (a.length - 1) / 2) * 13 * K, cy = y + (people.length ? (people.some((q) => (window.IH_SPRITES || {})[String(q.name || '').trim().split(/\s+/)[0].toLowerCase()]) ? 64 : 41) : 26) * K;
          if (bad) g.append(mk('circle', { class: 'iso-bad', cx: x, cy: cy - 3 * K, r: 6 * K }));
          g.append(mk('text', { class: 'iso-open', x: x, y: cy, 'text-anchor': 'middle' }, op.kind === 'lock' ? (op.unlocked ? '🔓' : '🔒') : OPEN_ICON[op.kind] || '🚪')); });
        lab.append(g); cur = null;
      });
      svg.append(lab);
      if (shown.length > 1) { let lp = null; f.rooms.forEach((r) => parsePoints(r.points).forEach((q) => { const w = project(q[0], q[1], z0, yaw, cx, cy); if (!lp || w[0] < lp[0]) lp = w; })); if (lp) {  svg.append(mk('text', { class: 'iso-floor-title', x: lp[0] - 6, y: lp[1] + 4, 'text-anchor': 'end' }, f.title)); } }
    });
    const m = 22 + 16 * K; x0 -= m + (shown.length > 1 ? 70 * K : 0); y0 -= m; x1 += m; y1 += m;
    const fit = [x0, y0, x1 - x0, y1 - y0].map((v) => Math.round(v));
    svg.setAttribute('viewBox', fit.join(' ')); svg.fit = fit; svg.boxes = boxes; svg.unit = P; svg.kEff = K;
    return svg;
  }

  const api = { project: project, parsePoints: parsePoints, boundsOf: boundsOf, edgesOf: edgesOf, orderRooms: orderRooms, orderRoomsYaw: orderRoomsYaw, precedes: precedes, wallPrecedes: wallPrecedes, orderWalls: orderWalls, viewDir: viewDir, levelZ: levelZ, explodedGap: explodedGap, parsePlan: parsePlan, kioskAlert: kioskAlert, kioskText: kioskText, edgeFor: edgeFor, detailShapes: detailShapes, WALL: WALL, SLAB: SLAB, render: render };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else window.HouseIso = api;
})();
