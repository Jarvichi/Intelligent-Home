/* Work Runner page: layout and data wiring only. Read-only. Everything visible is a shared component from ih_ui (ih-elements.js).
   Every value is rendered with textContent. */
(() => {
  'use strict';
  const E = window.IHElements;
  const base = location.pathname.endsWith('/') ? location.pathname : location.pathname + '/';
  const $ = (id) => document.getElementById(id);
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined && text !== null) e.textContent = String(text); return e; };
  const chip = (status, label) => { const c = document.createElement('ih-chip'); c.setAttribute('status', status); c.setAttribute('label', label); return c; };
  const dur = (s) => { if (typeof s !== 'number') return '–'; const m = Math.floor(s / 60); return m >= 60 ? Math.floor(m / 60) + ' h ' + (m % 60) + ' min' : m ? m + ' min ' + (s % 60) + ' s' : s + ' s'; };
  const WORK_HREF = '/app/32c8114c_ih_work';
  const runsTable = $('runs-table'), runsPanel = $('runs-filter');
  let last = null, failed = false;

  runsPanel.fields = [{ key: 'result', label: 'Result', options: [{ value: 'failed', label: 'Failed' }, { value: 'ok', label: 'Succeeded' }] }];
  const isFailed = (r) => r.result === 'failed';
  runsTable.columns = [
    { key: 'task', label: 'Task', primary: true, sortValue: (r) => r.task || 0, render: (r) => (r.task ? '#' + r.task + (r.title ? ' ' + r.title : '') : '–') },
    { key: 'mode', label: 'Mode', render: (r) => r.mode || '–' },
    { key: 'result', label: 'Result', chip: true, sortValue: (r) => (isFailed(r) ? 0 : 1), text: (r) => r.result + (r.error ? ' ' + r.error : ''), render: (r) => chip(isFailed(r) ? 'failed' : 'ok', isFailed(r) ? 'Failed' : 'Done') },
    { key: 'seconds', label: 'Took', searchable: false, sortValue: (r) => (typeof r.seconds === 'number' ? r.seconds : -1), render: (r) => dur(r.seconds) },
    { key: 'at', label: 'When', searchable: false }
  ];
  runsTable.rowId = (r) => r.id;
  runsTable.matchers = { result: (r, v) => (v === 'failed') === isFailed(r) };
  runsTable.detail = (r) => E.kv([['Result', r.result + (r.error ? ' (' + r.error + ')' : '')], ['Mode', r.mode || 'Not reported'], ['Took', dur(r.seconds)], ['When', r.at]]);

  function nowRow(v) {
    const row = document.createElement('ih-collapsible-row');
    row.setAttribute('heading', (v.ref ? v.ref + ' · ' : '') + (v.title || '(no title)'));
    row.setAttribute('summary', v.stage + ' · running for ' + dur(v.elapsed_s));
    const c = chip(v.stalled ? 'warning' : 'ok', v.stalled ? 'No update for a while' : v.stage); c.setAttribute('slot', 'chip'); row.append(c);
    row.append(E.kv([['Task', (v.ref ? v.ref + ' · ' : '') + (v.title || '(no title)')], ['Stage', v.stage + (v.stalled ? ' (no update for a while)' : '')], ['Running for', dur(v.elapsed_s)]]));
    return row;
  }
  function stateRows(j) {
    const g = j.pr_guard, rows = [];
    rows.push(['Mode', j.mode === 'live' ? 'Live' : 'Dry run (only looks, claims nothing)']);
    rows.push(['LIVE file', j.live_file ? 'present' : 'missing']);
    rows.push(['Paused', j.paused || 'No']);
    rows.push(['Last pass', (j.last_pass || 'none yet') + (j.last_result ? ' · ' + j.last_result : '')]);
    rows.push(['Pace gate', j.gate ? j.gate.text + ' (' + j.gate.at + ')' : 'not reported']);
    if (j.pace !== null && j.pace !== undefined) rows.push(['Pace', String(j.pace)]);
    if (j.run) rows.push(['Work run', [j.run.kind, j.run.state, j.run.text].filter(Boolean).join(' · ')]);
    rows.push(['Worker lock', j.lock && j.lock.present ? 'file last used ' + dur(j.lock.age_s) + ' ago' : 'no lock file']);
    rows.push(['PR guard', g ? (g.mode === 'live' ? 'On' : 'Dry (looks only, opens nothing)') + ' · ' + (g.at || '') + ' · ' + (g.checked || 0) + ' branch(es) with commits' + (g.error ? ' · error: ' + g.error : '') : 'not run yet']);
    return rows;
  }
  function problemRow(heading, text, help) {
    const c = document.createElement('ih-card'); c.setAttribute('heading', heading); c.setAttribute('description', text);
    if (help) c.append(el('p', 'ih-metadata', help));
    return c;
  }
  function render(j) {
    last = j; failed = false;
    const bad = (j.problems && j.problems.length) || (j.pr_guard && (j.pr_guard.error || (j.pr_guard.attention || []).length));
    const h = $('health');
    if (j.paused) { h.setAttribute('status', 'warning'); h.setAttribute('label', 'Paused: ' + j.paused); }
    else if (bad) { h.setAttribute('status', 'failed'); h.setAttribute('label', 'Needs attention'); }
    else { h.setAttribute('status', 'ok'); h.setAttribute('label', 'All healthy'); }
    const m = $('mode-chip'), dry = j.mode !== 'live';
    m.setAttribute('mode', dry ? 'dry' : 'live');
    if (dry) m.setAttribute('explain', 'Dry run: the runner only looks at the queue and claims nothing. Switch it to live in the add-on options when you are ready.');
    const jobs = j.jobs || [];
    const now = $('now-rows'); now.replaceChildren(...jobs.map(nowRow)); now.hidden = !jobs.length;
    $('now').setAttribute('description', jobs.length ? (jobs.length === 1 ? 'One job is running.' : jobs.length + ' jobs are running.') : j.work_reachable ? 'Nothing is running.' : 'The running job is unknown.');
    $('work-note').hidden = !!j.work_reachable;
    const st = $('state-rows'); st.replaceChildren(E.kv(stateRows(j)));
    const g = j.pr_guard, pr = $('problems'); pr.replaceChildren();
    for (const p of j.problems || []) pr.append(problemRow('Problem', p));
    for (const p of (g && g.attention) || []) pr.append(problemRow('Branch waiting for a pull request', p, g.mode === 'live' ? 'PR guard opens the pull request on its next hourly check.' : 'PR guard is in dry mode, so it did not open one. Set PR guard to live in the add-on options to let it.'));
    for (const p of (g && g.actions) || []) pr.append(problemRow('PR guard did something', p));
    $('problems-card').hidden = !pr.children.length;
    const runs = j.runs || [];
    runsTable.rows = runs.map((r, i) => Object.assign({}, r, { id: 'run:' + i }));
    runsTable.hidden = !runs.length; runsPanel.hidden = !runs.length; $('runs-empty').hidden = !!runs.length;
    $('heading').setAttribute('description', 'Runs the Claude work for the Work add-on. This page only shows what it is doing. Checked ' + new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }) + '.');
  }

  async function refresh() {
    $('now').setAttribute('description', last ? $('now').getAttribute('description') : 'Checking…');
    try {
      const r = await fetch(base + 'api/status', { cache: 'no-store' });
      if (!r.ok) throw new Error('status ' + r.status);
      render(await r.json());
    } catch (e) {
      failed = true;
      const h = $('health'); h.setAttribute('status', 'failed'); h.setAttribute('label', 'Not reachable');
    }
  }
  $('view').addEventListener('change', (e) => { $('view-state').hidden = e.detail.value !== 'state'; $('view-runs').hidden = e.detail.value !== 'runs'; });
  $('open-work').addEventListener('click', () => { if (window.IHNav && IHNav.goTop) IHNav.goTop(WORK_HREF); else window.top.location.href = WORK_HREF; });
  document.querySelector('ih-tools-menu').addEventListener('ih-action', (e) => {
    if (e.detail.action === 'check') refresh(); else if (e.detail.action === 'collapse') runsTable.collapseAll();
  });
  refresh();
  setInterval(() => { if (!document.hidden) refresh(); }, 15000);
})();
