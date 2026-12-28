'use strict';
(() => {
  const $ = s => document.querySelector(s);
  const el = (tag, text) => { const e = document.createElement(tag); if (text !== undefined) e.textContent = text; return e; };
  let url = null, busy = false, voicesKey = '';
  const ago = t => {
    if (!t) return 'never';
    const s = Math.max(0, Date.now() / 1000 - t);
    return s < 90 ? 'just now' : s < 5400 ? Math.round(s / 60) + ' min ago' : s < 129600 ? Math.round(s / 3600) + ' h ago' : Math.round(s / 86400) + ' days ago';
  };
  const setStatus = (state, text) => { const s = $('#service-status'); s.setAttribute('status', state); s.textContent = text; };
  async function load() {
    let d;
    try {
      const r = await fetch('api/status');
      if (!r.ok) throw new Error('status ' + r.status);
      d = await r.json();
    } catch (e) { setStatus('error', 'Not reachable'); return; }
    setStatus(d.model_loaded ? 'ok' : 'warn', d.model_loaded ? 'Ready' : 'Loading the model');
    $('#f-model').textContent = d.model_loaded ? 'Loaded' : 'Loading…';
    $('#f-version').textContent = d.version;
    $('#f-port').textContent = String(d.wyoming_port);
    $('#f-voice').textContent = d.default_voice;
    $('#f-speed').textContent = String(d.speed);
    $('#f-count').textContent = String(d.requests) + (d.tries ? ' (plus ' + d.tries + ' tried here)' : '');
    $('#f-last').textContent = d.requests ? ago(d.last_request) + (d.last_voice ? ' (' + d.last_voice + ')' : '') : 'none yet';
    const key = d.voices.map(v => v.name + v.language).join('|') + '|' + d.default_voice;
    if (key !== voicesKey) {
      voicesKey = key;
      const sel = $('#t-voice'), keep = sel.value, rows = $('#voices');
      sel.replaceChildren(); rows.replaceChildren();
      d.voices.forEach(v => {
        sel.append(new Option(v.name + ' (' + v.language + ')', v.name));
        const tr = el('tr'); tr.append(el('td', v.name + (v.name === d.default_voice ? ' (default)' : '')), el('td', v.language)); rows.append(tr);
      });
      sel.value = [...sel.options].some(o => o.value === keep) ? keep : d.default_voice;
      $('#v-empty').hidden = d.voices.length > 0;
      $('#t-go').disabled = busy || d.voices.length === 0;
    }
  }
  $('#try').onsubmit = async ev => {
    ev.preventDefault();
    if (busy) return;
    busy = true; $('#t-go').disabled = true; $('#t-msg').textContent = 'Working…';
    try {
      const r = await fetch('api/try', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({text: $('#t-text').value, voice: $('#t-voice').value})});
      if (!r.ok) { const j = await r.json().catch(() => ({})); throw new Error(j.error || 'That did not work.'); }
      const blob = await r.blob();
      if (url) URL.revokeObjectURL(url);
      url = URL.createObjectURL(blob);
      const a = $('#t-audio'); a.src = url; a.hidden = false;
      $('#t-msg').textContent = 'Done.';
      try { await a.play(); } catch (e) { $('#t-msg').textContent = 'Done. Press play to listen.'; }
    } catch (e) { $('#t-msg').textContent = e.message; }
    busy = false; $('#t-go').disabled = false;
    load();
  };
  $('#t-text').oninput = () => { $('#t-left').textContent = (200 - $('#t-text').value.length) + ' characters left'; };
  document.querySelector('ih-tools-menu').addEventListener('ih-action', (e) => { if (e.detail.action === 'check') load(); });
  load();
  setInterval(load, 10000);
})();
