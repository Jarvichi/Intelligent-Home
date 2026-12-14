/* Run with node ih_transport/tests/test_flight_date.js. */
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const window = {};
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '..', 'app', 'ui', 'flight-date.js'), 'utf8'), {window, Date, Math});
const F = window.IHFlightDate;
assert.strictEqual(F.label('2027-07-30'), 'Fri 30 Jul 2027');
assert.strictEqual(F.label('2027-01-01'), 'Fri 1 Jan 2027');
assert.strictEqual(F.label('2028-02-29'), 'Tue 29 Feb 2028');
for (const bad of ['2027-02-30', '2027-7-3', '', null, undefined, 'x', '2027-13-01']) assert.strictEqual(F.label(bad), '');
assert.strictEqual(F.line({date: '2027-07-30', phase: 'upcoming', days_until: 12}), 'Flight on Fri 30 Jul 2027 · in 12 days');
assert.strictEqual(F.line({date: '2027-07-30', phase: 'upcoming', days_until: 1}), 'Flight on Fri 30 Jul 2027 · in 1 day');
assert.strictEqual(F.line({date: '2027-07-30', phase: 'past', days_until: -5}), 'Past flight');
for (const p of ['active', 'undated']) assert.strictEqual(F.line({date: '2027-07-30', phase: p}), '');
assert.strictEqual(F.line(undefined), '');
console.log('flight-date ok');
