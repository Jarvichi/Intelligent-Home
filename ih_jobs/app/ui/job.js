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
  const NOTES = {
    property_alert: 'The saved search (area, radius, price, bedrooms) and the pause switch are edited on the Data add-on, Property tab.'
  };

  const spec = RESULTS[name];
  if (spec) {
    table.setAttribute('noun', spec.noun); table.setAttribute('sort', spec.sort); table.setAttribute('dir', spec.dir);
    table.columns = spec.columns; table.rowId = (r) => r.id;
    if (spec.searchText) table.searchText = spec.searchText;
    if (spec.detail) table.detail = spec.detail;
  }

  async function results() {
    if (!spec) { $('res-state').textContent = NOTES[name] ? '' : 'No extra results for this job yet.'; $('res-note').textContent = NOTES[name] || ''; return; }
    try {
      const rows = spec.rows(await getJson(spec.api));
      $('res-state').textContent = rows.length ? '' : spec.empty;
      $('res-section').hidden = !rows.length;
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
