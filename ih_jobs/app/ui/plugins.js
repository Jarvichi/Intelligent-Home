/* Plugin results page. Reads api/playlists and api/plan-check (same origin, relative). Every value is rendered with textContent. */
(() => {
  'use strict';
  const $ = (id) => document.getElementById(id);
  async function getJson(path) { const r = await fetch(path, { headers: { Accept: 'application/json' }, cache: 'no-store' }); if (!r.ok) throw new Error(String(r.status)); return r.json(); }
  const lines = (rows) => rows.flatMap((t) => [document.createTextNode(t), document.createElement('br')]);
  async function playlists() {
    let j = null;
    try { j = await getJson('api/playlists'); } catch (e) { j = null; }
    if (!j) { $('pl-state').textContent = 'Could not read the playlists.'; return; }
    const rows = j.available && Array.isArray(j.rows) ? j.rows : [];
    $('pl-state').textContent = rows.length ? rows.length + ' playlist' + (rows.length === 1 ? '' : 's') + ' stored.' : 'No data: no playlist has arrived yet.';
    $('pl-rows').replaceChildren(...lines(rows.map((r) => r.name + ': ' + r.songs + ' songs, received ' + new Date(r.updated * 1000).toLocaleString())));
  }
  async function planChecks() {
    let j = null;
    try { j = await getJson('api/plan-check'); } catch (e) { j = null; }
    if (!j) { $('pc-state').textContent = 'Could not read the plan checks.'; return; }
    const rows = j.available && Array.isArray(j.rows) ? j.rows : [];
    $('pc-state').textContent = rows.length ? '' : 'No data: no plan has been checked yet.';
    $('pc-rows').replaceChildren(...lines(rows.map((r) => r.month + ' ' + r.agent + ': ' + r.plans + ' plans, ' + r.with_miss + ' name a missing entity, ' + r.claimed_miss + ' claim one, ' + r.unconfirmed + ' UNCONFIRMED, ' + r.reviewed + ' reviewed')));
  }
  playlists(); planChecks();
  setInterval(() => { if (!document.hidden) { playlists(); planChecks(); } }, 30000);
})();
