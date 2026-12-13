/* Settings > Cars: the car list. Each car has a source (how its data reaches Home Assistant), the entities it reads and optional controls.
   Turning a car off keeps its setup but hides it from the Cars page. Several cars can use the same source. */
(() => {
  'use strict';
  const el = (tag, text, cls) => { const n = document.createElement(tag); if (text != null) n.textContent = text; if (cls) n.className = cls; return n; };
  const FIELDS = [['battery','Battery'],['fuel','Fuel'],['range','Range'],['odometer','Odometer'],['location','Location'],['charging','Charging'],['lock_state','Lock status'],['doors','Doors'],['windows','Windows'],['boot','Boot'],['bonnet','Bonnet'],['cable','Charging cable'],['charge_limit','Charge limit'],['time_to_full','Time to full'],['voltage_12v','12 V battery'],['service_due','Service due'],['oil_level','Oil level'],['history','Charging or fuel history'],
    ['status','Status text (for example charging status)'],['doors_secured','All doors locked and closed'],['door_fl','Door: front left (open sensor)'],['door_fr','Door: front right'],['door_rl','Door: rear left'],['door_rr','Door: rear right'],
    ['window_fl','Window: front left (open sensor)'],['window_fr','Window: front right'],['window_rl','Window: rear left'],['window_rr','Window: rear right'],
    ['tyre_fl','Tyre pressure: front left'],['tyre_fr','Tyre pressure: front right'],['tyre_rl','Tyre pressure: rear left'],['tyre_rr','Tyre pressure: rear right'],
    ['tyre_target_fl','Tyre target: front left'],['tyre_target_fr','Tyre target: front right'],['tyre_target_rl','Tyre target: rear left'],['tyre_target_rr','Tyre target: rear right'],
    ['since_refuel','Distance since last refuel'],['oil_change_in','Oil change in (days)'],['service_in','Service in (days)'],['allowed_mileage','Lease mileage allowed to date (miles)']];
  const ACTIONS = [['lock','Lock control (lock entity)'],['preheat','Preheat (button entity)'],['cool','Cool (button entity)']];
  const FUEL = ['electric','petrol','diesel','hybrid','unknown'];
  let root = null, dialog = null, sources = [], cars = [], editing = null, entityDirectory = null, onChange = () => {};
  async function api(path, options) {
    const response = await fetch('api/' + path, options);
    let data; try { data = await response.json(); } catch (_) { throw new Error('The service returned an unexpected response.'); }
    if (!response.ok) throw new Error(data.error || 'The request could not be completed.');
    return data;
  }
  const send = (method, body) => ({method, headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)});
  function loadEntities() {
    if (!entityDirectory) entityDirectory = api('entities').then(d => d.entities).catch(e => { entityDirectory = null; throw e; });
    return entityDirectory;
  }
  const sourceOf = id => sources.find(s => s.id === id) || {};
  function field(form, name, label, value, entity) {
    const wrap = el('label', label), input = el('input'); input.name = name; input.value = value || ''; input.maxLength = 150;
    if (entity) input.placeholder = 'Search Home Assistant entities';
    wrap.append(input); form.append(wrap);
    if (entity && window.IHEntityPicker) window.IHEntityPicker.attach(input, loadEntities, {hints: [name]});
    return input;
  }
  function openEditor(car) {
    editing = car || null;
    const form = dialog.querySelector('form'), grid = form.querySelector('.car-fields'), msg = form.querySelector('[role=status]');
    dialog.querySelector('h2').textContent = car ? 'Edit car' : 'Add car'; msg.textContent = ''; grid.replaceChildren();
    const label = el('label', 'Source'), select = el('select'); select.name = 'source';
    for (const s of sources) { const o = el('option', s.label); o.value = s.id; select.append(o); }
    select.value = car ? car.source : 'ha_entities'; label.append(select); grid.append(label);
    const note = el('p', '', 'muted car-source-note'); grid.append(note);
    field(grid, 'name', 'Name', car?.name); field(grid, 'plate', 'Registration (optional)', car?.plate);
    const fuel = el('label', 'Fuel'), fuelSelect = el('select'); fuelSelect.name = 'fuel_type';
    for (const f of FUEL) { const o = el('option', f); o.value = f; fuelSelect.append(o); }
    fuelSelect.value = car?.fuel_type || sourceOf(select.value).fuel_type || 'unknown'; fuel.append(fuelSelect); grid.append(fuel);
    const filter = field(grid, 'contains', 'Only match entities containing (optional, for example t_roc)', '', false);
    const suggest = el('button', 'Suggest entities', 'btn btn-outline'); suggest.type = 'button'; grid.append(suggest);
    for (const [key, text] of FIELDS) field(grid, 'e_' + key, text, car?.entities?.[key], true);
    for (const [key, text] of [['annual_allowance', 'Lease miles a year (optional, used when the allowed mileage sensor has none)'], ['lease_end_allowance', 'Total lease miles (optional, used when the allowed mileage sensor has none)']]) {
      const input = field(grid, key, text, car?.[key], false); input.type = 'number'; input.min = '1'; input.max = '200000'; input.step = 'any'; input.inputMode = 'decimal';
    }
    const leaseLabel = el('label', 'Lease (optional, a car lease from Money: its miles a year, dates and excess mileage rate replace the fields above)'), leaseSelect = el('select'); leaseSelect.name = 'lease_id';
    const none = el('option', 'No lease'); none.value = ''; leaseSelect.append(none);
    if (car?.lease_id) { const keep = el('option', car.lease_id); keep.value = car.lease_id; leaseSelect.append(keep); }
    leaseLabel.append(leaseSelect); grid.append(leaseLabel);
    api('cars/leases').then(d => { leaseSelect.replaceChildren(none); for (const l of d.leases) { const o = el('option', l.name); o.value = l.id; leaseSelect.append(o); } if (car?.lease_id && !d.leases.some(l => l.id === car.lease_id)) { const o = el('option', 'Lease not found (' + car.lease_id + ')'); o.value = car.lease_id; leaseSelect.append(o); } leaseSelect.value = car?.lease_id || ''; }).catch(() => {});
    for (const [key, text] of ACTIONS) field(grid, 'a_' + key, text, car?.actions?.[key], true);
    const enabled = el('label', 'Show this car on the Cars page'), box = el('input'); box.type = 'checkbox'; box.name = 'enabled'; box.checked = car ? car.enabled !== false : true; box.style.minHeight = 'auto'; box.style.width = 'auto'; enabled.append(box); grid.append(enabled);
    const describe = () => { const s = sourceOf(select.value); note.textContent = (s.where || '') + (s.confirmed === false ? ' The entity patterns for this source are guesses until checked against the real car.' : ''); };
    select.onchange = () => { describe(); if (!car) fuelSelect.value = sourceOf(select.value).fuel_type || 'unknown'; }; describe();
    suggest.onclick = async () => {
      msg.textContent = 'Looking…';
      try {
        const got = await api('cars/suggest?source=' + encodeURIComponent(select.value) + '&contains=' + encodeURIComponent(filter.value));
        let n = 0;
        for (const [k, v] of Object.entries(got.entities)) { const i = form.elements['e_' + k]; if (i && !i.value) { i.value = v; n++; } }
        for (const [k, v] of Object.entries(got.actions)) { const i = form.elements['a_' + k]; if (i && !i.value) { i.value = v; n++; } }
        msg.textContent = n ? n + ' entities filled in. Check them, then save.' : 'Nothing new found. Choose the entities yourself.';
      } catch (e) { msg.textContent = e.message; }
    };
    dialog.showModal();
  }
  async function save(event) {
    event.preventDefault(); const form = event.currentTarget, msg = form.querySelector('[role=status]');
    const entities = {}, actions = {};
    for (const [k] of FIELDS) { const v = form.elements['e_' + k].value.trim(); if (v) entities[k] = v; }
    for (const [k] of ACTIONS) { const v = form.elements['a_' + k].value.trim(); if (v) actions[k] = v; }
    const miles = {};
    for (const k of ['annual_allowance', 'lease_end_allowance']) { const v = form.elements[k].value.trim(); if (v) miles[k] = Number(v); }
    const lease = form.elements.lease_id.value; if (lease) miles.lease_id = lease;
    const body = {...miles, source: form.elements.source.value, name: form.elements.name.value, plate: form.elements.plate.value, fuel_type: form.elements.fuel_type.value, entities, actions, enabled: form.elements.enabled.checked, images: editing?.images || {}};
    try { await api('cars/config' + (editing ? '/' + editing.id : ''), send(editing ? 'PUT' : 'POST', body)); dialog.close(); await load(); onChange(); }
    catch (e) { msg.textContent = e.message; }
  }
  async function toggle(car) {
    const body = Object.assign({}, car, {enabled: car.enabled === false}); delete body.id;
    try { await api('cars/config/' + car.id, send('PUT', body)); await load(); onChange(); } catch (e) { root.prepend(el('p', e.message, 'muted')); }
  }
  async function remove(car) {
    if (!window.confirm('Remove ' + car.name + '? Its setup is deleted.')) return;
    try { await api('cars/config/' + car.id, {method: 'DELETE'}); await load(); onChange(); } catch (e) { root.prepend(el('p', e.message, 'muted')); }
  }
  function draw() {
    root.replaceChildren();
    if (!cars.length) root.append(el('p', 'No cars yet. Add one and choose how its data reaches Home Assistant.', 'muted'));
    const ranked = window.IHVehiclePanel ? window.IHVehiclePanel.orderedCars(cars.filter(x => x.enabled !== false)) : [];
    for (const car of cars) {
      const row = el('div', null, 'config-item'), info = el('div'), actions = el('div', null, 'actions');
      info.append(el('strong', car.name), el('p', sourceOf(car.source).label || car.source, 'muted'));
      if (car.enabled === false) info.append(el('span', 'Off', 'badge'));
      const on = el('button', car.enabled === false ? 'Turn on' : 'Turn off', 'btn btn-outline'), edit = el('button', 'Edit', 'btn btn-outline'), del = el('button', 'Remove', 'btn btn-outline');
      for (const b of [on, edit, del]) b.type = 'button';
      on.onclick = () => toggle(car); edit.onclick = () => openEditor(car); del.onclick = () => remove(car);
      const at = ranked.indexOf(ranked.find(x => x.id === car.id));
      if (ranked.length > 1 && at >= 0) for (const [label, step, text] of [['up', -1, '▲'], ['down', 1, '▼']]) {
        const mv = el('button', text, 'btn btn-outline'); mv.type = 'button'; mv.disabled = at + step < 0 || at + step >= ranked.length;
        mv.setAttribute('aria-label', 'Move ' + car.name + ' ' + label + ' on the Cars page'); mv.onclick = () => { window.IHVehiclePanel.moveCar(car.id, step, ranked); draw(); onChange(); }; actions.append(mv);
      }
      if (window.IHVehiclePanel && car.enabled !== false) {
        const isMine = window.IHVehiclePanel.getMine() === car.id, mine = el('button', isMine ? '★ My car' : '☆ Make my car', 'btn btn-outline'); mine.type = 'button';
        mine.setAttribute('aria-pressed', String(isMine)); mine.title = isMine ? 'This car opens first on this device. Tap to undo.' : 'Open this car first on this device.';
        mine.onclick = () => { window.IHVehiclePanel.setMine(isMine ? '' : car.id); draw(); }; actions.append(mine);
      }
      actions.append(on, edit, del); row.append(info, actions); root.append(row);
    }
  }
  async function load() { const data = await api('cars/config'); cars = data.cars; sources = data.sources; draw(); }
  function start(target, addButton, changed) {
    root = target; onChange = changed || onChange;
    dialog = el('dialog'); dialog.setAttribute('aria-labelledby', 'car-editor-title');
    dialog.innerHTML = '<form><div class="section-head"><h2 id="car-editor-title">Add car</h2><button type="button" class="icon" aria-label="Close">×</button></div><div class="car-fields form-grid"></div><p role="status"></p><div class="actions end"><button type="button" class="btn btn-outline" data-cancel>Cancel</button><button class="btn" type="submit">Save</button></div></form>';
    (document.querySelector('main') || document.body).append(dialog);
    dialog.querySelector('.icon').onclick = dialog.querySelector('[data-cancel]').onclick = () => dialog.close();
    dialog.querySelector('form').onsubmit = save;
    addButton.onclick = () => openEditor(null);
    return load().catch(e => { root.replaceChildren(el('p', e.message, 'muted')); });
  }
  window.IHCarSettings = {start, reload: load};
})();
