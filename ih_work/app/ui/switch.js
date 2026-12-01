/* Worker master switch: ON/OFF at the top of the page. Rendered with textContent. OFF = the STOP file: nothing starts (pace pickups, handoffs, run-now, runs, sprint). */
(() => {
  const base = location.pathname.endsWith('/') ? location.pathname : location.pathname + '/';
  const state = document.getElementById('switch-state'), btn = document.getElementById('switch-btn'), note = document.getElementById('switch-note');
  if (!state || !btn) return;
  let cur = null;
  function render(sw) {
    cur = sw;
    if (!sw) { state.textContent = 'Worker: unknown'; btn.disabled = true; note.textContent = ''; return; }
    state.textContent = sw.on ? 'Worker: ON' : 'Worker: OFF';
    btn.textContent = sw.on ? 'Turn OFF' : 'Turn ON';
    btn.disabled = !sw.on && sw.by_option && !sw.by_switch;
    note.textContent = sw.on
      ? 'Work starts when the pace gate, handoffs or Work this now allow it. Turn OFF to stop all new work (items already running finish).'
      : (sw.by_option ? 'Held OFF by the "stop" option in the add-on configuration; change it there.' : 'Nothing new starts: no pace pickups, handoffs, Work this now, timed runs or end-of-week sprint.');
  }
  async function load() {
    try { const r = await fetch(base + 'api/switch', { cache: 'no-store' }); const j = r.ok ? await r.json() : null; render(j && j.switch); } catch (e) { render(null); }
  }
  btn.addEventListener('click', async () => {
    if (!cur) return;
    btn.disabled = true;
    try {
      const r = await fetch(base + 'api/switch', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ on: !cur.on }) });
      const j = r.ok ? await r.json() : null; if (j) render(j); else load();
    } catch (e) { load(); }
  });
  load(); setInterval(load, 30000);
})();
