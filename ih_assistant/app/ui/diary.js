/* Private diary viewer: read only. Everything is rendered with textContent. */
(() => {
  const base = location.pathname.endsWith('/') ? location.pathname : location.pathname + '/';
  const sel = document.getElementById('diary-persona'), list = document.getElementById('diary-list'), empty = document.getElementById('diary-empty');
  if (!sel) return;
  async function load() {
    list.replaceChildren();
    if (!sel.value) { empty.hidden = false; return; }
    let lines = [];
    try {
      const r = await fetch(base + 'api/diary?persona=' + encodeURIComponent(sel.value), { cache: 'no-store' });
      const j = await r.json();
      lines = r.ok && j.text && j.count ? String(j.text).split('\n') : [];
    } catch (e) { lines = []; }
    for (const t of lines) {
      const row = document.createElement('div');
      row.className = 'owner-row';
      row.textContent = t;
      list.appendChild(row);
    }
    empty.hidden = lines.length > 0;
  }
  async function init() {
    try {
      const r = await fetch(base + 'api/personas', { cache: 'no-store' });
      const j = await r.json();
      for (const p of (r.ok && Array.isArray(j.personas) ? j.personas : [])) {
        const o = document.createElement('option');
        o.value = p.key; o.textContent = p.key;
        sel.appendChild(o);
      }
    } catch (e) { /* the card stays empty */ }
    sel.addEventListener('change', load);
    load();
  }
  init();
})();
