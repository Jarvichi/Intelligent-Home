/* Property tab: the homes the saved Rightmove search returns (kept answer, no upstream call on open), the saved search form and the alert pause switch.
   Every value is rendered with textContent. The area typed here is sent only to this add-on's own endpoints. */
(() => {
  const base = location.pathname.endsWith('/') ? location.pathname : location.pathname + '/';
  const $ = (id) => document.getElementById(id);
  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
  const tabs = $('main-tabs');
  if (!tabs || !$('panel-property')) return;
  if (window.IHUI && IHUI.ihTabs) IHUI.ihTabs(tabs, [$('panel-status'), $('panel-property')]);

  const LINK = 'https://www.rightmove.co.uk/properties/', MEDIA = 'https://media.rightmove.co.uk';
  const money = (v) => typeof v === 'number' && isFinite(v) ? '£' + Math.round(v).toLocaleString('en-GB') : '–';
  const day = (iso) => {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || '');
    if (!m) return '–';
    return new Date(+m[1], +m[2] - 1, +m[3]).toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' });
  };
  const ago = (t) => {
    const s = Math.max(0, Math.round(Date.now() / 1000 - t));
    return s < 90 ? 'just now' : s < 5400 ? Math.round(s / 60) + ' min ago' : s < 172800 ? (s / 3600).toFixed(1) + ' h ago' : Math.round(s / 86400) + ' days ago';
  };
  const statusOf = (r) => r.update === 'price_reduced' ? 'Price cut' : r.update === 'new' ? 'New' : 'Listed';
  const safeLink = (u) => typeof u === 'string' && u.startsWith(LINK) && /^[0-9]+$/.test(u.slice(LINK.length));

  async function getJson(path) {
    const r = await fetch(base + path, { cache: 'no-store' });
    if (!r.ok) throw new Error(String(r.status));
    return r.json();
  }
  async function post(path, body) {
    const r = await fetch(base + path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body || {}) });
    let j = {};
    try { j = await r.json(); } catch (e) { j = {}; }
    if (!r.ok || j.ok === false) throw new Error(j.error || 'Request failed (' + r.status + ').');
    return j;
  }

  /* ---------- table ---------- */
  const table = $('prop-table'), panel = $('prop-filter');
  table.columns = [
    { key: 'address', label: 'Address', primary: true },
    { key: 'price', label: 'Price', searchable: false, sortValue: (r) => r.price === null ? -1 : r.price, render: (r) => r.price_text || money(r.price) },
    { key: 'beds', label: 'Beds', searchable: false, sortValue: (r) => r.beds === null ? -1 : r.beds, render: (r) => r.beds === null ? '–' : String(r.beds) },
    { key: 'type', label: 'Type', render: (r) => r.type || '–' },
    { key: 'added', label: 'Added', searchable: false, sortValue: (r) => r.added || '', render: (r) => day(r.added) },
    { key: 'status', label: 'Status', render: (r) => r.statusText },
    { key: 'link', label: 'Rightmove', searchable: false, render: (r) => {
      if (!safeLink(r.url)) return '–';
      const a = el('a', '', 'Open'); a.href = r.url; a.target = '_blank'; a.rel = 'noopener noreferrer'; return a;
    } }
  ];
  table.rowId = (r) => r.id;
  table.detail = (r) => {
    const d = el('div', 'prop-detail');
    if (typeof r.image === 'string' && r.image.startsWith(MEDIA)) {
      const img = el('img'); img.src = r.image; img.alt = 'First photo'; img.loading = 'lazy'; img.referrerPolicy = 'no-referrer'; img.width = 320; img.height = 213; d.appendChild(img);
    }
    if (r.title) d.appendChild(el('span', '', r.title));
    if (r.baths !== null && r.baths !== undefined) d.appendChild(el('span', 'ih-metadata', r.baths + ' bathroom' + (r.baths === 1 ? '' : 's')));
    if (safeLink(r.url)) { const a = el('a', '', r.url); a.href = r.url; a.target = '_blank'; a.rel = 'noopener noreferrer'; d.appendChild(a); }
    return d;
  };
  function setFilterOptions(rows) {
    const uniq = (f) => Array.from(new Set(rows.map(f).filter((x) => x !== null && x !== undefined && x !== ''))).map(String);
    const opt = (vals) => vals.map((v) => ({ value: v, label: v }));
    const types = uniq((r) => r.type).sort(), beds = uniq((r) => r.beds).sort((a, b) => a - b), stat = uniq((r) => r.statusText).sort();
    const want = JSON.stringify([types, beds, stat]);
    if (panel._want === want) return;
    panel._want = want;
    panel.fields = [{ key: 'type', label: 'Type', options: opt(types) }, { key: 'beds', label: 'Bedrooms', options: opt(beds) }, { key: 'statusText', label: 'Status', options: opt(stat) }];
  }

  /* ---------- load and render ---------- */
  let formSet = false, current = null;
  function fillForm(s) {
    $('f-area').value = s.area || '';
    $('f-min_price').value = s.min_price || 0;
    $('f-max_price').value = s.max_price || 0;
    $('f-min_beds').value = s.min_beds || 0;
    for (const [id, vals, cur] of [['f-radius', s.radii, s.radius], ['f-added_days', s.added_choices, s.added_days]]) {
      const sel = $(id);
      sel.replaceChildren(...(vals || []).map((v) => { const o = el('option', '', String(v)); o.value = String(v); return o; }));
      sel.value = String(cur);
    }
    $('prop-search-sub').textContent = (s.source === 'page' ? 'Edited on this page; it overrides the add-on options.' : 'Using the add-on options.') +
      ' Saving a different search makes the alert treat the results as already seen (no messages).';
    $('prop-reset').hidden = s.source !== 'page';
  }
  function renderPause(s) {
    const paused = s.paused === true;
    $('prop-alert-sub').textContent = paused
      ? 'Paused: no messages are sent. New homes are still recorded as seen, so resuming does not flood you.'
      : 'On: the alert checks about twice a day and sends one Discord message per new home.';
    const b = $('prop-pause'); b.textContent = paused ? 'Resume alert' : 'Pause alert'; b.setAttribute('aria-pressed', paused ? 'true' : 'false');
  }
  function render(j, keepForm) {
    current = j;
    const s = j.settings || {};
    const rows = (Array.isArray(j.listings) ? j.listings : []).filter((r) => r && typeof r === 'object' && typeof r.id === 'string')
      .map((r) => Object.assign({}, r, { statusText: statusOf(r), beds: typeof r.beds === 'number' ? r.beds : null, price: typeof r.price === 'number' ? r.price : null }));
    const u = j.usage || {};
    $('prop-sub').textContent = 'Source: Rightmove via RapidAPI. This list is the kept answer; opening the page makes no upstream call.';
    const bits = [];
    bits.push(j.updated_at ? 'Last updated ' + new Date(j.updated_at * 1000).toLocaleString('en-GB', { weekday: 'short', day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) + ' (' + ago(j.updated_at) + ')' : 'Last updated: never (No data)');
    if (typeof u.used === 'number' && typeof u.cap === 'number') bits.push('Calls this month: ' + u.used + ' of ' + u.cap);
    if (typeof u.remaining_requests === 'number') bits.push('Plan has ' + u.remaining_requests + ' left');
    $('prop-meta').textContent = bits.join(' · ');
    const n = $('prop-notice'); n.textContent = j.notice || ''; n.hidden = !j.notice;
    table.setAttribute('empty', j.configured ? 'No data: nothing is kept for this search yet. Use Refresh now, or wait for the next alert check.' : 'No data: the property search is not set up.');
    setFilterOptions(rows);
    table.rows = rows;
    if (!keepForm || !formSet) { fillForm(s); formSet = true; }
    renderPause(s);
    $('prop-refresh').disabled = !j.configured;
  }
  async function load(keepForm) {
    try { render(await getJson('api/property'), keepForm); }
    catch (e) { $('prop-sub').textContent = 'The property page could not be loaded.'; table.rows = []; }
  }

  /* ---------- actions ---------- */
  const note = (id, text) => { $(id).textContent = text; };
  $('prop-form').addEventListener('submit', async (ev) => {
    ev.preventDefault();
    const body = { area: $('f-area').value, min_price: Number($('f-min_price').value || 0), max_price: Number($('f-max_price').value || 0), min_beds: Number($('f-min_beds').value || 0), radius: Number($('f-radius').value), added_days: Number($('f-added_days').value) };
    $('prop-save').disabled = true; note('prop-form-note', 'Saving…');
    try {
      await post('api/property/search', body);
      note('prop-form-note', 'Saved. The next alert check records this search quietly.');
      formSet = false; await load(false);
    } catch (e) { note('prop-form-note', e.message); }
    $('prop-save').disabled = false;
  });
  let armed = 0;
  $('prop-reset').addEventListener('click', async () => {
    const b = $('prop-reset');
    if (!armed) { armed = setTimeout(() => { armed = 0; b.textContent = 'Use the add-on options'; }, 4000); b.textContent = 'Tap again to confirm'; return; }
    clearTimeout(armed); armed = 0; b.textContent = 'Use the add-on options';
    try { await post('api/property/reset'); note('prop-form-note', 'Back to the add-on options.'); formSet = false; await load(false); } catch (e) { note('prop-form-note', e.message); }
  });
  $('prop-pause').addEventListener('click', async () => {
    const want = !(current && current.settings && current.settings.paused === true);
    $('prop-pause').disabled = true;
    try { await post('api/property/pause', { paused: want }); note('prop-pause-note', want ? 'Paused.' : 'Resumed.'); await load(true); } catch (e) { note('prop-pause-note', e.message); }
    $('prop-pause').disabled = false;
  });
  $('prop-refresh').addEventListener('click', async () => {
    $('prop-refresh').disabled = true; note('prop-refresh-note', 'Asking…');
    try { await post('api/property/refresh'); note('prop-refresh-note', 'Done.'); await load(true); } catch (e) { note('prop-refresh-note', e.message); }
    $('prop-refresh').disabled = !(current && current.configured);
  });

  load(false);
  $('tab-property').addEventListener('click', () => load(true));
})();
