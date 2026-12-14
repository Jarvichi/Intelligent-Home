/* Wording for a saved flight's date and stage. The stage (phase) is decided by the server (flightdate.py, Europe/London dates); this only formats. */
(function (root) {
  'use strict';
  const DAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  /* '2027-07-30' -> 'Fri 30 Jul 2027'; anything that is not a real yyyy-mm-dd -> ''. Uses UTC so the browser time zone cannot shift the day. */
  function label(iso) {
    const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(iso || ''); if (!m) return '';
    const y = +m[1], mo = +m[2], d = +m[3], t = new Date(Date.UTC(y, mo - 1, d));
    if (t.getUTCFullYear() !== y || t.getUTCMonth() !== mo - 1 || t.getUTCDate() !== d) return '';
    return DAYS[t.getUTCDay()] + ' ' + d + ' ' + MONTHS[mo - 1] + ' ' + y;
  }
  /* One line for the card for upcoming and past flights; '' for active and undated flights (those show live status). */
  function line(f) {
    const date = label(f && f.date); if (!f || !date) return '';
    if (f.phase === 'upcoming') return 'Flight on ' + date + ' · in ' + f.days_until + (f.days_until === 1 ? ' day' : ' days');
    if (f.phase === 'past') return 'Past flight';
    return '';
  }
  root.IHFlightDate = {label, line};
})(typeof window !== 'undefined' ? window : globalThis);
