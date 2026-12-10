/* Pure view-window maths for the Usage and events chart (no DOM). A view is {from, to} in unix seconds. */
(function (root) {
  'use strict';
  var MIN_SPAN = 600; // 10 minutes

  // Keep the window inside [min, max] and no smaller than minSpan. A span larger than the data is shrunk to the data.
  function clamp(view, min, max, minSpan) {
    var ms = minSpan || MIN_SPAN, whole = Math.max(1, max - min);
    var span = Math.min(Math.max(view.to - view.from, Math.min(ms, whole)), whole);
    var from = view.from;
    if (from < min) from = min;
    if (from + span > max) from = max - span;
    return { from: from, to: from + span };
  }

  // Zoom by factor (<1 zooms in). anchorT is the time that must stay at fraction frac (0..1) of the plot width.
  function zoomAnchor(view, factor, anchorT, frac, min, max, minSpan) {
    var span = (view.to - view.from) * factor;
    var from = anchorT - frac * span;
    return clamp({ from: from, to: from + span }, min, max, minSpan);
  }

  // Move the window by dt seconds.
  function pan(view, dt, min, max, minSpan) {
    return clamp({ from: view.from + dt, to: view.to + dt }, min, max, minSpan);
  }

  var api = { MIN_SPAN: MIN_SPAN, clamp: clamp, zoomAnchor: zoomAnchor, pan: pan };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.UsageZoom = api;
})(typeof window !== 'undefined' ? window : this);
