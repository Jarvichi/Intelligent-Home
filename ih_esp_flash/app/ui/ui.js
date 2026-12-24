(function () {
  'use strict';
  var $ = function (id) { return document.getElementById(id); };
  var S = null, since = 0, timer = null;
  // Ingress runs under a path prefix, so every URL is relative.
  function api(path, opts) {
    return fetch(path, opts).then(function (r) { return r.json().then(function (j) { j.__ok = r.ok; return j; }); });
  }
  function post(path, obj) {
    return api(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(obj) });
  }
  function el(tag, text, attrs) {
    var e = document.createElement(tag);
    if (text != null) e.textContent = text;
    for (var k in (attrs || {})) e.setAttribute(k, attrs[k]);
    return e;
  }
  function fill(sel, items, label, value) {
    var keep = sel.value;
    sel.textContent = '';
    items.forEach(function (it) { var o = el('option', label(it)); o.value = value(it); sel.appendChild(o); });
    if (keep) sel.value = keep;
  }
  function say(text, bad) { var m = $('f-msg'); m.textContent = text || ''; m.style.color = bad ? '#c0392b' : ''; }
  function btn(text, fn) { var b = el('button', text, { type: 'button' }); b.onclick = fn; return b; }
  function row(tbody, cells) {
    var tr = el('tr');
    cells.forEach(function (c) { var td = el('td'); if (c instanceof Node) td.appendChild(c); else td.textContent = c; tr.appendChild(td); });
    tbody.appendChild(tr);
  }

  function render() {
    var b = $('banner');
    b.className = 'ef-banner' + (S.enabled ? '' : ' off');
    b.textContent = !S.enabled ? 'Flashing is switched off. It stays off until USB access is OKed for this add-on.'
      : (S.ports.length ? 'Ready. Serial ports seen: ' + S.ports.join(', ') : 'Flashing is on but no serial port is visible. Plug in the board.');
    fill($('f-board'), S.boards, function (x) { return x.name + ' (' + x.chip + ')'; }, function (x) { return x.id; });
    fill($('f-fw'), S.firmware, function (x) { return x.filename; }, function (x) { return x.id; });
    fill($('f-port'), S.ports.length ? S.ports : [''], function (x) { return x || '(none visible)'; }, function (x) { return x; });
    fill($('nb-chip'), S.chips.concat(['unknown']), function (x) { return x; }, function (x) { return x; });
    $('b-flash').disabled = !S.enabled || S.job.running;
    $('b-check').disabled = !S.enabled || S.job.running;
    var tb = $('boards').tBodies[0]; tb.textContent = '';
    S.boards.forEach(function (x) {
      row(tb, [x.name, x.chip, x.notes, btn('Delete', function () { if (confirm('Delete board ' + x.name + '?')) post('api/boards/delete', { id: x.id }).then(load); })]);
    });
    tb = $('fws').tBodies[0]; tb.textContent = '';
    S.firmware.forEach(function (x) {
      var cb = el('input', null, { type: 'checkbox', 'aria-label': 'keeps BLE sensors' }); cb.checked = !!x.keeps_ble;
      cb.onchange = function () { post('api/firmware/ble', { id: x.id, keeps_ble: cb.checked }).then(load); };
      row(tb, [x.filename, Math.round(x.size / 1024) + ' KB', x.sha256.slice(0, 12), cb,
        btn('Delete', function () { if (confirm('Delete ' + x.filename + '?')) post('api/firmware/delete', { id: x.id }).then(load); })]);
    });
    tb = $('hist').tBodies[0]; tb.textContent = '';
    S.flashes.forEach(function (x) {
      row(tb, [x.started_at, x.board, x.firmware, x.status + (x.message ? ': ' + x.message : ''),
        btn('Log', function () { api('api/flash_log?id=' + x.id).then(function (j) { $('log').textContent = j.log || j.error || ''; }); })]);
    });
    bleWarn();
  }
  function bleWarn() {
    var fw = S && S.firmware.filter(function (x) { return String(x.id) === $('f-fw').value; })[0];
    $('ble-warn').hidden = !fw || !!fw.keeps_ble;
  }
  function load() { return api('api/state').then(function (j) { S = j; render(); if (j.job.running) poll(); }); }
  function poll() {
    if (timer) return;
    timer = setInterval(function () {
      api('api/job?since=' + since).then(function (j) {
        if (j.lines.length) { var log = $('log'); log.textContent += j.lines.join('\n') + '\n'; log.scrollTop = log.scrollHeight; }
        since = j.next;
        if (!j.running) { clearInterval(timer); timer = null; say(j.status + ': ' + j.message, j.status !== 'ok'); load(); }
      });
    }, 1000);
  }

  $('f-fw').onchange = bleWarn;
  $('b-check').onclick = function () {
    say('Reading the chip…');
    post('api/check', { board: $('f-board').value, port: $('f-port').value }).then(function (j) {
      if (!j.__ok) return say(j.error, true);
      say('Found ' + j.chip + (j.matches ? ': matches the board.' : ': does NOT match the board (' + j.board_chip + ').'), !j.matches);
    });
  };
  $('b-flash').onclick = function () {
    $('log').textContent = ''; since = 0; say('Starting…');
    post('api/flash', {
      board: $('f-board').value, firmware: $('f-fw').value, port: $('f-port').value, offset: $('f-offset').value,
      erase: $('f-erase').checked, skip_backup: $('f-skipbk').checked, ack_no_ble: $('f-ack') && $('f-ack').checked,
      confirm: $('f-confirm').value
    }).then(function (j) { if (!j.__ok) return say(j.error, true); say('Flashing…'); poll(); });
  };
  $('b-board').onclick = function () {
    post('api/boards', { name: $('nb-name').value, chip: $('nb-chip').value, notes: $('nb-notes').value }).then(function (j) { if (!j.__ok) say(j.error, true); load(); });
  };
  $('b-upload').onclick = function () {
    var f = $('up-file').files[0];
    if (!f) return say('Choose a .bin file first.', true);
    fetch('api/firmware?name=' + encodeURIComponent(f.name) + '&keeps_ble=' + ($('up-ble').checked ? 1 : 0), { method: 'POST', body: f })
      .then(function (r) { return r.json().then(function (j) { say(r.ok ? 'Uploaded.' : j.error, !r.ok); load(); }); });
  };
  load();
})();
