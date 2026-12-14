/* Wording for a flight's schedule (from the ih_data flight_schedule topic). Pure: no DOM. Times are the airport's own local time exactly as the hub sends them
   ('2027-07-30T09:00+01:00' -> '09:00'), so the browser time zone cannot shift them. */
(function (root) {
  'use strict';
  const clock = iso => { const m = /^\d{4}-\d{2}-\d{2}T(\d{2}:\d{2})/.exec(iso || ''); return m ? m[1] : ''; };
  const day = iso => { const m = /^(\d{4}-\d{2}-\d{2})T/.exec(iso || ''); return m ? m[1] : ''; };
  const place = (p, withName) => { p = p || {}; const code = p.iata || '', name = p.city || p.name || ''; return withName ? [code, name].filter(Boolean).join(' ') : code; };
  /* '09:00', '09:00 (+1 day)' when the day differs from the flight date, '' when unknown. */
  function timeText(iso, flightDate) {
    const t = clock(iso); if (!t) return '';
    const d = day(iso); if (!d || !flightDate || d === flightDate) return t;
    const diff = Math.round((Date.UTC(+d.slice(0, 4), +d.slice(5, 7) - 1, +d.slice(8)) - Date.UTC(+flightDate.slice(0, 4), +flightDate.slice(5, 7) - 1, +flightDate.slice(8))) / 86400000);
    return t + ' (' + (diff > 0 ? '+' : '') + diff + (Math.abs(diff) === 1 ? ' day)' : ' days)');
  }
  function delayText(min) {
    if (typeof min !== 'number') return '';
    if (min >= 5) return min + ' min late'; if (min <= -5) return -min + ' min early'; return 'On time';
  }
  /* One end of the journey -> [time text, detail text]: ['09:00 · now 09:10', 'Terminal 5 · Gate B4']. */
  function endText(side, flightDate, ctx) {
    side = side || {}; const parts = [];
    const sched = timeText(side.scheduled_local, flightDate); parts.push(sched || 'Time not published yet');
    const rev = timeText(side.revised_local, flightDate); if (sched && rev && rev !== sched) parts.push('now ' + rev);
    return [parts.join(' · '), (side.terminal ? 'Terminal ' + side.terminal : 'Terminal not published yet') + ' · ' + (side.gate ? 'Gate ' + side.gate : (ctx && ctx.gateNote) || 'Gate not published yet')];
  }
  /* Rows for a card: {route, rows: [[label, text, detail?]], notes: []} or {message} when there is no schedule to show.
     f is the flight_status answer for the card ({schedule, schedule_available, configured, date, phase, days_until}). */
  function describe(f) {
    if (!f || !f.date || f.phase === 'past' || f.phase === 'undated') return {message: ''};
    if (!f.configured) return {message: 'Flight schedules need the ih_data hub: set data_url and data_token in the Transport add-on settings.'};
    const s = f.schedule;
    if (!s || !f.schedule_available) return {message: 'The ih_data hub could not give the schedule just now.'};
    if (s.configured === false) return {message: 'Flight schedules are not set up in the ih_data hub yet (it needs an AeroDataBox key).'};
    if (!s.found) return {message: s.note || 'No schedule found for this flight on this date.', notice: s.notice || ''};
    const ctx = {gateNote: f.phase === 'upcoming' && f.days_until > 1 ? 'Gate shown nearer the day' : 'Gate not published yet'};
    const dep = s.departure || {}, arr = s.arrival || {};
    const route = [place(dep.airport, true), place(arr.airport, true)].filter(Boolean).join(' → ');
    const rows = [['Departs'].concat(endText(dep, f.date, ctx)), ['Arrives'].concat(endText(arr, f.date, ctx))];
    const status = [s.status_text, delayText(s.delay_minutes)].filter(Boolean);
    if (status.length) rows.push(['Status', status.join(' · ')]);
    if (s.aircraft) rows.push(['Aircraft', s.aircraft]);
    const notes = [];
    if (s.stale) notes.push('Older result. ' + (s.notice || ''));
    else if (s.notice) notes.push(s.notice);
    if (s.legs > 1) notes.push('This flight number has ' + s.legs + ' legs that day; the first is shown.');
    return {route, rows, notes, source: s.source || '', updated_at: s.updated_at || null};
  }
  root.IHFlightSchedule = {timeText, delayText, describe};
})(typeof window !== 'undefined' ? window : globalThis);
