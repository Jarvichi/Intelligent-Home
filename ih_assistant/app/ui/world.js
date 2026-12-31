/* Map of The Nook: places joined by lines, where each resident is, and the owner's own places and links. Text is set with textContent. */
(() => {
  const base = location.pathname.endsWith('/') ? location.pathname : location.pathname + '/';
  const $ = (id) => document.getElementById(id);
  const map = $('world-map'), loading = $('world-loading'), error = $('world-error'), empty = $('world-empty');
  if (!map) return;
  const SVG = 'http://www.w3.org/2000/svg';
  const W = 360, BW = 140, BH = 38, LEFT = 90, MID = 180, RIGHT = 270;
  let data = null, picked = '';

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }
  function draw(tag, attrs, text) {
    const e = document.createElementNS(SVG, tag);
    for (const [k, v] of Object.entries(attrs || {})) e.setAttribute(k, v);
    if (text !== undefined) e.textContent = text;
    return e;
  }
  const title = (id) => id === 'home' ? 'Home' : id;
  const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);

  /* ---------- where everything goes ---------- */
  function layout(nodes) {
    const at = {}, heads = [];
    const put = (id, x, y) => { at[id] = { x, y }; };
    const hike = nodes.filter((n) => n.kind === 'hike'), half = Math.ceil(hike.length / 2);
    heads.push(['Countryside loop', 14]);
    hike.forEach((n, i) => (i < half ? put(n.id, LEFT, 44 + (half - 1 - i) * 52) : put(n.id, RIGHT, 44 + (i - half) * 52)));
    const home = 44 + half * 52 + 8;
    put('home', MID, home);
    const hub = home + 76;
    put(data.town.name, MID, hub);
    const town = nodes.filter((n) => (n.kind === 'shop' && n.id !== 'train station') || n.kind === 'custom');
    town.forEach((n, i) => put(n.id, i % 2 ? RIGHT : LEFT, hub + 52 + Math.floor(i / 2) * 46));
    const station = hub + 52 + Math.ceil(town.length / 2) * 46 + 10;
    put('train station', MID, station);
    heads.push(['Far away', station + 40]);
    const far = nodes.filter((n) => n.kind === 'away' && n.id !== 'airport');
    put('airport', RIGHT, station + 72);
    far.filter((n) => n.what.includes('train')).forEach((n, i) => put(n.id, LEFT, station + 72 + i * 56));
    far.filter((n) => !n.what.includes('train')).forEach((n, i) => put(n.id, i % 2 ? RIGHT : LEFT, station + 140 + Math.floor(i / 2) * 56));
    const height = Math.max(...Object.values(at).map((p) => p.y)) + 34;
    return { at, heads, height };
  }

  /* A line between two places. Town places hang off the high street; the owner's links are curves. */
  function path(l, at) {
    let a = at[l.a], b = at[l.b];
    const town = data.town.name, other = l.a === town ? l.b : l.b === town ? l.a : '';
    const kind = other && (data.graph.nodes.find((n) => n.id === other) || {}).kind;
    if (kind === 'custom') return `M${MID} ${at[other].y} H${at[other].x}`;     // a stub off the high street
    if (!l.custom) {
      if (kind === 'shop') {
        const t = at[town], p = at[other];
        return p.x === MID ? `M${MID} ${t.y} V${p.y}` : `M${MID} ${t.y} V${p.y} H${p.x}`;
      }
      return `M${a.x} ${a.y} L${b.x} ${b.y}`;
    }
    if (a.x === b.x && a.x !== MID) {
      const side = a.x < MID ? -1 : 1, x = a.x + side * BW / 2;
      return `M${x} ${a.y} Q${x + side * 36} ${(a.y + b.y) / 2} ${x} ${b.y}`;
    }
    return `M${a.x} ${a.y} Q${(a.x + b.x) / 2 + 30} ${(a.y + b.y) / 2 - 30} ${b.x} ${b.y}`;
  }

  function words(name) {
    const lines = [''];
    for (const w of name.split(' ')) {
      const last = lines[lines.length - 1];
      if (last && (last + ' ' + w).length > 19) lines.push(w);
      else lines[lines.length - 1] = last ? last + ' ' + w : w;
    }
    const out = lines.slice(0, 2).map((s) => s.length > 20 ? s.slice(0, 19) + '…' : s);
    if (lines.length > 2) out[1] = out[1].slice(0, 18) + '…';
    return out;
  }

  function picture() {
    const { at, heads, height } = layout(data.graph.nodes);
    const svg = draw('svg', { viewBox: `0 0 ${W} ${height}`, class: 'nook-svg', role: 'group', 'aria-label': `Map of ${data.name}: places and the lines between them` });
    for (const [text, y] of heads) svg.appendChild(draw('text', { x: 4, y, class: 'nook-head' }, text));
    const links = data.graph.links.filter((l) => at[l.a] && at[l.b]);
    const lit = (l) => picked && (l.a === picked || l.b === picked);
    for (const l of [...links.filter((x) => !lit(x)), ...links.filter(lit)]) {
      svg.appendChild(draw('path', { d: path(l, at), class: 'nook-link' + (l.custom ? ' nook-own' : '') + (lit(l) ? ' nook-lit' : ''), 'data-link': `${l.a}|${l.b}` }));
    }
    svg.appendChild(draw('text', { x: MID + 6, y: (at.home.y + at[data.town.name].y) / 2 + 4, class: 'nook-note' }, 'bus, bike or car'));
    for (const n of data.graph.nodes) {
      const p = at[n.id];
      if (!p) continue;
      const here = data.residents.filter((r) => r.node === n.id);
      const g = draw('g', { class: 'nook-node' + (here.length ? ' nook-here' : '') + (n.custom ? ' nook-custom' : '') + (picked === n.id ? ' nook-picked' : ''),
        tabindex: '0', role: 'button', 'data-node': n.id, 'aria-label': title(n.id) + (here.length ? ', ' + here.map((r) => r.name).join(' and ') + ' here' : '') });
      g.appendChild(draw('rect', { x: p.x - BW / 2, y: p.y - BH / 2, width: BW, height: BH, rx: 8 }));
      const rows = words(title(n.id));
      rows.forEach((row, i) => g.appendChild(draw('text', { x: p.x, y: p.y + 4 + (i - (rows.length - 1) / 2) * 13, class: 'nook-name' }, row)));
      here.forEach((r, i) => {
        const x = p.x + BW / 2 - 10 - i * 20, y = p.y - BH / 2;
        g.appendChild(draw('circle', { cx: x, cy: y, r: 9, class: 'nook-who' }));
        g.appendChild(draw('text', { x, y: y + 4, class: 'nook-initial' }, r.name.charAt(0)));
      });
      svg.appendChild(g);
    }
    return svg;
  }

  function about() {
    const n = data.graph.nodes.find((x) => x.id === picked);
    const box = el('div', 'nook-about');
    box.setAttribute('role', 'status');
    if (!n) { box.appendChild(el('p', 'ih-metadata', 'Tap a place to see what is there and what it is linked to.')); return box; }
    box.appendChild(el('b', 'nook-cap', title(n.id)));
    box.appendChild(el('p', '', n.what + (n.hours ? `. Open ${n.hours}.` : '.')));
    const h = data.holidays.find((x) => x.name === n.id), s = data.hike.stops.find((x) => x.name === n.id);
    if (h && h.ticket_from) box.appendChild(el('p', '', `Ticket from ${h.ticket_from}.`));
    if (h && h.visited) box.appendChild(el('p', '', 'She has been there.'));
    if (s && s.passed) box.appendChild(el('p', '', 'Passed on this walk.'));
    const near = data.graph.links.filter((l) => l.a === n.id || l.b === n.id).map((l) => title(l.a === n.id ? l.b : l.a) + (l.how ? ` (${l.how})` : ''));
    box.appendChild(el('p', 'ih-metadata', near.length ? 'Linked to: ' + near.join(', ') : 'Not linked to anywhere yet.'));
    return box;
  }

  /* ---------- the owner's own places and links ---------- */
  async function send(body) {
    const r = await fetch(base + 'api/world', { method: 'POST', headers: { 'Content-Type': 'application/json' }, cache: 'no-store', body: JSON.stringify(body) });
    const j = await r.json();
    if (!r.ok || !j.ok) throw new Error(typeof j.why === 'string' ? j.why : 'error ' + r.status);
  }
  function say(text, bad) {
    const s = $('nook-result');
    s.textContent = text;
    s.dataset.state = bad ? 'unavailable' : 'current';
  }

  async function remove(body, what) {
    const ok = await window.IHElements.confirm({ heading: 'Remove ' + what + '?', message: 'This cannot be undone.', confirm: 'Remove', destructive: true });
    if (!ok) return;
    try { await send(body); say('Removed.'); } catch (e) { say('Not removed: ' + e.message, true); }
    load();
  }

  function own() {
    const rows = [];
    const row = (text, body, what) => {
      const r = el('div', 'nook-row');
      const b = el('button', 'ih-button', 'Remove');
      b.type = 'button';
      b.setAttribute('aria-label', 'Remove ' + what);
      b.addEventListener('click', () => remove(body, what));
      r.append(el('span', 'nook-cap', text), b);
      rows.push(r);
    };
    for (const n of data.graph.nodes.filter((x) => x.custom)) row(`${n.id}: ${n.what} (${n.hours})`, { op: 'remove_place', name: n.id }, n.id);
    for (const l of data.graph.links.filter((x) => x.custom)) row(`${title(l.a)} – ${title(l.b)}`, { op: 'remove_link', a: l.a, b: l.b }, `the link ${title(l.a)} – ${title(l.b)}`);
    if (!rows.length) rows.push(el('p', 'ih-empty-inline', 'Nothing added yet.'));
    $('nook-own').replaceChildren(...rows);
  }

  function options(select, first) {
    const was = select.value;
    const make = (value, text) => { const o = el('option', '', text); o.value = value; return o; };
    select.replaceChildren(...first.map(([v, t]) => make(v, t)), ...data.graph.nodes.map((n) => make(n.id, cap(title(n.id)))));
    if (was && [...select.options].some((o) => o.value === was)) select.value = was;
  }

  function form(dialogId, buttonId, errorId, body, done, prepare) {
    const d = $(dialogId), why = $(errorId), save = d.querySelector('[data-save]');
    $(buttonId).addEventListener('click', () => { if (!data) return; why.textContent = ''; prepare(); d.show(); });
    save.addEventListener('click', async () => {
      save.setAttribute('disabled', '');
      why.textContent = '';
      try { await send(body()); d.close('ok'); say(done); load(); }
      catch (e) { why.textContent = 'Not saved: ' + e.message; }
      save.removeAttribute('disabled');
    });
  }

  form('nook-place-dialog', 'nook-add-place', 'nook-place-error', () => ({ op: 'add_place', name: $('nook-name').value, what: $('nook-what').value,
    opens: $('nook-opens').value, shuts: $('nook-shuts').value, next_to: $('nook-next').value }), 'Place added.', () => {
    $('nook-name').value = $('nook-what').value = '';
    $('nook-opens').value = '09:00';
    $('nook-shuts').value = '18:00';
    options($('nook-next'), [['none', 'Nothing']]);
    $('nook-next').value = data.town.name;
  });
  form('nook-link-dialog', 'nook-add-link', 'nook-link-error', () => ({ op: 'add_link', a: $('nook-a').value, b: $('nook-b').value }), 'Link added.', () => {
    options($('nook-a'), []);
    options($('nook-b'), []);
  });

  /* ---------- the list, everything in words ---------- */
  function area(heading, nodes) {
    const s = el('section', 'world-area');
    s.appendChild(el('h3', '', heading));
    const list = el('ul', 'world-grid');
    list.append(...nodes);
    s.appendChild(list);
    return s;
  }
  function card(name, note, here, passed) {
    const n = el('li', 'world-node' + (here ? ' world-here' : passed ? ' world-passed' : ''));
    n.appendChild(el('b', '', name));
    if (note) n.appendChild(el('span', '', note));
    if (here) n.appendChild(el('span', 'world-marker', 'Clara is here'));
    return n;
  }
  function list() {
    const j = data;
    const parts = [area('Home', [card('Home', '', j.here === 'home')])];
    if (j.journey) parts.push(area('On the road', [card(`To ${j.journey.to}`, `By ${j.journey.by}, arrives ${j.journey.arrives}`, true)]));
    const mine = j.graph.nodes.filter((n) => n.custom).map((n) => card(n.id, n.what, j.residents.some((r) => r.key === 'clara' && r.node === n.id)));
    parts.push(area(j.town.name, [...j.town.places.map((p) => card(p.name, p.what, p.here)), ...mine]));
    parts.push(area(`Countryside loop, ${j.hike.miles} miles`, j.hike.stops.map((s) => card(s.name, '', s.here, s.passed))));
    parts.push(area('Far away, by train and plane', j.holidays.map((h) => card(h.name, h.ticket_from ? `Ticket from ${h.ticket_from}` : `By ${h.by}, ${h.price} buttons${h.visited ? ', been there' : ''}`, h.here))));
    $('nook-list').replaceChildren(...parts);
  }

  function select(id) {
    picked = picked === id ? '' : id;
    $('nook-picture').replaceChildren(picture(), about());
    const again = [...map.querySelectorAll('[data-node]')].find((g) => g.getAttribute('data-node') === id);
    if (again) again.focus({ preventScroll: true });
  }

  function render(j) {
    data = j;
    $('nook-status').textContent = `Buttons: ${j.buttons}. ${j.job ? `Job: ${j.job}.` : 'No job.'}`;
    $('nook-residents').replaceChildren(...j.residents.map((r) => el('li', '', `${r.name}: ${r.where}`)));
    $('nook-picture').replaceChildren(picture(), about());
    own();
    list();
    map.hidden = false;
  }

  async function load() {
    loading.hidden = false;
    error.hidden = empty.hidden = true;
    try {
      const r = await fetch(base + 'api/world', { cache: 'no-store' });
      const j = await r.json();
      if (!r.ok || !j.ok) throw new Error('world');
      if (j.on) render(j);
      else { empty.hidden = false; map.hidden = true; }
    } catch (e) {
      error.hidden = false;
      map.hidden = true;
    }
    loading.hidden = true;
  }

  map.addEventListener('click', (ev) => { const g = ev.target.closest('[data-node]'); if (g) select(g.getAttribute('data-node')); });
  map.addEventListener('keydown', (ev) => {
    const g = ev.target.closest('[data-node]');
    if (g && (ev.key === 'Enter' || ev.key === ' ')) { ev.preventDefault(); select(g.getAttribute('data-node')); }
  });
  $('nook-list-toggle').addEventListener('click', () => {
    const open = $('nook-list-toggle').getAttribute('aria-expanded') !== 'true';
    $('nook-list-toggle').setAttribute('aria-expanded', String(open));
    $('nook-list').hidden = !open;
  });
  error.addEventListener('retry', load);
  document.addEventListener('click', (ev) => { if (ev.target.closest('[data-action="check"]')) load(); });
  load();
})();
