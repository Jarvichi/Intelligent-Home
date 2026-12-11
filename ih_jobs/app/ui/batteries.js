/* Batteries page. Reads api/battery (same origin, relative). Every value is rendered with textContent. */
(() => {
  'use strict';
  const base = location.pathname.endsWith('/') ? location.pathname : location.pathname.replace(/[^/]*$/, '');
  const $ = (id) => document.getElementById(id);
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined && text !== null) n.textContent = String(text); return n; };
  let rows = [], loaded = false;
  const uniq = (key) => Array.from(new Set(rows.map((r) => r[key]).filter(Boolean))).sort();
  const filter = window.IHUI.ihFilter($('filter-host'), {
    search: 'Search batteries',
    fields: [{ key: 'area', label: 'Area', options: [] }, { key: 'kind', label: 'Kind', options: [] }],
    onChange: () => render()
  });
  function fillSelect(key, idx) {
    const sel = filter.panel.querySelectorAll('select')[idx], cur = sel.value;
    sel.replaceChildren();
    const all = el('option', '', 'All'); all.value = ''; sel.append(all);
    for (const v of uniq(key)) { const o = el('option', '', v); o.value = v; sel.append(o); }
    sel.value = uniq(key).indexOf(cur) >= 0 ? cur : '';
  }
  function render() {
    const fv = filter.values(), q = (fv.search || '').trim().toLowerCase();
    const shown = rows.filter((r) => (!fv.area || r.area === fv.area) && (!fv.kind || r.kind === fv.kind) &&
      (!q || [r.name, r.area, r.kind, r.type].join(' ').toLowerCase().indexOf(q) >= 0));
    const tb = $('bt-body'); tb.replaceChildren();
    for (const r of shown) {
      const tr = el('tr', r.due ? 'bt-due' : '');
      tr.append(el('td', '', r.name), el('td', '', r.area || '-'), el('td', '', r.kind || '-'), el('td', '', r.type || '-'),
        el('td', '', r.pct === null ? '-' : Math.round(r.pct) + '%'),
        el('td', '', (r.change || '-') + (r.due ? ' (due soon)' : '')), el('td', '', r.empty || '-'));
      tb.append(tr);
    }
    $('bt-table').hidden = !shown.length;
    filter.setCount(shown.length + ' of ' + rows.length);
    $('bt-state').hidden = !!shown.length;
    if (!shown.length && loaded) $('bt-state').textContent = rows.length ? 'No batteries match. Choose Clear.' : 'No battery forecast is published yet.';
  }
  const FLAG = { BUY: 'error', Low: 'warn', OK: 'ok', Spare: '', Check: '' };
  const open = new Set();
  function renderAudit(audit) {
    const tb = $('au-body'); tb.replaceChildren();
    for (const a of audit) {
      const tr = el('tr', 'bt-click' + (a.status === 'BUY' ? ' bt-due' : ''));
      tr.tabIndex = 0; tr.setAttribute('aria-expanded', open.has(a.type) ? 'true' : 'false');
      const flag = el('td'); const f = el('span', 'bt-flag bt-' + (FLAG[a.status] || 'muted'), a.status || '-'); flag.append(f);
      tr.append(el('td', '', a.type), el('td', '', a.devices), el('td', '', a.cells), el('td', '', a.stock), el('td', '', a.soon), flag, el('td', '', a.buy || '-'));
      const toggle = () => { if (open.has(a.type)) open.delete(a.type); else open.add(a.type); renderAudit(audit); };
      tr.addEventListener('click', toggle);
      tr.addEventListener('keydown', (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); toggle(); } });
      tb.append(tr);
      if (open.has(a.type)) {
        const d = el('tr', 'bt-detail'), td = el('td'); td.colSpan = 7;
        td.append(el('div', '', 'Devices: ' + (a.list || '-')), el('div', '', 'Needed within 30 days: ' + (a.soon_list || '-')));
        d.append(td); tb.append(d);
      }
    }
    $('au-table').hidden = !audit.length;
    $('au-state').hidden = !!audit.length; if (!audit.length) $('au-state').textContent = 'No battery audit is published yet.';
  }
  function renderStock(audit) {
    const g = $('st-grid'); g.replaceChildren();
    for (const a of audit) {
      const box = el('div', 'bt-step'), num = el('strong', '', a.stock);
      const mk = (label, delta) => { const b = el('button', 'bt-btn', label); b.type = 'button'; b.setAttribute('aria-label', (delta > 0 ? 'Add one ' : 'Remove one ') + a.type); b.addEventListener('click', () => step(a, delta, num, box)); return b; };
      box.append(el('span', '', a.type), mk('-', -1), num, mk('+', 1)); g.append(box);
    }
  }
  async function step(a, delta, num, box) {
    const btns = box.querySelectorAll('button'); btns.forEach((b) => { b.disabled = true; });
    const msg = $('st-msg'); msg.textContent = '';
    try {
      const r = await fetch(base + 'api/battery/stock', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ type: a.type.toLowerCase(), delta }) });
      const j = await r.json();
      if (!r.ok || !j.ok) throw new Error(j.error || 'failed');
      a.stock = j.stock; num.textContent = j.stock;
    } catch (e) { msg.textContent = 'Could not change ' + a.type + ' stock.'; }
    btns.forEach((b) => { b.disabled = false; });
  }
  async function refresh() {
    let j = null;
    try { const r = await fetch(base + 'api/battery', { cache: 'no-store' }); if (r.ok) j = await r.json(); } catch (e) { j = null; }
    const pill = $('mode');
    if (!j || !j.available) { pill.setAttribute('status', 'error'); pill.textContent = 'Unavailable'; if (!loaded) $('bt-state').textContent = 'Battery data could not be read.'; return; }
    loaded = true;
    pill.setAttribute('status', j.mode === 'live' ? 'ok' : 'warn');
    pill.textContent = j.mode === 'live' ? 'Plugin live' : j.mode === 'dry' ? 'Plugin in test mode' : 'Plugin state unknown';
    $('lede').textContent = j.mode === 'live' ? 'Which house batteries need changing, soonest first.' : 'Which house batteries need changing, soonest first. In test mode the plugin does not publish or send alerts.';
    rows = Array.isArray(j.forecast) ? j.forecast : [];
    fillSelect('area', 0); fillSelect('kind', 1);
    render();
    const audit = Array.isArray(j.audit) ? j.audit : [];
    renderAudit(audit);
    if (!document.activeElement || !document.activeElement.classList.contains('bt-btn')) renderStock(audit);
    const log = Array.isArray(j.swap_log) ? j.swap_log : [];
    $('sw-list').replaceChildren(...log.map((t) => el('li', '', t)));
    $('sw-empty').hidden = !!log.length;
  }
  refresh();
  setInterval(() => { if (!document.hidden) refresh(); }, 60000);
})();
