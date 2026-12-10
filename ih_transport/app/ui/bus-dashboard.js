/* Native Buses tab: reads GET api/bus/page (the entities bus_watch publishes) and draws status, weekly timetable, journey history and bus-type controls itself. */
(() => {
  'use strict';
  const DAYS = [['mon','Monday'],['tue','Tuesday'],['wed','Wednesday'],['thu','Thursday'],['fri','Friday'],['sat','Saturday'],['sun','Sunday']];
  const STATUS_FIELDS = [['stop','Stop'],['usual','Usual bus'],['arrives','Arrives'],['eta_min','Minutes away'],['late_min','Minutes late'],['deck','Deck'],['vehicle','Vehicle'],['note','Note'],['updated','Updated']];
  let mounted = false, loading = null, rootEl = null, tools = null, lastLoad = 0, filter = {journey:'all', verdict:'all'}, data = null;
  function text(tag, value, cls) { const el = document.createElement(tag); if (value != null) el.textContent = String(value); if (cls) el.className = cls; return el; }
  function shown(v) { return v == null || v === '' ? '—' : String(v); }
  function statusFields(item) {
    const a = (item && item.attributes) || {};
    return STATUS_FIELDS.filter(([k]) => a[k] != null && a[k] !== '').map(([k, label]) => [label, String(a[k])]);
  }
  function statusCard(title, item) {
    const card = text('section', null, 'card bus-tile'); card.append(text('span', title, 'muted'));
    const state = item && item.state;
    card.append(text('strong', !item || !item.entity ? 'Not set up' : (state == null ? 'Unavailable' : state)));
    for (const [label, value] of statusFields(item)) { const row = text('div', null, 'bus-entity-row'); row.append(text('span', label, 'bus-entity-label'), text('span', value, 'bus-entity-value')); card.append(row); }
    return card;
  }
  function weeklyRows(schedule) {
    const rows = (schedule && schedule.attributes && schedule.attributes.rows) || {};
    return DAYS.map(([key, label]) => ({day: label, times: (Array.isArray(rows[key]) ? rows[key] : []).filter(x => Array.isArray(x)).map(x => ({stop: String(x[0]), time: String(x[1])}))}));
  }
  function closedRows(schedule) { const c = schedule && schedule.attributes && schedule.attributes.closed; return Array.isArray(c) ? c.filter(Array.isArray) : []; }
  function historyRows(promise, f) {
    const rows = (promise && promise.attributes && promise.attributes.rows) || [];
    return (Array.isArray(rows) ? rows : []).filter(r => r && (!f || f.journey === 'all' || r.journey === f.journey) && (!f || f.verdict === 'all' || r.verdict === f.verdict))
      .sort((a, b) => String(b.date).localeCompare(String(a.date)) || String(b.scheduled).localeCompare(String(a.scheduled)));
  }
  function table(headers, rows) {
    const t = text('table', null, 'bus-table'); const head = text('tr'); headers.forEach(h => head.append(text('th', h)));
    t.append(head); rows.forEach(cells => { const tr = text('tr'); cells.forEach(c => tr.append(text('td', c))); t.append(tr); }); return t;
  }
  function weeklyTable(schedule) {
    const rows = weeklyRows(schedule);
    return table(['Day', 'Buses'], rows.map(r => [r.day, r.times.length ? r.times.map(x => x.time + ' ' + x.stop).join('\n') : '—']));
  }
  function historyTable(promise, f) {
    const rows = historyRows(promise, f);
    if (!rows.length) return text('p', 'No journeys match.', 'muted');
    return table(['Date', 'Journey', 'Scheduled', 'Stop', 'Result', 'Bus'], rows.map(r => [shown(r.date), r.journey === 'return' ? 'Home' : 'Morning', shown(r.scheduled), shown(String(r.stop_name || r.stop || '').split(' (')[0]), shown(r.label || r.verdict), shown(r.bus)]));
  }
  function select(label, options, value, onchange) {
    const s = document.createElement('select'); s.setAttribute('aria-label', label);
    options.forEach(([v, l]) => { const o = text('option', l); o.value = v; s.append(o); }); s.value = value; s.onchange = () => onchange(s.value); return s;
  }
  function render() {
    const root = rootEl, p = data;
    const status = text('div', null, 'bus-section'); status.append(text('h3', 'Live status'));
    const grid = text('div', null, 'bus-status-grid'); grid.append(statusCard('Morning bus', p.morning), statusCard('Bus home', p.home)); status.append(grid);
    const summary = p.promise && p.promise.attributes && p.promise.attributes.summary; if (summary) status.append(text('p', summary, 'muted'));
    const week = text('div', null, 'bus-section card'); week.append(text('h3', 'Weekly timetable'), weeklyTable(p.schedule));
    const closed = closedRows(p.schedule); if (closed.length) week.append(text('p', 'Closed: ' + closed.map(c => c.join(' · ')).join('; '), 'muted'));
    const hist = text('div', null, 'bus-section card'); hist.append(text('h3', 'Journey history'));
    const body = text('div'); const redraw = () => body.replaceChildren(historyTable(p.promise, filter));
    hist.append(select('Journey', [['all','All journeys'],['morning','Morning'],['return','Home']], filter.journey, v => { filter.journey = v; redraw(); }),
      select('Result', [['all','All results'],['kept','Double-decker kept'],['broken','Single-decker'],['unknown','Unknown'],['no_bus','No bus seen']], filter.verdict, v => { filter.verdict = v; redraw(); }), body);
    redraw();
    const types = text('div', null, 'bus-section card'); types.append(text('h3', 'Bus types'), text('div', null, 'bus-types-body'));
    root.replaceChildren(status, week, hist, types);
    loadTypes(types.children[1]);
  }
  async function loadTypes(target) {
    target.replaceChildren();
    try {
      const d = await tools.api('bus/types'); const unknown = d.unknown || d.unknown_codes || [];
      if (!Array.isArray(unknown) || !unknown.length) { target.append(text('p', 'No unclassified buses to show.', 'muted')); return; }
      target.append(text('p', 'Choose the type of a bus that has not been classified yet.', 'muted'));
      for (const entry of unknown) {
        const code = String(entry && typeof entry === 'object' ? (entry.code || entry.vehicle || '') : entry); if (!code) continue;
        const row = text('div', null, 'bus-entity-row'); row.append(text('span', code, 'bus-entity-label'));
        const note = text('span', '', 'muted');
        row.append(select('Type of ' + code, [['','Choose type'],['single','Single-decker'],['double','Double-decker']], '', async v => {
          if (!v) return;
          try { await tools.api('bus/types', tools.json('POST', {code, deck: v})); await loadTypes(target); } catch (e) { note.textContent = e.message || 'Could not save this answer.'; }
        }), note); target.append(row);
      }
    } catch (e) { target.append(text('p', e.message || 'Bus types are unavailable.', 'muted')); }
  }
  async function load(force) {
    if (!force && Date.now() - lastLoad < 30000) return;
    lastLoad = Date.now(); data = await tools.api('bus/page');
  }
  async function start(root, helpers) {
    if (mounted) return; if (loading) return loading;
    tools = helpers; rootEl = root;
    loading = (async () => {
      root.textContent = 'Loading the bus information…';
      try { await load(true); render(); mounted = true; }
      catch (error) {
        root.replaceChildren(text('p', error.message || 'The bus information is unavailable.', 'muted'));
        const retry = text('button', 'Try again', 'btn btn-outline'); retry.type = 'button'; retry.onclick = () => start(root, helpers); root.append(retry);
      } finally { loading = null; }
    })();
    return loading;
  }
  async function refresh() {
    if (!mounted || Date.now() - lastLoad < 30000) return;
    try { await load(true); const active = document.activeElement; if (!active || !rootEl.contains || !rootEl.contains(active)) render(); } catch (_) {}
  }
  window.IHBusDashboard = {start, refresh, statusFields, weeklyRows, closedRows, historyRows};
})();
