/* Read-only map of The Nook (task 922), built from the game's own lists. Every value is rendered with textContent. */
(() => {
  const base = location.pathname.endsWith('/') ? location.pathname : location.pathname + '/';
  const $ = (id) => document.getElementById(id);
  const map = $('world-map'), loading = $('world-loading'), error = $('world-error'), empty = $('world-empty');
  if (!map) return;

  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }

  function node(name, note, here, passed) {
    const n = el('li', 'world-node' + (here ? ' world-here' : passed ? ' world-passed' : ''));
    n.appendChild(el('b', '', name));
    if (note) n.appendChild(el('span', '', note));
    if (here) n.appendChild(el('span', 'world-marker', 'Clara is here'));
    return n;
  }

  function area(title, nodes) {
    const s = el('section', 'world-area');
    s.appendChild(el('h3', '', title));
    const list = el('ul', 'world-grid');
    list.append(...nodes);
    s.appendChild(list);
    return s;
  }

  function render(j) {
    const holidays = j.holidays.map((h) => node(h.name, h.ticket_from ? `Ticket from ${h.ticket_from}` : `By ${h.by}, ${h.price} buttons${h.visited ? ', been there' : ''}`, h.here));
    const parts = [el('p', 'world-status', `Clara is ${j.where}. Buttons: ${j.buttons}. ${j.job ? `Job: ${j.job}.` : 'No job.'}`), area('Home', [node('Home', '', j.here === 'home')])];
    if (j.journey) parts.push(area('On the road', [node(`To ${j.journey.to}`, `By ${j.journey.by}, arrives ${j.journey.arrives}`, true)]));
    parts.push(area(j.town.name, j.town.places.map((p) => node(p.name, p.what, p.here))));
    if (j.here === 'town' && !j.town.places.some((p) => p.here)) parts[parts.length - 1].querySelector('h3').appendChild(el('span', 'world-marker', 'Clara is here'));
    parts.push(area(`Countryside loop, ${j.hike.miles} miles`, j.hike.stops.map((s) => node(s.name, '', s.here, s.passed))));
    parts.push(area('Far away, by train and plane', holidays));
    map.replaceChildren(...parts);
    map.hidden = false;
  }

  async function load() {
    loading.hidden = false;
    error.hidden = empty.hidden = map.hidden = true;
    try {
      const r = await fetch(base + 'api/world', { cache: 'no-store' });
      const j = await r.json();
      if (!r.ok || !j.ok) throw new Error('world');
      if (j.on) render(j);
      else empty.hidden = false;
    } catch (e) {
      error.hidden = false;
    }
    loading.hidden = true;
  }

  error.addEventListener('retry', load);
  document.addEventListener('click', (ev) => { if (ev.target.closest('[data-action="check"]')) load(); });
  load();
})();
