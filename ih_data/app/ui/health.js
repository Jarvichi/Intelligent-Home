/* Topic health card: one row per topic (status, last good answer, age, last problem). Every value is rendered with textContent. */
(() => {
  const base = location.pathname.endsWith('/') ? location.pathname : location.pathname + '/';
  const box = document.getElementById('health-rows'), sub = document.getElementById('health-sub');
  if (!box) return;
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
  const age = (s) => s === null || s === undefined ? '-' : s < 90 ? s + ' s' : s < 5400 ? Math.round(s / 60) + ' min' : (s / 3600).toFixed(1) + ' h';
  const when = (t) => t ? new Date(t * 1000).toLocaleString() : 'never';
  async function init() {
    try {
      const r = await fetch(base + 'api/health', { cache: 'no-store' });
      if (!r.ok) throw new Error(String(r.status));
      const j = await r.json();
      sub.textContent = (j.stale.length ? 'Stale: ' + j.stale.join(', ') + '. ' : 'Nothing is stale. ') + 'Stale alerts are ' + (j.alerts_on ? 'on.' : 'off.');
      box.replaceChildren(...j.topics.map((x) => {
        const row = el('div', 'src-row'), head = el('div', 'src-head');
        head.appendChild(el('span', 'src-name', x.topic));
        head.appendChild(el('span', 'today-tag', x.status));
        head.appendChild(el('span', 'src-topic', 'last good ' + when(x.last_good) + ' (' + age(x.age_s) + ' ago, limit ' + age(x.limit_s) + ')'));
        row.appendChild(head);
        if (x.last_error) row.appendChild(el('div', 'ih-metadata', 'Last problem: ' + x.last_error_kind + ' at ' + when(x.last_error) + '; ' + x.errors_total + ' in total.'));
        return row;
      }));
    } catch (e) { sub.textContent = 'Health could not be loaded.'; }
  }
  init();
})();
