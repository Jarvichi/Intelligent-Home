/* Jobs page. Reads api/status and api/jobs (same origin, relative). Every value is rendered with textContent. */
(() => {
  'use strict';
  const L = window.JobsLogic;
  const base = location.pathname.endsWith('/') ? location.pathname : location.pathname + '/';
  const $ = (id) => document.getElementById(id);
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined && text !== null) n.textContent = String(text); return n; };
  const when = (ms, now) => L.formatWhen(ms, now) || 'Not reported';

  let data = null;
  let trust = null;       // AI trust test results, shown inside the trust row
         // last good read: { jobs, children, checked_ms }
  let readFailed = false; // the latest read failed
  let serviceOk = null;   // null = unknown
  let loaded = false;
  let busy = false;
  const open = new Set();
  // Search, Show and Sort by live in the shared collapsible filter. An empty Show means all; an empty Sort means Next run.
  const filter = window.IHUI.ihFilter($('filter-host'), {
    search: 'Search jobs',
    fields: [
      { key: 'show', label: 'Show', options: [{ label: 'Live', value: 'live' }, { label: 'Test mode', value: 'dry' }, { label: 'Switched off', value: 'off' }, { label: 'Not run yet', value: 'wait' }] },
      { key: 'sort', label: 'Sort by', options: [{ label: 'Last run', value: 'last' }, { label: 'Name', value: 'name' }, { label: 'Most runs', value: 'runs' }] }
    ],
    onChange: () => { if (loaded) renderList(); }
  });
  { const sel = filter.panel.querySelectorAll('select'); sel[0].options[0].textContent = 'All'; sel[1].options[0].textContent = 'Next run'; }

  async function getJson(path) {
    const r = await fetch(base + path, { cache: 'no-store' });
    if (!r.ok) throw new Error(path + ' ' + r.status);
    return r.json();
  }

  async function refresh() {
    if (busy) return;
    busy = true;
    const btn = $('check');
    btn.disabled = true; btn.textContent = 'Checking…';
    const [svc, jobs] = await Promise.allSettled([getJson('api/status'), getJson('api/jobs')]);
    serviceOk = svc.status === 'fulfilled' && svc.value && typeof svc.value.healthy === 'boolean' ? svc.value.healthy : null;
    try {
      if (jobs.status !== 'fulfilled') throw new Error('read failed');
      const j = jobs.value;
      if (!j || !j.available || !Array.isArray(j.jobs)) throw new Error('unavailable');
      const checked = typeof j.checked_at === 'number' ? (j.checked_at < 1e12 ? j.checked_at * 1000 : j.checked_at) : Date.now();
      const own = j.jobs.filter((x) => x && typeof x === 'object' && typeof x.name === 'string');
      const kids = (Array.isArray(j.children) ? j.children : []).filter((c) => c && typeof c === 'object');
      data = { own, jobs: own.concat(kids.map(L.childAsJob)), children: kids, checked_ms: checked };
      readFailed = false;
    } catch (e) { readFailed = true; }
    loaded = true;
    render();
    btn.disabled = false; btn.textContent = 'Check again';
    busy = false;
  }

  function health() {
    const pill = $('health');
    const set = (status, text) => { pill.setAttribute('status', status); pill.textContent = text; };
    if (!loaded) return set('unknown', 'Checking…');
    if (serviceOk === false) return set('error', 'Service unavailable');
    if (readFailed && !data) return set('error', 'Results unavailable');
    if (readFailed) return set('warn', 'Results out of date');
    if (!data) return set('unknown', 'Checking…');
    const s = L.summarise(data.jobs, data.checked_ms);
    if (s.failing.length) return set('error', s.failing.length + (s.failing.length === 1 ? ' job failing' : ' jobs failing'));
    if (serviceOk === null) return set('warn', 'Service state unknown');
    set('ok', 'All healthy');
  }

  function plural(n, one, many) { return n + ' ' + (n === 1 ? one : many); }

  function renderSummary() {
    const sub = $('now-sub'), tiles = $('tiles');
    $('lede').textContent = "Runs the house's scheduled jobs and watches over the Jobs family." + (data ? ' Checked ' + when(data.checked_ms, data.checked_ms) + '.' : '');
    if (!loaded) { sub.textContent = 'Loading job results…'; tiles.hidden = true; return; }
    if (!data) { sub.textContent = 'Job results could not be read, so nothing can be said about the jobs yet.'; tiles.hidden = true; return; }
    const s = L.summarise(data.jobs, data.checked_ms), now = data.checked_ms;
    let text;
    if (!s.total) text = 'Jobs reports no jobs.';
    else {
      const parts = [plural(s.live, 'job is', 'jobs are') + ' live', s.dry + ' in test mode', s.off + ' switched off'];
      text = (s.failing.length ? plural(s.failing.length, 'job has', 'jobs have') + ' failed on the last run: ' + s.failing.join(', ') + '. ' : 'No job has failed. ') + parts.join(', ') + '.';
    }
    if (readFailed) text = 'Could not refresh. These results are from ' + when(data.checked_ms, Date.now()) + '. ' + text;
    sub.textContent = text;
    tiles.replaceChildren();
    if (!s.total) { tiles.hidden = true; return; }
    const tile = (cls, big, small) => { const t = el('div', 'jb-tile ' + cls); t.append(el('b', '', big), el('span', '', small)); tiles.append(t); };
    tile(s.failing.length ? 'bad' : 'ok', s.failing.length, (s.failing.length === 1 ? 'Job failing' : 'Jobs failing') + ' (' + plural(s.errors, 'error', 'errors') + ' in total)');
    tile('', s.last ? when(s.last.ms, now) : 'None', s.last ? 'Last run: ' + s.last.name : 'No job has run yet');
    tile('', s.next ? when(s.next.ms, now) : 'None', s.next ? 'Next run: ' + s.next.name : 'No next run is scheduled');
    const groups = Object.keys(s.waitingGroups).map((k) => s.waitingGroups[k] + ' ' + k).join(', ');
    tile(s.waiting ? 'warn' : 'ok', s.waiting, 'Not run yet' + (groups ? ' (' + groups + ')' : ''));
    tiles.hidden = false;
  }

  // Built-in jobs that a running, live child add-on with the same job name already does.
  function builtinCovered() {
    if (!data) return [];
    return data.own.filter((j) => j.kind === 'Built-in job' && L.modeOf(j) === 'dry' && !L.hasRun(j) &&
      data.children.some((c) => c && c.key === j.name && c.up === true && c.mode === 'live')).map((j) => j.name);
  }

  function itemFor(job, now) {
    const mode = L.modeOf(job), off = mode === 'off', fail = L.failed(job), wait = L.notRunYet(job);
    const item = el('div', 'jb-item');
    const bodyId = 'body-' + job.name.replace(/[^a-zA-Z0-9_-]/g, '_');
    const isOpen = open.has(job.name);
    const btn = el('button', 'jb-disc');
    btn.type = 'button'; btn.dataset.job = job.name;
    btn.setAttribute('aria-expanded', String(isOpen)); btn.setAttribute('aria-controls', bodyId);
    btn.append(el('span', 'jb-dot' + (off ? ' off' : fail ? ' bad' : mode === 'dry' ? ' warn' : '')));
    btn.firstChild.setAttribute('aria-hidden', 'true');
    const t = el('span', 't', job.name + ' ');
    const chip = L.modeChip(mode);   // none for a healthy live job
    if (chip) { const c = el('span', 'jb-tag ' + chip.cls, chip.label); c.title = chip.text; t.append(c); }
    if (fail) t.append(el('span', 'jb-tag bad', 'Failed'));
    const last = L.lastMs(job, now), next = L.nextMs(job);
    const sub = off ? 'Switched off' : (job.family ? (job.up ? 'family add-on · running' : 'family add-on · not responding') + (last !== null ? ' · heard ' + when(last, now) : '') : L.scheduleText(job) + ' · ' + (last !== null ? 'last ' + when(last, now) : 'not run yet') + (next !== null ? ' · next ' + when(next, now) : ''));
    const s = el('span', 's', sub);
    const chev = el('span', 'chev'); chev.setAttribute('aria-hidden', 'true');
    btn.append(t, s, chev);
    const body = el('div', 'jb-body'); body.id = bodyId; body.hidden = !isOpen;
    const covered = builtinCovered().indexOf(job.name) >= 0;
    if (covered) body.append(el('p', 'ih-metadata', 'Test mode, not run here. The live child add-on with the same name does this work.'));
    if (job.last_error) {
      const pe = L.plainError(job.last_error), box = el('div', 'jb-action');
      box.append(el('b', '', pe.title), el('p', '', pe.text));
      if (pe.openPr) { const b = el('button', 'jb-btn primary', 'Open PR'); b.type = 'button'; b.dataset.url = pe.url; box.append(b); }
      else if (pe.help) box.append(el('p', 'ih-metadata', pe.help));
      body.append(box);
    }
    const result = job.last_ok === true ? 'Succeeded' : job.last_ok === false ? 'Failed' : (wait || off ? 'Not run yet' : 'Not reported');
    const rows = job.family ? [
      ['Kind', 'Family add-on'], ['Mode', L.modeLabel(mode)], ['Running', job.up ? 'Yes' : 'No, not responding'],
      ['Last heard from', last !== null ? when(last, now) : 'Not reported'], ['Version', job.version || 'Not reported']
    ] : [
      ['Kind', L.kindLabel(job.kind)], ['Mode', L.modeLabel(mode)], ['Why', L.whyText(job.why)],
      ['Last run', last !== null ? when(last, now) : 'Not reported'],
      ['Last run mode', job.last_mode ? L.modeLabel(job.last_mode) : 'Not reported'],
      ['Result', result],
      ['Next run', next !== null ? when(next, now) : 'Not reported'],
      ['Runs', job.runs == null ? 'Not reported' : job.runs], ['Errors', job.errors == null ? 'Not reported' : job.errors],
      ['Last error', job.last_error ? job.last_error : 'None']
    ];
    const dl = el('dl', 'jb-kv');
    for (const [k, v] of rows) dl.append(el('dt', '', k), el('dd', '', v));
    body.append(dl);
    if (trust && job.name === trustName()) body.append(trustDetail());
    item.append(btn, body);
    return item;
  }

  function stateBox(kind, title, text) {
    const box = $('state');
    if (!kind) { box.hidden = true; box.replaceChildren(); return; }
    box.hidden = false; box.className = 'jb-state' + (kind === 'bad' ? ' bad' : '');
    box.replaceChildren(el('b', '', title), document.createTextNode(text));
  }

  // The AI trust test is a job, not a card: its results sit inside the row of the trust job or add-on.
  function trustName() {
    if (!data) return null;
    const hit = data.jobs.find((j) => /trust/i.test(j.name));
    return hit ? hit.name : 'AI trust test';
  }
  function allRows() {
    if (!data) return [];
    if (!trust || data.jobs.some((j) => /trust/i.test(j.name))) return data.jobs;
    return data.jobs.concat([{ name: 'AI trust test', kind: 'Plugin', mode: trust.dry ? 'dry' : 'live', runs: null, errors: null, last_ok: null, last_run: null, next_run: null, schedule: null }]);
  }
  function trustDetail() {
    const wrap = el('div', 'jb-sub-detail'), id = 'trust-results';
    const b = el('button', 'jb-disc'); b.type = 'button'; b.setAttribute('aria-expanded', 'false'); b.setAttribute('aria-controls', id);
    const ch = el('span', 'chev'); ch.setAttribute('aria-hidden', 'true');
    const rows = Array.isArray(trust.rows) ? trust.rows : [];
    b.append(el('span', 't', 'Latest test results'), el('span', 's', 'Month ' + trust.month + (trust.dry ? ' (test run, no to-do added)' : '') + ' · ' + rows.length + ' AI' + (rows.length === 1 ? '' : 's')), ch);
    const body = el('div', 'jb-body'); body.id = id; body.hidden = true;
    for (const r of rows) body.append(el('p', 'ih-metadata', r.name + ': ' + (r.test === null ? 'not scored' : r.test + ' / 100') + ' (' + r.scored + ' scored' + (r.unscored ? ', ' + r.unscored + ' not' : '') + (r.invented ? ', made something up' : '') + ')'));
    body.append(el('p', 'ih-metadata', 'Only names and scores are shown, never the questions or answers. These results are to move to the AI layer.'));
    wrap.append(b, body);
    return wrap;
  }

  function renderList() {
    const list = $('list'), count = $('count');
    const focused = document.activeElement && document.activeElement.dataset ? document.activeElement.dataset.job : null;
    list.setAttribute('aria-busy', String(!loaded));
    if (!loaded) { list.replaceChildren(); $('off-box').hidden = true; count.textContent = ''; stateBox('info', 'Loading job results…', ' This takes a few seconds.'); return; }
    if (!data) {
      list.replaceChildren(); $('off-box').hidden = true; count.textContent = '';
      stateBox('bad', 'Job results could not be read.', ' This is a failed read, not an empty list. Check that the Jobs service is running, then choose Check again.');
      return;
    }
    const fv = filter.values(), q = fv.search, show = fv.show || 'all', key = fv.sort || 'next', now = data.checked_ms;
    const all = allRows(), c = L.counts(all);
    const shown = L.sortJobs(L.filterJobs(all, q, show), key, now);
    const active = shown.filter((j) => L.modeOf(j) !== 'off'), off = shown.filter((j) => L.modeOf(j) === 'off');
    list.replaceChildren(...active.map((j) => itemFor(j, now)));
    const offBox = $('off-box'), offBody = $('off-body');
    offBox.hidden = !off.length;
    $('off-title').textContent = 'Switched off (' + off.length + ')';
    const offOpen = $('off-toggle').getAttribute('aria-expanded') === 'true' || show === 'off';
    if (off.length) {
      const wrap = el('div', 'jb-off-list');
      wrap.append(...off.map((j) => itemFor(j, now)));
      offBody.replaceChildren(wrap);
      $('off-toggle').setAttribute('aria-expanded', String(offOpen)); offBody.hidden = !offOpen;
    }
    filter.setCount(shown.length + ' of ' + plural(all.length, 'job', 'jobs'));
    count.textContent = readFailed ? 'Could not refresh; showing the last good read.' : '';
    if (!all.length) stateBox('info', 'No jobs reported.', ' Jobs is running but lists nothing. Review the add-on configuration.');
    else if (!shown.length) stateBox('info', 'No jobs match.', ' Clear the search or choose All to see every job.');
    else stateBox(readFailed ? 'bad' : null, 'Could not refresh job results.', ' The list below is from the last good read.');
    if (focused) { const again = document.querySelector('[data-job="' + CSS.escape(focused) + '"]'); if (again) again.focus(); }
  }

  async function trustCard() {
    let j = null;
    try { j = await getJson('api/trust'); } catch (e) { j = null; }
    trust = j && j.available ? j : null;
    if (loaded) renderList();
  }

  // Name each failing job, say why in plain words and give a next step.
  function openJob(name) {
    open.add(name);
    const off = $('off-toggle');
    renderList();
    const b = document.querySelector('[data-job="' + CSS.escape(name) + '"]');
    if (b) { if (b.closest('#off-body')) { off.setAttribute('aria-expanded', 'true'); $('off-body').hidden = false; } b.scrollIntoView({ block: 'center' }); b.focus(); }
  }
  function renderAttention() {
    const box = $('attention'), chip = $('mode-chip');
    box.replaceChildren();
    const items = data ? L.attention(allRows()) : [];
    box.hidden = !items.length;
    for (const it of items) {
      const row = el('div', 'jb-row');
      row.append(el('span', 'jb-dot bad'));
      const g = el('div', 'grow'); g.append(el('b', '', it.name + ' failed'), el('span', 'm', it.title + '. ' + it.text));
      row.append(g);
      if (it.openPr) { const b = el('button', 'jb-btn primary', 'Open PR'); b.type = 'button'; b.dataset.url = it.url; row.append(b); }
      else { const b = el('button', 'jb-btn', 'Open details'); b.type = 'button'; b.dataset.openJob = it.name; row.append(b); }
      box.append(row);
    }
    const dry = data ? data.jobs.filter((j) => L.modeOf(j) === 'dry').length : 0;
    chip.hidden = !dry;
    if (dry) { const mc = L.modeChip('dry'); chip.className = 'jb-tag jb-chip ' + mc.cls; chip.textContent = plural(dry, 'job', 'jobs') + ' in test mode'; $('mode-chip-text').textContent = mc.text; }
    else { $('mode-chip-text').hidden = true; chip.setAttribute('aria-expanded', 'false'); }
  }

  async function ghCard() {
    const card = $('gh-card');
    let j = null;
    try { j = await getJson('api/github-issues'); } catch (e) { j = null; }
    if (!j || !j.available) { card.hidden = true; return; }
    card.hidden = false;
    const l = j.last;
    $('gh-sub').textContent = l ? 'Last run: ' + l.at + (l.dry ? ' (dry, nothing written)' : '') + '. Open issues ' + l.open + ', new tasks ' + l.created + ', problems ' + l.problems + '.' : 'No run yet.';
    $('gh-rows').replaceChildren(...(Array.isArray(j.rows) ? j.rows : []).map((r) => {
      const row = el('div', 'ih-toolbar jb-bus');
      row.append(el('span', '', 'Issue #' + r.issue + ' -> task #' + r.task + ' (' + (r.commented && r.labeled ? 'linked' : 'link pending') + ')'));
      return row;
    }));
  }

  function render() { health(); renderSummary(); renderAttention(); renderList(); }

  document.addEventListener('click', (e) => {
    const u = e.target.closest('[data-url]');
    if (u && /^https:\/\//.test(u.dataset.url)) { window.open(u.dataset.url, '_blank', 'noopener'); return; }
    const o = e.target.closest('[data-open-job]');
    if (o) { openJob(o.dataset.openJob); return; }
    const mc = e.target.closest('#mode-chip');
    if (mc) { const x = mc.getAttribute('aria-expanded') !== 'true'; mc.setAttribute('aria-expanded', String(x)); $('mode-chip-text').hidden = !x; return; }
    const b = e.target.closest('.jb-disc');
    if (!b) return;
    const body = document.getElementById(b.getAttribute('aria-controls'));
    const now = b.getAttribute('aria-expanded') !== 'true';
    b.setAttribute('aria-expanded', String(now));
    if (body) body.hidden = !now;
    if (b.dataset.job) { if (now) open.add(b.dataset.job); else open.delete(b.dataset.job); }
  });
  $('check').addEventListener('click', refresh);
  render();
  refresh();
  trustCard();
  ghCard();
  setInterval(() => { if (!document.hidden) { refresh(); trustCard(); ghCard(); } }, 30000);
})();
