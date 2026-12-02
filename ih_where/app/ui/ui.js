/* Where page. Read-only. Every value is rendered with textContent; relative URLs only. */
(() => {
  const base = location.pathname.endsWith('/') ? location.pathname : location.pathname + '/';
  const $ = (id) => document.getElementById(id);
  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }
  function when(sec) {
    const t = new Date(sec * 1000);
    return isNaN(t) ? 'unknown time' : t.toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
  }
  function stat(label, value) {
    const d = el('div', 'wh-stat');
    d.appendChild(el('b', '', value));
    d.appendChild(el('span', '', label));
    return d;
  }
  function str(v) { return typeof v === 'string' ? v : ''; }
  // A room beats 'unknown': the answer's room, else the best non-unknown room in the odds (older data).
  function bestRoom(p) {
    if (str(p.room)) return str(p.room);
    if (p.home === false || !Array.isArray(p.rooms)) return '';
    let best = '', bp = 0;
    for (const o of p.rooms) if (str(o.room) && o.room !== 'unknown' && typeof o.p === 'number' && o.p > bp) { best = o.room; bp = o.p; }
    return best;
  }
  const CONF = ['certain', 'likely', 'weak', 'none'];

  function evidenceLine(e) {
    const kind = str(e.kind);
    const room = str(e.room).replace(/_/g, ' ');
    if (kind === 'home_switch') return 'Home switch says ' + str(e.detail) + '.';
    if (kind === 'motion') return 'Motion in the ' + room + ' ' + (typeof e.age_s === 'number' ? Math.round(e.age_s / 60) + ' min ago' : '') + ' (someone, not who).';
    if (kind === 'light') return typeof e.age_s === 'number' ? 'A room light in the ' + room + ' changed ' + Math.round(e.age_s / 60) + ' min ago (someone, not who).' : 'A light in the ' + room + ' has been on for a long time (a weak sign only).';
    if (kind === 'best_guess') return 'Best guess: the ' + room + ' (the best room in the rough odds).';
    if (kind === 'ibeacon') return 'A linked iBeacon was last detected near the ' + room + ' receiver ' + (typeof e.age_s === 'number' ? Math.round(e.age_s / 60) + ' min ago' : '') + '; proximity is approximate.';
    if (kind === 'linked_device') return 'Linked device last reported in the ' + room + ' ' + (typeof e.age_s === 'number' ? Math.round(e.age_s / 60) + ' min ago' : '') + '; the person may be elsewhere.';
    if (kind === 'wifi') return 'Phone last reported by the ' + room + ' Wi-Fi node ' + (typeof e.age_s === 'number' ? Math.round(e.age_s / 60) + ' min ago' : '') + '; the person may be elsewhere.';
    return str(e.detail);
  }

  function render(j) {
    const pill = $('pill');
    pill.setAttribute('status', j.stale ? 'warn' : j.ran ? 'ok' : 'unknown');
    pill.textContent = j.stale ? 'Stale' : j.ran ? 'Running' : 'Waiting';
    $('stale').hidden = !j.stale;
    $('empty').hidden = !!j.ran;
    $('error').hidden = true;
    $('summary').replaceChildren(
      stat('Last run', j.ran && typeof j.at === 'number' ? when(j.at) : 'Not yet'),
      stat('Motion window', (typeof j.window_min === 'number' ? j.window_min : '–') + ' min'),
      stat('Wi-Fi node', j.wifi_available ? 'Available' : 'Not available'),
      stat('Version', str(j.version) || '–'));
    const unavailable = Array.isArray(j.unavailable_rooms) ? j.unavailable_rooms : [];
    $('notes').textContent = (j.notes || []).join(' ') + (unavailable.length ? ' Unavailable sensors: ' + unavailable.map(r => str(r).replace(/_/g, ' ')).join(', ') + '.' : '');
    const box = $('people');
    box.replaceChildren();
    for (const p of (Array.isArray(j.people) ? j.people : [])) {
      const card = el('ih-card', 'wh-person');
      card.appendChild(el('h2', '', str(p.person).charAt(0).toUpperCase() + str(p.person).slice(1)));
      const conf = CONF.includes(p.confidence) ? p.confidence : 'none';
      card.appendChild(el('span', 'wh-tag ' + conf, 'Confidence: ' + conf));
      card.appendChild(el('p', 'wh-text', str(p.text)));
      const ul = el('ul', 'wh-list');
      for (const e of (Array.isArray(p.evidence) ? p.evidence : [])) ul.appendChild(el('li', '', evidenceLine(e)));
      card.appendChild(ul);
      const odds = Array.isArray(p.rooms) ? p.rooms : [];
      if (p.moving && typeof p.moving === 'object') card.appendChild(el('p', 'wh-moving', '→ ' + str(p.moving.text)));
      if (odds.length) {
        const det = el('details', 'wh-odds');
        det.appendChild(el('summary', '', 'Where might they be? (rough odds)'));
        for (const o of odds) {
          const pct = Math.round((typeof o.p === 'number' ? o.p : 0) * 100);
          const row = el('div', 'wh-odds-row');
          row.appendChild(el('span', 'wh-odds-name', NICE(o.room)));
          const bar = el('span', 'wh-odds-bar'); const fill = el('i'); fill.style.width = Math.max(0, Math.min(100, pct)) + '%'; bar.appendChild(fill);
          row.appendChild(bar);
          row.appendChild(el('span', 'wh-odds-pct', pct + '%'));
          det.appendChild(row);
        }
        det.appendChild(el('p', 'ih-metadata', 'A rule-of-thumb estimate from recent evidence, not a measured probability. "unknown" stays in the list, but the answer names the best room whenever any room has evidence, even if unknown has the higher share.'));
        card.appendChild(det);
      }
      box.appendChild(card);
    }
    const activity = Array.isArray(j.activity) ? j.activity : [];
    const activityList = $('activity'); activityList.replaceChildren();
    for (const a of activity) {
      const line = el('li');
      line.textContent = str(a.room).replace(/_/g, ' ') + (a.active ? ': sensor active' : ': last detected ' + Math.floor(a.age_s / 60) + ' min ago');
      activityList.appendChild(line);
    }
    const context = Array.isArray(j.context) ? j.context : [];
    for (const c of context) activityList.appendChild(el('li', '', str(c.room).replace(/_/g, ' ') + ': ' + str(c.detail)));
    $('activity-empty').hidden = activity.length + context.length > 0;
    const timeline = Array.isArray(j.timeline) ? j.timeline : [];
    const timelineList = $('timeline'); timelineList.replaceChildren();
    for (const e of timeline) {
      const line = el('li'); line.appendChild(el('span', 't', when(e.at)));
      line.appendChild(document.createTextNode(str(e.room).replace(/_/g, ' ') + (e.source === 'recovered' ? ' · recovered motion period' : ' · sensor observed active')));
      timelineList.appendChild(line);
    }
    $('timeline-empty').hidden = timeline.length > 0;
    const preview = Array.isArray(j.preview) ? j.preview : [], previewList = $('preview'); previewList.replaceChildren();
    for (const route of preview) {
      const line = el('li');
      line.appendChild(el('strong', '', str(route.person).charAt(0).toUpperCase() + str(route.person).slice(1) + ': '));
      line.appendChild(document.createTextNode((route.path || []).map(x => str(x).replace(/_/g, ' ')).join(' → ') + ' · ' + str(route.text)));
      previewList.appendChild(line);
    }
    $('preview-empty').hidden = preview.length > 0;
    $('preview-empty').textContent = j.preview_configured ? 'No unambiguous route suggestions right now.' : 'Configure room connections to try route suggestions.';
    const rec = Array.isArray(j.recent) ? j.recent : [];
    const ul = $('recent');
    ul.replaceChildren();
    for (const r of rec) {
      const li = el('li');
      li.appendChild(el('span', 't', typeof r.at === 'number' ? when(r.at) : ''));
      li.appendChild(document.createTextNode(str(r.text)));
      ul.appendChild(li);
    }
    $('recent-empty').hidden = rec.length > 0;
  }

  const SVGNS = 'http://www.w3.org/2000/svg';
  function sv(tag, attrs) {
    const e = document.createElementNS(SVGNS, tag);
    for (const k in (attrs || {})) e.setAttribute(k, attrs[k]);
    return e;
  }
  let plan = null, lastData = null;
  const NICE = (s) => str(s).replace(/_/g, ' ');
  function centroid(pts) {
    let a = 0, cx = 0, cy = 0;
    for (let i = 0; i < pts.length; i++) {
      const [x1, y1] = pts[i], [x2, y2] = pts[(i + 1) % pts.length], f = x1 * y2 - x2 * y1;
      a += f; cx += (x1 + x2) * f; cy += (y1 + y2) * f;
    }
    if (Math.abs(a) < 1e-6) return pts[0];
    return [cx / (3 * a), cy / (3 * a)];
  }
  function renderPlan() {
    const box = $('plan-floors');
    box.replaceChildren();
    const floors = plan && Array.isArray(plan.floors) ? plan.floors : [];
    $('plan-empty').hidden = floors.length > 0;
    if (!floors.length || !lastData) return;
    const alias = plan.aliases || {}, avatars = plan.avatars || {};
    const sensed = new Set((lastData.activity || []).map(a => str(a.room)));
    const active = new Set((lastData.activity || []).filter(a => a.active).map(a => str(a.room)));
    const planId = (room) => alias[room] || room;
    const here = {};
    const away = [];
    for (const p of (Array.isArray(lastData.people) ? lastData.people : [])) {
      const name = str(p.person), room = bestRoom(p);
      const odds = (Array.isArray(p.rooms) ? p.rooms : []).filter(o => o.room !== 'unknown' && Number(o.p) > 0.05);
      if (p.home !== false && odds.length) {
        for (const o of odds) (here[planId(o.room)] = here[planId(o.room)] || []).push(Object.assign({}, p, { _p: Number(o.p), _room: str(o.room) }));
      } else if (room && p.home !== false) (here[planId(room)] = here[planId(room)] || []).push(Object.assign({}, p, { _p: 1, _room: room }));
      else away.push(NICE(name) + (p.home === false ? ' (away)' : ' (room unknown)'));
    }
    const sensorPlanIds = new Set([...sensed].map(planId));
    const activePlanIds = new Set([...active].map(planId));
    const placed = new Set();
    const ax = floors.flatMap(f => f.rooms.flatMap(r => r.points.map(p => p[0]))), ay = floors.flatMap(f => f.rooms.flatMap(r => r.points.map(p => p[1])));
    const gvb = ax.length ? [Math.min(...ax) - 8, Math.min(...ay) - 8, Math.max(...ax) - Math.min(...ax) + 16, Math.max(...ay) - Math.min(...ay) + 16] : null;
    for (const fl of floors) {
      const wrap = el('div', 'wh-floor');
      wrap.appendChild(el('h3', '', str(fl.label)));
      const vb = gvb || fl.viewBox;   // one shared box for every floor so all floors have the same scale
      const svg = sv('svg', { viewBox: vb.join(' '), role: 'img', 'aria-label': str(fl.label) + ' floor plan' });
      for (const r of fl.rooms) {
        const poly = sv('polygon', { points: r.points.map(p => p.join(',')).join(' '), class: 'wh-room' + (sensorPlanIds.has(r.id) ? ' has-sensor' : '') + (activePlanIds.has(r.id) ? ' active' : '') });
        const title = sv('title'); title.textContent = str(r.label); poly.appendChild(title);
        svg.appendChild(poly);
        const [cx, cy] = centroid(r.points);
        const lab = sv('text', { x: cx, y: cy + 36, class: 'wh-room-label' }); lab.textContent = str(r.label);
        svg.appendChild(lab);
        const people = here[r.id] || [];
        people.forEach((p, i) => {
          placed.add(str(p.person));
          const px = cx + (i - (people.length - 1) / 2) * 62, py = cy - 14;
          const g = sv('g', { class: 'wh-avatar', opacity: String(Math.max(0.15, Math.min(1, p._p))) });
          const conf = CONF.includes(p.confidence) ? p.confidence : 'none';
          g.appendChild(sv('circle', { cx: px, cy: py, r: 28, class: 'wh-avatar-ring ' + conf }));
          const file = avatars[str(p.person)];
          if (file && /^[a-z0-9_-]{1,40}\.(png|jpg|jpeg|webp)$/.test(file)) {
            const id = 'clip-' + fl.id + '-' + str(p.person);
            const clip = sv('clipPath', { id }); clip.appendChild(sv('circle', { cx: px, cy: py, r: 24 })); g.appendChild(clip);
            g.appendChild(sv('image', { href: base + 'avatar/' + file, x: px - 24, y: py - 24, width: 48, height: 48, 'clip-path': 'url(#' + id + ')', preserveAspectRatio: 'xMidYMid slice' }));
          } else {
            const t = sv('text', { x: px, y: py, class: 'wh-avatar-text' }); t.textContent = str(p.person).charAt(0).toUpperCase(); g.appendChild(t);
          }
          const tt = sv('title'); tt.textContent = NICE(p.person) + ': ' + NICE(p._room) + ' ' + Math.round(p._p * 100) + '% (' + conf + ')'; g.appendChild(tt);
          svg.appendChild(g);
        });
      }
      wrap.appendChild(svg);
      box.appendChild(wrap);
    }
    const missing = [];
    for (const k in here) for (const p of here[k]) if (!placed.has(str(p.person))) missing.push(NICE(p.person) + ': ' + NICE(p._room) + ' (not on the plan)');
    const pct = [];
    for (const q of (Array.isArray(lastData.people) ? lastData.people : [])) {
      const o = (Array.isArray(q.rooms) ? q.rooms : []).filter(x => Number(x.p) >= 0.01);
      if (q.home !== false && o.length) pct.push(NICE(q.person) + ': ' + o.map(x => NICE(x.room) + ' ' + Math.round(x.p * 100) + '%').join(', '));
    }
    $('plan-away').textContent = [...away, ...missing, ...pct].join(' · ');
  }
  function room_of(p) { return str(p.room); }
  async function loadPlan() {
    try {
      const r = await fetch(base + 'api/floorplan', { cache: 'no-store' });
      plan = r.ok ? await r.json() : null;
    } catch (e) { plan = null; }
    renderPlan();
  }
  function tab(which) {
    $('view-overview').hidden = which !== 'overview';
    $('view-plan').hidden = which !== 'plan';
    $('tab-overview').setAttribute('aria-selected', String(which === 'overview'));
    $('tab-plan').setAttribute('aria-selected', String(which === 'plan'));
    if (which === 'plan') renderPlan();
  }
  $('tab-overview').addEventListener('click', () => tab('overview'));
  $('tab-plan').addEventListener('click', () => tab('plan'));

  async function load() {
    try {
      const r = await fetch(base + 'api/where', { cache: 'no-store' });
      if (!r.ok) throw new Error('where ' + r.status);
      lastData = await r.json();
      render(lastData);
      if (!$('view-plan').hidden) renderPlan();
    } catch (e) {
      $('error').hidden = false;
      $('pill').setAttribute('status', 'error');
      $('pill').textContent = 'Unavailable';
    }
  }
  if (window.IHNav) IHNav.setTitle('Where');
  loadPlan();
  load();
  setInterval(load, 30000);
})();
