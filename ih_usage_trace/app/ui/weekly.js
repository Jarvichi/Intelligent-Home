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
  // Each breakdown is a shared ih-table inside its own card. The card is hidden while the report has no rows for it.
  function fill(id, map, suffix, label) {
    var t = $(id), keys = Object.keys(map || {});
    t.columns = [
      { key: 'name', label: label, primary: true },
      { key: 'value', label: t.getAttribute('data-value-label') || 'Units', sortValue: function (r) { return Number(r.value); }, render: function (r) { return r.value + suffix; } }
    ];
    t.rowId = function (r) { return r.name; };
    t.rows = keys.map(function (k) { return { name: k, value: map[k] }; });
    $(id + '-card').hidden = !keys.length;
  }
  function show(d) {
    var r = d.report;
    if (!r) {
      $('weekly-note').textContent = d.transcripts_readable ? 'No weekly report yet. The first one is made on Sunday at 06:00.' : 'No weekly report yet. This add-on cannot read the Claude session files, so the report must be posted to it.';
      ['weekly-kind', 'weekly-model', 'weekly-day', 'weekly-comp'].forEach(function (id) { $(id + '-card').hidden = true; });
      return;
    }
    $('weekly-note').textContent = 'Week to ' + r.date + ': ' + r.total + ' units over ' + r.files + ' session files (' + (r.source === 'push' ? 'posted by the collector' : 'read here') + '). ' + r.units + '.';
    fill('weekly-kind', r.by_kind_pct, '%', 'Kind');
    fill('weekly-model', r.by_model, '', 'Model');
    fill('weekly-day', r.by_day, '', 'Day');
    fill('weekly-comp', r.by_component, '', 'Component');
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
  $('sections').addEventListener('change', function (e) { if (e.target === $('sections') && $('sections').value === 'weekly') load($('weekly-date').value); });
  document.querySelector('ih-tools-menu').addEventListener('ih-action', function (e) { if (e.detail.action === 'check') load($('weekly-date').value); });
  load();
})();
