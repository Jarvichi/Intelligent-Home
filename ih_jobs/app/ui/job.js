/* One page per job: /job?name=<plugin>. Results first (a searchable table, tap a row for its details), then an "About this job" section from api/jobs.
   Every value is rendered with textContent. */
(() => {
  'use strict';
  const L = window.JobsLogic, E = window.IHElements;
  const $ = (id) => document.getElementById(id);
  const name = new URLSearchParams(location.search).get('name') || '';
  const table = $('res'), filterPanel = document.querySelector('ih-filter-panel');
  filterPanel.fields = [];
  async function getJson(path) { const r = await fetch(path, { headers: { Accept: 'application/json' }, cache: 'no-store' }); if (!r.ok) throw new Error(String(r.status)); return r.json(); }
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined && text !== null) n.textContent = String(text); return n; };
  const when = (ms, now) => (ms === null || ms === undefined ? 'Not reported' : L.formatWhen(ms, now) || 'Not reported');
  const stamp = (sec) => new Date(sec * 1000).toLocaleString([], { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });

  // name -> { api, noun, columns, rows(json) -> [...], detail(row) -> Node, sort, dir, note }. Jobs not listed show the fallback text.
  const RESULTS = {
    apple_music: {
      api: 'api/playlists', noun: 'playlists', sort: 'updated', dir: 'desc',
      empty: 'No data: no playlist has arrived yet.',
      note: 'Playlists your iPhone Shortcut has sent. A playlist sent again replaces the old copy.',
      columns: [
        { key: 'name', label: 'Playlist', primary: true },
        { key: 'songs', label: 'Songs', searchable: false },
        { key: 'updated', label: 'Received', searchable: false, render: (r) => stamp(r.updated) }
      ],
      rows: (j) => (j.available && Array.isArray(j.rows) ? j.rows : []).map((r) => ({ id: r.name, name: r.name, songs: r.songs, updated: r.updated })),
      detail: (r) => songsTable(r)
    },
    property_alert: {
      api: 'api/property', noun: 'homes', sort: 'added', dir: 'desc',
      empty: 'No data: no results are kept yet. Save a search and use Refresh now, or wait for the next alert check.',
      note: 'Homes for sale from Rightmove and Zoopla (a home on both may show twice here, but is alerted once) through the Data hub: the last fetched list, with whether a message was sent. Status: New = not yet sent, Price cut = re-listed lower, Listed = seen, Alerted = message sent.',
      columns: [
        { key: 'address', label: 'Address', primary: true },
        { key: 'price', label: 'Price', searchable: false, sortValue: (r) => (r.price === null ? -1 : r.price), render: (r) => r.price_text || money(r.price) },
        { key: 'beds', label: 'Beds', searchable: false, sortValue: (r) => (r.beds === null ? -1 : r.beds), render: (r) => (r.beds === null ? '–' : String(r.beds)) },
        { key: 'type', label: 'Type', render: (r) => r.type || '–' },
        { key: 'added', label: 'Added', searchable: false, sortValue: (r) => r.added || '', render: (r) => day(r.added) },
        { key: 'statusText', label: 'Status' },
        { key: 'source', label: 'Site', render: (r) => r.source || '–' },
        { key: 'link', label: 'Link', searchable: false, render: (r) => {
          if (!safeLink(r.url)) return '–';
          const a = el('a', '', 'Open'); a.href = r.url; a.target = '_blank'; a.rel = 'noopener noreferrer'; return a;
        } }
      ],
      rows: (j) => (j.available && Array.isArray(j.rows) ? j.rows : []).map((r) => Object.assign({}, r, { statusText: STATUS[r.status] || 'Listed' })),
      onJson: propRender, fields: propFields
    },
    octopus_booking: {
      api: 'api/octopus', noun: 'items', sort: 'item', dir: 'asc',
      empty: 'No data: the free-hour check has not run yet.',
      note: 'Octoplus free-hour booking: the last decision and notes. Dry mode only says what it would book.',
      columns: [
        { key: 'item', label: 'Item', primary: true },
        { key: 'status', label: 'Status' }
      ],
      rows: (j) => (j.available && Array.isArray(j.rows) ? j.rows : [])
    },
    plan_check: {
      api: 'api/plan-check', noun: 'months', sort: 'month', dir: 'desc',
      empty: 'No data: no plan has been checked yet.',
      note: 'Per AI and month. Missing: names a Home Assistant entity that does not exist (including ones that propose a new one). Claimed: states an entity exists when it does not. UNCONFIRMED: the AI said it was unsure. Counts only.',
      columns: [
        { key: 'agent', label: 'AI', primary: true },
        { key: 'month', label: 'Month' },
        { key: 'plans', label: 'Plans', searchable: false },
        { key: 'with_miss', label: 'Missing', searchable: false },
        { key: 'claimed_miss', label: 'Claimed', searchable: false },
        { key: 'unconfirmed', label: 'UNCONFIRMED', searchable: false },
        { key: 'reviewed', label: 'Reviewed', searchable: false }
      ],
      rows: (j) => (j.available && Array.isArray(j.rows) ? j.rows : []).map((r) => Object.assign({ id: r.month + r.agent }, r))
    }
  };
  // A playlist's songs: the standard filter panel (search) and sortable table (#, Title, Artist), fetched when the row is opened.
  let songsSeq = 0;
  function songsTable(r) {
    const wrap = el('ih-stack'), id = 'songs-' + (++songsSeq), msg = el('p', 'ih-metadata', 'Loading songs…');
    const panel = document.createElement('ih-filter-panel'), t = document.createElement('ih-table');
    panel.setAttribute('for', id); panel.setAttribute('search-label', 'Search songs'); panel.fields = [];
    t.id = id; t.setAttribute('noun', 'songs'); t.setAttribute('sort', 'n'); t.setAttribute('dir', 'asc');
    t.columns = [{ key: 'n', label: '#', searchable: false, render: (x) => String(x.n + 1) }, { key: 'title', label: 'Title', primary: true }, { key: 'artist', label: 'Artist' }];
    t.rowId = (x) => x.id;
    const rm = document.createElement('ih-button'); rm.setAttribute('variant', 'quiet'); rm.textContent = 'Remove this playlist';
    rm.addEventListener('click', () => {
      if (rm.dataset.sure !== '1') { rm.dataset.sure = '1'; rm.textContent = 'Tap again to remove'; return; }
      rm.textContent = 'Removing…';
      fetch('api/playlist/remove', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name: r.name }) })
        .then((x) => { if (!x.ok) throw new Error(String(x.status)); return results(); })
        .catch(() => { rm.dataset.sure = ''; rm.textContent = 'Could not remove. Try again.'; });
    });
    wrap.append(panel, t, msg, rm);
    getJson('api/playlist?name=' + encodeURIComponent(r.name) + '&offset=0&limit=5000').then((j) => {
      const got = Array.isArray(j.tracks) ? j.tracks : [];
      t.rows = got.map((x, i) => ({ id: i, n: i, title: x[0], artist: x[1] || '' }));
      msg.textContent = got.length < j.songs ? 'Showing the first ' + got.length + ' of ' + j.songs + ' songs.' : '';
    }).catch(() => { msg.textContent = 'Could not read the songs.'; });
    return wrap;
  }
  const NOTES = {};

  // ---- property_alert: saved search form, pause switch and the last fetched listings (api/property reads the plugin's own database; Refresh asks the data hub once) ----
  const safeLink = (u) => typeof u === 'string' && /^https:\/\/www\.(rightmove\.co\.uk\/properties\/[0-9]+|zoopla\.co\.uk\/for-sale\/details\/[0-9]+\/)$/.test(u);
  const STATUS = { new: 'New', price_cut: 'Price cut', listed: 'Listed', alerted: 'Alerted' };
  const money = (v) => (typeof v === 'number' && isFinite(v) ? '£' + Math.round(v).toLocaleString('en-GB') : '–');
  const day = (iso) => {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || '');
    return m ? new Date(+m[1], +m[2] - 1, +m[3]).toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' }) : '–';
  };
  async function postJson(path, body) {
    const r = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });
    let j = {};
    try { j = await r.json(); } catch (e) { j = {}; }
    if (!r.ok || j.ok === false) throw new Error(j.error || 'Request failed (' + r.status + ').');
    return j;
  }
  const prop = { built: false, form: null, current: null };
  function propSetup(j) {
    const top = $('res-top'), field = (label, input) => { const l = el('label', 'prop-field'); l.append(el('span', '', label), input); return l; };
    const input = (id, type, extra) => { const i = el('input'); i.id = id; i.type = type; Object.assign(i, extra || {}); return i; };
    const select = (id, vals) => { const s = el('select'); s.id = id; for (const v of vals) { const o = el('option', '', String(v)); o.value = String(v); s.append(o); } return s; };
    const f = el('form', 'prop-form'); f.autocomplete = 'off';
    const area = input('f-area', 'text', { maxLength: 60, required: true, placeholder: 'e.g. Cambridge or CB1' });
    const minp = input('f-min_price', 'number', { min: 0, max: 100000000, step: 1000, inputMode: 'numeric' });
    const maxp = input('f-max_price', 'number', { min: 0, max: 100000000, step: 1000, inputMode: 'numeric' });
    const beds = input('f-min_beds', 'number', { min: 0, max: 20, step: 1, inputMode: 'numeric' });
    const rad = select('f-radius', j.radii || []), days = select('f-added_days', j.added_choices || []);
    const save = document.createElement('ih-button'); save.textContent = 'Save search';
    const note = el('span', 'ih-metadata'); note.setAttribute('role', 'status');
    const row = el('div', 'prop-actions'); row.append(save, note);
    const hint = el('p', 'ih-metadata prop-hint', 'Area: a town or postcode area (for example Cambridge or CB1), or a Rightmove location identifier (looks like OUTCODE^1234). Rightmove looks it up once. Radius is the distance around it.');
    f.append(field('Area or Rightmove identifier', area), field('Min price (£, 0 = any)', minp), field('Max price (£, 0 = any)', maxp), field('Min bedrooms (0 = any)', beds),
      field('Radius (miles)', rad), field('Added within (days)', days), row);
    save.addEventListener('click', () => { if (f.reportValidity()) f.requestSubmit ? f.requestSubmit() : f.dispatchEvent(new Event('submit', { cancelable: true })); });
    f.addEventListener('submit', async (ev) => {
      ev.preventDefault();
      note.textContent = 'Saving…';
      try {
        await postJson('api/property/search', { area: area.value, min_price: Number(minp.value || 0), max_price: Number(maxp.value || 0), min_beds: Number(beds.value || 0), radius: Number(rad.value), added_days: Number(days.value) });
        note.textContent = 'Saved. Fetching the results (no messages are sent for a new search)…';
        await postJson('api/property/refresh');
        note.textContent = 'Saved.';
      } catch (e) { note.textContent = e.message; }
      prop.fill = true; results();
    });
    const pause = document.createElement('ih-button'); pause.setAttribute('variant', 'secondary');
    pause.addEventListener('click', async () => {
      const want = !(prop.current && prop.current.paused === true);
      try { await postJson('api/property/pause', { paused: want }); } catch (e) { $('prop-pause-note').textContent = e.message; return; }
      results();
    });
    const refresh = document.createElement('ih-button'); refresh.setAttribute('variant', 'secondary'); refresh.textContent = 'Refresh now';
    refresh.addEventListener('click', async () => {
      const n = $('prop-pause-note'); n.textContent = 'Asking the data hub…';
      try { const r = await postJson('api/property/refresh'); n.textContent = 'Done: ' + r.count + ' homes.'; } catch (e) { n.textContent = e.message; }
      results();
    });
    const pnote = el('span', 'ih-metadata'); pnote.id = 'prop-pause-note'; pnote.setAttribute('role', 'status');
    const pstate = el('p', 'ih-metadata'); pstate.id = 'prop-pause-state';
    const prow = el('div', 'prop-actions'); prow.append(pause, refresh, pnote);
    const info = el('p', 'ih-metadata'); info.id = 'prop-info';
    top.replaceChildren(hint, f, pstate, prow, info);
    prop.form = { area, minp, maxp, beds, rad, days, pause, pstate, info };
    prop.built = true;
  }
  function propRender(j) {
    if (!prop.built) propSetup(j);
    prop.current = j;
    const F = prop.form, s = j.search;
    if (!prop.filled || prop.fill) {            // fill the form once, and again after a save; never while the page is polling (it would wipe typing)
      F.area.value = s ? s.area : ''; F.minp.value = s ? s.min_price : 0; F.maxp.value = s ? s.max_price : 0; F.beds.value = s ? s.min_beds : 0;
      F.rad.value = String(s ? s.radius : 3); F.days.value = String(s ? s.added_days : 7);
      prop.filled = true; prop.fill = false;
    }
    const paused = j.paused === true;
    F.pause.textContent = paused ? 'Resume alert' : 'Pause alert';
    F.pstate.textContent = !s ? 'No search saved yet. Enter the area and save to start the alert.' : paused ? 'Paused: no messages are sent. New homes are still recorded as seen, so resuming does not flood you.'
      : 'On: the alert checks about twice a day and sends one Discord message per new home.';
    F.info.textContent = j.fetched_at ? 'Updated ' + stamp(j.fetched_at) + (j.cached ? ' (kept answer from the data hub, no new call upstream)' : ' (fresh from the data hub)') + '. Opening this page never calls the hub; use Refresh now.' : 'Updated: never (No data). Use Refresh now.';
  }
  function propFields(rows) {
    const uniq = (f) => Array.from(new Set(rows.map(f).filter((x) => x !== null && x !== undefined && x !== ''))).map(String);
    const opt = (vals) => vals.map((v) => ({ value: v, label: v }));
    const types = uniq((r) => r.type).sort(), beds = uniq((r) => r.beds).sort((a, b) => a - b), stat = uniq((r) => r.statusText).sort();
    return [{ key: 'type', label: 'Type', options: opt(types) }, { key: 'beds', label: 'Bedrooms', options: opt(beds) }, { key: 'statusText', label: 'Status', options: opt(stat) }];
  }

  const spec = RESULTS[name];
  if (spec) {
    table.setAttribute('noun', spec.noun); table.setAttribute('sort', spec.sort); table.setAttribute('dir', spec.dir);
    table.columns = spec.columns; table.rowId = (r) => r.id;
    if (spec.searchText) table.searchText = spec.searchText;
    if (spec.detail) table.detail = spec.detail;
  }

  // Apple Music: "Make a playlist on my iPhone". Keeps ONE pending list; the second Shortcut fetches it (api/playlist/queue is POST only here).
  if (name === 'apple_music' && $('res-top')) {
    const box = el('ih-stack'), nm = document.createElement('input'), ta = document.createElement('textarea'), go = document.createElement('ih-button'), msg = el('p', 'ih-metadata', '');
    nm.placeholder = 'New playlist name'; nm.maxLength = 200; nm.setAttribute('aria-label', 'New playlist name');
    ta.placeholder = 'One song per line: Title || Artist'; ta.rows = 6; ta.setAttribute('aria-label', 'Songs, one per line');
    go.textContent = 'Queue for my iPhone';
    go.addEventListener('click', async () => {
      msg.textContent = 'Saving…';
      try {
        const r = await fetch('api/playlist/queue', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ name: nm.value, songs: ta.value }) });
        const j = await r.json();
        msg.textContent = r.ok ? 'Queued ' + j.songs + ' songs. Run the second Shortcut on your iPhone.' : (j.error || 'Could not save.');
        if (r.ok) { nm.value = ''; ta.value = ''; }
      } catch (e) { msg.textContent = 'Could not save.'; }
    });
    box.append(el('p', 'ih-metadata', 'Make a playlist: the house keeps this list until your second Shortcut fetches it.'), nm, ta, go, msg);
    $('res-top').append(box);
  }

  let fieldsKey = '';
  async function results() {
    if (!spec) { $('res-state').textContent = NOTES[name] ? '' : 'No extra results for this job yet.'; $('res-note').textContent = NOTES[name] || ''; return; }
    try {
      const json = await getJson(spec.api);
      if (spec.onJson) spec.onJson(json);
      const rows = spec.rows(json);
      $('res-state').textContent = rows.length ? '' : spec.empty;
      $('res-section').hidden = !rows.length;
      if (spec.fields) { const f = spec.fields(rows), k = JSON.stringify(f); if (k !== fieldsKey) { fieldsKey = k; filterPanel.fields = f; } }
      table.rows = rows;
      $('res-note').textContent = spec.note;
    } catch (e) { $('res-state').textContent = 'Could not read the results.'; }
  }

  async function about() {
    try {
      const j = await getJson('api/jobs');
      const job = (j.jobs || []).find((x) => x && x.name === name);
      const now = typeof j.checked_at === 'number' ? (j.checked_at < 1e12 ? j.checked_at * 1000 : j.checked_at) : Date.now();
      if (!job) { $('ov-state').textContent = 'No job with this name. It may be switched off or renamed.'; return; }
      $('ov-state').textContent = '';
      const mode = job.mode === 'live' ? 'live' : job.mode === 'off' ? 'off' : 'dry';
      $('ov').replaceChildren(E.kv([['Kind', L.kindLabel(job.kind)], ['Mode', L.modeLabel(mode)], ['Why', L.whyText(job.why)], ['Schedule', L.scheduleText(job)],
        ['Last run', when(L.lastMs(job, now), now)], ['Next run', when(L.nextMs(job), now)], ['Runs', job.runs], ['Errors', job.errors], ['Last error', job.last_error ? String(job.last_error) : 'None']]));
    } catch (e) { $('ov-state').textContent = 'Could not read the job. Try again in a moment.'; }
  }

  $('back').addEventListener('click', () => { location.href = './'; });
  const h = $('heading'); h.setAttribute('heading', name || 'Job'); document.title = (name || 'Job') + ' · Intelligent Home';
  results(); about();
  setInterval(() => { if (!document.hidden) { results(); about(); } }, 30000);
})();
