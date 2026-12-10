/* Run and gate log page: reads api/log, filters in the browser. Everything is set with textContent (no HTML from data). */
(() => {
  const base = location.pathname.replace(/[^/]*$/, '');
  const $ = (id) => document.getElementById(id);
  let data = null, picked = '';
  const num = (v, d) => (v === null || v === undefined) ? '-' : Number(v).toFixed(d == null ? 1 : d);
  const when = (s) => s ? String(s).replace('T', ' ').slice(0, 19) : '-';
  function row(table, cells, head, cls, onclick) {
    const tr = document.createElement('tr'); if (cls) tr.className = cls;
    cells.forEach((c) => { const td = document.createElement(head ? 'th' : 'td'); td.textContent = c; tr.appendChild(td); });
    if (onclick) tr.addEventListener('click', onclick);
    table.appendChild(tr);
  }
  function render() {
    const rt = $('lg-runs'), et = $('lg-events'); rt.textContent = ''; et.textContent = '';
    if (!data) { $('lg-run-count').textContent = 'Could not load the log.'; return; }
    const kind = $('f-kind').value, sp = $('f-sprint').value, ev = $('f-event').value;
    const runs = data.runs.filter((r) => (!kind || r.kind === kind) && (!sp || String(r.sprint_stop) === sp));
    row(rt, ['Started', 'Kind', 'Mode', 'Ended', 'Picked', 'Finished', 'Session % start/end', 'Week % start/end', 'Pace start/end', 'Band', 'Sprint', 'Ended because'], true);
    runs.forEach((r) => row(rt, [when(r.started_at), r.kind, r.dry ? 'dry' : 'live', when(r.ended_at), r.items_picked, r.items_finished,
      num(r.start_session) + ' / ' + num(r.end_session), num(r.start_week) + ' / ' + num(r.end_week), num(r.start_pace) + ' / ' + num(r.end_pace),
      r.band || '-', r.sprint_stop ? 'yes' : 'no', r.end_reason || (r.ended_at ? '' : 'still running')], false,
      r.run_id === picked ? 'lg-row lg-sel' : 'lg-row', () => { picked = (picked === r.run_id) ? '' : r.run_id; load(); }));
    $('lg-run-count').textContent = runs.length + ' of ' + data.runs.length + ' runs shown';
    const evs = data.events.filter((e) => !ev || e.event === ev);
    row(et, ['Time', 'Event', 'Task', 'Run', 'Band', 'Session %', 'Week %', 'Pace', 'Reason'], true);
    evs.forEach((e) => row(et, [when(e.at), e.event, e.ref || '', e.run_id || '', e.band || '', num(e.session), num(e.week), num(e.pace), e.reason || '']));
    $('lg-ev-count').textContent = evs.length + ' lines' + (picked ? ' for run ' + picked : ' (newest 300)');
    $('lg-clear').hidden = !picked;
  }
  async function load() {
    try {
      const r = await fetch(base + 'api/log' + (picked ? '?run=' + encodeURIComponent(picked) : ''), { cache: 'no-store' });
      data = r.ok ? await r.json() : null;
    } catch (e) { data = null; }
    render();
  }
  ['f-kind', 'f-sprint', 'f-event'].forEach((id) => $(id).addEventListener('change', render));
  $('lg-clear').addEventListener('click', () => { picked = ''; load(); });
  load(); setInterval(load, 60000);
})();
