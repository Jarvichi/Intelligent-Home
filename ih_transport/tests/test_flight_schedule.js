/* Run with node ih_transport/tests/test_flight_schedule.js. */
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const window = {};
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '..', 'app', 'ui', 'flight-schedule.js'), 'utf8'), {window, Date, Math});
const S = window.IHFlightSchedule; const same = (a, b) => assert.strictEqual(JSON.stringify(a), JSON.stringify(b));
assert.strictEqual(S.timeText('2027-07-30T09:00+01:00', '2027-07-30'), '09:00');
assert.strictEqual(S.timeText('2027-07-31T00:20+02:00', '2027-07-30'), '00:20 (+1 day)');
assert.strictEqual(S.timeText('2027-08-01T00:20+02:00', '2027-07-30'), '00:20 (+2 days)');
for (const bad of [null, undefined, '', 'junk', 7]) assert.strictEqual(S.timeText(bad, '2027-07-30'), '');
assert.strictEqual(S.delayText(25), '25 min late'); assert.strictEqual(S.delayText(-10), '10 min early'); assert.strictEqual(S.delayText(3), 'On time'); assert.strictEqual(S.delayText(null), '');
const sched = {configured: true, found: true, status_text: 'Expected', delay_minutes: 25, aircraft: 'Airbus A320', source: 'aerodatabox', updated_at: 5, stale: false, notice: '', legs: 1,
  departure: {airport: {iata: 'LHR', city: 'London'}, scheduled_local: '2027-07-30T09:00+01:00', terminal: '5', gate: null},
  arrival: {airport: {iata: 'AGP', city: 'Malaga'}, scheduled_local: '2027-07-30T12:10+02:00', revised_local: '2027-07-30T12:35+02:00', terminal: '2', gate: 'B4'}};
const f = {configured: true, schedule: sched, schedule_available: true, date: '2027-07-30', phase: 'upcoming', days_until: 20};
let d = S.describe(f);
assert.strictEqual(d.route, 'LHR London → AGP Malaga');
same(d.rows[0], ['Departs', '09:00', 'Terminal 5 · Gate shown nearer the day']);
same(d.rows[1], ['Arrives', '12:10 · now 12:35', 'Terminal 2 · Gate B4']);
same(d.rows[2], ['Status', 'Expected · 25 min late']); same(d.rows[3], ['Aircraft', 'Airbus A320']);
d = S.describe(Object.assign({}, f, {phase: 'active', days_until: 0})); assert.ok(d.rows[0][2].endsWith('Gate not published yet'));
d = S.describe(Object.assign({}, f, {schedule: Object.assign({}, sched, {stale: true, notice: 'Limit reached.', legs: 2})}));
same(d.notes, ['Older result. Limit reached.', 'This flight number has 2 legs that day; the first is shown.']);
d = S.describe(Object.assign({}, f, {schedule: {configured: true, found: true, departure: {}, arrival: {}}}));
assert.strictEqual(d.rows[0][1] + ' | ' + d.rows[0][2], 'Time not published yet | Terminal not published yet · Gate shown nearer the day'); assert.strictEqual(d.rows.length, 2);
assert.ok(S.describe(Object.assign({}, f, {schedule: {configured: false, found: false}})).message.includes('AeroDataBox key'));
assert.strictEqual(S.describe(Object.assign({}, f, {schedule: {configured: true, found: false, note: 'Nothing.'}})).message, 'Nothing.');
assert.ok(S.describe(Object.assign({}, f, {schedule: null, schedule_available: false})).message.includes('could not give the schedule'));
assert.ok(S.describe(Object.assign({}, f, {configured: false})).message.includes('ih_data hub'));
for (const ph of ['past', 'undated']) same(S.describe(Object.assign({}, f, {phase: ph})), {message: ''});
same(S.describe(undefined), {message: ''});
console.log('flight-schedule ok');
