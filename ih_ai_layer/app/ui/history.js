/* History tab: outside AI job history. Admin ingress only. Every value is rendered with textContent. */
(() => {
  'use strict';
  const base = location.pathname.endsWith('/') ? location.pathname : location.pathname + '/';
  const $ = (id) => document.getElementById(id);
  const table = $('jobs'), filter = $('hist-filter');
  const panes = new Map();   // job id -> detail node, kept across table redraws so a half-typed note survives
  function el(tag, text, cls) { const e = document.createElement(tag); if (text !== undefined) e.textContent = text; if (cls) e.className = cls; return e; }
  const words = (s) => (s ? String(s).charAt(0).toUpperCase() + String(s).slice(1).replace(/_/g, ' ') : '');
  function when(s) {
    const d = new Date(String(s || '').replace(' ', 'T'));
    return isNaN(d) ? String(s || '') : d.toLocaleString('en-GB', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }).replace(/,/g, '');
  }
  const marks = (x) => [x.flagged ? '⚑ Flagged' : '', x.closed ? 'Closed' : '', x.has_note ? '✎ Note' : ''].filter(Boolean).join(' · ');

  async function post(id, what, body) {
    try {
      const r = await fetch(base + 'api/jobs/' + encodeURIComponent(id) + '/' + what, { method: 'POST', body: JSON.stringify(body) });
      return r.ok;
    } catch (e) { return false; }
  }
  function button(text, variant, fn) {
    const b = el('ih-button', text); b.setAttribute('variant', variant); b.addEventListener('click', fn); return b;
  }
  async function change(id, what, body, done) {
    if (!(await post(id, what, body))) { IHToast.show('Could not save. Try again.'); return; }
    IHToast.show(done);
    await load();
    await open(id);
  }

  function fill(pane, j, draft) {
    pane.replaceChildren(el('b', 'Prompt'), el('pre', j.prompt || '(none)', 'job-text'), el('b', 'Answer'), el('pre', j.response || '(none)', 'job-text'));
    // The list already shows the AI and status: name the recipient only when a different AI answered.
    if (j.to && j.ai && j.to !== j.ai) pane.prepend(el('p', 'Sent to ' + j.to + ', answered by ' + j.ai, 'ih-metadata'));
    const tries = Array.isArray(j.attempts) ? j.attempts : [];
    if (tries.length) {
      const ul = el('ul');
      for (const t of tries) ul.appendChild(el('li', [t.ai, words(t.result), t.error, t.seconds != null && t.seconds + 's'].filter(Boolean).join(' · ')));
      pane.append(el('b', 'Tries'), ul);
    }
    const times = ['queued_at', 'sent_at', 'answered_at'].filter((k) => j[k]).map((k) => words(k.replace('_at', '')) + ' ' + when(j[k])).join(' · ');
    if (times) pane.append(el('p', times, 'ih-metadata'));
    if (j.verdict) pane.append(el('b', 'Claude verdict'), el('pre', j.verdict, 'job-text'));
    const note = el('textarea', undefined, 'input'); note.rows = 3; note.maxLength = 2000; note.value = j.note || ''; note.setAttribute('aria-label', 'Your note'); note.placeholder = 'Your note';
    pane.dataset.saved = note.value;
    note.value = draft === null ? note.value : draft;
    const bar = el('div', undefined, 'job-actions');
    bar.append(
      button('Save note', 'primary', () => change(j.id, 'note', { note: note.value }, 'Note saved')),
      button(j.flagged ? 'Remove flag' : 'Flag', 'secondary', () => change(j.id, 'flag', { value: !j.flagged }, j.flagged ? 'Flag removed' : 'Flagged')),
      button(j.closed ? 'Reopen' : 'Close', 'secondary', () => change(j.id, 'close', { value: !j.closed }, j.closed ? 'Reopened' : 'Closed')));
    pane.append(note, bar);
  }
  function pane(id) {
    let p = panes.get(id);
    if (!p) { p = el('div', 'Loading…', 'job-pane'); panes.set(id, p); }
    return p;
  }
  async function open(id) {
    const p = pane(id);
    try {
      const r = await fetch(base + 'api/jobs/' + encodeURIComponent(id), { cache: 'no-store' });
      if (!r.ok) throw new Error('job ' + r.status);
      const j = await r.json();
      const typed = p.querySelector('textarea');
      fill(p, j, typed && typed.value !== p.dataset.saved ? typed.value : null);   // keep an unsaved note
    } catch (e) { p.textContent = 'Could not load this job. Close it and open it again.'; }
  }

  table.rowId = (x) => x.id;
  table.detail = (x) => pane(x.id);
  table.columns = [
    { key: 'title', label: 'Job', primary: true, render: (x) => x.title || x.id },
    { key: 'time', label: 'When', render: (x) => when(x.time), sortValue: (x) => x.time },
    { key: 'ai', label: 'AI', render: (x) => x.ai || x.to || '–', sortValue: (x) => x.ai || x.to || '' },
    { key: 'status', label: 'Status', render: (x) => words(x.status) || '–', sortValue: (x) => x.status || '' },
    { key: 'marks', label: 'Marks', chip: true, render: marks }
  ];
  table.matchers = {
    mark: (x, v) => (v === 'flagged' ? x.flagged : v === 'note' ? x.has_note : true),
    state: (x, v) => (v === 'closed') === !!x.closed,
    service: (x, v) => (x.ai || x.to) === v
  };
  table.addEventListener('ih-row-toggle', (e) => { if (e.detail.open) open(e.detail.id); });

  let services = '';
  function fields(jobs) {
    const names = Array.from(new Set(jobs.map((x) => x.ai || x.to).filter(Boolean))).sort();
    const key = JSON.stringify(names);
    if (key === services) return;    // rebuilding the selects would clear what is picked
    services = key;
    filter.fields = [
      { key: 'mark', label: 'Marked', options: [{ value: 'flagged', label: 'Flagged' }, { value: 'note', label: 'Has a note' }] },
      { key: 'state', label: 'Open or closed', options: [{ value: 'open', label: 'Open' }, { value: 'closed', label: 'Closed' }] },
      { key: 'service', label: 'AI', options: names.map((n) => ({ value: n, label: n })) }
    ];
  }

  async function load() {
    try {
      const r = await fetch(base + 'api/jobs', { cache: 'no-store' });
      if (!r.ok) throw new Error('jobs ' + r.status);
      const jobs = (await r.json()).jobs;
      $('hist-error').hidden = true;
      table.setAttribute('empty', jobs.length ? 'No jobs match.' : 'No jobs yet.');
      fields(jobs);
      table.rows = jobs;
    } catch (e) {
      $('hist-error').hidden = false;
      table.setAttribute('empty', 'No data.');
      table.rows = [];
    }
  }
  $('tab-history').addEventListener('click', load);
  $('hist-error').addEventListener('retry', load);
  window.addEventListener('ih-check', load);
  load();
})();
