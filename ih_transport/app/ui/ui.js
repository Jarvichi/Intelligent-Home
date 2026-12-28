(() => {
  'use strict';
  const $ = s => document.querySelector(s);
  const el = (tag, text, cls) => { const n = document.createElement(tag); if (text != null) n.textContent = text; if (cls) n.className = cls; return n; };
  const fields = {
    bus: [['outbound','Outbound entity'],['return','Return entity'],['promise','Promise entity'],['schedule','Schedule entity']],
    flight: [],
    rail: [['origin','From station'],['destination','To station']]
  };
  const tabs = {buses:'bus',trains:'rail',cars:null,flights:'flight',settings:null};
  const labels = {bus:'bus journey',rail:'train route',flight:'flight'};
  const busFields = [['operator_ref','Operator reference'],['line_ref','Line reference'],['sweep_stop','Outbound stop reference'],['promise_stop','Promise stop reference'],['direction','Direction'],['morning_entity','Outbound entity'],['publish_entity','Return entity'],['promise_entity','Promise entity'],['schedule_entity','Schedule entity']];
  const importedKeys = new Set(['operator_ref','line_ref','presence_entity','direction','stops','schedule','closed','route_stops','route_polyline','start_before_min','shadow_after_min','dm_when_eta_min','avg_speed_kmh','road_factor','stale_min','sweep_start','sweep_end','sweep_km','sweep_stop','promise_stop','keep_days','seconds','poll_seconds','operator_name','ai_order','ai_retry_days','return_leg','return_route_stops','publish_entity','morning_entity','promise_entity','schedule_entity','publish_name','morning_name','publish_interval','promise_rows','return_row_prefix','direction_label']);
  let flightPollAt = 0, active = 'buses', items = [], overview = null, editing = null, kind = 'bus', vehiclePollAt = 0;
  async function api(path, options) {
    const response = await fetch('api/' + path, options);
    let data; try { data = await response.json(); } catch (_) { throw new Error('The service returned an unexpected response.'); }
    if (!response.ok) { const err = new Error(data.error || 'The request could not be completed.'); err.data = data; throw err; }
    return data;
  }
  const json = (method, body) => ({method,headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
  function message(where, text) { $(where).textContent = text || ''; }
  let stations = [], stationLoading = null;
  const stationLabel = station => station.name + ' (' + station.code + ')';
  function stationCode(value) {
    const text = value.trim();
    if (!text) return '';
    const match = stations.find(s => stationLabel(s).toLowerCase() === text.toLowerCase() || s.code.toLowerCase() === text.toLowerCase());
    if (match) return match.code;
    const names = stations.filter(s => s.name.toLowerCase() === text.toLowerCase());
    if (names.length === 1) return names[0].code;
    if (/^[a-z]{3}$/i.test(text)) return text.toUpperCase();
    throw new Error('Choose a station from the suggestions.');
  }
  function stationName(code) { const station = stations.find(s => s.code === code); return station ? stationLabel(station) : code || ''; }
  function loadStations() {
    if (stations.length) return Promise.resolve();
    if (!stationLoading) stationLoading = api('rail/stations').then(data => {
      if (!Array.isArray(data.stations) || !data.stations.length) throw new Error('No stations were returned.');
      stations = data.stations;
      render();
    }).catch(e => { message('#rail-status', 'Station lookup: ' + e.message); throw e; }).finally(() => { stationLoading = null; });
    return stationLoading;
  }
  function stationInput(input) {
    const options = el('div', null, 'station-options');
    const status = el('span', '', 'station-hint');
    status.setAttribute('role', 'status');
    input.setAttribute('autocomplete', 'off');
    input.insertAdjacentElement('afterend', options);
    options.insertAdjacentElement('afterend', status);
    options.hidden = true;
    let matches = [], selected = -1;
    function close() { options.hidden = true; input.setAttribute('aria-expanded', 'false'); }
    function choose(station) { input.value = stationLabel(station); status.textContent = ''; close(); input.focus(); }
    function update() {
      options.replaceChildren(); selected = -1;
      const query = input.value.trim().toLowerCase();
      if (!query) { status.textContent = 'Start typing to find a station.'; close(); return; }
      if (stations.some(s => stationLabel(s).toLowerCase() === query)) { status.textContent = ''; close(); return; }
      matches = stations.filter(s => s.name.toLowerCase().includes(query) || s.code.toLowerCase().includes(query)).slice(0, 8);
      if (!matches.length) { status.textContent = 'No matching stations found.'; close(); return; }
      status.textContent = 'Choose a station below.';
      for (const station of matches) {
        const button = el('button', stationLabel(station), 'station-option'); button.type = 'button';
        button.addEventListener('mousedown', event => event.preventDefault());
        button.addEventListener('click', () => choose(station)); options.append(button);
      }
      options.hidden = false; input.setAttribute('aria-expanded', 'true');
    }
    async function show() {
      status.textContent = 'Loading stations…';
      try { await loadStations(); if (document.activeElement === input) update(); }
      catch (e) { close(); status.textContent = 'Unable to load stations: ' + e.message + ' Select the field to try again.'; }
    }
    input.setAttribute('aria-expanded', 'false');
    input.addEventListener('focus', show);
    input.addEventListener('input', () => { if (stations.length) update(); else show(); });
    input.addEventListener('blur', () => setTimeout(close, 150));
    input.addEventListener('keydown', event => {
      if (event.key === 'Escape') { close(); return; }
      if (options.hidden || !matches.length) return;
      if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
        event.preventDefault(); selected = (selected + (event.key === 'ArrowDown' ? 1 : -1) + matches.length) % matches.length;
        [...options.children].forEach((button, i) => button.classList.toggle('selected', i === selected));
      } else if (event.key === 'Enter' && selected >= 0) { event.preventDefault(); choose(matches[selected]); }
    });
  }
  function showTab(name) {
    active = name;
    if (name === 'buses') IHBusDashboard.start($('#bus-dashboard'),{api,json});
    if (name === 'trains') loadStations().catch(() => {});
    if (name === 'flights') loadFlights();
    if (name === 'cars') { vehiclePollAt=Date.now(); IHVehiclePanel.refresh($('#vehicle-panel')).then(() => { if (IHVehiclePanel.hasLiveCars() && !$('#legacy-cars').dataset.initialized) $('#legacy-cars').open=false; $('#legacy-cars').dataset.initialized='true'; }); IHCarsDashboard.start($('#cars-dashboard')); }
    Object.keys(tabs).forEach(t => { $('#panel-'+t).hidden = t !== name; $('#tab-'+t).setAttribute('aria-selected', String(t === name)); });
  }
  Object.keys(tabs).forEach(t => $('#tab-'+t).addEventListener('click', () => showTab(t)));
  let entityDirectory = null;
  function loadEntities() {
    if (!entityDirectory) entityDirectory = api('entities').then(data => data.entities).catch(error => { entityDirectory = null; throw error; });
    return entityDirectory;
  }
  function formField(target, key, label, value, station, entity = false) {
    const l = el('label', label); const input = el('input'); input.name = key; input.value = value || '';
    input.placeholder = station ? 'Start typing a station name' : entity ? 'Search Home Assistant entities' : '';
    input.maxLength = 150;
    if (station) { input.value = stationName(value); }
    if (station && key === 'origin') input.required = true;
    l.append(input); target.append(l); if (station) stationInput(input);
    if (entity) IHEntityPicker.attach(input, loadEntities, {hints: [key.replace('_entity','')]});
  }
  function openEditor(k, item) {
    kind=k; editing=item || null; $('#editor-title').textContent=(item ? 'Edit ' : 'Add ') + labels[k];
    $('#item-form').elements.name.value=item?.name || ''; $('#item-fields').replaceChildren(); message('#editor-message','');
    if (k === 'flight') {
      const l = el('label', 'Callsign or flight number'); const input = el('input'); input.name = 'callsign'; input.value = item?.callsign || ''; input.maxLength = 12; input.placeholder = 'BAW123 or BA123';
      input.required = true; l.append(input); $('#item-fields').append(l);
      const dl = el('label', 'Flight date (optional)'); const di = el('input'); di.type = 'date'; di.name = 'date'; di.value = item?.date || ''; dl.append(di); $('#item-fields').append(dl);
      $('#item-fields').append(el('p', item && !item.callsign ? 'Add a callsign to track this flight.' : 'With a date the schedule (times, terminal, gate, status) is looked up from now until the day after the flight, and the live position only on the day of the flight and the day after.', 'muted'));
    }
    fields[k].forEach(([key,label]) => formField($('#item-fields'),key,label,item?.entities[key],k === 'rail',k !== 'rail'));
    $('#editor').showModal();
  }
  $('#add-bus').onclick=()=>openEditor('bus'); $('#add-rail').onclick=()=>openEditor('rail'); $('#add-flight').onclick=()=>openEditor('flight');
  $('#close').onclick=$('#cancel').onclick=()=>$('#editor').close();
  $('#item-form').onsubmit=async event=>{
    event.preventDefault(); const form=event.currentTarget; const values={};
    try { if (kind === 'rail') await loadStations(); fields[kind].forEach(([key])=>{const field=form.elements[key]; const v=field.dataset.entityId || field.value.trim(); if(v) values[key]=kind === 'rail' ? stationCode(v) : v;}); const body={kind,name:form.elements.name.value}; if(kind!=='flight') body.entities=values; if(kind==='flight') {body.callsign=form.elements.callsign.value.trim(); body.date=form.elements.date.value;} await api('items'+(editing ? '/'+editing.id : ''),json(editing ? 'PUT':'POST',body)); $('#editor').close(); await refresh(); }
    catch(e){message('#editor-message',e.message);}
  };
  function editActions(card, item) {
    const actions=el('div',null,'actions'); const edit=el('button','Edit','btn btn-outline'); edit.type='button'; edit.onclick=()=>openEditor(item.kind,item);
    const remove=el('button','Remove','btn btn-outline'); remove.type='button'; let armed=false;
    remove.onclick=async()=>{if(!armed){armed=true;remove.textContent='Confirm removal';setTimeout(()=>{armed=false;remove.textContent='Remove';},5000);return;} try{await api('items/'+item.id,{method:'DELETE'});await refresh();}catch(e){message('#message',e.message);}};
    actions.append(edit,remove); card.append(actions);
  }
  function itemCard(item) {
    const card=el('article',null,'card block'); card.append(el('h3',item.name));
    const data=(overview?.items || []).find(x=>x.id===item.id);
    const hasEntities=fields[item.kind].some(([key])=>item.entities[key]);
    if (hasEntities && !overview?.available) card.append(el('p','Home Assistant is unavailable.','muted'));
    else for (const [key,label] of fields[item.kind]) {
      if (!item.entities[key]) continue; const value=data?.values?.[key]; const row=el('div',null,'value-row');
      row.append(el('span',label.replace(' entity',''),'muted'),el('strong',value?.available ? [value.state,value.unit].filter(Boolean).join(' ') : 'Unavailable')); card.append(row);
      if (item.kind==='bus' && value?.details) { const detail=value.details; const summary=[detail.stop,detail.arrives,detail.vehicle,detail.deck,detail.note].filter(v=>typeof v==='string'||typeof v==='number').join(' · '); if(summary) card.append(el('p',summary,'muted')); }
    }
    return card;
  }
  let flightData = {}, flightsConfigured = true;
  const feet = m => Math.round(m * 3.28084).toLocaleString(), mph = k => Math.round(k * 0.621371);
  function flightRows(card, d) {
    const row = (label, text) => { const r = el('div', null, 'value-row'); r.append(el('span', label, 'muted'), el('strong', text)); card.append(r); };
    if (!d.found) { card.append(el('p', d.note || 'Not airborne or not found.', 'muted')); }
    else {
      row('Status', d.airborne ? 'Airborne' : 'On the ground');
      if (d.lat != null && d.lon != null) {
        const r = el('div', null, 'value-row'); const link = el('a', 'Open in Apple Maps'); link.href = 'https://maps.apple.com/?ll=' + encodeURIComponent(d.lat + ',' + d.lon) + '&q=' + encodeURIComponent(d.callsign || 'Flight'); link.target = '_blank'; link.rel = 'noopener noreferrer';
        r.append(el('span', 'Position', 'muted'), link); card.append(r);
      }
      if (d.altitude_m != null) row('Altitude', d.altitude_m.toLocaleString() + ' m (' + feet(d.altitude_m) + ' ft)');
      if (d.speed_kmh != null) row('Speed', d.speed_kmh + ' km/h (' + mph(d.speed_kmh) + ' mph)');
      if (d.heading_deg != null) row('Heading', d.heading_deg + '°');
      if (d.last_contact) row('Last contact', new Date(d.last_contact).toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'}));
    }
    if (d.stale) card.append(el('p', 'Older result. ' + (d.notice || ''), 'muted'));
    else if (d.notice) card.append(el('p', d.notice, 'muted'));
    if (d.updated_at) card.append(el('p', 'OpenSky, updated ' + new Date(d.updated_at * 1000).toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'}), 'muted'));
  }
  function flightBlock(card, s) {
    if (!s) card.append(el('p', 'Loading…', 'muted'));
    else if (!s.configured) card.append(el('p', 'Flight positions need the ih_data hub: set data_url and data_token in the Transport add-on settings.', 'muted'));
    else if (!s.available) card.append(el('p', 'The ih_data hub could not give a flight position just now.', 'muted'));
    else flightRows(card, s.flight);
  }
  function scheduleBlock(card, s) {
    const d = IHFlightSchedule.describe(s);
    if (d.message !== undefined) { if (d.message) card.append(el('p', d.message, 'muted')); if (d.notice) card.append(el('p', d.notice, 'muted')); return; }
    if (d.route) card.append(el('p', d.route, 'flight-route'));
    d.rows.forEach(([label, text, detail]) => { const r = el('div', null, 'value-row'); r.append(el('span', label, 'muted'), el('strong', text)); card.append(r); if (detail) card.append(el('p', detail, 'muted flight-detail')); });
    d.notes.forEach(n => card.append(el('p', n, 'muted')));
    const names = {aerodatabox: 'AeroDataBox', aviationstack: 'Aviationstack'};
    if (d.source) card.append(el('p', (names[d.source] || d.source) + (d.updated_at ? ', updated ' + new Date(d.updated_at * 1000).toLocaleTimeString([], {hour: '2-digit', minute: '2-digit'}) : ''), 'muted'));
  }
  /* Schedule first (from the day the date is set), then the live position only inside the live window (flight day and the day after, or no date). */
  function flightDetail(card, s) {
    if (!s) { card.append(el('p', 'Loading…', 'muted')); return; }
    const line = IHFlightDate.line(s); if (line) card.append(el('p', line, 'muted'));
    if (s.phase === 'past') return;
    if (s.date && s.phase !== 'undated') scheduleBlock(card, s);
    if (s.phase === 'upcoming') card.append(el('p', 'Live position shows from the flight day.', 'muted'));
    else { if (s.date) card.append(el('h4', 'Live position')); flightBlock(card, s); }
  }
  function flightCard(item) {
    const card = el('article', null, 'card block'); card.append(el('h3', item.name));
    if (!item.callsign) { card.append(el('p', 'Add a callsign to track this flight.', 'muted')); if (item.date) card.append(el('p', IHFlightDate.label(item.date), 'muted')); return card; }
    card.append(el('p', item.callsign + (item.date ? ' · ' + IHFlightDate.label(item.date) : ''), 'muted'));
    flightDetail(card, flightData[item.id]);
    return card;
  }
  async function loadFlights() {
    if (!items.some(i => i.kind === 'flight' && i.callsign)) return;
    try { const data = await api('flights'); flightsConfigured = data.configured; flightData = {}; data.flights.forEach(f => { flightData[f.id] = f; }); render(); }
    catch (e) { message('#flight-status', e.message); }
  }
  $('#flight-search').onsubmit = async event => {
    event.preventDefault(); const code = event.currentTarget.elements.callsign.value.trim(), day = event.currentTarget.elements.date.value; const root = $('#flight-result'); root.replaceChildren(); message('#flight-status', 'Looking up…');
    try {
      const s = await api('flights/status?callsign=' + encodeURIComponent(code) + (day ? '&date=' + encodeURIComponent(day) : '')); message('#flight-status', '');
      const card = el('article', null, 'card block'); card.append(el('h3', code.toUpperCase().replace(/[\s-]+/g, ''))); if (day) card.append(el('p', IHFlightDate.label(day), 'muted')); flightDetail(card, s);
      const save = el('button', 'Save this flight', 'btn btn-outline'); save.type = 'button';
      save.onclick = async () => { try { await api('items', json('POST', {kind: 'flight', name: card.querySelector('h3').textContent, callsign: code, date: day})); root.replaceChildren(); await refresh(); } catch (e) { message('#flight-status', e.message); } };
      const actions = el('div', null, 'actions'); actions.append(save); card.append(actions); root.append(card);
    } catch (e) { message('#flight-status', e.message); }
  };
  function render() {
    for(const [section,k] of [['bus','bus'],['flight','flight']]) {
      const root=$('#'+section+'-items');root.replaceChildren(); const matching=items.filter(i=>i.kind===k);
      if(!matching.length && section !== 'bus') root.append(el('p','Nothing added yet. Add one in Settings.','muted'));
      matching.forEach(i=>root.append(k==='flight' ? flightCard(i) : itemCard(i)));
    }
    const routes=$('#rail-routes'); routes.replaceChildren();
    items.filter(i=>i.kind==='rail').forEach(item=>{
      const select=el('button',null,'route-choice'); select.type='button';
      select.append(el('strong',item.name),el('span',stationName(item.entities.origin)+(item.entities.destination ? ' → '+stationName(item.entities.destination) : ''),'muted'));
      select.onclick=()=>{const f=$('#rail-search');f.elements.origin.value=stationName(item.entities.origin);f.elements.destination.value=stationName(item.entities.destination);f.requestSubmit();};
      routes.append(select);
    });
    for (const k of ['bus','rail','flight']) {
      const root = $('#config-'+k); root.replaceChildren();
      const matching = items.filter(item => item.kind === k);
      if (!matching.length) root.append(el('p', 'Nothing added yet.', 'muted'));
      for (const item of matching) {
        const row = el('div', null, 'config-item');
        const details = el('div'); details.append(el('strong', item.name));
        if (k === 'flight') details.append(el('p', item.callsign ? item.callsign + (item.date ? ' · ' + IHFlightDate.label(item.date) : '') : 'Add a callsign to track this flight.', 'muted'));
        if (k === 'rail') details.append(el('p', stationName(item.entities.origin) + (item.entities.destination ? ' → ' + stationName(item.entities.destination) : ''), 'muted'));
        row.append(details); editActions(row, item); root.append(row);
      }
    }
    const b=overview?.bus; message('#bus-state',b ? 'Bus runner: '+b.state+(b.reason ? ' — '+b.reason : '') : '');
    if(overview && !overview.rail_configured) message('#rail-status','Add the Realtime Trains token in the add-on settings to find trains.');
  }
  async function refresh(){try{const [config,view]=await Promise.all([api('items'),api('overview')]);items=config.items;overview=view;render();message('#message','');loadFlights();}catch(e){message('#message',e.message);}}
  $('#rail-search').onsubmit=async event=>{
    event.preventDefault(); const f=event.currentTarget; message('#rail-status','Finding trains…'); $('#rail-results').replaceChildren();
    try {
      await loadStations();
      const params=new URLSearchParams({from:stationCode(f.elements.origin.value),to:stationCode(f.elements.destination.value)});
      const data=await api('rail/departures?'+params);
      message('#rail-status',(data.stale ? 'Showing older results. '+(data.notice||'') : (data.cached?'Cached results. ':'Updated. '))+' '+new Date(data.updated_at*1000).toLocaleString());
      if(!data.services.length) $('#rail-results').append(el('p','No departures found.','muted'));
      const time=value=>{if(!value)return '';const d=new Date(value);return Number.isNaN(d.valueOf()) ? value : d.toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'});};
      for(const train of data.services){
        const row=el('article',null,'card train-row');
        const clock=el('strong',time(train.scheduled)||'—','train-time');
        const info=el('div',null,'train-info');
        info.append(el('strong',train.destination||'Destination unavailable'));
        const detail=[train.platform?'Platform '+train.platform:'',train.operator].filter(Boolean).join(' · ');
        if(detail) info.append(el('span',detail,'muted'));
        const status=train.cancelled?'Cancelled':train.expected && train.expected!==train.scheduled ? 'Expected '+time(train.expected) : '';
        row.append(clock,info); if(status) row.append(el('span',status,train.cancelled?'train-status cancelled':'train-status'));
        $('#rail-results').append(row);
      }
    }catch(e){message('#rail-status',e.message);}
  };
  async function busTypes(){const root=$('#bus-types');root.replaceChildren();try{const data=await api('bus/types');const unknown=data.unknown || data.unknown_codes || [];if(!Array.isArray(unknown)||!unknown.length){root.append(el('p','No unclassified buses to show.','muted'));return;}for(const entry of unknown){const code=String(typeof entry==='object' ? (entry.code || entry.vehicle || '') : entry);if(!code)continue;const row=el('div',null,'value-row');row.append(el('span',code));const select=el('select');[['','Choose type'],['single','Single-decker'],['double','Double-decker']].forEach(([v,l])=>{const option=el('option',l);option.value=v;select.append(option);});select.onchange=async()=>{if(!select.value)return;try{await api('bus/types',json('POST',{code,deck:select.value}));await busTypes();}catch(e){message('#message',e.message);}};row.append(select);root.append(row);}}catch(e){root.append(el('p',e.message,'muted'));}}
  async function busSettings(){try{const data=await api('bus/settings');const target=$('#bus-fields');target.replaceChildren();busFields.forEach(([k,l])=>formField(target,k,l,String(data[k]??''),false,k.endsWith('_entity')));}catch(e){message('#bus-settings-message',e.message);}}
  $('#bus-settings').onsubmit=async event=>{event.preventDefault();const value={};busFields.forEach(([k])=>value[k]=event.currentTarget.elements[k].dataset.entityId || event.currentTarget.elements[k].value);try{await api('bus/settings',json('PUT',value));message('#bus-settings-message','Saved.');}catch(e){message('#bus-settings-message',e.message);}};
  $('#import-bus').onclick=async()=>{message('#import-message','Reading IH Jobs settings…');try{
    let hass=window.parent?.document.querySelector('home-assistant')?.hass;
    if(!hass?.callWS) throw new Error('Open Transport inside Home Assistant to import the bus settings.');
    let addons=await hass.callWS({type:'supervisor/api',endpoint:'/addons',method:'get'});addons=addons.data||addons;const jobs=(addons.addons||[]).filter(a=>a.slug?.endsWith('_ih_jobs'));if(jobs.length!==1)throw new Error('Could not identify exactly one IH Jobs add-on.');
    let info=await hass.callWS({type:'supervisor/api',endpoint:'/addons/'+jobs[0].slug+'/info',method:'get'});info=info.data||info;const plugin=(info.options?.plugins||[]).find(p=>p.name==='bus_watch');if(!plugin)throw new Error('Could not find the bus job settings in IH Jobs.');
    let source=typeof plugin.settings==='string'?JSON.parse(plugin.settings):plugin.settings;if(!source || typeof source!=='object')throw new Error('Could not read the bus job settings.');const settings={};for(const key of importedKeys)if(source[key] !== undefined)settings[key]=source[key];
    const result=await api('bus/import',json('POST',{settings}));message('#import-message','Imported '+result.imported_files+' files and '+result.imported_bus_types+' bus type answers. Configure the BODS key and enable the Transport bus runner in add-on settings.');await busSettings();await busTypes();await refresh();
  }catch(e){message('#import-message',e.message||'Could not import the bus job.');}};
  document.querySelectorAll('#rail-search input').forEach(stationInput);
  document.querySelector('ih-tools-menu').addEventListener('ih-action', (e) => { if (e.detail.action !== 'check') return; refresh(); busTypes();
    if (active === 'buses') IHBusDashboard.refresh(); if (active === 'cars') { IHCarsDashboard.refresh(); IHVehiclePanel.refresh($('#vehicle-panel')); } });
  showTab(active);refresh();busTypes();busSettings();IHCarSettings.start($('#config-car'),$('#add-car'),()=>IHVehiclePanel.refresh($('#vehicle-panel')));
  setInterval(() => { if (active === 'cars') { IHCarsDashboard.refresh(); IHVehiclePanel.tick(); if (Date.now()-vehiclePollAt >= 30000) {vehiclePollAt=Date.now(); IHVehiclePanel.refresh($('#vehicle-panel'));} } if (active === 'buses') IHBusDashboard.refresh(); if (active === 'flights' && Date.now()-flightPollAt >= 60000) { flightPollAt=Date.now(); loadFlights(); } }, 5000);
})();
