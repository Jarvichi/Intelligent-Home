/* Run with node ih_ui/tests/test_elements.js. Pure logic of elements.js plus a load check with stubbed DOM globals. */
const assert = require('assert');
const fs = require('fs');
const path = require('path');
const vm = require('vm');
const defined = {};
const ctx = {
  window: {}, document: { addEventListener() {}, removeEventListener() {} },
  customElements: { get: (n) => defined[n], define: (n, c) => { defined[n] = c; } },
  HTMLElement: class {}, CustomEvent: class {}, Object, Array, String, Number, Set, JSON, Promise, setTimeout
};
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '..', 'elements.js'), 'utf8'), ctx);
const names = ['ih-chip', 'ih-button', 'ih-card', 'ih-metric', 'ih-page-heading', 'ih-tools-menu', 'ih-segmented', 'ih-collapsible-row', 'ih-filter-panel', 'ih-table', 'ih-dialog', 'ih-empty', 'ih-loading', 'ih-error'];
for (const n of names) assert(defined[n], n + ' is defined');
const L = ctx.window.IHElements.logic;

// sort: numbers numeric, text case-insensitive/natural, empty last in both directions, stable
const rows = [{ n: 'b', v: 10 }, { n: 'A', v: 2 }, { n: 'c', v: null }, { n: 'd', v: 2 }];
assert.deepStrictEqual(L.sortRows(rows, (r) => r.v, 'asc').map((r) => r.n), ['A', 'd', 'b', 'c']);
assert.deepStrictEqual(L.sortRows(rows, (r) => r.v, 'desc').map((r) => r.n), ['b', 'A', 'd', 'c']);
assert.deepStrictEqual(L.sortRows(rows, (r) => r.n, 'asc').map((r) => r.n), ['A', 'b', 'c', 'd']);
assert.deepStrictEqual(L.sortRows([{ n: 'job10' }, { n: 'job9' }], (r) => r.n, 'asc').map((r) => r.n), ['job9', 'job10']);

// filter: search is case-insensitive over searchOf; empty select = All
const f = [{ n: 'Car log', s: 'ok' }, { n: 'bus', s: 'failed' }, { n: 'car wash', s: 'failed' }];
const searchOf = (r) => r.n, match = (r, k, v) => r[k] === v;
assert.strictEqual(L.filterRows(f, { search: 'CAR', selects: {} }, searchOf, match).length, 2);
assert.strictEqual(L.filterRows(f, { search: 'car', selects: { s: 'failed' } }, searchOf, match).length, 1);
assert.strictEqual(L.filterRows(f, { search: '', selects: { s: '' } }, searchOf, match).length, 3);
assert.strictEqual(L.filterRows(f, null, searchOf, match).length, 3);
assert.strictEqual(L.filterRows(f, { search: 'zzz' }, searchOf, match).length, 0);

// responsive decision
assert.strictEqual(L.isNarrow(393, 640), true);
assert.strictEqual(L.isNarrow(640, 640), false);
assert.strictEqual(L.isNarrow(1440), false);
assert.strictEqual(L.isNarrow(0, 640), false);   // not laid out yet: keep the table

// counts, keyboard
assert.strictEqual(L.activeCount({ search: 'x', a: '', b: 'y', c: 'z' }), 2);
assert.strictEqual(L.resultText(3, 3, 'jobs'), '3 jobs');
assert.strictEqual(L.resultText(2, 8, 'jobs'), '2 of 8 jobs');
assert.strictEqual(L.listHeaderText(30, 30, 'jobs', false), '30 jobs');
assert.strictEqual(L.listHeaderText(4, 30, 'jobs', true), 'Showing 4 of 30 jobs');
assert.strictEqual(L.listHeaderText(30, 30, 'jobs', true), 'Showing 30 of 30 jobs');
assert.strictEqual(L.nextIndex('ArrowRight', 2, 3, false), 0);
assert.strictEqual(L.nextIndex('ArrowLeft', 0, 3, false), 2);
assert.strictEqual(L.nextIndex('ArrowDown', 0, 3, true), 1);
assert.strictEqual(L.nextIndex('ArrowDown', 0, 3, false), -1);
assert.strictEqual(L.nextIndex('End', 0, 4, true), 3);
assert.strictEqual(L.nextIndex('Home', 3, 4, false), 0);
assert.strictEqual(L.nextIndex('a', 0, 4, false), -1);

// chips: five status words, aliases, mode chip only when abnormal
assert.deepStrictEqual(['ok', 'warning', 'failed', 'off', 'unknown'].map((s) => L.chipSpec(s).label), ['OK', 'Warning', 'Failed', 'Off', 'Unknown']);
assert.strictEqual(L.chipSpec('error').key, 'failed');
assert.strictEqual(L.chipSpec('nonsense').key, 'unknown');
assert(L.chipSpec('ok').icon && L.chipSpec('failed').icon);
assert.strictEqual(L.modeVisible('live', 'live'), false);
assert.strictEqual(L.modeVisible('live'), false);
assert.strictEqual(L.modeVisible('dry', 'live'), true);
assert.strictEqual(L.modeVisible('', 'live'), false);
assert.strictEqual(L.modeSpec('dry').label, 'Test mode');
console.log('elements ok');
