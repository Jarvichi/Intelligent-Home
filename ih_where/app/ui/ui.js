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
    const room = NICE(e.room);
    if (kind === 'home_switch') return 'Home switch says ' + str(e.detail) + '.';
    if (kind === 'motion') return 'Motion in the ' + room + ' ' + (typeof e.age_s === 'number' ? Math.round(e.age_s / 60) + ' min ago' : '') + ' (someone, not who).';
    if (kind === 'light') return 'A room light in the ' + room + ' changed ' + (typeof e.age_s === 'number' ? Math.round(e.age_s / 60) + ' min ago' : 'recently') + ' (a reason to stay, not movement).';
    if (kind === 'presence') return 'In use: a TV, hint or light in the ' + room + ' is a reason to stay (no motion needed).';
    if (kind === 'conflict') return str(e.detail) + '.';
    if (kind === 'wifi_node') return 'Phone on the ' + room + ' Wi-Fi node ' + (typeof e.age_s === 'number' ? Math.round(e.age_s / 60) + ' min ago' : '') + ' (sticky, may lag).';
    if (kind === 'ibeacon') return 'A linked iBeacon was last detected near the ' + room + ' receiver ' + (typeof e.age_s === 'number' ? Math.round(e.age_s / 60) + ' min ago' : '') + '; proximity is approximate.';
    if (kind === 'linked_device') return 'Linked device last reported in the ' + room + ' ' + (typeof e.age_s === 'number' ? Math.round(e.age_s / 60) + ' min ago' : '') + '; the person may be elsewhere.';
    if (kind === 'wifi') return 'Phone last reported by the ' + room + ' Wi-Fi node ' + (typeof e.age_s === 'number' ? Math.round(e.age_s / 60) + ' min ago' : '') + '; the person may be elsewhere.';
    return str(e.detail);
  }

  const BASIS = {
    held: 'Held: the room model disagrees', ble_calibrated: 'Signal model calibrated', ble_uncalibrated: 'Weak: signal model not calibrated',
    motion_only: 'Weak: motion only', none: ''
  };
  function badge(p, conf) {
    const basis = str(p.basis);
    if (p.held) return { cls: 'weak', text: 'Held: the room model says ' + NICE(p.held.room) };
    if (conf === 'none' || conf === 'certain') return { cls: conf, text: 'Confidence: ' + conf };
    const seeded = basis.endsWith('_seeded');
    const core = seeded ? basis.slice(0, -7) : basis;
    let text = 'Confidence: ' + conf;
    if (core === 'ble_uncalibrated') text = 'Weak: signal model not calibrated';
    else if (core === 'motion_only') text = p.has_device === false ? 'Weak: motion only, no tracked device' : 'Weak: motion only, no signal readings';
    else if (core === 'ble_calibrated') text = conf === 'likely' ? 'Likely: calibrated signal model' : 'Weak: calibrated model, low share';
    if (seeded) text += ' (model only since restart)';
    return { cls: conf, text };
  }
  const WHY_TITLE = { moved: 'Moved because', deduced: 'Deduced because', ambiguous: 'Could not tell', held: 'Held because', evidence: 'Evidence' };
  function whyPanel(p) {
    const det = el('details', 'wh-why');
    det.appendChild(el('summary', '', 'Why this answer'));
    const why = Array.isArray(p.why) ? p.why : [];
    for (const g of ['moved', 'deduced', 'ambiguous', 'held', 'evidence']) {
      const items = why.filter(w => w.group === g);
      if (!items.length) continue;
      det.appendChild(el('h4', '', WHY_TITLE[g]));
      const ul = el('ul', 'wh-list');
      for (const w of items) ul.appendChild(el('li', '', (typeof w.at === 'number' ? when(w.at) + ' ' : '') + str(w.text)));
      det.appendChild(ul);
    }
    const ev = Array.isArray(p.evidence) ? p.evidence : [];
    if (ev.length) {
      det.appendChild(el('h4', '', 'Raw evidence'));
      const ul = el('ul', 'wh-list');
      for (const e of ev) ul.appendChild(el('li', '', evidenceLine(e)));
      det.appendChild(ul);
    }
    return det;
  }
  const KIND_LABEL = { moved: 'moved', deduced: 'deduced', held: 'held', settled: 'settled', corrected: 'corrected', seeded: 'seeded', ambiguous: 'unclear' };
  // Copy trail: encoded snapshot for Claude (see trail_copy.js). Clipboard API first, a temporary textarea inside the HA ingress iframe,
  // and a read-only textarea shown below the button when neither works so the string can be selected by hand.
  function copyText(text) {
    if (navigator.clipboard && navigator.clipboard.writeText) {
      return navigator.clipboard.writeText(text).then(() => true, () => legacyCopy(text));
    }
    return Promise.resolve(legacyCopy(text));
  }
  function legacyCopy(text) {
    const ta = document.createElement('textarea');
    ta.value = text; ta.setAttribute('readonly', ''); ta.style.cssText = 'position:fixed;top:0;left:0;opacity:0';
    document.body.appendChild(ta); ta.select(); ta.setSelectionRange(0, text.length);
    let ok = false;
    try { ok = document.execCommand('copy'); } catch (e) { ok = false; }
    ta.remove();
    return ok;
  }
  function copyButton(p, box) {
    const wrap = el('span', 'wh-copy');
    const btn = el('button', 'wh-btn', 'Copy trail'); btn.type = 'button';
    const msg = el('span', 'ih-metadata wh-copy-msg'); msg.setAttribute('role', 'status');
    let area = null, timer = null;
    btn.addEventListener('click', async () => {
      btn.disabled = true;
      try {
        const text = await WhereTrail.encode(WhereTrail.build(lastData || {}, str(p.person)));
        const ok = await copyText(text);
        msg.textContent = ok ? 'Copied (' + text.length + ' chars)' : 'Copy not available: select the text below (' + text.length + ' chars)';
        if (!ok) {
          if (!area) { area = el('textarea', 'wh-copy-area'); area.readOnly = true; area.rows = 4; area.setAttribute('aria-label', 'Encoded trail'); box.appendChild(area); }
          area.value = text; area.focus(); area.select();
        } else if (area) { area.remove(); area = null; }
        clearTimeout(timer);
        if (ok) timer = setTimeout(() => { msg.textContent = ''; }, 2000);
      } catch (e) { msg.textContent = 'Could not copy: ' + e.message; }
      btn.disabled = false;
    });
    wrap.appendChild(btn); wrap.appendChild(msg);
    return wrap;
  }
  function trailPanel(p) {
    const box = el('div', 'wh-trail');
    const head = el('div', 'wh-trail-head');
    head.appendChild(el('h4', '', 'Trail'));
    head.appendChild(copyButton(p, box));
    box.appendChild(head);
    const trail = Array.isArray(p.trail) ? p.trail : [];
    if (!trail.length) { box.appendChild(el('p', 'ih-empty-inline', 'No moves recorded yet.')); return box; }
    const ul = el('ul', 'wh-list');
    for (const t of trail) {
      const li = el('li');
      li.appendChild(el('span', 't', when(t.at)));
      li.appendChild(el('span', 'wh-kind wh-kind-' + str(t.kind), KIND_LABEL[t.kind] || str(t.kind)));
      li.appendChild(document.createTextNode(' ' + (t.from ? NICE(t.from) + ' \u2192 ' : '') + NICE(t.room) + (t.pathway ? ' (pathway)' : '') + '. ' + str(t.detail)));
      ul.appendChild(li);
    }
    box.appendChild(ul);
    return box;
  }
  function correctionPanel(p, rooms) {
    const det = el('details', 'wh-correct');
    det.appendChild(el('summary', '', 'Not here'));
    det.appendChild(el('p', 'ih-metadata', 'Wrong room? Say where ' + str(p.person) + ' really is. This resets the answer and saves a training label.'));
    const sel = el('select'); sel.setAttribute('aria-label', 'Real room');
    for (const r of (Array.isArray(rooms) ? rooms : [])) { const o = el('option', '', str(r.name)); o.value = str(r.id); sel.appendChild(o); }
    const btn = el('button', 'wh-btn', 'Save the real room'); btn.type = 'button';
    const msg = el('p', 'ih-metadata'); msg.setAttribute('role', 'status');
    btn.addEventListener('click', async () => {
      btn.disabled = true;
      try {
        const r = await fetch(base + 'api/correct', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ person: str(p.person), room: sel.value }) });
        const j = await r.json().catch(() => ({}));
        if (!r.ok) throw new Error(str(j.error) || ('HTTP ' + r.status));
        msg.textContent = j.labelled ? 'Saved. A training label was added.' : 'Saved. (No tracked device, so no training label.)';
        await load();
      } catch (e) { msg.textContent = 'Could not save: ' + e.message; }
      btn.disabled = false;
    });
    det.appendChild(sel); det.appendChild(btn); det.appendChild(msg);
    return det;
  }
  function healthCard(h) {
    const ul = $('health-list');
    ul.replaceChildren();
    const card = $('health');
    card.hidden = !h || !Object.keys(h).length;
    if (card.hidden) return;
    const add = (ok, text) => ul.appendChild(el('li', ok ? 'wh-ok' : 'wh-bad', (ok ? 'OK: ' : 'Check: ') + text));
    add(!!h.map_ok, h.map_ok ? 'House plan readable.' : 'House plan not readable (' + str(h.plan_error) + ').');
    const unk = Array.isArray(h.unknown_rooms) ? h.unknown_rooms : [];
    add(!unk.length, unk.length ? 'Room names the plan does not know: ' + unk.map(u => NICE(u.name) + ' (' + str(u.option) + ')').join(', ') + '. Fix them in the add-on options or add a room_aliases entry.' : 'Every configured room name is on the house plan.');
    const al = Array.isArray(h.aliased) ? h.aliased : [];
    if (al.length) ul.appendChild(el('li', '', 'Mapped to plan rooms: ' + al.map(a => NICE(a.from) + ' \u2192 ' + NICE(a.to)).join(', ') + '.'));
    const nd = Array.isArray(h.people_without_device) ? h.people_without_device : [];
    add(!nd.length, nd.length ? 'No tracked device: ' + nd.map(NICE).join(', ') + '. Their answer comes from motion only.' : 'Everyone has a tracked device.');
    const un = Array.isArray(h.untrained_rooms) ? h.untrained_rooms : [];
    add(!un.length, un.length ? 'Fewer than 3 labelled stretches in: ' + un.map(NICE).join(', ') + '.' : 'Every room has training data.');
    const sb = Array.isArray(h.silent_boards) ? h.silent_boards : [];
    add(!sb.length, sb.length ? 'Boards with no readings for 10 min: ' + sb.map(NICE).join(', ') + '.' : 'All boards are reporting.');
    const ms = h.missed_sensors || {};
    Object.keys(ms).sort().forEach(k => add(false, 'sensor ' + NICE(k) + ' missed ' + ms[k] + (ms[k] === 1 ? ' walk' : ' walks') + ' in 24 h (moved on timing).'));
    const c = h.calibration || {};
    add(!!c.calibrated, c.calibrated ? 'Signal model tested on held-out labels: ' + Math.round((c.accuracy || 0) * 100) + '% right over ' + c.windows + ' windows.' : 'Signal model not calibrated yet (' + (c.windows || 0) + ' tested windows; needs 20 and two rooms). Percentages stay hidden.');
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
    $('notes').textContent = (j.notes || []).join(' ') + (unavailable.length ? ' Unavailable sensors: ' + unavailable.map(r => NICE(r)).join(', ') + '.' : '');
    healthCard(j.config_health);
    const box = $('people');
    box.replaceChildren();
    for (const p of (Array.isArray(j.people) ? j.people : [])) {
      const card = el('ih-card', 'wh-person');
      card.appendChild(el('h2', '', str(p.person).charAt(0).toUpperCase() + str(p.person).slice(1)));
      const conf = CONF.includes(p.confidence) ? p.confidence : 'none';
      const b = badge(p, conf);
      card.appendChild(el('span', 'wh-tag ' + b.cls, b.text));
      if (typeof p.held_24h === 'number' && p.held_24h > 0) card.appendChild(el('span', 'wh-tag wh-held-count', 'Held moves (24 h): ' + p.held_24h));
      card.appendChild(el('p', 'wh-text', str(p.text)));
      if (p.pathway) card.appendChild(el('p', 'ih-metadata', 'Pathway room: people pass through here, so this answer settles back into a normal room if no sensor follows.'));
      card.appendChild(whyPanel(p));
      card.appendChild(trailPanel(p));
      if (p.home === true) card.appendChild(correctionPanel(p, j.rooms));
      const odds = Array.isArray(p.rooms) ? p.rooms : [];
      if (p.moving && typeof p.moving === 'object') card.appendChild(el('p', 'wh-moving', '→ ' + str(p.moving.text)));
      if (odds.length) {
        const det = el('details', 'wh-odds');
        det.appendChild(el('summary', '', p.calibrated ? 'Where might they be? (calibrated on your labels)' : 'Where might they be? (ranking, not calibrated)'));
        for (const o of odds) {
          const pct = Math.round((typeof o.p === 'number' ? o.p : 0) * 100);
          const row = el('div', 'wh-odds-row');
          row.appendChild(el('span', 'wh-odds-name', NICE(o.room) + (o.pathway ? ' (pathway)' : '')));
          const bar = el('span', 'wh-odds-bar'); const fill = el('i'); fill.style.width = Math.max(0, Math.min(100, pct)) + '%'; bar.appendChild(fill);
          row.appendChild(bar);
          row.appendChild(el('span', 'wh-odds-pct', p.calibrated ? pct + '%' : ''));
          det.appendChild(row);
        }
        det.appendChild(el('p', 'ih-metadata', p.calibrated ? 'Share of the belief after motion, signal and presence evidence. The signal part was tested on held-out labels (Training tab).' : 'Bars show the ranking only. Percentages stay hidden until the signal model has enough labels to be tested (Training tab).'));
        card.appendChild(det);
      }
      box.appendChild(card);
    }
    const activity = Array.isArray(j.activity) ? j.activity : [];
    const activityList = $('activity'); activityList.replaceChildren();
    for (const a of activity) {
      const line = el('li');
      line.textContent = NICE(a.room) + (a.active ? ': sensor active' : ': last detected ' + Math.floor(a.age_s / 60) + ' min ago');
      activityList.appendChild(line);
    }
    const presence = Array.isArray(j.presence) ? j.presence : [];
    for (const u of presence) activityList.appendChild(el('li', '', NICE(u.room) + ': in use (' + str(u.what) + '), a reason to stay, not motion'));
    const context = Array.isArray(j.context) ? j.context : [];
    for (const c of context) activityList.appendChild(el('li', '', NICE(c.room) + ': ' + str(c.detail)));
    $('activity-empty').hidden = activity.length + context.length + presence.length > 0;
    const timeline = Array.isArray(j.timeline) ? j.timeline : [];
    const timelineList = $('timeline'); timelineList.replaceChildren();
    for (const e of timeline) {
      const line = el('li'); line.appendChild(el('span', 't', when(e.at)));
      line.appendChild(document.createTextNode(NICE(e.room) + (e.source === 'recovered' ? ' · recovered motion period' : ' · sensor observed active')));
      timelineList.appendChild(line);
    }
    $('timeline-empty').hidden = timeline.length > 0;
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
  const NICE = (s) => { const id = str(s); const r = ((lastData && lastData.rooms) || []).find(x => x && x.id === id); return r && typeof r.name === 'string' && r.name ? r.name : id.replace(/_/g, ' '); };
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
    $('view-train').hidden = which !== 'train';
    $('view-replay').hidden = which !== 'replay';
    $('tab-replay').setAttribute('aria-selected', String(which === 'replay'));
    $('tab-train').setAttribute('aria-selected', String(which === 'train'));
    $('tab-overview').setAttribute('aria-selected', String(which === 'overview'));
    $('tab-plan').setAttribute('aria-selected', String(which === 'plan'));
    if (which === 'plan') renderPlan();
    document.dispatchEvent(new CustomEvent('wh-tab', { detail: which }));
  }
  $('tab-overview').addEventListener('click', () => tab('overview'));
  $('tab-plan').addEventListener('click', () => tab('plan'));
  $('tab-train').addEventListener('click', () => tab('train'));
  $('tab-replay').addEventListener('click', () => tab('replay'));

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
  document.querySelector('ih-tools-menu').addEventListener('ih-action', (e) => { if (e.detail.action === 'check') { loadPlan(); load(); } });
  loadPlan();
  load();
  setInterval(load, 30000);
})();
