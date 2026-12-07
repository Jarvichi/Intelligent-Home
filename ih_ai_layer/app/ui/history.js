/* Outside AI job history. Admin ingress only. Every value is rendered with textContent. */
(() => {
  const base = location.pathname.endsWith('/') ? location.pathname : location.pathname + '/';
  const $ = (id) => document.getElementById(id);
  const list = $('hist-list'), detail = $('hist-detail'), only = $('hist-flagged');
  function el(tag, text, cls) { const e = document.createElement(tag); if (text !== undefined) e.textContent = text; if (cls) e.className = cls; return e; }
  async function post(id, what, body) {
    const r = await fetch(base + 'api/jobs/' + encodeURIComponent(id) + '/' + what, { method: 'POST', body: JSON.stringify(body) });
    return r.ok;
  }
  function btn(text, fn) { const b = el('button', text); b.type = 'button'; b.addEventListener('click', fn); return b; }
  async function open(id) {
    const r = await fetch(base + 'api/jobs/' + encodeURIComponent(id), { cache: 'no-store' });
    if (!r.ok) { detail.textContent = 'Could not load this job.'; detail.hidden = false; return; }
    const j = await r.json();
    detail.replaceChildren(el('h3', j.title || j.id), el('p', [j.time, j.to && 'to ' + j.to, j.ai && 'answered by ' + j.ai, j.status].filter(Boolean).join(' · '), 'ih-metadata'));
    detail.appendChild(el('b', 'Prompt')); detail.appendChild(el('pre', j.prompt || '(none)'));
    detail.appendChild(el('b', 'Answer')); detail.appendChild(el('pre', j.response || '(none)'));
    const tries = Array.isArray(j.attempts) ? j.attempts : [];
    if (tries.length) { detail.appendChild(el('b', 'Tries')); const ul = el('ul'); for (const t of tries) ul.appendChild(el('li', [t.ai, t.result, t.error, t.seconds != null && t.seconds + 's'].filter(Boolean).join(' · '))); detail.appendChild(ul); }
    const times = ['queued_at', 'sent_at', 'answered_at'].filter((k) => j[k]).map((k) => k.replace('_at', '') + ' ' + j[k]).join(' · ');
    if (times) detail.appendChild(el('p', times, 'ih-metadata'));
    if (j.verdict) { detail.appendChild(el('b', 'Claude verdict')); detail.appendChild(el('pre', j.verdict)); }
    const note = el('textarea'); note.rows = 3; note.maxLength = 2000; note.value = j.note || ''; note.setAttribute('aria-label', 'Your note');
    detail.appendChild(note);
    detail.appendChild(btn('Save note', async () => { await post(id, 'note', { note: note.value }); load(); }));
    detail.appendChild(btn(j.flagged ? 'Remove flag' : 'Flag', async () => { await post(id, 'flag', { value: !j.flagged }); open(id); load(); }));
    detail.appendChild(btn(j.closed ? 'Reopen' : 'Close', async () => { await post(id, 'close', { value: !j.closed }); open(id); load(); }));
    detail.appendChild(btn('Back', () => { detail.hidden = true; list.hidden = false; }));
    list.hidden = true; detail.hidden = false;
  }
  async function load() {
    try {
      const r = await fetch(base + 'api/jobs' + (only.checked ? '?flag=1' : ''), { cache: 'no-store' });
      const j = await r.json();
      list.replaceChildren();
      if (!j.jobs.length) list.appendChild(el('p', 'No jobs yet.', 'ih-empty-inline'));
      for (const x of j.jobs) {
        const row = el('button', [x.flagged ? '⚑' : '', x.closed ? '(closed)' : '', x.time, x.title || x.id, x.ai || x.to, x.has_note ? '✎' : ''].filter(Boolean).join(' · '));
        row.type = 'button'; row.className = 'hist-row'; row.addEventListener('click', () => open(x.id)); list.appendChild(row);
      }
    } catch (e) { list.textContent = 'History could not be loaded.'; }
  }
  only.addEventListener('change', load);
  load();
})();
