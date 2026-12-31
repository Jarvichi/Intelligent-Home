/* Map of The Nook: places joined by lines, where each resident is, and the owner's own places and links. Text is set with textContent. */
(() => {
  const base = location.pathname.endsWith('/') ? location.pathname : location.pathname + '/';
  const $ = (id) => document.getElementById(id);
  const map = $('world-map'), loading = $('world-loading'), error = $('world-error'), empty = $('world-empty');
  if (!map) return;
  const SVG = 'http://www.w3.org/2000/svg';
  const BAY = 'Lantern Bay';
  const W = 360, BW = 164, BH = 40, TW = 44, TH = 36, LEFT = 90, MID = 180, RIGHT = 270;
  let data = null, picked = '', seen = null;
  const pictureUrl = (name) => base + 'api/picture/' + name + '.png';
  function img(name, cls, alt) {
    const e = el('img', cls);
    e.loading = 'lazy'; e.decoding = 'async'; e.alt = alt; e.width = 448; e.height = 368; e.src = pictureUrl(name);
    return e;
  }
  function button(text, label, act, off) {
    const b = el('button', 'ih-button', text);
    b.type = 'button';
    if (label) b.setAttribute('aria-label', label);
    if (off) b.disabled = true;
    b.addEventListener('click', act);
    return b;
  }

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
    const near = nodes.filter((n) => n.kind === 'bay');
    far.filter((n) => n.by === 'train' && !(near.length && n.id === BAY)).forEach((n, i) => put(n.id, LEFT, station + 72 + i * 56));
    const abroad = far.filter((n) => n.by !== 'train');
    abroad.forEach((n, i) => put(n.id, i % 2 ? RIGHT : LEFT, station + 140 + Math.floor(i / 2) * 56));
    if (near.length) {
      const top = station + 140 + Math.ceil(abroad.length / 2) * 56;
      heads.push([BAY, top]);
      put(BAY, MID, top + 28);
      near.forEach((n, i) => put(n.id, i % 2 ? RIGHT : LEFT, top + 80 + Math.floor(i / 2) * 46));
    }
    const height = Math.max(...Object.values(at).map((p) => p.y)) + 34;
    return { at, heads, height };
  }

  /* A line between two places. Town places hang off the high street; the owner's links are curves. */
  function path(l, at) {
    let a = at[l.a], b = at[l.b];
    const town = data.town.name, other = l.a === town ? l.b : l.b === town ? l.a : '';
    const kind = other && (data.graph.nodes.find((n) => n.id === other) || {}).kind;
    const near = [l.a, l.b].find((id) => (data.graph.nodes.find((n) => n.id === id) || {}).kind === 'bay');
    if (near && !l.custom && at[BAY]) return `M${MID} ${at[BAY].y} V${at[near].y} H${at[near].x}`;     // off the front at Lantern Bay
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
      if (last && (last + ' ' + w).length > 15) lines.push(w);
      else lines[lines.length - 1] = last ? last + ' ' + w : w;
    }
    const out = lines.slice(0, 2).map((s) => s.length > 16 ? s.slice(0, 15) + '…' : s);
    if (lines.length > 2) out[1] = out[1].slice(0, 14) + '…';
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
    if (links.some((l) => l.a === 'home' && l.b === data.town.name)) svg.appendChild(draw('text', { x: MID + 6, y: (at.home.y + at[data.town.name].y) / 2 + 4, class: 'nook-note' }, 'bus, bike or car'));
    for (const n of data.graph.nodes) {
      const p = at[n.id];
      if (!p) continue;
      const here = data.residents.filter((r) => r.node === n.id);
      const g = draw('g', { class: 'nook-node' + (here.length ? ' nook-here' : '') + (n.custom ? ' nook-custom' : '') + (picked === n.id ? ' nook-picked' : ''),
        tabindex: '0', role: 'button', 'data-node': n.id, 'aria-label': title(n.id) + (here.length ? ', ' + here.map((r) => r.name).join(' and ') + ' here' : '') });
      g.appendChild(draw('rect', { x: p.x - BW / 2, y: p.y - BH / 2, width: BW, height: BH, rx: 8 }));
      const left = p.x - BW / 2 + 2, top = p.y - TH / 2;
      if (n.picture) g.appendChild(draw('image', { x: left, y: top, width: TW, height: TH, preserveAspectRatio: 'xMidYMid slice', class: 'nook-thumb', 'data-src': pictureUrl(n.picture) }));
      else {
        g.appendChild(draw('rect', { x: left, y: top, width: TW, height: TH, rx: 6, class: 'nook-blank' }));
        g.appendChild(draw('text', { x: left + TW / 2, y: p.y + 3, class: 'nook-none' }, 'no pic'));
      }
      const rows = words(title(n.id)), tx = p.x + TW / 2 + 1;
      rows.forEach((row, i) => g.appendChild(draw('text', { x: tx, y: p.y + 4 + (i - (rows.length - 1) / 2) * 13, class: 'nook-name' }, row)));
      here.forEach((r, i) => {
        const x = p.x + BW / 2 - 10 - i * 20, y = p.y - BH / 2;
        g.appendChild(draw('circle', { cx: x, cy: y, r: 9, class: 'nook-who' }));
        g.appendChild(draw('text', { x, y: y + 4, class: 'nook-initial' }, r.name.charAt(0)));
      });
      svg.appendChild(g);
    }
    return svg;
  }

  /* ---------- the owner's changes ---------- */
  async function send(body) {
    const r = await fetch(base + 'api/world', { method: 'POST', headers: { 'Content-Type': 'application/json' }, cache: 'no-store', body: JSON.stringify(body) });
    const j = await r.json();
    if (!r.ok || !j.ok) throw new Error(typeof j.why === 'string' ? j.why : 'error ' + r.status);
    return j;
  }
  function say(text, bad) {
    for (const s of [$('nook-result'), map.querySelector('[data-said]')]) {
      if (!s) continue;
      s.textContent = text;
      s.dataset.state = bad ? 'unavailable' : 'current';
    }
  }
  async function act(body, done) {
    let text = done, bad = false;
    try { await send(body); } catch (e) { text = 'Not done: ' + e.message; bad = true; }
    await load();
    say(text, bad);
  }
  async function remove(body, what) {
    const ok = await window.IHElements.confirm({ heading: 'Remove ' + what + '?', message: 'This cannot be undone.', confirm: 'Remove', destructive: true });
    if (ok) act(body, 'Removed.');
  }

  /* one Save handler per dialog; what it sends is set when the dialog is opened */
  const pending = {};
  function open(kind, heading, save, prepare, body, done) {
    const d = $(`nook-${kind}-dialog`);
    $(`nook-${kind}-error`).textContent = '';
    prepare();
    d.querySelector('.ihc-dialog-title').textContent = heading;
    d.querySelector('[data-save]').textContent = save;
    pending[kind] = { body, done };
    d.show();
  }
  for (const kind of ['place', 'link', 'describe', 'item']) {
    const d = $(`nook-${kind}-dialog`), save = d.querySelector('[data-save]');
    save.addEventListener('click', async () => {
      const why = $(`nook-${kind}-error`);
      save.setAttribute('disabled', '');
      why.textContent = '';
      try { await send(pending[kind].body()); d.close('ok'); const done = pending[kind].done; await load(); say(done); }
      catch (e) { why.textContent = 'Not saved: ' + e.message; }
      save.removeAttribute('disabled');
    });
  }
  function placeDialog(n) {
    open('place', n ? 'Edit place' : 'New place', n ? 'Save' : 'Add place', () => {
      $('nook-name').value = n ? n.id : '';
      $('nook-what').value = n ? n.what : '';
      $('nook-opens').value = n ? n.opens : '09:00';
      $('nook-shuts').value = n ? n.shuts : '18:00';
      $('nook-next-row').hidden = !!n;
      options($('nook-next'), [['none', 'Nothing']]);
      $('nook-next').value = data.town.name;
    }, () => Object.assign({ what: $('nook-what').value, opens: $('nook-opens').value, shuts: $('nook-shuts').value },
      n ? { op: 'edit_place', name: n.id, to: $('nook-name').value } : { op: 'add_place', name: $('nook-name').value, next_to: $('nook-next').value }),
    n ? 'Place saved.' : 'Place added.');
  }
  function describeDialog(n) {
    open('describe', cap(title(n.id)), 'Save', () => { $('nook-describe').value = n.what; },
      () => ({ op: 'describe', name: n.id, what: $('nook-describe').value }), 'Description saved.');
  }
  function linkDialog(l) {
    open('link', l ? 'Change link' : 'New link', l ? 'Save' : 'Add link', () => {
      options($('nook-a'), []);
      options($('nook-b'), []);
      if (l) { $('nook-a').value = l.a; $('nook-b').value = l.b; }
    }, () => l ? { op: 'edit_link', a: l.a, b: l.b, to_a: $('nook-a').value, to_b: $('nook-b').value } : { op: 'add_link', a: $('nook-a').value, b: $('nook-b').value },
    l ? 'Link saved.' : 'Link added.');
  }
  function itemDialog(r) {
    open('item', `Add item for ${r.name}`, 'Add item', () => { $('nook-item').value = $('nook-item-note').value = ''; },
      () => ({ op: 'give', resident: r.key, name: $('nook-item').value, note: $('nook-item-note').value }), `Added for ${r.name}.`);
  }
  let uploadFor = '';
  function upload(name) { uploadFor = name; $('nook-file').value = ''; $('nook-file').click(); }
  $('nook-file').addEventListener('change', () => {
    const file = $('nook-file').files[0];
    if (!file) return;
    if (file.size > 1200000) { say('Not done: the picture is over 1200 kB.', true); return; }
    const reader = new FileReader();
    reader.onload = () => act({ op: 'set_picture', name: uploadFor, png: String(reader.result).split(',')[1] || '' }, 'Picture saved.');
    reader.readAsDataURL(file);
  });

  /* "Build picture" (or "Requested") and the owner's own upload, for a place with no picture */
  function pictureButtons(n) {
    const out = [];
    if (n.may_ask) {
      out.push(n.asked ? button('Requested', `Picture of ${title(n.id)} requested`, () => {}, true)
        : button('Build picture', `Ask Claude to build a picture of ${title(n.id)}`, async (ev) => {
          ev.target.disabled = true;
          act({ op: 'ask_picture', name: n.id }, 'Claude has been asked for the picture.');
        }, !!data.no_inbox));
      out.push(button('Upload PNG', `Upload a picture of ${title(n.id)}`, () => upload(n.id)));
    }
    if (n.imported) {
      out.push(button('Replace picture', `Replace the picture of ${title(n.id)}`, () => upload(n.id)));
      out.push(button('Remove picture', '', () => remove({ op: 'remove_picture', name: n.id }, `the picture of ${title(n.id)}`)));
    }
    return out;
  }
  function row(content, buttons) {
    const r = el('div', 'nook-row'), acts = el('div', 'nook-row-actions');
    acts.append(...buttons);
    r.append(content, acts);
    return r;
  }
  function linkRow(l, from) {
    const name = from ? title(l.a === from ? l.b : l.a) + (l.how ? ` (${l.how})` : '') : `${title(l.a)} – ${title(l.b)}`;
    const what = `the link ${title(l.a)} – ${title(l.b)}`;
    return row(el('span', 'nook-row-text', name), l.custom
      ? [button('Change', 'Change ' + what, () => linkDialog(l)), button('Remove', 'Remove ' + what, () => remove({ op: 'remove_link', a: l.a, b: l.b }, what))]
      : [button('Hide', 'Hide ' + what, () => act({ op: 'hide_link', a: l.a, b: l.b }, 'Hidden. Restore it under "Your places and links".'))]);
  }

  /* ---------- her house, shown instead of the map while Home is picked; read only ---------- */
  function house() {
    const h = data.house, box = el('div', 'nook-house');
    const back = button('Back to the map', '', () => select('home'));
    back.dataset.back = '1';
    const here = h.rooms.find((r) => r.id === h.now);
    box.append(back, el('h3', 'owner-sub', 'Home: the rooms'), el('p', 'ih-metadata', here ? `Clara is in the ${here.name}.` : h.note));
    const RW = 76, PH = 62, at = {};
    for (const r of h.rooms) at[r.id] = { x: 45 + r.col * 90, y: 8 + r.row * 108 };
    const height = Math.max(...h.rooms.map((r) => at[r.id].y)) + PH + 24;
    const svg = draw('svg', { viewBox: `0 0 ${W} ${height}`, class: 'nook-svg', role: 'group', 'aria-label': 'The rooms of the house and the lines between them' });
    for (const [a, b] of h.links) svg.appendChild(draw('path', { d: `M${at[a].x} ${at[a].y + PH / 2} L${at[b].x} ${at[b].y + PH / 2}`, class: 'nook-link' }));
    for (const r of h.rooms) {
      const p = at[r.id], now = r.id === h.now;
      const g = draw('g', { class: 'nook-room' + (now ? ' nook-here' : ''), role: 'img', 'aria-label': r.name + (now ? ', Clara is here' : '') });
      g.appendChild(draw('image', { x: p.x - RW / 2, y: p.y, width: RW, height: PH, preserveAspectRatio: 'xMidYMid slice', href: pictureUrl(r.picture) }));
      g.appendChild(draw('rect', { x: p.x - RW / 2, y: p.y, width: RW, height: PH, class: 'nook-frame' }));
      g.appendChild(draw('rect', { x: p.x - RW / 2, y: p.y + PH + 2, width: RW, height: 15, rx: 4, class: 'nook-plate' }));
      g.appendChild(draw('text', { x: p.x, y: p.y + PH + 13, class: 'nook-name' }, r.name));
      if (now) {
        g.appendChild(draw('circle', { cx: p.x + RW / 2 - 6, cy: p.y + 4, r: 9, class: 'nook-who' }));
        g.appendChild(draw('text', { x: p.x + RW / 2 - 6, y: p.y + 8, class: 'nook-initial' }, 'C'));
      }
      svg.appendChild(g);
    }
    box.appendChild(svg);
    return box;
  }
  const view = () => picked === 'home' && data.house ? house() : watch(picture());

  function about() {
    const n = data.graph.nodes.find((x) => x.id === picked);
    const box = el('div', 'nook-about');
    if (!n) { box.appendChild(el('p', 'ih-metadata', 'Tap a place to see what is there, change it or see its links.')); return box; }
    box.appendChild(el('b', 'nook-cap', title(n.id)));
    if (n.picture) box.appendChild(img(n.picture, 'nook-preview', 'Picture of ' + title(n.id)));
    box.appendChild(el('p', '', n.what + (n.hours ? `. Open ${n.hours}.` : '.')));
    const h = data.holidays.find((x) => x.name === n.id), s = data.hike.stops.find((x) => x.name === n.id);
    if (h && h.ticket_from) box.appendChild(el('p', '', `Ticket from ${h.ticket_from}.`));
    if (h && h.visited) box.appendChild(el('p', '', 'She has been there.'));
    if (s && s.passed) box.appendChild(el('p', '', 'Passed on this walk.'));
    const acts = el('div', 'nook-actions');
    if (n.custom) {
      acts.append(button('Edit place', '', () => placeDialog(n)),
        button('Remove place', '', () => remove({ op: 'remove_place', name: n.id }, n.id)));
    } else acts.append(button('Edit description', '', () => describeDialog(n)));
    acts.append(...pictureButtons(n));
    box.appendChild(acts);
    if (n.may_ask && data.no_inbox) box.appendChild(el('p', 'ih-metadata', data.no_inbox));
    const said = el('p', 'ih-metadata');
    said.setAttribute('role', 'status');
    said.dataset.said = '1';
    box.appendChild(said);
    const near = data.graph.links.filter((l) => l.a === n.id || l.b === n.id);
    box.appendChild(el('p', 'ih-metadata', near.length ? 'Linked to:' : 'Not linked to anywhere yet.'));
    box.append(...near.map((l) => linkRow(l, n.id)));
    return box;
  }

  function without() {
    const rows = data.graph.nodes.filter((n) => n.may_ask).map((n) => row(el('span', 'nook-row-text nook-cap', title(n.id)), pictureButtons(n)));
    if (rows.length && data.no_inbox) rows.unshift(el('p', 'ih-metadata', data.no_inbox));
    if (!rows.length) rows.push(el('p', 'ih-empty-inline', 'Every place has a picture.'));
    $('nook-nopic').replaceChildren(...rows);
  }

  function belongings() {
    const out = data.residents.map((r) => {
      const box = el('section', 'nook-person');
      const head = el('div', 'nook-list-heading');
      head.append(el('h4', '', r.name), r.belongings ? button('+ Add item', `Add an item for ${r.name}`, () => itemDialog(r)) : '');
      box.appendChild(head);
      if (!r.belongings) box.appendChild(el('p', 'ih-metadata', 'Their saved world cannot be read.'));
      else if (!r.belongings.length) box.appendChild(el('p', 'ih-empty-inline', 'Nothing yet.'));
      else box.append(...r.belongings.map((t) => {
        const text = el('div', 'nook-row-text');
        text.append(el('span', 'nook-item-name', t.name), el('small', '', [t.from === 'you' ? 'From you' : t.from === 'parcel' ? 'Came by parcel' : '', t.note].filter(Boolean).join(': ')));
        return row(text, t.from === 'you' ? [button('Remove', `Remove ${t.name} from ${r.name}`, () => remove({ op: 'take', resident: r.key, name: t.name }, t.name))] : []);
      }));
      return box;
    });
    $('nook-belongings').replaceChildren(...out);
  }

  function own() {
    const rows = [];
    for (const n of data.graph.nodes.filter((x) => x.custom)) {
      rows.push(row(el('span', 'nook-row-text', `${n.id}: ${n.what} (${n.hours})`),
        [button('Edit', 'Edit ' + n.id, () => placeDialog(n)), button('Remove', 'Remove ' + n.id, () => remove({ op: 'remove_place', name: n.id }, n.id))]));
    }
    rows.push(...data.graph.links.filter((x) => x.custom).map((l) => linkRow(l)));
    for (const l of data.graph.hidden) {
      const what = `the link ${title(l.a)} – ${title(l.b)}`;
      rows.push(row(el('span', 'nook-row-text', `Hidden: ${title(l.a)} – ${title(l.b)}`), [button('Restore', 'Restore ' + what, () => act({ op: 'restore_link', a: l.a, b: l.b }, 'Restored.'))]));
    }
    if (!rows.length) rows.push(el('p', 'ih-empty-inline', 'Nothing added or hidden yet.'));
    $('nook-own').replaceChildren(...rows);
  }

  function options(select, first) {
    const was = select.value;
    const make = (value, text) => { const o = el('option', '', text); o.value = value; return o; };
    select.replaceChildren(...first.map(([v, t]) => make(v, t)), ...data.graph.nodes.map((n) => make(n.id, cap(title(n.id)))));
    if (was && [...select.options].some((o) => o.value === was)) select.value = was;
  }
  $('nook-add-place').addEventListener('click', () => { if (data) placeDialog(); });
  $('nook-add-link').addEventListener('click', () => { if (data) linkDialog(); });

  /* the small pictures on the map are fetched only when they come near the screen */
  function watch(svg) {
    if (seen) seen.disconnect();
    const show = (e) => e.setAttribute('href', e.getAttribute('data-src'));
    if (!window.IntersectionObserver) { svg.querySelectorAll('image').forEach(show); return svg; }
    seen = new IntersectionObserver((entries) => entries.forEach((x) => {
      if (!x.isIntersecting) return;
      show(x.target.querySelector('image'));
      seen.unobserve(x.target);
    }), { rootMargin: '200px' });
    svg.querySelectorAll('g.nook-node').forEach((g) => { if (g.querySelector('image')) seen.observe(g); });
    return svg;
  }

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
    const node = data.graph.nodes.find((x) => x.id.toLowerCase() === name.toLowerCase());
    if (node && node.picture) n.appendChild(img(node.picture, 'nook-card-picture', ''));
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
    parts.push(area(BAY, j.graph.nodes.filter((n) => n.kind === 'bay').map((n) => card(n.id, n.what, j.residents.some((r) => r.key === 'clara' && r.node === n.id)))));
    parts.push(area('Far away, by train and plane', j.holidays.map((h) => card(h.name, h.ticket_from ? `Ticket from ${h.ticket_from}` : `By ${h.by}, ${h.price} buttons${h.visited ? ', been there' : ''}`, h.here))));
    $('nook-list').replaceChildren(...parts);
  }

  function select(id) {
    picked = picked === id ? '' : id;
    $('nook-picture').replaceChildren(view(), about());
    const again = [...map.querySelectorAll('[data-node]')].find((g) => g.getAttribute('data-node') === id);
    if (again) again.focus({ preventScroll: true });
    else {
      const back = map.querySelector('[data-back]');
      if (back) { back.focus({ preventScroll: true }); back.scrollIntoView({ block: 'start' }); }
    }
  }

  function render(j) {
    data = j;
    $('nook-status').textContent = `Buttons: ${j.buttons}. ${j.job ? `Job: ${j.job}.` : 'No job.'}`;
    $('nook-residents').replaceChildren(...j.residents.map((r) => el('li', '', `${r.name}: ${r.where}`)));
    $('nook-picture').replaceChildren(view(), about());
    without();
    belongings();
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
