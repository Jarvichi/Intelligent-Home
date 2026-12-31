/* "Send Clara a parcel". Everything is rendered with textContent. */
(() => {
  const base = location.pathname.endsWith('/') ? location.pathname : location.pathname + '/';
  const $ = (id) => document.getElementById(id);
  const send = $('parcel-send'), res = $('parcel-result');
  const say = (text, bad) => { res.textContent = text; res.dataset.state = bad ? 'unavailable' : 'current'; };

  function line(cls, text) {
    const e = document.createElement('div');
    e.className = cls;
    e.textContent = text;
    return e;
  }

  const when = (s) => new Date(s * 1000).toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

  async function load() {
    try {
      const r = await fetch(base + 'api/parcels', { cache: 'no-store' });
      const j = await r.json();
      if (!r.ok || !Array.isArray(j.parcels)) throw new Error(j.why || 'error');
      const list = $('parcel-list');
      list.replaceChildren();
      for (const p of j.parcels) {
        const row = line('parcel-row', '');
        row.append(line('', p.name), line('ih-metadata', p.status === 'delivered' ? 'Delivered ' + when(p.arrived) : 'On its way, due ' + when(p.due)));
        list.appendChild(row);
      }
      $('parcel-empty').hidden = j.parcels.length > 0;
    } catch (e) {
      say('Could not read the parcels.', true);
    }
  }

  send.addEventListener('click', async () => {
    const name = $('parcel-name').value.trim();
    if (!name) { say('Say what it is first.', true); return; }
    send.disabled = true;
    say('Sending…', false);
    try {
      const r = await fetch(base + 'api/parcel', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, cache: 'no-store',
        body: JSON.stringify({ name, note: $('parcel-note').value, does: $('parcel-does').value, when: $('parcel-when').value }),
      });
      const j = await r.json();
      if (!r.ok || !j.ok) say('Not sent: ' + (typeof j.why === 'string' ? j.why : 'error ' + r.status), true);
      else {
        say('Sent.', false);
        for (const id of ['parcel-name', 'parcel-note', 'parcel-does']) $(id).value = '';
      }
    } catch (e) {
      say('Not sent: the page could not reach the add-on.', true);
    } finally {
      send.disabled = false;
      load();
    }
  });

  load();
})();
