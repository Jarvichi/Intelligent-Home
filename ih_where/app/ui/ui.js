/* Where page. Read-only. Every value is rendered with textContent; relative URLs only. */
(() => {
  const base = location.pathname.endsWith('/') ? location.pathname : location.pathname + '/';
  const $ = (id) => document.getElementById(id);
  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }
  function when(sec) {
    const t = new Date(sec * 1000);
    return isNaN(t) ? 'unknown time' : t.toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
  }
  function stat(label, value) {
    const d = el('div', 'wh-stat');
    d.appendChild(el('b', '', value));
    d.appendChild(el('span', '', label));
    return d;
  }
  function str(v) { return typeof v === 'string' ? v : ''; }
  const CONF = ['certain', 'likely', 'weak', 'none'];

  function evidenceLine(e) {
    const kind = str(e.kind);
    const room = str(e.room).replace(/_/g, ' ');
    if (kind === 'home_switch') return 'Home switch says ' + str(e.detail) + '.';
    if (kind === 'motion') return 'Motion in the ' + room + ' ' + (typeof e.age_s === 'number' ? Math.round(e.age_s / 60) + ' min ago' : '') + ' (someone, not who).';
    if (kind === 'wifi') return 'Phone is on the Wi-Fi node in the ' + room + '.';
    return str(e.detail);
  }

  function render(j) {
    const pill = $('pill');
    pill.setAttribute('status', j.ran ? 'ok' : 'unknown');
    pill.textContent = j.ran ? 'Running' : 'Waiting';
    $('empty').hidden = !!j.ran;
    $('error').hidden = true;
    $('summary').replaceChildren(
      stat('Last run', j.ran && typeof j.at === 'number' ? when(j.at) : 'Not yet'),
      stat('Motion window', (typeof j.window_min === 'number' ? j.window_min : '–') + ' min'),
      stat('Wi-Fi node', j.wifi_available ? 'Available' : 'Not available'),
      stat('Version', str(j.version) || '–'));
    $('notes').textContent = (j.notes || []).join(' ');
    const box = $('people');
    box.replaceChildren();
    for (const p of (Array.isArray(j.people) ? j.people : [])) {
      const card = el('ih-card', 'wh-person');
      card.appendChild(el('h2', '', str(p.person).charAt(0).toUpperCase() + str(p.person).slice(1)));
      const conf = CONF.includes(p.confidence) ? p.confidence : 'none';
      card.appendChild(el('span', 'wh-tag ' + conf, 'Confidence: ' + conf));
      card.appendChild(el('p', 'wh-text', str(p.text)));
      const ul = el('ul', 'wh-list');
      for (const e of (Array.isArray(p.evidence) ? p.evidence : [])) ul.appendChild(el('li', '', evidenceLine(e)));
      card.appendChild(ul);
      box.appendChild(card);
    }
    const rec = Array.isArray(j.recent) ? j.recent : [];
    const ul = $('recent');
    ul.replaceChildren();
    for (const r of rec) {
      const li = el('li');
      li.appendChild(el('span', 't', typeof r.at === 'number' ? when(r.at) : ''));
      li.appendChild(document.createTextNode(str(r.text)));
      ul.appendChild(li);
    }
    $('recent-empty').hidden = rec.length > 0;
  }

  async function load() {
    try {
      const r = await fetch(base + 'api/where', { cache: 'no-store' });
      if (!r.ok) throw new Error('where ' + r.status);
      render(await r.json());
    } catch (e) {
      $('error').hidden = false;
      $('pill').setAttribute('status', 'error');
      $('pill').textContent = 'Unavailable';
    }
  }
  if (window.IHNav) IHNav.setTitle('Where');
  load();
  setInterval(load, 30000);
})();
