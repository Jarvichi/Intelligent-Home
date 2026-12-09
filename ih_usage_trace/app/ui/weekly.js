/* ih_usage_trace page: the Weekly tab. Reads api/weekly (read only). Nodes are made with createElement and textContent only. */
(function () {
  'use strict';
  var $ = function (id) { return document.getElementById(id); };
  function el(tag, text) { var n = document.createElement(tag); n.textContent = text; return n; }
  function clear(n) { while (n.firstChild) n.removeChild(n.firstChild); }
  function api(path) {
    return fetch('api' + path, { cache: 'no-store' }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (d) { if (!r.ok) throw new Error(d.error || ('Error ' + r.status)); return d; });
    });
  }
  function fill(id, map, suffix) {
    var t = $(id), tb = t.tBodies[0], keys = Object.keys(map || {});
    clear(tb);
    keys.forEach(function (k) {
      var tr = document.createElement('tr');
      tr.appendChild(el('td', k));
      tr.appendChild(el('td', map[k] + suffix));
      tb.appendChild(tr);
    });
    t.hidden = !keys.length;
  }
  function show(d) {
    var r = d.report;
    if (!r) {
      $('weekly-note').textContent = d.transcripts_readable ? 'No weekly report yet. The first one is made on Sunday at 06:00.' : 'No weekly report yet. This add-on cannot read the Claude session files, so the report must be posted to it.';
      ['weekly-kind', 'weekly-model', 'weekly-day', 'weekly-comp'].forEach(function (id) { $(id).hidden = true; });
      return;
    }
    $('weekly-note').textContent = 'Week to ' + r.date + ': ' + r.total + ' units over ' + r.files + ' session files (' + (r.source === 'push' ? 'posted by the collector' : 'read here') + '). ' + r.units + '.';
    fill('weekly-kind', r.by_kind_pct, '%');
    fill('weekly-model', r.by_model, '');
    fill('weekly-day', r.by_day, '');
    fill('weekly-comp', r.by_component, '');
  }
  function load(date) {
    return api('/weekly' + (date ? '?date=' + encodeURIComponent(date) : '')).then(function (d) {
      var sel = $('weekly-date');
      clear(sel);
      d.dates.forEach(function (x) { var o = el('option', x); o.value = x; sel.appendChild(o); });
      if (d.report) sel.value = d.report.date;
      sel.hidden = d.dates.length < 2;
      show(d);
    }).catch(function (e) { $('weekly-note').textContent = 'Could not load: ' + e.message; });
  }
  $('weekly-date').addEventListener('change', function () { load($('weekly-date').value); });
  $('tab-weekly').addEventListener('click', function () { load($('weekly-date').value); });
  load();
})();
