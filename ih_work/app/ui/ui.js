/* Work page: layout and data wiring only. Everything visible is a shared component from ih_ui (ih-elements.js).
   Reads api/status, api/runs, api/workers, api/pickup, api/today, api/dayplan, api/log and ui.json (same origin, relative).
   Every value is rendered with textContent or .value. */
(() => {
  'use strict';
  const E = window.IHElements;
  const base = location.pathname.endsWith('/') ? location.pathname : location.pathname + '/';
  const $ = (id) => document.getElementById(id);
  const el = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined && text !== null) n.textContent = String(text); return n; };
  const chip = (status, label) => { const c = document.createElement('ih-chip'); c.setAttribute('status', status); c.setAttribute('label', label); return c; };
  const num = (v) => typeof v === 'number' && isFinite(v) ? v : null;
  const plural = (n, one, many) => n + ' ' + (n === 1 ? one : many);
  const clock = (t) => t.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
  const clockText = (iso) => { const t = new Date(iso); return isNaN(t) ? '' : t.toLocaleString([], { weekday: 'short', hour: '2-digit', minute: '2-digit' }); };
  async function getJson(path) {
    const r = await fetch(base + path, { cache: 'no-store' });
    if (!r.ok) throw new Error(path + ' ' + r.status);
    return r.json();
  }
  // Keep the filter's select options in step with the data without clearing what is chosen.
  function setOptions(panel, key, label, values) {
    const f = panel.fields || [];
    const have = (f.find((x) => x.key === key) || { options: [] }).options.map((o) => o.value).join('|');
    if (have === values.join('|') && f.length) return;
    const others = f.filter((x) => x.key !== key);
    panel.fields = others.concat([{ key, label, options: values.map((v) => (typeof v === 'string' ? { value: v, label: v } : v)) }]);
  }

  const tools = document.querySelector('ih-tools-menu');
  let busy = false;

  /* ---------- Right now (one status card) ---------- */
  const STAGE = { starting: 'Starting', assessing: 'Assessing', planning: 'Planning', implementing: 'Implementing', reporting: 'Reporting', reviewing: 'Reviewing' };
  const WORKER = { queue: 'Work queue', overnight: 'Overnight worker' };
  const elapsed = (s) => {
    s = Math.max(0, Math.floor(s));
    if (s < 60) return s + ' s';
    const m = Math.floor(s / 60);
    return m < 60 ? m + ' min' : Math.floor(m / 60) + ' h ' + (m % 60) + ' min';
  };
  let workers = [], runView = null, pickup = null, serviceOk = null, serviceChecked = null;

  function pickupText(n) {
    if (!n) return '';
    if (n.now) return 'The next job is picked up as soon as one is waiting.';
    if (!n.at) return 'Next job: ' + (n.reason || 'not known yet') + '.';
    const t = new Date(n.at);
    if (isNaN(t)) return '';
    const day = t.toDateString() === new Date().toDateString() ? 'today' : 'on ' + t.toLocaleDateString([], { weekday: 'long' });
    return 'Next job: no earlier than ' + day + ' at ' + clock(t) + (n.reason ? ' (' + n.reason + ')' : '') + '. This assumes no more Claude usage before then.';
  }
  function runText(v) {
    if (!v) return '';
    const a = v.active;
    if (a) {
      const items = a.max_items === null ? 'no item limit' : a.started + ' of ' + a.max_items + ' items';
      return (a.dry ? '[test mode] ' : '') + (a.kind === 'now' ? 'Manual run' : NAMES[a.kind]) + ' is ' + a.state + '. ' + (a.phase_text ? 'Phase: ' + a.phase_text + '. ' : '') + items + ' (blocks of ' + a.block_size + '), pace target ' + a.pace_target +
        (a.stop_by_at ? ', stop by ' + clockText(a.stop_by_at) : '') + '. ' + (a.reason || '');
    }
    if (v.last) return 'No run is active. The last run ended ' + clockText(v.last.ended_at) + ': ' + v.last.reason + ' (' + plural(v.last.started, 'item', 'items') + ').';
    return 'No run is active.';
  }
  function workerRow(w) {
    const row = document.createElement('ih-collapsible-row');
    const stage = STAGE[w.stage] || String(w.stage);
    row.setAttribute('heading', w.title || '(no title)');
    row.setAttribute('summary', (WORKER[w.worker] || w.worker) + ' · running ' + elapsed(w.elapsed_s));
    const c = chip(w.stalled ? 'warning' : 'ok', w.stalled ? 'Stalled' : stage); c.setAttribute('slot', 'chip'); row.append(c);
    const rows = [['Worker', WORKER[w.worker] || w.worker], ['Stage', stage + ' (worked out from the tools the worker uses)'], ['Running for', elapsed(w.elapsed_s)]];
    if (w.progress) rows.push(['Progress', w.progress]);
    if (w.detail) rows.push(['Detail', w.detail]);
    if (w.stalled) rows.push(['No update for', elapsed(w.age_s) + (w.stall_s ? ' (limit ' + elapsed(w.stall_s) + ')' : '')]);
    row.append(E.kv(rows));
    return row;
  }
  function renderStatus() {
    const card = $('status'), box = $('workers');
    box.replaceChildren(...workers.map(workerRow));
    box.hidden = !workers.length;
    const stalled = workers.filter((w) => w.stalled).length;
    card.setAttribute('description', workers.length
      ? plural(workers.length, 'job is', 'jobs are') + ' running now' + (stalled ? ', ' + stalled + ' not updating' : '') + '.'
      : 'Nothing is running right now.');
    const run = $('run-status'); run.textContent = runText(runView); run.hidden = !run.textContent;
    const line = $('pickup-line');
    line.textContent = workers.length ? '' : pickupText(pickup);
    line.hidden = !line.textContent;
    $('heading').setAttribute('description', 'Keeps one line of jobs for Claude and starts each one when the weekly allowance has room.' + (serviceChecked ? ' Checked ' + clock(serviceChecked) + '.' : ''));
  }
  function renderHealth() {
    const c = $('health');
    if (serviceOk === null) { c.setAttribute('status', 'unknown'); c.setAttribute('label', 'Checking…'); return; }
    c.setAttribute('status', serviceOk ? 'ok' : 'failed'); c.setAttribute('label', serviceOk ? 'Running' : 'Not running');
  }
  function renderMode() {
    const c = $('mode-chip'), dry = runView && runView.mode !== 'live';
    c.setAttribute('mode', dry ? 'dry' : 'live');
    if (dry) c.setAttribute('explain', 'Test mode: Work keeps the line of jobs but hands nothing out. Switch it to live in the add-on options when you are ready.');
  }
  async function refreshStatus() {
    if (busy) return;
    busy = true; $('check').setAttribute('loading', '');
    const [st, rn, wk, pk] = await Promise.allSettled([getJson('api/status'), getJson('api/runs'), getJson('api/workers'), getJson('api/pickup')]);
    if (st.status === 'fulfilled' && st.value && typeof st.value.healthy === 'boolean') {
      serviceOk = st.value.healthy; const ms = st.value.checked_at; serviceChecked = new Date(ms < 1e12 ? ms * 1000 : ms);
    } else { serviceOk = false; serviceChecked = new Date(); }
    if (rn.status === 'fulfilled') { runView = rn.value; renderRuns(runView); }
    if (wk.status === 'fulfilled') workers = Array.isArray(wk.value && wk.value.workers) ? wk.value.workers : [];
    pickup = pk.status === 'fulfilled' ? pk.value && pk.value.next_pickup : null;
    renderHealth(); renderMode(); renderStatus();
    $('check').removeAttribute('loading'); busy = false;
  }

  /* ---------- Now: run now and scheduled runs ---------- */
  const NAMES = { night: 'Night run', day: 'Day run' };
  const forms = {};
  let editing = false;
  const say = (t) => { $('run-msg').textContent = t || ''; };
  async function call(method, path, body) {
    const opt = { method, cache: 'no-store' };
    if (body !== undefined) { opt.headers = { 'Content-Type': 'application/json' }; opt.body = JSON.stringify(body); }
    const r = await fetch(base + 'api/runs' + path, opt);
    let j = null;
    try { j = await r.json(); } catch (e) { /* not JSON */ }
    if (!r.ok) throw new Error(j && typeof j.error === 'string' ? j.error : 'Request failed (' + r.status + ')');
    return j;
  }
  const maxValue = (unl, n) => (unl.checked ? null : parseInt(n.value, 10));
  const input = (attrs) => Object.assign(document.createElement('input'), Object.assign({ className: 'input' }, attrs));
  const field = (label, inp) => { const l = el('label', '', label); l.append(inp); return l; };

  function buildForm(kind) {
    const f = {};
    f.row = document.createElement('ih-collapsible-row');
    f.row.setAttribute('heading', NAMES[kind]);
    f.on = input({ type: 'checkbox', className: '' });
    const onLabel = el('label', 'wk-check'); onLabel.append(f.on, document.createTextNode('Turned on'));
    f.start = input({ type: 'time' }); f.stop = input({ type: 'time' });
    f.pace = input({ type: 'number', min: '-10', max: '10', step: '0.5' });
    f.max = input({ type: 'number', min: '1', max: '1000', step: '1' });
    f.block = input({ type: 'number', min: '1', max: '20', step: '1' });
    f.review = input({ type: 'number', min: '0', max: '30', step: '1' });
    f.unl = input({ type: 'checkbox', className: '' });
    const unlLabel = el('label', 'wk-check'); unlLabel.append(f.unl, document.createTextNode('No limit (keep going until the pace target or stop time)'));
    const grid = el('div', 'wk-grid');
    grid.append(onLabel, field('Start', f.start), field('Stop by', f.stop), field('Pace target (-10 to 10)', f.pace), field('Max to-dos per run', f.max), unlLabel,
      field('Block size (to-dos fed at once, 1 to 20)', f.block), field('Answers to check per run (0 = skip)', f.review));
    f.save = document.createElement('ih-button'); f.save.textContent = 'Save ' + NAMES[kind].toLowerCase();
    const actions = el('div', 'wk-actions'); actions.append(f.save);
    const stack = document.createElement('ih-stack'); stack.append(grid, actions);
    f.row.append(stack);
    for (const i of [f.on, f.start, f.stop, f.pace, f.max, f.unl, f.block, f.review]) i.addEventListener('input', () => { editing = true; });
    f.unl.addEventListener('change', () => { f.max.disabled = f.unl.checked; });
    f.save.addEventListener('click', async () => {
      const p = { enabled: f.on.checked, start: f.start.value, stop_by: f.stop.value, pace_target: parseFloat(f.pace.value), max_items: maxValue(f.unl, f.max), block_size: parseInt(f.block.value, 10), review_batch_size: parseInt(f.review.value, 10) };
      if (isNaN(p.block_size) || p.block_size < 1 || p.block_size > 20) { say('Block size must be from 1 to 20.'); return; }
      if (isNaN(p.review_batch_size) || p.review_batch_size < 0 || p.review_batch_size > 30) { say('Answers to check must be from 0 to 30.'); return; }
      if (isNaN(p.pace_target) || p.pace_target < -10 || p.pace_target > 10) { say('Pace target must be from -10 to 10.'); return; }
      f.save.setAttribute('loading', '');
      try { const patch = {}; patch[kind] = p; runView = await call('POST', '/settings', patch); renderRuns(runView, true); renderStatus(); say(NAMES[kind] + ' saved.'); } catch (e) { say(e.message); }
      f.save.removeAttribute('loading');
    });
    forms[kind] = f;
    $('run-forms').append(f.row);
  }
  function fill(kind, s) {
    const f = forms[kind];
    f.on.checked = !!s.enabled; f.start.value = s.start; f.stop.value = s.stop_by; f.pace.value = s.pace_target;
    f.unl.checked = s.max_items === null; f.max.disabled = f.unl.checked; f.max.value = s.max_items === null ? 3 : s.max_items;
    f.block.value = s.block_size || 5; f.review.value = s.review_batch_size === undefined ? 10 : s.review_batch_size;
    f.row.setAttribute('summary', (s.enabled ? 'On' : 'Off') + ' · ' + s.start + ' to ' + s.stop_by + ' · pace target ' + s.pace_target);
  }
  function renderRuns(v, force) {
    if (!v || typeof v !== 'object') return;
    $('runs-card').hidden = false; $('sched-card').hidden = false;
    if (!forms.night) { buildForm('night'); buildForm('day'); }
    if (v.settings && (force || !editing)) { fill('night', v.settings.night); fill('day', v.settings.day); if (force) editing = false; }
    const a = v.active;
    $('now-go').toggleAttribute('disabled', !!a);
    $('now-stop').toggleAttribute('disabled', !a);
    $('now-finish').toggleAttribute('disabled', !a || !!a.finishing);
    $('now-why').textContent = a
      ? (a.finishing ? 'Finishing: nothing new is started, the run ends when the current items are done. Stop run ends it at once.' : '')
      : 'The stop buttons are greyed because no run is active' + (v.last ? ' (the last run ended ' + clockText(v.last.ended_at) + ': ' + v.last.reason + ')' : '') + '.';
  }
  async function loadRuns() { try { runView = await call('GET', ''); renderRuns(runView); renderMode(); renderStatus(); } catch (e) { $('runs-card').hidden = true; $('sched-card').hidden = true; } }
  $('now-unl').addEventListener('change', () => { $('now-max').disabled = $('now-unl').checked; });
  $('now-go').addEventListener('click', async () => {
    const pace = parseFloat($('now-pace').value);
    if (isNaN(pace) || pace < -10 || pace > 10) { say('Pace target must be from -10 to 10.'); return; }
    const review = parseInt($('now-review').value, 10);
    try { runView = await call('POST', '/start', { pace_target: pace, max_items: maxValue($('now-unl'), $('now-max')), block_size: parseInt($('now-block').value, 10) || 5, review_batch_size: Number.isNaN(review) ? 10 : review }); renderRuns(runView); renderStatus(); say(''); } catch (e) { say(e.message); loadRuns(); }
  });
  $('now-finish').addEventListener('click', async () => {
    try { runView = await call('POST', '/stop', { graceful: true }); renderRuns(runView); renderStatus(); say(''); } catch (e) { say(e.message); loadRuns(); }
  });
  $('now-stop').addEventListener('click', async () => {
    const ok = await E.confirm({ heading: 'Stop the run now?', message: 'This ends the run at once. Items already started are not undone.', confirm: 'Stop run', destructive: true });
    if (!ok) return;
    try { runView = await call('POST', '/stop', {}); renderRuns(runView); renderStatus(); say(''); } catch (e) { say(e.message); loadRuns(); }
  });

  /* ---------- Today: allowance rows ---------- */
  const todayTable = $('today-table'), todayPanel = $('today-filter');
  const usageText = (r) => {
    const used = num(r.used), cap = num(r.cap), unit = typeof r.unit === 'string' && r.unit ? ' ' + r.unit : '';
    if (used !== null && cap !== null) return used + ' of ' + cap + unit;
    return typeof r.note === 'string' ? r.note : '';
  };
  const scoreText = (r) => {
    const v = typeof r.value === 'string' && r.value ? r.value.slice(0, 24) : '';
    if (v) return v;
    const s = num(r.score);
    if (s !== null) return Math.round(s) + '%';
    const pct = num(r.pct);
    if (pct !== null) return Math.round(pct) + '%';
    return r.plain === true ? '' : '–';
  };
  todayTable.columns = [
    { key: 'name', label: 'Name', primary: true },
    { key: 'score', label: 'Score', searchable: false, sortValue: (r) => num(r.rawScore) !== null ? r.rawScore : -1, render: (r) => scoreText(r) || '–' },
    { key: 'usage', label: 'Used', render: (r) => usageText(r) || '–' },
    { key: 'state', label: 'State', render: (r) => r.state || '–' }
  ];
  todayTable.rowId = (r) => r.id;
  todayTable.detail = (r) => {
    const rows = [];
    if (r.model) rows.push(['Model', r.model]);
    if (num(r.used) !== null && num(r.cap) !== null && r.note) rows.push(['Note', r.note]);
    return rows.length ? E.kv(rows) : null;
  };
  async function loadToday() {
    let j = null;
    try { j = await getJson('api/today'); } catch (e) { j = null; }
    const all = j && Array.isArray(j.rows) ? j.rows.filter((r) => r && typeof r === 'object' && typeof r.name === 'string' && r.name) : [];
    $('today-card').hidden = !all.length;
    if (!all.length) return;
    $('today-card').setAttribute('heading', typeof j.title === 'string' && j.title ? j.title : 'Today');
    const sub = typeof j.subtitle === 'string' ? j.subtitle : '';
    if (sub) $('today-card').setAttribute('description', sub); else $('today-card').removeAttribute('description');
    const foot = $('today-foot'); foot.textContent = typeof j.footnote === 'string' ? j.footnote : ''; foot.hidden = !foot.textContent;
    const states = Array.from(new Set(all.map((r) => r.state).filter((s) => typeof s === 'string' && s)));
    if (states.length > 1) setOptions(todayPanel, 'state', 'State', states); else todayPanel.fields = [];
    todayTable.rows = all.map((r, i) => Object.assign({}, r, { id: 'today:' + i + ':' + r.name, rawScore: r.score }));
  }

  /* ---------- Today: day plan ---------- */
  const planTable = $('plan-table'), planPanel = $('plan-filter');
  planPanel.fields = [{ key: 'status', label: 'Status', options: [{ value: 'open', label: 'Not yet' }, { value: 'done', label: 'Done' }] }];
  planTable.columns = [
    { key: 'time', label: 'Time', searchable: false, sortValue: (r) => r.time || '99:99', render: (r) => r.time || 'any time' },
    { key: 'what', label: 'What', primary: true },
    { key: 'who', label: 'For' },
    { key: 'kind', label: 'Type' },
    { key: 'status', label: 'Status', chip: true, searchable: false, sortValue: (r) => (r.done ? 1 : 0), render: (r) => chip(r.done ? 'ok' : 'unknown', r.done ? 'Done' : 'Not yet') }
  ];
  planTable.rowId = (r) => r.id;
  planTable.matchers = {
    status: (r, v) => (v === 'done') === !!r.done,
    who: (r, v) => String(r.who).split(',').map((w) => w.trim()).indexOf(v) >= 0
  };
  planTable.detail = (r) => E.kv([['For', r.who], ['Type', r.kind], ['Status', r.done ? 'Done today' : 'Not yet'], ['Source', r.auto || 'Not reported']]);
  async function loadPlan() {
    let d = null;
    try { d = await getJson('api/dayplan'); } catch (e) { d = null; }
    const bad = !d || !Array.isArray(d.rows);
    $('plan-error').hidden = !bad;
    if (bad) return;
    setOptions(planPanel, 'who', 'For', d.who || []);
    setOptions(planPanel, 'kind', 'Type', d.kinds || []);
    planTable.rows = d.rows.map((r, i) => Object.assign({}, r, { id: 'plan:' + i }));
    const done = d.rows.filter((r) => r.done).length;
    $('plan-foot').textContent = done + ' done · built at ' + d.built;
  }

  /* ---------- History: runs and the gate log ---------- */
  const runsTable = $('runs-table'), eventsTable = $('events-table'), runsPanel = $('runs-filter'), eventsPanel = $('events-filter');
  const nf = (v) => (v === null || v === undefined ? '–' : Number(v).toFixed(1));
  const when = (s) => (s ? String(s).replace('T', ' ').slice(0, 19) : '–');
  const pair = (a, b) => nf(a) + ' / ' + nf(b);
  let logData = null, picked = '';
  runsPanel.fields = [
    { key: 'kind', label: 'Kind', options: [{ value: 'day', label: 'Day' }, { value: 'night', label: 'Night' }, { value: 'now', label: 'Now' }] },
    { key: 'sprint', label: 'Sprint', options: [{ value: '1', label: 'Sprint stop applied' }, { value: '0', label: 'No sprint' }] }
  ];
  eventsPanel.fields = [{ key: 'event', label: 'Event', options: [{ value: 'gate', label: 'Gate changed' }, { value: 'sprint', label: 'Sprint, no run' }, { value: 'pick', label: 'Item picked' }, { value: 'finish', label: 'Item finished' }] }];
  runsTable.columns = [
    { key: 'started', label: 'Started', primary: true, render: (r) => when(r.started_at), sortValue: (r) => r.started_at || '' },
    { key: 'kind', label: 'Kind' },
    { key: 'mode', label: 'Mode', render: (r) => r.mode },
    { key: 'ended', label: 'Ended', searchable: false, render: (r) => when(r.ended_at), sortValue: (r) => r.ended_at || '' },
    { key: 'picked', label: 'Picked', searchable: false, render: (r) => String(r.items_picked) },
    { key: 'finished', label: 'Finished', searchable: false, render: (r) => String(r.items_finished) },
    { key: 'why', label: 'Ended because', render: (r) => r.why }
  ];
  runsTable.rowId = (r) => r.run_id;
  runsTable.matchers = { kind: (r, v) => r.kind === v, sprint: (r, v) => String(r.sprint_stop ? 1 : 0) === v };
  runsTable.detail = (r) => {
    const wrap = el('ih-stack');
    wrap.append(E.kv([['Session % start / end', pair(r.start_session, r.end_session)], ['Week % start / end', pair(r.start_week, r.end_week)], ['Pace start / end', pair(r.start_pace, r.end_pace)],
      ['Band', r.band || '–'], ['Sprint stop applied', r.sprint_stop ? 'Yes' : 'No']]));
    const b = document.createElement('ih-button'); b.setAttribute('variant', 'secondary'); b.setAttribute('data-pick-run', r.run_id); b.textContent = 'Show this run\'s decisions';
    wrap.append(b);
    return wrap;
  };
  eventsTable.columns = [
    { key: 'at', label: 'Time', searchable: false, render: (e) => when(e.at), sortValue: (e) => e.at || '' },
    { key: 'event', label: 'Event', primary: true },
    { key: 'ref', label: 'Task', render: (e) => e.ref || '–' },
    { key: 'run_id', label: 'Run', hideNarrow: true, render: (e) => e.run_id || '–' },
    { key: 'band', label: 'Band', render: (e) => e.band || '–' },
    { key: 'reason', label: 'Reason', render: (e) => e.reason || '–' }
  ];
  eventsTable.rowId = (e) => e.id;
  eventsTable.matchers = { event: (e, v) => e.event === v };
  eventsTable.detail = (e) => E.kv([['Session %', nf(e.session)], ['Week %', nf(e.week)], ['Pace', nf(e.pace)], ['Run', e.run_id || '–']]);
  function renderLog() {
    const bad = !logData || !Array.isArray(logData.runs) || !Array.isArray(logData.events);
    $('log-error').hidden = !bad;
    if (bad) return;
    runsTable.rows = logData.runs.map((r) => Object.assign({}, r, { mode: r.dry ? 'Test' : 'Live', why: r.end_reason || (r.ended_at ? '' : 'still running') }));
    eventsTable.rows = logData.events.map((e, i) => Object.assign({}, e, { id: 'ev:' + i }));
    $('events-run').hidden = !picked;
    $('events-run-text').textContent = picked ? 'Showing only the lines for run ' + picked + '.' : '';
    $('events-card').setAttribute('description', 'Every time the gate changed its mind (with the reason), and each item picked or finished.' + (picked ? '' : ' Newest 300 lines.'));
  }
  async function loadLog() {
    try { logData = await getJson('api/log' + (picked ? '?run=' + encodeURIComponent(picked) : '')); } catch (e) { logData = null; }
    renderLog();
  }
  $('events-all').addEventListener('click', () => { picked = ''; loadLog(); });
  document.addEventListener('click', (e) => {
    const b = e.target.closest('[data-pick-run]');
    if (b) { picked = b.getAttribute('data-pick-run'); loadLog(); $('events-card').scrollIntoView({ block: 'start' }); }
  });

  /* ---------- About ---------- */
  async function loadInfo() {
    try {
      const i = await getJson('ui.json');
      $('description').textContent = typeof i.description === 'string' && i.description ? i.description : '';
      const caps = $('capabilities'); caps.replaceChildren();
      for (const x of (Array.isArray(i.navigation) ? i.navigation : []).filter((t) => typeof t === 'string' && t.trim())) caps.append(el('li', '', x.trim().charAt(0).toUpperCase() + x.trim().slice(1)));
    } catch (e) { $('description').textContent = 'Add-on details could not be loaded.'; }
  }

  /* ---------- Views, tools, errors ---------- */
  const VIEWS = ['now', 'today', 'history'];
  $('view').addEventListener('change', (e) => { for (const v of VIEWS) $('view-' + v).hidden = v !== e.detail.value; });
  $('check').addEventListener('click', refreshStatus);
  $('plan-error').addEventListener('retry', loadPlan);
  $('log-error').addEventListener('retry', loadLog);
  tools.addEventListener('ih-action', (e) => {
    if (e.detail.action === 'check') { refreshStatus(); loadToday(); loadPlan(); loadLog(); }
    else if (e.detail.action === 'collapse') { for (const t of [todayTable, planTable, runsTable, eventsTable]) t.collapseAll(); }
  });
  renderStatus();
  loadInfo(); loadRuns(); refreshStatus(); loadToday(); loadPlan(); loadLog();
  setInterval(() => { if (!document.hidden) refreshStatus(); }, 10000);
  setInterval(() => { if (!document.hidden) { loadToday(); loadPlan(); loadLog(); } }, 60000);
})();
