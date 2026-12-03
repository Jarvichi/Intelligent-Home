/* Today day plan page: reads api/dayplan, filters in the browser. Everything is set with textContent (no HTML from data). */
(() => {
  const base = location.pathname.replace(/[^/]*$/, '');
  const $ = (id) => document.getElementById(id);
  const sel = { status: $('f-status'), who: $('f-who'), kind: $('f-kind'), sort: $('f-sort') };
  let data = null;
  function fill(select, values) {
    const keep = select.value;
    while (select.options.length > 1) select.remove(1);
    values.forEach((v) => { const o = document.createElement('option'); o.value = v; o.textContent = v; select.appendChild(o); });
    select.value = values.indexOf(keep) >= 0 ? keep : '';
  }
  function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function render() {
    const box = $('dp-rows'); box.textContent = '';
    if (!data) { $('dp-count').textContent = 'Could not load the plan.'; return; }
    const st = sel.status.value, who = sel.who.value, kind = sel.kind.value, key = sel.sort.value;
    const rows = data.rows.filter((r) =>
      (!st || (st === 'done') === !!r.done) && (!kind || r.kind === kind) &&
      (!who || r.who.split(',').map((w) => w.trim()).indexOf(who) >= 0));
    rows.sort((a, b) => key === 'time' ? 0 : String(a[key]).localeCompare(String(b[key])));
    rows.forEach((r) => {
      const d = el('details', 'dp-row'); d.dataset.done = r.done ? 'true' : 'false';
      const s = el('summary');
      s.appendChild(el('span', 'dp-mark', r.done ? '✓' : '○'));
      s.appendChild(el('span', 'dp-time', r.time || 'any time'));
      s.appendChild(el('span', 'dp-what', r.what));
      const m = el('span', 'dp-meta'); m.appendChild(el('span', 'today-tag', r.who)); m.appendChild(el('span', 'today-tag', r.kind));
      s.appendChild(m); d.appendChild(s);
      d.appendChild(el('div', 'dp-more', 'For ' + r.who + ' · ' + r.kind + ' · ' + (r.done ? 'done today' : 'not yet') + (r.auto ? ' · ' + r.auto : '')));
      box.appendChild(d);
    });
    const done = data.rows.filter((r) => r.done).length;
    $('dp-count').textContent = rows.length + ' of ' + data.count + ' shown · ' + done + ' done';
    $('dp-empty').hidden = rows.length > 0;
    $('dp-foot').textContent = 'Built at ' + data.built;
  }
  async function load() {
    try {
      const r = await fetch(base + 'api/dayplan', { cache: 'no-store' });
      data = r.ok ? await r.json() : null;
    } catch (e) { data = null; }
    if (data) { fill(sel.who, data.who || []); fill(sel.kind, data.kinds || []); }
    render();
  }
  Object.keys(sel).forEach((k) => sel[k].addEventListener('change', render));
  load(); setInterval(load, 60000);
})();
