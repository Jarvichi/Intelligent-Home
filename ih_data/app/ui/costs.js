/* Running costs card: week and month totals and the last 30 days. Every value is rendered with textContent. */
(() => {
  const base = location.pathname.endsWith('/') ? location.pathname : location.pathname + '/';
  const card = document.getElementById('costs-card'), totals = document.getElementById('costs-totals'), table = document.getElementById('costs-table');
  if (!card) return;
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
  const money = (v) => typeof v === 'number' && isFinite(v) ? '£' + v.toFixed(2) : '–';
  function render(j) {
    const d = j && j.ok && j.data && Array.isArray(j.data.days) ? j.data : null;
    if (!d || !d.days.length) { card.hidden = true; return; }
    totals.replaceChildren();
    for (const [name, k] of [['Today', 'today'], ['This week', 'week'], ['This month', 'month']]) {
      const x = d[k];
      if (!x) continue;
      const row = el('div', 'src-field');
      row.appendChild(el('b', '', name));
      row.appendChild(el('span', '', money(x.total) + ' (electricity ' + money(x.electricity) + ', gas ' + money(x.gas) + (x.heating !== undefined ? ', heating ' + money(x.heating) : '') + ')'));
      totals.appendChild(row);
    }
    const t = el('table', 'ih-table');
    const head = el('tr');
    for (const h of ['Day', 'Electricity', 'Gas', 'Heating']) head.appendChild(el('th', '', h));
    t.appendChild(head);
    for (const x of d.days) {
      const r = el('tr');
      r.appendChild(el('td', '', x.day));
      for (const v of [x.electricity, x.gas, x.heating]) r.appendChild(el('td', '', money(v)));
      t.appendChild(r);
    }
    table.replaceChildren(t);
    card.hidden = false;
  }
  async function load() {
    try { const r = await fetch(base + 'api/costs', { cache: 'no-store' }); render(await r.json()); } catch (e) { card.hidden = true; }
  }
  load();
  setInterval(load, 300000);
})();
