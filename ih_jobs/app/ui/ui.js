/* Jobs page: layout and data wiring only. Everything visible is a shared component from ih_ui (ih-elements.js).
   Reads api/status, api/jobs, api/trust, api/github-issues (same origin, relative). Every value is rendered with textContent. */
(() => {
  'use strict';
  const L = window.JobsLogic, E = window.IHElements;
  const base = location.pathname.endsWith('/') ? location.pathname : location.pathname + '/';
  const $ = (id) => document.getElementById(id);
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined && text !== null) n.textContent = String(text); return n; };
  const when = (ms, now) => L.formatWhen(ms, now) || 'Not reported';
  const plural = (n, one, many) => n + ' ' + (n === 1 ? one : many);

  let data = null;        // last good read: { own, jobs, children, checked_ms }
  let trust = null;       // AI trust test results, shown inside the trust row
  let readFailed = false; // the latest read failed
  let serviceOk = null;   // null = unknown
  let loaded = false;
  let busy = false;

  const table = $('jobs'), filterPanel = document.querySelector('ih-filter-panel'), tools = document.querySelector('ih-tools-menu');
  filterPanel.fields = [
    { key: 'status', label: 'Status', options: [{ value: 'failed', label: 'Failed' }, { value: 'ok', label: 'OK' }, { value: 'wait', label: 'Not run yet' }] },
    { key: 'mode', label: 'Mode', options: [{ value: 'live', label: 'Live' }, { value: 'dry', label: 'Test mode' }, { value: 'off', label: 'Switched off' }] }
  ];

  async function getJson(path) {
    const r = await fetch(base + path, { cache: 'no-store' });
    if (!r.ok) throw new Error(path + ' ' + r.status);
    return r.json();
  }

  // ---- data ----
  async function refresh() {
    if (busy) return;
    busy = true;
    $('check').setAttribute('loading', '');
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
    $('check').removeAttribute('loading');
    busy = false;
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
  // Built-in jobs that a running, live child add-on with the same job name already does.
  function builtinCovered() {
    if (!data) return [];
    return data.own.filter((j) => j.kind === 'Built-in job' && L.modeOf(j) === 'dry' && !L.hasRun(j) &&
      data.children.some((c) => c && c.key === j.name && c.up === true && c.mode === 'live')).map((j) => j.name);
  }

  // ---- view model: one plain object per table row ----
  const STATUS_RANK = { failed: 0, wait: 1, ok: 2, off: 3 };
  function rowFor(job, now) {
    const mode = L.modeOf(job);
    const status = mode === 'off' ? 'off' : L.failed(job) ? 'failed' : L.notRunYet(job) ? 'wait' : 'ok';
    return { id: (job.family ? 'family:' : 'job:') + job.name, job, name: job.name, mode, status, last: L.lastMs(job, now), next: L.nextMs(job), runs: job.runs == null ? null : job.runs };
  }
  const STATUS_CHIP = { failed: ['failed', 'Failed'], ok: ['ok', 'OK'], wait: ['unknown', 'Not run yet'], off: ['off', 'Off'] };
  function statusCell(r) {
    const wrap = el('span', '');
    const c = document.createElement('ih-chip'); c.setAttribute('status', STATUS_CHIP[r.status][0]); c.setAttribute('label', STATUS_CHIP[r.status][1]);
    wrap.append(c);
    const mc = L.modeChip(r.mode);   // none for a live job; the Off chip would repeat the status
    if (mc && r.mode !== 'off') {
      const m = document.createElement('ih-chip'); m.setAttribute('variant', 'mode'); m.setAttribute('mode', r.mode); m.setAttribute('label', mc.label);
      wrap.append(' ', m);
    }
    return wrap;
  }
  const columns = [
    { key: 'name', label: 'Job', primary: true },
    { key: 'status', label: 'Status', chip: true, sortValue: (r) => STATUS_RANK[r.status], text: (r) => STATUS_CHIP[r.status][1] + ' ' + (r.mode === 'live' ? '' : L.modeLabel(r.mode)), render: statusCell },
    { key: 'last', label: 'Last run', searchable: false, render: (r) => (r.last === null ? 'Not run yet' : when(r.last, data.checked_ms)) },
    { key: 'next', label: 'Next run', searchable: false, render: (r) => (r.next === null ? 'Not scheduled' : when(r.next, data.checked_ms)) },
    { key: 'runs', label: 'Runs', searchable: false, render: (r) => (r.runs === null ? 'Not reported' : String(r.runs)) }
  ];
  table.columns = columns;
  table.rowId = (r) => r.id;
  table.matchers = { status: (r, v) => r.status === v, mode: (r, v) => r.mode === v };
  table.detail = (r) => detailFor(r);

  function detailFor(r) {
    const job = r.job, now = data.checked_ms, wrap = el('ih-stack');
    if (builtinCovered().indexOf(job.name) >= 0) wrap.append(el('p', 'ih-metadata', 'Test mode, not run here. The live child add-on with the same name does this work.'));
    if (job.last_error) {
      const pe = L.plainError(job.last_error);
      const card = document.createElement('ih-card'); card.setAttribute('tone', 'bad'); card.setAttribute('heading', pe.title); card.setAttribute('description', pe.text);
      if (pe.openPr) { const b = document.createElement('ih-button'); b.setAttribute('slot', 'actions'); b.setAttribute('data-url', pe.url); b.textContent = 'Open PR'; card.append(b); }
      else if (pe.help) card.append(el('p', 'ih-metadata', pe.help));
      wrap.append(card);
    }
    const last = r.last, next = r.next;
    const result = job.last_ok === true ? 'Succeeded' : job.last_ok === false ? 'Failed' : (r.status === 'wait' || r.status === 'off' ? 'Not run yet' : 'Not reported');
    wrap.append(E.kv(job.family ? [
      ['Kind', 'Family add-on'], ['Mode', L.modeLabel(r.mode)], ['Running', job.up ? 'Yes' : 'No, not responding'],
      ['Last heard from', last !== null ? when(last, now) : 'Not reported'], ['Version', job.version || 'Not reported']
    ] : [
      ['Kind', L.kindLabel(job.kind)], ['Mode', L.modeLabel(r.mode)], ['Running as', L.modeLabel(r.mode) + (job.live_set === true && r.mode !== 'live' ? ' (set to Live, held back)' : job.live_set === false && r.mode === 'live' ? ' (set to Test, restart pending)' : '')], ['Why', L.whyText(job.why)],
      ['Schedule', L.scheduleText(job)],
      ['Last run', last !== null ? when(last, now) : 'Not reported'],
      ['Last run mode', job.last_mode ? L.modeLabel(job.last_mode) : 'Not reported'],
      ['Result', result],
      ['Last success', L.parseMs(job.last_success) !== null ? when(L.parseMs(job.last_success), now) + (job.last_success_mode ? ' (' + L.modeLabel(job.last_success_mode).toLowerCase() + ')' : '') : 'Not reported'],
      ['Next run', next !== null ? when(next, now) : 'Not reported'],
      ['Runs', job.runs], ['Errors', job.errors],
      ['Last error', job.last_error ? job.last_error : 'None']
    ]));
    if (runnable(job)) wrap.append(runButton(job, r.status === 'failed'));
    if (typeof job.live_set === 'boolean') wrap.append(modeButton(job), undoButton());
    if (!job.family) { const b = document.createElement('ih-button'); b.setAttribute('variant', 'secondary'); b.setAttribute('data-job-page', job.name); b.textContent = 'Open job page'; wrap.append(b); }
    if (trust && job.name === trustName()) wrap.append(trustDetail());
    return wrap;
  }
  // Retry (failed rows) / Run now: only built-in jobs and family add-ons can be run from here (the add-on refuses any other name).
  function runnable(job) { return !!job && (job.family ? !!job.key : job.kind === 'Built-in job'); }
  function runButton(job, failedRow, slot) {
    const b = document.createElement('ih-button');
    if (slot) b.setAttribute('slot', slot);
    if (!failedRow) b.setAttribute('variant', 'secondary');
    b.setAttribute('data-run-job', job.family ? job.key : job.name); b.setAttribute('data-run-label', job.name);
    b.textContent = failedRow ? 'Retry' : 'Run now';
    return b;
  }
  // Make live / Make test: plugins only. Two taps (the second confirms). The add-on changes its own setting and restarts itself (a few seconds).
  function modeButton(job) {
    const b = document.createElement('ih-button'), toLive = job.live_set !== true;
    b.setAttribute('variant', 'secondary'); b.setAttribute('data-mode-job', job.name); b.setAttribute('data-mode-live', toLive ? '1' : '0');
    b.textContent = toLive ? 'Make live' : 'Make test';
    return b;
  }
  function undoButton() { const b = document.createElement('ih-button'); b.setAttribute('variant', 'quiet'); b.setAttribute('data-mode-undo', '1'); b.textContent = 'Undo last mode change'; return b; }
  async function changeMode(btn) {
    const undo = btn.hasAttribute('data-mode-undo'), msg = $('run-msg'), name = btn.getAttribute('data-mode-job') || '', toLive = btn.getAttribute('data-mode-live') === '1';
    if (btn.dataset.sure !== '1') {
      btn.dataset.sure = '1'; const old = btn.textContent;
      btn.textContent = undo ? 'Tap again to undo' : toLive ? 'Tap again: ' + name + ' will really act, and the Jobs add-on restarts' : 'Tap again: back to test mode, and the Jobs add-on restarts';
      setTimeout(() => { btn.dataset.sure = ''; btn.textContent = old; }, 8000);
      return;
    }
    btn.dataset.sure = ''; btn.setAttribute('loading', ''); msg.hidden = false; msg.textContent = 'Changing the mode…';
    try {
      const r = await fetch(base + 'api/job-mode', { method: 'POST', cache: 'no-store', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(undo ? { undo: true } : { name: name, live: toLive }) });
      let j = {}; try { j = await r.json(); } catch (e) { j = {}; }
      if (r.ok && j.ok) msg.textContent = j.changed === false ? 'Already set that way.' : 'Mode changed. The Jobs add-on is restarting; this page updates in about a minute.';
      else msg.textContent = 'Not changed: ' + (j.error || 'error ' + r.status);
    } catch (e) { msg.textContent = 'Not changed: the page could not reach the add-on.'; }
    btn.removeAttribute('loading');
  }
  async function runJob(btn) {
    const msg = $('run-msg'), name = btn.getAttribute('data-run-job'), label = btn.getAttribute('data-run-label') || name;
    btn.setAttribute('loading', '');
    msg.hidden = false; msg.textContent = 'Running ' + label + '…';
    try {
      const r = await fetch(base + 'api/run', { method: 'POST', cache: 'no-store', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ job: name }) });
      let j = {}; try { j = await r.json(); } catch (e) { j = {}; }
      const how = j.mode === 'dry' ? ' (test mode: nothing live was changed)' : '';
      if (r.ok && j.ok) msg.textContent = label + ' ran' + how + '.';
      else if (r.ok) msg.textContent = label + ' ran but did not finish OK' + how + '.';
      else msg.textContent = label + ' not run: ' + (j.why || j.error || 'error ' + r.status);
    } catch (e) { msg.textContent = label + ' not run: the page could not reach the add-on.'; }
    btn.removeAttribute('loading');
    refresh();
  }
  function trustDetail() {
    const rows = Array.isArray(trust.rows) ? trust.rows : [];
    const row = document.createElement('ih-collapsible-row');
    row.setAttribute('heading', 'Latest test results');
    row.setAttribute('summary', 'Month ' + trust.month + (trust.dry ? ' (test run, no to-do added)' : '') + ' · ' + rows.length + ' AI' + (rows.length === 1 ? '' : 's'));
    for (const r of rows) row.append(el('p', 'ih-metadata', r.name + ': ' + (r.test === null ? 'not scored' : r.test + ' / 100') + ' (' + r.scored + ' scored' + (r.unscored ? ', ' + r.unscored + ' not' : '') + (r.invented ? ', made something up' : '') + ')'));
    row.append(el('p', 'ih-metadata', 'Only names and scores are shown, never the questions or answers. These results are to move to the AI layer.'));
    return row;
  }

  // ---- rendering ----
  function setChip(chip, status, label) { chip.setAttribute('status', status); chip.setAttribute('label', label); }
  function health() {
    const chip = $('health');
    if (!loaded) return setChip(chip, 'unknown', 'Checking…');
    if (serviceOk === false) return setChip(chip, 'failed', 'Service unavailable');
    if (readFailed && !data) return setChip(chip, 'failed', 'Results unavailable');
    if (readFailed) return setChip(chip, 'warning', 'Results out of date');
    if (!data) return setChip(chip, 'unknown', 'Checking…');
    const s = L.summarise(data.jobs, data.checked_ms);
    if (s.failing.length) return setChip(chip, 'failed', plural(s.failing.length, 'job failing', 'jobs failing'));
    if (serviceOk === null) return setChip(chip, 'warning', 'Service state unknown');
    setChip(chip, 'ok', 'All healthy');   // hide-ok: the chip disappears while everything is fine
  }
  function renderModeChip() {
    const chip = $('mode-chip'), dry = data ? data.jobs.filter((j) => L.modeOf(j) === 'dry').length : 0;
    chip.setAttribute('mode', dry ? 'dry' : 'live');
    if (dry) { chip.setAttribute('label', plural(dry, 'job', 'jobs') + ' in test mode'); chip.setAttribute('explain', L.modeChip('dry').text); }
  }
  function summaryText() {
    if (!loaded) return 'Loading job results…';
    if (!data) return 'Job results could not be read, so nothing can be said about the jobs yet.';
    const s = L.summarise(data.jobs, data.checked_ms);
    let text;
    if (!s.total) text = 'Jobs reports no jobs.';
    else {
      const parts = [plural(s.live, 'job is', 'jobs are') + ' live', s.dry + ' in test mode', s.off + ' switched off'];
      text = (s.failing.length ? plural(s.failing.length, 'job has', 'jobs have') + ' failed on the last run: ' + s.failing.join(', ') + '. ' : 'No job has failed. ') + parts.join(', ') + '.';
    }
    return (readFailed ? 'Could not refresh. These results are from ' + when(data.checked_ms, Date.now()) + '. ' : '') + text;
  }
  function renderMetrics() {
    const box = $('metrics');
    box.replaceChildren();
    if (!data) { box.hidden = true; return; }
    const s = L.summarise(data.jobs, data.checked_ms), now = data.checked_ms;
    if (!s.total) { box.hidden = true; return; }
    const m = (label, value, unit, context, tone) => { const n = document.createElement('ih-metric'); n.setAttribute('label', label); n.setAttribute('value', value); if (unit) n.setAttribute('unit', unit); n.setAttribute('context', context); if (tone) n.setAttribute('tone', tone); box.append(n); };
    m('Failing', String(s.failing.length), s.failing.length === 1 ? 'job' : 'jobs', plural(s.errors, 'error', 'errors') + ' in total', s.failing.length ? 'bad' : 'ok');
    m('Last run', s.last ? when(s.last.ms, now) : 'None', '', s.last ? s.last.name : 'No job has run yet');
    m('Next run', s.next ? when(s.next.ms, now) : 'None', '', s.next ? s.next.name : 'No next run is scheduled');
    const groups = Object.keys(s.waitingGroups).map((k) => s.waitingGroups[k] + ' ' + k).join(', ');
    m('Not run yet', String(s.waiting), s.waiting === 1 ? 'job' : 'jobs', groups || 'Every job has run', s.waiting ? 'warning' : 'ok');
    box.hidden = false;
  }
  function renderAttention() {
    const box = $('attention');
    box.replaceChildren();
    const items = data ? L.attention(allRows()) : [];
    box.hidden = !items.length;
    for (const it of items) {
      const row = document.createElement('ih-collapsible-row');
      row.setAttribute('heading', it.name + ' failed'); row.setAttribute('summary', it.title + '. ' + it.text);
      const chip = document.createElement('ih-chip'); chip.setAttribute('slot', 'chip'); chip.setAttribute('status', 'failed'); row.append(chip);
      const b = document.createElement('ih-button'); b.setAttribute('slot', 'actions');
      if (it.openPr) { b.setAttribute('data-url', it.url); b.textContent = 'Open PR'; }
      else { b.setAttribute('variant', 'secondary'); b.setAttribute('data-open-job', it.name); b.textContent = 'Open details'; }
      row.append(b);
      const jr = allRows().find((j) => j.name === it.name);
      if (runnable(jr)) row.append(runButton(jr, true, 'actions'));
      box.append(row);
    }
  }
  function renderList() {
    const show = (id, on) => { $(id).hidden = !on; };
    show('loading', !loaded);
    show('unreadable', loaded && !data);
    show('stale', loaded && !!data && readFailed);
    const rows = data ? allRows() : [];
    show('none', loaded && !!data && !rows.length);
    show('jobs-section', loaded && !!data && rows.length > 0);
    if (!data) return;
    table.rows = rows.map((j) => rowFor(j, data.checked_ms));
  }
  function render() {
    health(); renderModeChip();
    const now = $('now');
    $('heading').setAttribute('description', "Runs the house's scheduled jobs and watches over the Jobs family." + (data ? ' Checked ' + when(data.checked_ms, data.checked_ms) + '.' : ''));
    now.setAttribute('description', summaryText());
    renderMetrics(); renderAttention(); renderList();
  }

  async function trustCard() {
    let j = null;
    try { j = await getJson('api/trust'); } catch (e) { j = null; }
    trust = j && j.available ? j : null;
    if (loaded) renderList();
  }
  async function ghCard() {
    const card = $('gh-card');
    let j = null;
    try { j = await getJson('api/github-issues'); } catch (e) { j = null; }
    if (!j || !j.available) { card.hidden = true; return; }
    card.hidden = false;
    const l = j.last;
    card.setAttribute('description', l ? 'Last run: ' + l.at + (l.dry ? ' (dry, nothing written)' : '') + '. Open issues ' + l.open + ', new tasks ' + l.created + ', problems ' + l.problems + '.' : 'No run yet.');
    $('gh-rows').replaceChildren(...(Array.isArray(j.rows) ? j.rows : []).flatMap((r) => [document.createTextNode('Issue #' + r.issue + ' -> task #' + r.task + ' (' + (r.commented && r.labeled ? 'linked' : 'link pending') + ')'), document.createElement('br')]));
  }

  // "Open details" on a failing job: open that row (clearing a filter that hides it) and move focus to it.
  function openJob(name) {
    const row = table.rows.find((r) => r.name === name);
    if (!row) return;
    if (!table.visibleRows().includes(row)) filterPanel.clear();
    table.expand(row.id);
  }

  document.addEventListener('click', (e) => {
    const u = e.target.closest('[data-url]');
    if (u && /^https:\/\//.test(u.getAttribute('data-url'))) { window.open(u.getAttribute('data-url'), '_blank', 'noopener'); return; }
    const md = e.target.closest('[data-mode-job],[data-mode-undo]');
    if (md) { if (!md.hasAttribute('loading')) changeMode(md); return; }
    const rn = e.target.closest('[data-run-job]');
    if (rn) { if (!rn.hasAttribute('loading')) runJob(rn); return; }
    const pg = e.target.closest('[data-job-page]');
    if (pg) { location.href = 'job?name=' + encodeURIComponent(pg.getAttribute('data-job-page')); return; }
    const o = e.target.closest('[data-open-job]');
    if (o) openJob(o.getAttribute('data-open-job'));
  });
  $('check').addEventListener('click', refresh);
  for (const id of ['unreadable', 'stale']) $(id).addEventListener('retry', refresh);
  tools.addEventListener('ih-action', (e) => {
    if (e.detail.action === 'check') refresh();
    else if (e.detail.action === 'collapse') table.collapseAll();
  });
  render();
  refresh();
  trustCard();
  ghCard();
  setInterval(() => { if (!document.hidden) { refresh(); trustCard(); ghCard(); } }, 30000);
})();
