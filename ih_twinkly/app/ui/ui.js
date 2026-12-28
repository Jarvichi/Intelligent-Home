/* Tree effects page. Talks to relative api/ URLs. Every value is written with textContent. */
(() => {
  const base = location.pathname.endsWith('/') ? location.pathname : location.pathname + '/';
  const $ = (id) => document.getElementById(id);
  const HEX = /^#[0-9a-f]{6}$/i;

  function el(tag, text, cls) {
    const e = document.createElement(tag);
    if (text !== undefined) e.textContent = text;
    if (cls) e.className = cls;
    return e;
  }
  const say = (t) => { $('msg').textContent = t || ''; };

  async function call(path, body) {
    const opts = body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) };
    const r = await fetch(base + path, opts);
    let j = {};
    try { j = await r.json(); } catch (e) { /* no body */ }
    if (!r.ok) throw new Error(j.error || ('Error ' + r.status));
    return j;
  }

  function spec() {
    const cols = [$('c1').value];
    if ($('use2').checked) cols.push($('c2').value);
    if ($('use3').checked) cols.push($('c3').value);
    return { name: $('name').value.trim(), pattern: $('pattern').value, colours: cols, speed: Number($('speed').value), smooth: Number($('smooth').value) };
  }

  function render(j) {
    const s = j.status || {};
    const pill = $('service-status');
    pill.setAttribute('status', s.reachable === false ? 'warn' : s.tree_set ? 'ok' : 'unknown');
    pill.textContent = !s.tree_set ? 'No tree set' : s.reachable === false ? 'Tree not reachable' : 'Running';
    $('mode').textContent = !s.tree_set ? 'Set tree_host in the add-on options' : s.reachable ? 'Tree is ' + (s.mode === 'off' ? 'off' : 'on (' + s.mode + ')') : 'Tree not reachable';
    $('note').textContent = s.preview_ends ? ' Preview running.' : (s.error ? ' ' + s.error : '');
    const sel = $('pattern');
    if (!sel.options.length) { for (const p of j.patterns || []) sel.appendChild(new Option(p, p)); hint(); }
    const body = $('saved');
    body.textContent = '';
    for (const e of j.effects || []) {
      const tr = document.createElement('tr');
      tr.appendChild(el('td', e.name + (e.id === j.last_applied ? ' (applied)' : '')));
      tr.appendChild(el('td', e.pattern));
      const cols = el('td');
      for (const c of e.colours || []) { const sw = el('span', '', 'tw-sw'); if (HEX.test(c)) sw.style.background = c; cols.appendChild(sw); }
      tr.appendChild(cols);
      tr.appendChild(el('td', String(e.speed)));
      tr.appendChild(el('td', e.pattern === 'fade' || e.pattern === 'rainbow' ? String(e.smooth || 5) : '-'));
      const act = el('td');
      const b1 = el('button', 'Apply', 'ih-button'); b1.type = 'button';
      b1.onclick = () => run(() => call('api/apply', { id: e.id }), 'Applied ' + e.name);
      const b2 = el('button', 'Edit', 'ih-button'); b2.type = 'button';
      b2.onclick = () => fill(e);
      const b3 = el('button', 'Delete', 'ih-button'); b3.type = 'button';
      b3.onclick = () => { if (confirm('Delete ' + e.name + '?')) run(() => call('api/delete', { id: e.id }), 'Deleted'); };
      act.append(b1, b2, b3);
      tr.appendChild(act);
      body.appendChild(tr);
    }
    $('saved-empty').hidden = (j.effects || []).length > 0;
  }

  function fill(e) {
    $('name').value = e.name; $('pattern').value = e.pattern; $('speed').value = e.speed; $('speed-n').textContent = e.speed;
    $('smooth').value = e.smooth || 5; $('smooth-n').textContent = $('smooth').value; hint();
    [1, 2, 3].forEach((n) => { const c = e.colours[n - 1]; if (c) $('c' + n).value = c; if (n > 1) $('use' + n).checked = !!c; });
    say('Editing ' + e.name + '. Save keeps the same name.');
  }

  async function load() {
    try { render(await call('api/data')); } catch (e) { say(e.message); }
  }

  async function run(fn, ok) {
    say('Working…');
    try { await fn(); say(ok); } catch (e) { say(e.message); }
    load();
  }

  let hintSeq = 0;
  async function hint() {
    const mine = ++hintSeq;
    const t = $('smooth-hint');
    const sp = spec();
    if (sp.pattern !== 'fade' && sp.pattern !== 'rainbow') { t.textContent = 'Smoothness has no effect on ' + sp.pattern + '.'; return; }
    try {
      const p = await call('api/plan', sp);
      if (mine !== hintSeq) return;
      let txt = '~' + p.steps + ' steps' + (sp.pattern === 'fade' ? ' per colour change' : ' per cycle') + ', ' + p.ups + ' updates/second';
      if (p.capped) txt += ' (limited: ' + (p.capped === 'frames' ? 'the tree holds at most 240 frames' : 'frames cannot be shorter than 20 ms') + ')';
      t.textContent = txt;
    } catch (e) { if (mine === hintSeq) t.textContent = ''; }
  }
  $('speed').oninput = () => { $('speed-n').textContent = $('speed').value; hint(); };
  $('smooth').oninput = () => { $('smooth-n').textContent = $('smooth').value; hint(); };
  $('pattern').onchange = hint;
  ['use2', 'use3'].forEach((id) => { $(id).onchange = hint; });
  document.querySelector('ih-tools-menu').addEventListener('ih-action', (e) => { if (e.detail.action === 'check') load(); });
  $('form').onsubmit = (ev) => { ev.preventDefault(); run(() => call('api/save', spec()), 'Saved'); };
  $('preview').onclick = () => run(() => call('api/preview', spec()), 'Preview running for 1 minute');
  $('stop').onclick = () => run(() => call('api/stop-preview', {}), 'Preview stopped');
  load();
  setInterval(load, 15000);
})();
