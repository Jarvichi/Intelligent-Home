/* AI Layer page: health line, tabs, tools menu and the Today tab. Reads api/status and api/today; text is always set with textContent. */
(() => {
  'use strict';
  const base = location.pathname.endsWith('/') ? location.pathname : location.pathname + '/';
  const $ = (id) => document.getElementById(id);
  const services = $('services');
  let seq = 0, shown = '';

  const el = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; };
  const num = (v) => (typeof v === 'number' && isFinite(v) ? v : null);
  const clock = (t) => t.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit' });

  IHUI.ihTabs($('tabs'), [$('panel-today'), $('panel-history')]);

  /* ---------- health ---------- */
  function setHealth(ok, chip, line, problem) {
    const health = $('health');
    health.setAttribute('label', chip);
    health.setAttribute('status', ok ? 'ok' : 'failed');
    $('checked').textContent = line;
    $('checked').dataset.state = ok ? 'current' : 'unavailable';
    $('health-error').hidden = ok;
    if (!ok) $('health-error').setAttribute('message', problem);
  }

  async function loadStatus(mine) {
    try {
      const r = await fetch(base + 'api/status', { cache: 'no-store' });
      if (!r.ok) throw new Error('status ' + r.status);
      const j = await r.json();
      if (!j || typeof j.healthy !== 'boolean') throw new Error('unexpected response');
      if (mine !== seq) return;
      const when = 'checked ' + clock(new Date(j.checked_at < 1e12 ? j.checked_at * 1000 : j.checked_at));
      if (j.healthy) setHealth(true, 'Running', 'Running · ' + when);
      else setHealth(false, 'Not running', 'Not running · ' + when, 'The service did not answer. Check the add-on log in Home Assistant, then check again.');
    } catch (e) {
      if (mine !== seq) return;
      setHealth(false, 'Not reachable', 'Unknown · tried ' + clock(new Date()), 'This page could not reach the add-on. Check it is started, then check again.');
    }
  }

  /* ---------- Today ---------- */
  const STATE = { test: ['warning', 'Test mode'], off: ['off', 'Off'], paused: ['warning', 'Paused'] };
  function stateOf(r) {
    if (r.state !== 'off' && r.health && r.health.state === 'cooling_down') return 'paused';
    return STATE[r.state] ? r.state : '';
  }
  function stateText(r) {
    const s = stateOf(r);
    if (!s) return '';
    const until = s === 'paused' ? num(r.health.until) : null;
    return STATE[s][1] + (until === null ? '' : ' until ' + clock(new Date(until * 1000)));
  }
  const usedText = (r) => (num(r.used) === null || num(r.cap) === null ? 'No daily limit' : r.used + ' of ' + r.cap + ' ' + (r.unit || 'calls'));

  function nameCell(r) {
    const wrap = el('span', 'svc-name', r.name), s = stateOf(r);
    if (s) {
      const chip = document.createElement('ih-chip');
      chip.setAttribute('status', STATE[s][0]); chip.setAttribute('label', stateText(r));
      wrap.append(' ', chip);
    }
    return wrap;
  }
  function usedCell(r) {
    const wrap = el('span', 'svc-used', usedText(r)), used = num(r.used), cap = num(r.cap);
    if (used !== null && cap) {
      const bar = el('progress');
      bar.max = cap; bar.value = Math.min(used, cap);
      bar.setAttribute('aria-label', r.name + ' allowance used');
      wrap.append(bar);
    }
    return wrap;
  }

  services.rowId = (r) => r.name;
  services.columns = [
    { key: 'name', label: 'Service', primary: true, render: nameCell, text: (r) => r.name, sortValue: (r) => r.name },
    // text() is what a phone card shows, so an abnormal state is named there too.
    { key: 'used', label: 'Used today', render: usedCell, text: (r) => usedText(r) + (stateText(r) ? ' · ' + stateText(r) : ''), sortValue: (r) => num(r.used) },
    { key: 'score', label: 'Answer score', chip: true, render: (r) => (num(r.score) !== null ? r.score + '%' : r.model ? 'Not scored' : ''), sortValue: (r) => num(r.score) },
    { key: 'model', label: 'Model', render: (r) => r.model || '–', sortValue: (r) => r.model || '' }
  ];
  services.detail = (r) => {
    const h = r.health;
    return h && h.failed > 0 ? el('p', 'ih-metadata', h.failed + ' of the last ' + h.calls + ' calls failed.') : null;
  };

  function showToday(rows, subtitle) {
    $('today-loading').hidden = true;
    $('today-error').hidden = rows !== null;
    services.hidden = rows === null;
    $('today-sub').hidden = rows === null;
    if (rows === null) { shown = ''; return; }
    $('today-sub').textContent = subtitle;
    const key = JSON.stringify(rows);
    if (key !== shown) { shown = key; services.rows = rows; }   // unchanged data: keep focus, sort menu and open cards
  }

  async function loadToday(mine) {
    try {
      const r = await fetch(base + 'api/today', { cache: 'no-store' });
      if (!r.ok) throw new Error('today ' + r.status);
      const j = await r.json();
      if (mine !== seq) return;
      const rows = (Array.isArray(j.rows) ? j.rows : []).filter((x) => x && typeof x.name === 'string' && x.name);
      $('mode-chip').setAttribute('mode', j.mode === 'test' || j.mode === 'stopped' ? j.mode : 'live');
      $('mode-chip').setAttribute('label', j.mode === 'stopped' ? 'Stopped' : 'Test mode');
      $('mode-chip').setAttribute('explain', j.mode === 'stopped' ? 'The stop switch is on, so no AI service is asked.' : 'Nothing is sent to any AI. Turn off shadow in the add-on settings to go live.');
      showToday(rows, typeof j.subtitle === 'string' ? j.subtitle : '');
    } catch (e) {
      if (mine === seq) showToday(null);
    }
  }

  function refresh() {
    const mine = ++seq;
    loadStatus(mine);
    loadToday(mine);
  }
  function checkAgain() { refresh(); window.dispatchEvent(new Event('ih-check')); }

  document.querySelector('ih-tools-menu').addEventListener('ih-action', (e) => { if (e.detail.action === 'check') checkAgain(); });
  $('health-error').addEventListener('retry', checkAgain);
  $('today-error').addEventListener('retry', refresh);
  refresh();
  setInterval(refresh, 30000);
})();
