/* Octopus free hours page. Reads api/data (relative URL, works under ingress). Every value is written with textContent. */
(() => {
  const base = location.pathname.endsWith('/') ? location.pathname : location.pathname + '/';
  const $ = (id) => document.getElementById(id);
  const num = (v) => (typeof v === 'number' && isFinite(v) ? v : 0);
  const str = (v) => (typeof v === 'string' ? v : '');

  function el(tag, text) {
    const e = document.createElement(tag);
    if (text !== undefined) e.textContent = text;
    return e;
  }
  function when(iso) {
    const t = new Date(str(iso));
    if (isNaN(t)) return '–';
    return t.toLocaleDateString([], { weekday: 'short', day: 'numeric', month: 'short' }) + ' ' + t.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  }
  function row(cells) {
    const tr = document.createElement('tr');
    cells.forEach((c) => tr.appendChild(el('td', c)));
    return tr;
  }

  function render(j) {
    const live = j.mode === 'live';
    const pill = $('service-status');
    const bad = !j.entities_found || j.last_error;
    pill.setAttribute('status', bad ? 'warn' : 'ok');
    pill.textContent = bad ? 'Needs a look' : 'Running';
    $('mode').textContent = live ? 'LIVE mode (it books)' : 'DRY mode (nothing is booked)';
    const last = $('last'), d = j.last;
    last.textContent = d ? 'Last check ' + when(d.time) : 'No check yet';
    last.dataset.state = d ? 'current' : 'unknown';
    let s = d ? 'Tokens: ' + (d.tokens == null ? 'unknown' : d.tokens) + '. ' : '';
    s += j.usage_ok ? 'Scores use real usage (' + num(j.profile_hours) + ' weekday-hours of history).' : 'Scores are flat: no usage history yet.';
    if (j.last_error) s += ' Problem: ' + str(j.last_error);
    $('summary').textContent = s;
    $('decision').textContent = d ? (d.action === 'book' ? (live ? 'Would book now: ' : 'Would book: ') : 'Waiting: ') + str(d.reason) : 'No decision yet.';
    const ul = $('pairs');
    ul.replaceChildren();
    ((d && d.pairs) || []).forEach((p) => ul.appendChild(el('li', str(p.text) + ' · ' + num(p.cost) + ' tokens · about ' + num(p.kwh) + ' kWh')));
    const sb = $('slots-body');
    sb.replaceChildren();
    const slots = (d && Array.isArray(d.slots)) ? d.slots : [];
    slots.forEach((x) => sb.appendChild(row([when(x.start), when(x.end), String(num(x.cost)), String(num(x.kwh))])));
    $('slots-empty').hidden = slots.length > 0;
    const lb = $('log-body');
    lb.replaceChildren();
    const log = Array.isArray(j.log) ? j.log : [];
    log.forEach((x) => lb.appendChild(row([when(x.time), str(x.text)])));
    $('log-empty').hidden = log.length > 0;
  }

  async function load() {
    try {
      const r = await fetch(base + 'api/data', { cache: 'no-store' });
      if (!r.ok) throw new Error('HTTP ' + r.status);
      render(await r.json());
    } catch (e) {
      const pill = $('service-status');
      pill.setAttribute('status', 'error');
      pill.textContent = 'No answer';
    }
  }
  $('refresh').addEventListener('click', load);
  load();
  setInterval(load, 30000);
})();
