/* "Message a person" box. Everything is rendered with textContent. The message text is never stored here; only time, length and parts are listed. */
(() => {
  const base = location.pathname.endsWith('/') ? location.pathname : location.pathname + '/';
  const $ = (id) => document.getElementById(id);
  const sel = $('owner-persona'), txt = $('owner-text'), send = $('owner-send'), res = $('owner-result');
  const live = {};

  function say(text, bad) {
    res.textContent = text;
    res.hidden = !text;
    res.dataset.state = bad ? 'unavailable' : 'current';
  }

  function modeLine() {
    const m = $('owner-mode');
    if (!sel.value) { m.textContent = ''; return; }
    m.textContent = live[sel.value]
      ? 'Live: the message is handed over and the assistant answers.'
      : 'Test mode: nothing is handed over. The attempt is only logged.';
  }

  function when(ts) {
    const t = new Date(ts);
    return isNaN(t) ? '' : t.toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
  }

  async function loadList() {
    const list = $('owner-list');
    list.replaceChildren();
    if (!sel.value) { $('owner-empty').hidden = false; return; }
    try {
      const r = await fetch(base + 'api/owner_messages?persona=' + encodeURIComponent(sel.value), { cache: 'no-store' });
      const j = await r.json();
      const rows = r.ok && Array.isArray(j.messages) ? j.messages : [];
      for (const m of rows) {
        const row = document.createElement('div');
        row.className = 'owner-row';
        const a = document.createElement('span');
        a.textContent = when(m.ts);
        const b = document.createElement('span');
        const parts = Number(m.parts) || 1;
        b.textContent = (Number(m.chars) || 0) + ' characters, ' + parts + (parts === 1 ? ' part' : ' parts') + (m.mode === 'dry' ? ', test mode' : m.ok === false ? ', failed' : '');
        row.append(a, b);
        list.appendChild(row);
      }
      $('owner-empty').hidden = rows.length > 0;
    } catch (e) {
      $('owner-empty').hidden = false;
    }
  }

  async function loadPersonas() {
    try {
      const r = await fetch(base + 'api/personas', { cache: 'no-store' });
      const j = await r.json();
      const ps = r.ok && Array.isArray(j.personas) ? j.personas : [];
      sel.replaceChildren();
      for (const p of ps) {
        live[p.key] = !!p.live;
        const o = document.createElement('option');
        o.value = p.key;
        o.textContent = p.key;
        sel.appendChild(o);
      }
      if (!ps.length) say('Could not load the people list.', true);
    } catch (e) {
      say('Could not load the people list.', true);
    }
    modeLine();
    loadList();
  }

  txt.addEventListener('input', () => { $('owner-count').textContent = txt.value.length + ' / 4000'; });
  sel.addEventListener('change', () => { modeLine(); loadList(); say('', false); });

  send.addEventListener('click', async () => {
    const text = txt.value.trim();
    if (!sel.value || !text) { say('Write a message first.', true); return; }
    send.disabled = true;
    say('Sending…', false);
    try {
      const r = await fetch(base + 'api/owner_message', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, cache: 'no-store',
        body: JSON.stringify({ persona: sel.value, text }),
      });
      const j = await r.json();
      if (!r.ok || !j.ok) {
        say('Not sent: ' + (typeof j.why === 'string' ? j.why : 'error ' + r.status), true);
      } else {
        const n = Number(j.parts) || 1;
        const pt = 'in ' + n + (n === 1 ? ' part' : ' parts');
        if (j.dry) say('Test mode: not handed over (' + pt + ', only logged).', false);
        else { say('Sent ' + pt + '.', false); txt.value = ''; $('owner-count').textContent = '0 / 4000'; }
      }
    } catch (e) {
      say('Not sent: the page could not reach the add-on.', true);
    } finally {
      send.disabled = false;
      loadList();
    }
  });

  loadPersonas();
})();
