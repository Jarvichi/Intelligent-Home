/* Data sources list: one expandable row per topic (what it holds, how to ask, current data). Every value is rendered with textContent. */
(() => {
  const base = location.pathname.endsWith('/') ? location.pathname : location.pathname + '/';
  const box = document.getElementById('sources'), empty = document.getElementById('sources-empty');
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
  const field = (label, value) => { const d = el('div', 'src-field'); d.appendChild(el('b', '', label)); d.appendChild(el('span', '', value)); return d; };

  /* Octopus table above the raw data: free sessions and slots on offer. Values go in with textContent only. */
  function table(pre, d) {
    const old = pre.previousElementSibling; if (old && old.className === 'src-table') old.remove();
    const t = el('table', 'src-table'), hd = el('tr');
    for (const h of ['Start', 'End', 'Kind', 'Tokens', 'Live now']) hd.appendChild(el('th', '', h));
    t.appendChild(hd);
    const add = (r, kind) => { const tr = el('tr'); for (const v of [r.start.replace('T', ' ').slice(0, 16), r.end.slice(11, 16), kind, r.token_cost == null ? '' : String(r.token_cost), r.live_now ? 'yes' : '']) tr.appendChild(el('td', '', v)); t.appendChild(tr); };
    (d.today || []).forEach((r) => add(r, 'free today')); (d.upcoming || []).forEach((r) => add(r, 'free later')); (d.available || []).forEach((r) => add(r, 'on offer'));
    t.appendChild(el('caption', '', 'Token balance: ' + (d.tokens == null ? 'unknown' : d.tokens)));
    pre.parentNode.insertBefore(t, pre);
  }

  async function load(pre, topic, params) {
    pre.textContent = 'Loading…';
    const qs = new URLSearchParams(params || {}).toString();
    try {
      const r = await fetch(base + 'api/preview/' + encodeURIComponent(topic) + (qs ? '?' + qs : ''), { cache: 'no-store' });
      const j = await r.json();
      pre.textContent = JSON.stringify(j, null, 2).slice(0, 8000);
      if (topic === 'octopus' && j.data) table(pre, j.data);
    } catch (e) { pre.textContent = 'Could not load.'; }
  }

  function row(s, port) {
    const wrap = el('div', 'src-row');
    const head = el('button', 'src-head');
    head.type = 'button'; head.setAttribute('aria-expanded', 'false');
    head.appendChild(el('span', 'src-name', s.title));
    head.appendChild(el('span', 'src-topic', s.topic));
    head.appendChild(el('span', 'today-tag', s.ready ? (s.today ? s.today + ' today' : 'ready') : 'not set up'));
    const body = el('div', 'src-body'); body.hidden = true;
    body.appendChild(field('Source', s.source));
    body.appendChild(field('Holds', s.holds));
    body.appendChild(field('Needs', s.option ? 'option: ' + s.option : 'nothing to set up'));
    body.appendChild(field('Used by', s.clients_today.length ? s.clients_today.join(', ') + ' (today)' : 'nobody yet today'));
    if (s.quota) body.appendChild(field('Calls this month', s.quota.used + ' used of ' + s.quota.cap + ' allowed here; plan remaining: ' + (s.quota.remaining_requests === null || s.quota.remaining_requests === undefined ? 'not known yet' : s.quota.remaining_requests)));
    body.appendChild(field('Ask', 'GET http://<host>:' + port + s.example));
    body.appendChild(field('Header', 'Authorization: Bearer <a client token from the add-on options>'));
    if (s.params.length) {
      const ul = el('ul', 'status-bullets');
      for (const p of s.params) ul.appendChild(el('li', '', p.name + ': ' + p.note));
      body.appendChild(el('b', 'src-sub', 'Parameters')); body.appendChild(ul);
    }
    body.appendChild(el('b', 'src-sub', 'Current data'));
    const pre = el('pre', 'src-pre', '');
    if (!s.ready) pre.textContent = 'Not set up: fill in the option above.';
    else if (s.safe) { /* loaded on first open */ }
    else {
      pre.textContent = 'Not loaded: this source is a paid or rate-limited call.';
      const form = el('div', 'src-form');
      const inp = el('input', 'src-input'); inp.placeholder = 'params, e.g. q=value&limit=3'; inp.setAttribute('aria-label', 'Parameters for ' + s.title);
      const btn = el('button', 'ih-button', 'Load'); btn.type = 'button';
      btn.addEventListener('click', () => { const q = Object.fromEntries(new URLSearchParams(inp.value)); if (Object.keys(q).length) load(pre, s.topic, q); else pre.textContent = 'Type the parameters first.'; });
      form.appendChild(inp); form.appendChild(btn); body.appendChild(form);
    }
    body.appendChild(pre);
    let loaded = false;
    head.addEventListener('click', () => {
      const open = head.getAttribute('aria-expanded') !== 'true';
      head.setAttribute('aria-expanded', String(open)); body.hidden = !open;
      if (open && !loaded && s.safe) { loaded = true; load(pre, s.topic, {}); }
    });
    wrap.appendChild(head); wrap.appendChild(body);
    return wrap;
  }

  async function init() {
    try {
      const r = await fetch(base + 'api/sources', { cache: 'no-store' });
      if (!r.ok) throw new Error(String(r.status));
      const j = await r.json();
      box.replaceChildren(...j.sources.map((s) => row(s, j.port)));
      empty.hidden = true;
    } catch (e) { empty.textContent = 'The source list could not be loaded.'; }
  }
  init();
})();
