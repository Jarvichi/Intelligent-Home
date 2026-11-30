/* Next pickup line: polls api/pickup every 60 s. Rendered with textContent. The time assumes no more usage, so it is "no earlier than". */
(() => {
  const base = location.pathname.endsWith('/') ? location.pathname : location.pathname + '/';
  const line = document.getElementById('pickup-line');
  if (!line) return;
  function text(n) {
    if (!n) return '';
    if (n.now) return 'Next pickup: now';
    if (!n.at) return 'Next pickup: ' + (n.reason || 'unknown');
    const t = new Date(n.at);
    if (isNaN(t)) return '';
    const day = t.toDateString() === new Date().toDateString() ? 'today' : 'on ' + t.toLocaleDateString([], { weekday: 'long' });
    return 'Next pickup: no earlier than ' + day + ' ' + t.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) + ' (' + (n.reason || '') + '; assumes no more usage)';
  }
  async function load() {
    try {
      const r = await fetch(base + 'api/pickup', { cache: 'no-store' });
      const j = r.ok ? await r.json() : null;
      line.textContent = text(j && j.next_pickup);
    } catch (e) { line.textContent = ''; }
    line.hidden = !line.textContent;
  }
  load(); setInterval(load, 60000);
})();
