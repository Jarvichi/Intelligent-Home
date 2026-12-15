/* One page per job: /job?name=<plugin>. Overview from api/jobs, then job-specific results. Every value is rendered with textContent. */
(() => {
  'use strict';
  const L = window.JobsLogic;
  const $ = (id) => document.getElementById(id);
  const name = new URLSearchParams(location.search).get('name') || '';
  async function getJson(path) { const r = await fetch(path, { headers: { Accept: 'application/json' }, cache: 'no-store' }); if (!r.ok) throw new Error(String(r.status)); return r.json(); }
  const lines = (rows) => rows.flatMap((t) => [document.createTextNode(t), document.createElement('br')]);
  const when = (ms, now) => (ms === null || ms === undefined ? 'Not reported' : L.formatWhen(ms, now) || 'Not reported');

  // Job-specific results: name -> { api, render(json) -> {state, rows, note} }. Jobs not listed show the note below.
  const RESULTS = {
    apple_music: {
      api: 'api/playlists',
      render: (j) => {
        const rows = j.available && Array.isArray(j.rows) ? j.rows : [];
        return { state: rows.length ? rows.length + ' playlist' + (rows.length === 1 ? '' : 's') + ' stored.' : 'No data: no playlist has arrived yet.',
          rows: rows.map((r) => r.name + ': ' + r.songs + ' songs, received ' + new Date(r.updated * 1000).toLocaleString()),
          note: 'Playlists your iPhone Shortcut has sent. A playlist sent again replaces the old copy. Names and song counts only.' };
      }
    },
    plan_check: {
      api: 'api/plan-check',
      render: (j) => {
        const rows = j.available && Array.isArray(j.rows) ? j.rows : [];
        return { state: rows.length ? '' : 'No data: no plan has been checked yet.',
          rows: rows.map((r) => r.month + ' ' + r.agent + ': ' + r.plans + ' plans, ' + r.with_miss + ' name a missing entity, ' + r.claimed_miss + ' claim one, ' + r.unconfirmed + ' UNCONFIRMED, ' + r.reviewed + ' reviewed'),
          note: 'Per AI and month: plans checked, plans naming a Home Assistant entity that does not exist (including ones that propose a new one), plans claiming an entity that does not exist, plans that said UNCONFIRMED, plans reviewed. Counts only.' };
      }
    },
    property_alert: {
      note: 'The saved search (area, radius, price, bedrooms) and the pause switch are edited on the Data add-on, Property tab.'
    }
  };

  function overview(job, now) {
    const mode = job.mode === 'live' ? 'live' : job.mode === 'off' ? 'off' : 'dry';
    const last = L.lastMs(job, now), next = L.nextMs(job);
    const kv = [['Kind', L.kindLabel(job.kind)], ['Mode', L.modeLabel(mode)], ['Why', L.whyText(job.why)], ['Schedule', L.scheduleText(job)],
      ['Last run', when(last, now)], ['Next run', when(next, now)], ['Runs', job.runs == null ? 'Not reported' : String(job.runs)],
      ['Errors', job.errors == null ? 'Not reported' : String(job.errors)], ['Last error', job.last_error ? String(job.last_error) : 'None']];
    $('ov').replaceChildren(...kv.flatMap(([k, v]) => { const dt = document.createElement('dt'), dd = document.createElement('dd'); dt.textContent = k; dd.textContent = v; return [dt, dd]; }));
  }

  async function load() {
    $('title').textContent = name || 'Job';
    document.title = (name || 'Job') + ' · Intelligent Home';
    try {
      const j = await getJson('api/jobs');
      const job = (j.jobs || []).find((x) => x && x.name === name);
      const checked = typeof j.checked_at === 'number' ? (j.checked_at < 1e12 ? j.checked_at * 1000 : j.checked_at) : Date.now();
      if (!job) { $('ov-state').textContent = 'No job with this name. It may be switched off or renamed.'; }
      else { $('ov-state').textContent = ''; overview(job, checked); }
    } catch (e) { $('ov-state').textContent = 'Could not read the job. Try again in a moment.'; }
    const spec = RESULTS[name];
    if (!spec || !spec.api) { $('res-state').textContent = spec ? '' : 'No extra results for this job yet.'; $('res-note').textContent = spec ? spec.note : ''; return; }
    try {
      const out = spec.render(await getJson(spec.api));
      $('res-state').textContent = out.state; $('res-rows').replaceChildren(...lines(out.rows)); $('res-note').textContent = out.note;
    } catch (e) { $('res-state').textContent = 'Could not read the results.'; }
  }
  load();
  setInterval(() => { if (!document.hidden) load(); }, 30000);
})();
