'use strict';
const assert = require('assert');
const Z = require('../app/ui/zoomlib.js');
const min = 1000, max = 1000 + 86400;
let v;
// clamp: inside, left edge, right edge, too small, too big
assert.deepStrictEqual(Z.clamp({ from: 5000, to: 8600 }, min, max), { from: 5000, to: 8600 });
assert.deepStrictEqual(Z.clamp({ from: 0, to: 3600 }, min, max), { from: min, to: min + 3600 });
assert.deepStrictEqual(Z.clamp({ from: max - 100, to: max + 3500 }, min, max), { from: max - 3600, to: max });
v = Z.clamp({ from: 5000, to: 5010 }, min, max);
assert.strictEqual(v.to - v.from, Z.MIN_SPAN);
v = Z.clamp({ from: 0, to: 1e9 }, min, max);
assert.deepStrictEqual(v, { from: min, to: max });
// pan is clamped and keeps the span
v = Z.pan({ from: 5000, to: 8600 }, -100000, min, max);
assert.deepStrictEqual(v, { from: min, to: min + 3600 });
v = Z.pan({ from: 5000, to: 8600 }, 600, min, max);
assert.deepStrictEqual(v, { from: 5600, to: 9200 });
// zoom keeps the anchor time at the same fraction
v = Z.zoomAnchor({ from: 10000, to: 20000 }, 0.5, 12500, 0.25, min, max);
assert.strictEqual(v.to - v.from, 5000);
assert.strictEqual(v.from + 0.25 * 5000, 12500);
// zoom in stops at the minimum span, zoom out stops at the data
v = Z.zoomAnchor({ from: 10000, to: 10800 }, 0.1, 10400, 0.5, min, max);
assert.strictEqual(v.to - v.from, Z.MIN_SPAN);
v = Z.zoomAnchor({ from: 10000, to: 20000 }, 100, 15000, 0.5, min, max);
assert.deepStrictEqual(v, { from: min, to: max });
// short data (shorter than the minimum span) does not break
v = Z.clamp({ from: 0, to: 100 }, 0, 300);
assert.deepStrictEqual(v, { from: 0, to: 300 });
console.log('zoomlib ok');
