/* Native Buses tab (0.12.0). Four views: College bus (live status + usual weekly buses), Double-decker (promise record + bus types), Look up (stop or route -> next buses) and Watches (set up scheduled bus watches).
   Reads GET api/bus/page (the entities the bus job publishes), api/bus/lookup, api/bus/watch and api/bus/types. */
(() => {
  'use strict';
  const DAYS = [['mon','Monday'],['tue','Tuesday'],['wed','Wednesday'],['thu','Thursday'],['fri','Friday'],['sat','Saturday'],['sun','Sunday']];
  const VIEWS = [['college','College bus'],['promise','Double-decker'],['lookup','Look up'],['watches','Watches'],['windows','Bus windows']];
  const STATUS_FIELDS = [['stop','Stop'],['usual','Usual bus'],['arrives','Expected at stop'],['direction','Direction'],['eta_min','Minutes away'],['late_min','Minutes late'],['deck','Deck'],['vehicle','Bus'],['note','Note'],['updated','Checked']];
  const RESULTS = [['kept','Double-decker kept'],['broken','Single-decker'],['unknown','Unknown'],['no_bus','No bus seen'],['no_info','No information']];
  const BADGE = {kept:'ok', broken:'bad', unknown:'muted', no_bus:'warn', no_info:'warn'};
  let mounted = false, loading = null, rootEl = null, tools = null, lastLoad = 0, data = null, view = 'college', body = null;
  let hist = {q:'', journey:'all', verdict:'all'}, week = {q:'', journey:'all', day:'all'};
  function text(tag, value, cls) { const el = document.createElement(tag); if (value != null) el.textContent = String(value); if (cls) el.className = cls; return el; }
  function shown(v) { return v == null || v === '' ? '—' : String(v); }
  function ago(value) {
    const t = Date.parse(value); if (!isFinite(t)) return String(value);
    const m = Math.round((Date.now() - t) / 60000);
    return m < 1 ? 'just now' : m < 60 ? m + ' min ago' : m < 1440 ? Math.round(m / 60) + ' h ago' : Math.round(m / 1440) + ' d ago';
  }
  function statusFields(item) {
    const a = (item && item.attributes) || {};
    return STATUS_FIELDS.filter(([k]) => a[k] != null && a[k] !== '').map(([k, label]) => [label, k === 'updated' ? ago(a[k]) : String(a[k])]);
  }
  /* The sentence the old Transport dashboard printed under the status tile. */
  function narrative(item) {
    const a = (item && item.attributes) || {}, s = item && item.state;
    if (!item || !item.entity) return 'Not set up yet.';
    if (s == null || s === 'unavailable') return 'No answer from the bus job yet.';
    if (a.eta_min != null) {
      const t = 'The no. 30 is about ' + s + ' from ' + shown(a.stop) + ' (expected ' + shown(a.arrives) + '; the usual bus is ' + shown(a.usual) + '). Last seen near ' + shown(a.last_seen_near) + ', ' + shown(a.km_away) + ' km along the route, GPS ' + shown(a.data_age_min) + ' min old.';
      return t + (a.deck ? ' Deck: ' + a.deck + '.' : '');
    }
    if (s === 'No live data') return 'No live data. ' + shown(a.note) + ', last seen near ' + shown(a.last_seen_near) + '. Do not trust a time.';
    if (s === 'No bus yet') return 'No bus on the road yet before ' + shown(a.stop) + '.';
    if (s === 'No data') return 'The bus feed is not answering. ' + shown(a.note);
    if (s === 'Off') return 'Not watching for a bus right now.' + (a.note ? ' ' + a.note : '');
    return s + '. ' + (a.note || '');
  }
  function weeklyRows(schedule) {
    const rows = (schedule && schedule.attributes && schedule.attributes.rows) || {};
    return DAYS.map(([key, label]) => ({day: label, times: (Array.isArray(rows[key]) ? rows[key] : []).filter(x => Array.isArray(x)).map(x => ({stop: String(x[0]), time: String(x[1])}))}));
  }
  function weekTable(schedule, prefix) {
    const out = [];
    weeklyRows(schedule).forEach(r => r.times.forEach(t => {
      const back = t.stop.indexOf(prefix) === 0;
      out.push({day: r.day, journey: back ? 'To home' : 'To college', stop: back ? t.stop.slice(prefix.length) : t.stop, time: t.time});
    }));
    return out;
  }
  function closedRows(schedule) { const c = schedule && schedule.attributes && schedule.attributes.closed; return Array.isArray(c) ? c.filter(Array.isArray) : []; }
  function historyRows(promise, f) {
    const rows = (promise && promise.attributes && promise.attributes.rows) || [];
    const q = f && f.q ? String(f.q).toLowerCase() : '';
    return (Array.isArray(rows) ? rows : []).filter(r => r && (!f || !f.journey || f.journey === 'all' || r.journey === f.journey) && (!f || !f.verdict || f.verdict === 'all' || r.verdict === f.verdict)
      && (!q || [r.date, r.text, r.scheduled, r.stop_name, r.stop, r.bus, r.label].join(' ').toLowerCase().indexOf(q) >= 0))
      .sort((a, b) => String(b.date).localeCompare(String(a.date)) || String(b.scheduled).localeCompare(String(a.scheduled)));
  }
  function weekRows(schedule, prefix, f) {
    const q = f && f.q ? String(f.q).toLowerCase() : '';
    return weekTable(schedule, prefix).filter(r => (!f || f.journey === 'all' || r.journey === f.journey) && (!f || f.day === 'all' || r.day === f.day) && (!q || (r.stop + ' ' + r.time + ' ' + r.day).toLowerCase().indexOf(q) >= 0));
  }
  function table(headers, rows) {
    const t = text('table', null, 'bus-table'); const head = text('tr'); headers.forEach(h => head.append(text('th', h)));
    t.append(head); rows.forEach(cells => { const tr = text('tr'); cells.forEach(c => tr.append(c && typeof c === 'object' ? c : text('td', c))); t.append(tr); });
    const wrap = text('div', null, 'bus-tablewrap'); wrap.append(t); return wrap;
  }
  function select(label, options, value, onchange) {
    const s = document.createElement('select'); s.setAttribute('aria-label', label);
    options.forEach(([v, l]) => { const o = text('option', l); o.value = v; s.append(o); }); s.value = value; s.onchange = () => onchange(s.value); return s;
  }
  function field(label, control) { const l = text('label', null, 'bus-field'); l.append(text('span', label, 'muted'), control); return l; }
  function input(type, value, attrs) { const i = document.createElement('input'); i.type = type; i.value = value || ''; Object.keys(attrs || {}).forEach(k => i.setAttribute(k, attrs[k])); return i; }
  function button(label, cls, onclick) { const b = text('button', label, 'btn ' + (cls || 'btn-outline')); b.type = 'button'; b.onclick = onclick; return b; }
  function badge(label, kind) { const td = text('td'); td.append(text('span', label, 'bus-badge bus-badge-' + (kind || 'muted'))); return td; }
  /* Standard filter UI: full-width search, result count, labelled selects in one row, Clear in the last column. */
  function filterBar(state, selects, defaults, redraw, countEl, searchLabel) {
    const bar = text('div', null, 'bus-filter');
    const q = input('search', state.q, {'aria-label': searchLabel, placeholder: searchLabel}); q.className = 'bus-search';
    q.oninput = () => { state.q = q.value; redraw(); };
    bar.append(q, countEl);
    const grid = text('div', null, 'bus-filter-grid'); const controls = [];
    selects.forEach(([key, label, options]) => { const s = select(label, options, state[key], v => { state[key] = v; redraw(); }); controls.push([key, s]); grid.append(field(label, s)); });
    const clear = button('Clear', 'btn-outline', () => { Object.keys(defaults).forEach(k => { state[k] = defaults[k]; }); q.value = ''; controls.forEach(([k, s]) => { s.value = state[k]; }); redraw(); });
    grid.append(field(' ', clear)); bar.append(grid); return bar;
  }
  function statusCard(title, item) {
    const card = text('section', null, 'card bus-tile'); card.append(text('span', title, 'muted'));
    card.append(text('strong', !item || !item.entity ? 'Not set up' : (item.state == null ? 'Unavailable' : item.state)));
    card.append(text('p', narrative(item), 'bus-markdown'));
    const rows = statusFields(item);
    if (rows.length) { const d = text('details', null, 'bus-details'); d.append(text('summary', 'Details')); for (const [label, value] of rows) { const row = text('div', null, 'bus-entity-row'); row.append(text('span', label, 'bus-entity-label'), text('span', value, 'bus-entity-value')); d.append(row); } card.append(d); }
    return card;
  }
  function viewCollege(p) {
    const root = text('div', null, 'bus-view');
    const grid = text('div', null, 'bus-status-grid'); grid.append(statusCard('College bus', p.morning), statusCard('Bus home', p.home)); root.append(grid);
    const sec = text('div', null, 'bus-section card'); sec.append(text('h3', 'Usual weekly buses'));
    const out = text('div'); const count = text('p', '', 'muted'); const prefix = 'Bus home: ';
    const redraw = () => { const rows = weekRows(p.schedule, prefix, week); count.textContent = rows.length + (rows.length === 1 ? ' bus' : ' buses'); out.replaceChildren(rows.length ? table(['Day','Journey','Stop','Usual bus'], rows.map(r => [r.day, badge(r.journey, r.journey === 'To home' ? 'accent' : 'info'), r.stop, r.time])) : text('p', 'No buses scheduled.', 'muted')); };
    sec.append(filterBar(week, [['journey','Journey',[['all','All'],['To college','To college'],['To home','To home']]], ['day','Day',[['all','All']].concat(DAYS.map(d => [d[1], d[1]]))]], {q:'', journey:'all', day:'all'}, redraw, count, 'Filter stops or times...'), out);
    redraw();
    const closed = closedRows(p.schedule); if (closed.length) sec.append(text('p', 'No service: ' + closed.map(c => c.join(' · ')).join('; '), 'muted'));
    sec.append(text('p', 'The bus feed is only asked from 25 minutes before the usual bus until 10 minutes after it, on college days. The time is distance divided by average speed, not the timetable: expect an error of a few minutes.', 'muted'));
    root.append(sec); return root;
  }
  function viewPromise(p) {
    const root = text('div', null, 'bus-view');
    const sec = text('div', null, 'bus-section card'); sec.append(text('h3', 'Double-decker promise'));
    const summary = p.promise && p.promise.attributes && p.promise.attributes.summary; sec.append(text('p', summary || 'No record yet.', 'bus-markdown'));
    const out = text('div'); const count = text('p', '', 'muted');
    const redraw = () => {
      const rows = historyRows(p.promise, hist); count.textContent = rows.length + (rows.length === 1 ? ' journey' : ' journeys');
      out.replaceChildren(rows.length ? table(['Date','Journey','Bus','Result'], rows.map(r => [shown(r.date), r.text || ((r.journey === 'return' ? 'Home ' : 'Morning ') + shown(r.scheduled) + ' · ' + shown(String(r.stop_name || r.stop || '').split(' (')[0])), shown(r.bus), badge(shown(r.label || r.verdict), BADGE[r.verdict])])) : text('p', 'No journeys recorded yet.', 'muted'));
    };
    const filter = filterBar(hist, [['journey','Journey',[['all','All'],['morning','Morning'],['return','Home']]], ['verdict','Result',[['all','All']].concat(RESULTS)]], {q:'', journey:'all', verdict:'all'}, redraw, count, 'Filter journeys...');
    sec.append(text('h3', 'Journey history'), filter, out); redraw();
    sec.append(text('p', 'The return buses (home to the first stop, about 15 minutes after a lesson) are shown for comparison and are not counted in the percentage above.', 'muted'));
    const types = text('div', null, 'bus-section card'); const target = text('div'); types.append(text('h3', 'Record a confirmed bus type'), target);
    root.append(sec, types); loadTypes(target); return root;
  }
  async function loadTypes(target) {
    target.replaceChildren();
    try {
      const d = await tools.api('bus/types'); const unknown = d.unknown || d.unknown_codes || [];
      if (!Array.isArray(unknown) || !unknown.length) { target.append(text('p', 'No unknown bus codes right now.', 'muted')); return; }
      target.append(text('p', unknown.length + ' bus code(s) with no confirmed type. Choose single or double decker for each.', 'muted'));
      for (const entry of unknown) {
        const code = String(entry && typeof entry === 'object' ? (entry.code || entry.vehicle || '') : entry); if (!code) continue;
        const row = text('div', null, 'bus-entity-row'); row.append(text('span', code, 'bus-entity-label'));
        const note = text('span', '', 'muted');
        row.append(select('Type of ' + code, [['','Choose type'],['single','Single-decker'],['double','Double-decker'],['unknown','Unknown']], '', async v => {
          if (!v) return;
          try { await tools.api('bus/types', tools.json('POST', {code, deck: v})); await loadTypes(target); } catch (e) { note.textContent = e.message || 'Could not save this answer.'; }
        }), note); target.append(row);
      }
    } catch (e) { target.append(text('p', e.message || 'Bus types are unavailable.', 'muted')); }
  }
  /* ---------------- Look up ---------------- */
  function viewLookup() {
    const root = text('div', null, 'bus-view'); const sec = text('div', null, 'bus-section card');
    sec.append(text('h3', 'Look up a bus'), text('p', 'Pick a stop to see the next usual buses there, or enter a route number to see the buses on the road now.', 'muted'));
    const stop = select('Stop', [['','Any stop']], '', () => {}); const route = input('text', '', {'aria-label': 'Route', placeholder: 'e.g. 30', maxlength: '12'});
    const journey = select('Direction', [['','Either way'],['morning','To college'],['return','To home']], '', () => {});
    const out = text('div'); const msg = text('p', '', 'muted'); msg.setAttribute('role', 'status');
    const addStops = d => { if (stop.children.length <= 1) (d.stops || []).forEach(s => { const o = text('option', s.name); o.value = s.key; stop.append(o); }); };
    const go = async () => {
      msg.textContent = 'Looking up…';
      try {
        const q = new URLSearchParams({stop: stop.value, route: route.value.trim(), journey: journey.value});
        const d = await tools.api('bus/lookup?' + q); msg.textContent = '';
        out.replaceChildren(lookupResult(d, q.get('route'))); addStops(d);
      } catch (e) { msg.textContent = e.message || 'The lookup failed.'; }
    };
    const form = text('div', null, 'bus-lookup-form'); form.append(field('Stop', stop), field('Route', route), field('Direction', journey), field(' ', button('Look up', 'btn', go)));
    route.onkeydown = e => { if (e && e.key === 'Enter') go(); };
    sec.append(form, msg, out); root.append(sec);
    tools.api('bus/lookup').then(addStops).catch(() => {});
    return root;
  }
  function lookupResult(d, route) {
    const box = text('div', null, 'bus-results');
    box.append(text('h4', 'Next usual buses'));
    const next = d.next || [];
    box.append(next.length ? table(['When','Time','Stop','Journey'], next.map(n => [n.when + (n.closed ? ' (no service: ' + n.closed + ')' : ''), n.time, n.stop_name + (n.name ? ' · ' + n.name : ''), n.journey_label])) : text('p', 'No usual buses found for that stop.', 'muted'));
    box.append(text('p', 'These are the usual buses saved for the college runs, not a full timetable.', 'muted'));
    const line = route || (d.live && d.live.route) || '';
    box.append(text('h4', 'On the road now' + (line ? ' (route ' + line + ')' : '')));
    const live = d.live;
    if (!live) box.append(text('p', d.live_note || 'No live information.', 'muted'));
    else {
      if (live.notice) box.append(text('p', live.notice, 'muted'));
      const buses = live.buses || [];
      box.append(buses.length ? table(['Bus','Towards','Away','Seen'], buses.map(b => [shown(b.vehicle) + (b.deck ? ' (' + b.deck + ')' : ''), shown(b.destination), b.eta_min != null ? 'about ' + Math.round(b.eta_min) + ' min' : b.distance_km != null ? b.distance_km + ' km' : '—', b.age_min != null ? b.age_min + ' min ago' : '—'])) : text('p', 'No buses on that route right now.', 'muted'));
    }
    return box;
  }
  /* ---------------- Watches ---------------- */
  function viewWatches() {
    const root = text('div', null, 'bus-view'); const list = text('div', null, 'bus-section card'); const form = text('div', null, 'bus-section card');
    root.append(list, form);
    let state = null, editing = null;
    const msg = text('p', '', 'muted'); msg.setAttribute('role', 'status');
    async function load() { try { state = await tools.api('bus/watch'); draw(); } catch (e) { list.replaceChildren(text('h3', 'Scheduled watches'), text('p', e.message || 'Watches are unavailable.', 'muted')); } }
    function drawList() {
      list.replaceChildren(text('h3', 'Scheduled watches'), text('p', 'Each watch is a bus the job follows on the days you choose.', 'muted'));
      if (!state.watches.length) list.append(text('p', 'No watches yet. Add one below.', 'muted'));
      for (const w of state.watches) {
        const row = text('div', null, 'bus-entity-row'); const info = text('div');
        info.append(text('strong', w.name || (w.journey_label + ' ' + w.time)), text('div', w.journey_label + ' · ' + w.stop_name + ' · ' + w.time + ' · ' + w.days.map(d => d[0].toUpperCase() + d.slice(1)).join(', '), 'muted'));
        const acts = text('div', null, 'actions');
        acts.append(button('Edit', 'btn-outline', () => { editing = w; msg.textContent = ''; drawForm(); }));
        let armed = false; const rm = button('Remove', 'btn-outline', async () => { if (!armed) { armed = true; rm.textContent = 'Confirm removal'; return; } try { state = await tools.api('bus/watch/' + w.id, {method: 'DELETE'}); draw(); } catch (e) { msg.textContent = e.message; } });
        acts.append(rm); row.append(info, acts); list.append(row);
      }
    }
    function drawForm() {
      const w = editing; form.replaceChildren(text('h3', w ? 'Edit watch' : 'Add a watch'));
      const name = input('text', w ? w.name : '', {maxlength: '60', 'aria-label': 'Name', placeholder: 'e.g. Wednesday lesson'});
      const journey = select('Direction', [['morning','To college'],['return','To home']], w ? w.journey : 'morning', () => fillStops());
      const time = input('time', w ? w.time : '07:30', {'aria-label': 'Usual bus time'});
      const days = text('div', null, 'bus-days'); const boxes = {};
      DAYS.forEach(([k, label]) => { const c = input('checkbox', ''); c.checked = !!(w && w.days.indexOf(k) >= 0); c.setAttribute('aria-label', label); boxes[k] = c; const l = text('label', null, 'bus-day'); l.append(c, text('span', label.slice(0, 3))); days.append(l); });
      const fresh = text('div', null, 'bus-new-stop'); fresh.hidden = true;
      const stop = select('Stop', [['','Choose a stop']], '', v => { fresh.hidden = v !== '__new'; });
      const nn = input('text', '', {'aria-label': 'New stop name', placeholder: 'Stop name'}), nc = input('text', '', {'aria-label': 'New stop code', placeholder: 'Stop code (NaPTAN/ATCO)'});
      const nla = input('text', '', {'aria-label': 'Latitude', placeholder: 'Latitude e.g. 51.01'}), nlo = input('text', '', {'aria-label': 'Longitude', placeholder: 'Longitude e.g. -3.10'});
      fresh.append(nn, nc, nla, nlo);
      function fillStops() {
        const keep = w && w.journey === journey.value ? w.stop : '';
        stop.replaceChildren(); [['','Choose a stop']].concat((state.stops[journey.value] || []).map(s => [s.key, s.name]), [['__new','Add a new stop…']]).forEach(([v, l]) => { const o = text('option', l); o.value = v; stop.append(o); });
        stop.value = keep; fresh.hidden = true;
      }
      fillStops();
      const save = button(w ? 'Save changes' : 'Add watch', 'btn', async () => {
        const value = {name: name.value.trim(), days: DAYS.map(d => d[0]).filter(k => boxes[k].checked), time: time.value, journey: journey.value, stop: stop.value === '__new' ? '' : stop.value};
        if (stop.value === '__new') value.new_stop = {name: nn.value, code: nc.value, lat: nla.value, lon: nlo.value};
        try { state = await tools.api('bus/watch' + (w ? '/' + w.id : ''), tools.json(w ? 'PUT' : 'POST', value)); editing = null; msg.textContent = 'Saved.'; draw(); } catch (e) { msg.textContent = e.message || 'Could not save the watch.'; }
      });
      const actions = text('div', null, 'actions'); actions.append(save); if (w) actions.append(button('Cancel', 'btn-outline', () => { editing = null; drawForm(); }));
      form.append(field('Name', name), field('Direction', journey), field('Stop', stop), fresh, field('Usual bus time', time), field('Days', days), actions, msg,
        text('p', 'Saved in the Transport bus settings. Whichever bus job reads those settings (the Transport runner) uses them; see the add-on documentation.', 'muted'));
    }
    function draw() { drawList(); drawForm(); }
    load(); return root;
  }
  /* ---------------- Bus windows ---------------- */
  /* One table row of the bus windows: when the ih_data hub may ask the bus feed. Usual-time rows (no To) keep their minutes before/after. */
  function windowCells(r) {
    const days = (r.days || []).map(d => d[0].toUpperCase() + d.slice(1)).join(', ');
    return [r.stop ? r.stop : 'All stops', days, shown(r.start), r.end ? r.end : (r.adj ? 'usual time ' + r.adj : 'usual time')];
  }
  function viewWindows() {
    const root = text('div', null, 'bus-view'); const list = text('div', null, 'bus-section card'); const form = text('div', null, 'bus-section card');
    root.append(list, form);
    let state = null, editing = null;
    const msg = text('p', '', 'muted'); msg.setAttribute('role', 'status');
    const say = e => { msg.textContent = (e && e.message) || 'Could not save.'; const bad = e && e.data && e.data.bad; if (Array.isArray(bad) && bad.length) msg.textContent += ' Bad lines: ' + bad.join(' ; '); };
    async function load() { try { state = await tools.api('bus/windows'); draw(); } catch (e) { list.replaceChildren(text('h3', 'Bus windows'), text('p', e.message || 'Bus windows are unavailable.', 'muted')); } }
    function drawList() {
      list.replaceChildren(text('h3', 'Bus windows'), text('p', 'The times when the ih_data hub may ask the bus feed. Outside them it keeps the last answer and makes no call. Saved here and sent to the hub together.', 'muted'));
      if (state.note) list.append(text('p', state.note, 'bus-markdown'));
      if (!state.rows.length) { list.append(text('p', 'No windows: the hub may ask at any time.', 'muted')); return; }
      const rows = state.rows.map(r => {
        const acts = text('td', null, 'actions');
        acts.append(button('Edit', 'btn-outline', () => { editing = r; msg.textContent = ''; drawForm(); }));
        let armed = false; const rm = button('Remove', 'btn-outline', async () => { if (!armed) { armed = true; rm.textContent = 'Confirm removal'; return; } try { state = await tools.api('bus/windows/' + r.id, {method: 'DELETE'}); editing = null; msg.textContent = 'Saved and sent to the hub.'; draw(); } catch (e) { say(e); rm.textContent = 'Remove'; armed = false; } });
        acts.append(rm); return windowCells(r).concat([acts]);
      });
      list.append(table(['Stop', 'Days', 'From', 'To', ''], rows));
    }
    function drawForm() {
      const w = editing; form.replaceChildren(text('h3', w ? 'Edit window' : 'Add a window'));
      const stop = input('text', w ? w.stop : '', {'aria-label': 'Stop', placeholder: 'Stop code, empty = all stops', maxlength: '40', list: 'bus-window-stops'});
      const dl = text('datalist'); dl.id = 'bus-window-stops';
      const seen = {}; ['morning', 'return'].forEach(j => ((state.stops || {})[j] || []).forEach(s => { if (!seen[s.key]) { seen[s.key] = 1; const o = text('option', s.name); o.value = s.key; dl.append(o); } }));
      const start = input('time', w ? w.start : '07:00', {'aria-label': 'From'}), end = input('time', w ? w.end : '09:00', {'aria-label': 'To'});
      const days = text('div', null, 'bus-days'); const boxes = {};
      DAYS.forEach(([k, label]) => { const c = input('checkbox', ''); c.checked = !!(w && w.days.indexOf(k) >= 0); c.setAttribute('aria-label', label); boxes[k] = c; const l = text('label', null, 'bus-day'); l.append(c, text('span', label.slice(0, 3))); days.append(l); });
      const save = button(w ? 'Save changes' : 'Add window', 'btn', async () => {
        const value = {stop: stop.value.trim(), days: DAYS.map(d => d[0]).filter(k => boxes[k].checked), start: start.value, end: end.value, adj: w && !end.value ? w.adj : ''};
        try { state = await tools.api('bus/windows' + (w ? '/' + w.id : ''), tools.json(w ? 'PUT' : 'POST', value)); editing = null; msg.textContent = 'Saved and sent to the hub.'; draw(); } catch (e) { say(e); }
      });
      const actions = text('div', null, 'actions'); actions.append(save); if (w) actions.append(button('Cancel', 'btn-outline', () => { editing = null; drawForm(); }));
      form.append(dl, field('Stop', stop), field('Days', days), field('From', start), field('To (empty = usual time)', end), actions, msg);
    }
    function draw() { drawList(); drawForm(); }
    load(); return root;
  }
  function render() {
    const root = rootEl; if (!root) return;
    const tabs = text('div', null, 'bus-view-tabs'); tabs.setAttribute('role', 'tablist'); tabs.setAttribute('aria-label', 'Bus views');
    VIEWS.forEach(([key, label]) => { const b = text('button', label); b.type = 'button'; b.setAttribute('role', 'tab'); b.setAttribute('aria-selected', String(key === view)); b.onclick = () => { view = key; render(); }; tabs.append(b); });
    body = text('div', null, 'bus-body'); body.setAttribute('role', 'tabpanel');
    body.append(view === 'college' ? viewCollege(data) : view === 'promise' ? viewPromise(data) : view === 'lookup' ? viewLookup() : view === 'windows' ? viewWindows() : viewWatches());
    root.replaceChildren(tabs, body);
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
  /* Only the live views redraw on their own, and never while a control inside the tab has focus (so a form or filter is not wiped mid-typing). */
  async function refresh() {
    if (!mounted || (view !== 'college' && view !== 'promise') || Date.now() - lastLoad < 30000) return;
    try { await load(true); const active = document.activeElement; if (!active || !rootEl.contains || !rootEl.contains(active)) render(); } catch (_) {}
  }
  window.IHBusDashboard = {start, refresh, statusFields, narrative, weeklyRows, weekRows, closedRows, historyRows, windowCells};
})();
