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
    const log = Array.isArray(j.swap_log) ? j.swap_log : [];
    $('sw-list').replaceChildren(...log.map((t) => el('li', '', t)));
    $('sw-empty').hidden = !!log.length;
  }
  refresh();
  setInterval(() => { if (!document.hidden) refresh(); }, 60000);
})();
