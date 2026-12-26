(function () {
  'use strict';
  var list = document.getElementById('list'), empty = document.getElementById('empty');
  var only = document.getElementById('only-unseen'), status = document.getElementById('status');
  function el(tag, cls, text) { var e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; }
  function get(url) { return fetch(url, {cache: 'no-store'}).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }); }
  function post(url, body) { return fetch(url, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)}).then(function (r) { return r.json(); }); }
  function when(iso) { var d = new Date(iso); return isNaN(d) ? '' : d.toLocaleString([], {day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit'}); }
  function card(s) {
    var a = el('article', 'n-story' + (s.seen ? ' seen' : ''));
    var h = el('h2'); var link = el('a', null, s.title); link.href = s.link; link.target = '_blank'; link.rel = 'noopener noreferrer'; h.appendChild(link);
    a.appendChild(h);
    if (s.image) { var img = el('img'); img.src = 'api' + s.image; img.alt = 'Kindle picture for: ' + s.title; img.loading = 'lazy'; a.appendChild(img); }
    if (s.summary) a.appendChild(el('p', null, s.summary));
    a.appendChild(el('div', 'n-meta', (s.source === 'bbc' ? 'BBC' : s.source === 'guardian' ? 'Guardian' : s.source) + ' · ' + when(s.published) + (s.seen ? ' · seen' : '')));
    if (!s.seen) {
      var b = el('button', 'btn btn-outline btn-sm', 'Mark seen'); b.type = 'button';
      b.addEventListener('click', function () { b.disabled = true; post('api/seen', {ids: [s.id]}).then(load); });
      a.appendChild(b);
    }
    return a;
  }
  function load() {
    Promise.all([get('api/stories?limit=60' + (only.checked ? '&unseen=1' : '')), get('api/status')]).then(function (r) {
      var data = r[0], st = r[1];
      list.textContent = '';
      data.stories.forEach(function (s) { list.appendChild(card(s)); });
      empty.hidden = data.stories.length > 0;
      var last = st.last || {};
      status.setAttribute('status', last.error && !last.fetched ? 'error' : 'ok');
      status.textContent = data.unseen + ' unseen · ' + (st.mode === 'live' ? 'live' : 'dry run');
      document.getElementById('fetchinfo').textContent = last.at ? 'Last fetch ' + when(last.at) + ' from ' + (last.source || 'no feed') + ': ' + last.fetched + ' stories, ' + last.new + ' new, pictures ' + last.images_ok + ' ok / ' + last.images_failed + ' failed.' + (last.error ? ' Note: ' + last.error : '') : 'Waiting for the first fetch.';
    }).catch(function () { status.setAttribute('status', 'error'); status.textContent = 'Cannot load'; });
  }
  fetch('ui.json').then(function (r) { return r.json(); }).then(function (i) { document.getElementById('purpose').textContent = i.purpose; }).catch(function () {});
  only.addEventListener('change', load);
  document.getElementById('reload').addEventListener('click', load);
  document.getElementById('seen-all').addEventListener('click', function () { post('api/seen', {all: true}).then(load); });
  document.querySelector('ih-tools-menu').addEventListener('ih-action', function (e) { if (e.detail.action === 'check') load(); });
  load(); setInterval(load, 60000);
}());
