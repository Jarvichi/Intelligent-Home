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

  const LIMITS = { 'parcel-book': 1000000, 'parcel-picture': 3000000 };

  function readFile(file) {
    return new Promise((done, fail) => {
      const reader = new FileReader();
      reader.onload = () => done({ name: file.name, data: String(reader.result).split(',')[1] || '' });
      reader.onerror = fail;
      reader.readAsDataURL(file);
    });
  }

  async function post(body) {
    const r = await fetch(base + 'api/parcel', { method: 'POST', headers: { 'Content-Type': 'application/json' }, cache: 'no-store', body: JSON.stringify(body) });
    const j = await r.json();
    if (!r.ok || !j.ok) throw new Error(typeof j.why === 'string' ? j.why : 'error ' + r.status);
  }

  async function act(body, done) {
    say('Working…', false);
    try {
      await post(body);
      say(done, false);
    } catch (e) {
      say('Not done: ' + e.message, true);
    }
    load();
  }

  function button(label, onClick) {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'ih-button';
    b.textContent = label;
    b.addEventListener('click', onClick);
    return b;
  }

  function bookRow(b) {
    const row = line('parcel-book-row', '');
    const day = b.part ? ', day ' + b.part + ' of about ' + b.of + ' (' + b.percent + '%)' : ', about ' + b.of + ' days';
    row.append(line('', 'Book: ' + b.title), line('ih-metadata', b.status + day));
    const actions = line('parcel-book-actions', '');
    if (b.status !== 'finished') {
      const stopped = b.status === 'stopped';
      actions.append(button(stopped ? 'Read again' : 'Stop reading', () => act({ book: b.id, action: stopped ? 'resume' : 'stop' }, stopped ? 'Back on.' : 'Stopped.')));
    }
    actions.append(button('Remove book', () => { if (confirm('Remove "' + b.title + '"?')) act({ book: b.id, action: 'remove' }, 'Removed.'); }));
    row.append(actions);
    return row;
  }

  function addBook(p) {
    const label = document.createElement('label');
    label.className = 'parcel-add';
    const pick = document.createElement('input');
    pick.type = 'file';
    pick.accept = '.txt,.md,text/plain,text/markdown';
    pick.className = 'owner-field';
    pick.addEventListener('change', async () => {
      const file = pick.files[0];
      if (!file) return;
      if (file.size > LIMITS['parcel-book']) { say('That book is too big (at most 1 MB).', true); pick.value = ''; return; }
      act({ add_to: p.id, text_file: await readFile(file) }, 'Book added.');
    });
    label.append(line('ih-metadata', 'Add a book to this parcel'), pick);
    return label;
  }

  async function load() {
    try {
      const r = await fetch(base + 'api/parcels', { cache: 'no-store' });
      const j = await r.json();
      if (!r.ok || !Array.isArray(j.parcels)) throw new Error(j.why || 'error');
      const list = $('parcel-list');
      list.replaceChildren();
      for (const p of j.parcels) {
        const row = line('parcel-row', '');
        const sent = p.status === 'delivered' ? 'Delivered ' + when(p.arrived) : 'On its way, due ' + when(p.due);
        row.append(line('', p.name), line('ih-metadata', sent + (p.picture ? ', with a picture' : '')));
        for (const b of p.books) row.append(bookRow(b));
        row.append(addBook(p));
        list.appendChild(row);
      }
      $('parcel-empty').hidden = j.parcels.length > 0;
      $('parcel-reading-off').hidden = j.reading_ready || !j.parcels.some((p) => p.books.length);
    } catch (e) {
      say('Could not read the parcels.', true);
    }
  }

  send.addEventListener('click', async () => {
    const name = $('parcel-name').value.trim();
    if (!name) { say('Say what it is first.', true); return; }
    const body = { name, note: $('parcel-note').value, does: $('parcel-does').value, when: $('parcel-when').value };
    send.disabled = true;
    say('Sending…', false);
    try {
      for (const [id, key] of [['parcel-book', 'text_file'], ['parcel-picture', 'picture_file']]) {
        const file = $(id).files[0];
        if (!file) continue;
        if (file.size > LIMITS[id]) throw new Error(file.name + ' is too big');
        body[key] = await readFile(file);
      }
      await post(body);
      say('Sent.', false);
      for (const id of ['parcel-name', 'parcel-note', 'parcel-does', 'parcel-book', 'parcel-picture']) $(id).value = '';
    } catch (e) {
      say('Not sent: ' + e.message, true);
    } finally {
      send.disabled = false;
      load();
    }
  });

  load();
})();
