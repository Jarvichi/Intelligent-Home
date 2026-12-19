// node tests/editor_geometry.test.js : pure editor logic (snap to walls, move a whole wall, draft check, doorway round trip); no browser needed
const assert = require('assert'), fs = require('fs'), path = require('path');
global.window = {}; global.document = {}; global.DOMParser = function () {}; global.XMLSerializer = function () {};
eval(fs.readFileSync(path.join(__dirname, '..', 'app', 'ui', 'house-editor.js'), 'utf8'));
const E = window.HouseEditor;

// snap: endpoint wins within threshold, else the nearest point along a wall, else nothing
const segs = [[[0, 0], [100, 0]], [[100, 0], [100, 100]]];
assert.deepStrictEqual(E.snapToWalls([103, 4], segs, 10), { p: [100, 0], kind: 'end' });
assert.deepStrictEqual(E.snapToWalls([50, 6], segs, 10), { p: [50, 0], kind: 'edge' });
assert.deepStrictEqual(E.snapToWalls([100, 55], segs, 10), { p: [100, 55], kind: 'edge' });
assert.strictEqual(E.snapToWalls([50, 30], segs, 10), null);
assert.strictEqual(E.snapToWalls([0, 0], [], 10), null);

// walls: all edges, with skip
const rooms = [{ key: 'a', pts: [[0, 0], [100, 0], [100, 100], [0, 100]] }, { key: 'b', pts: [[100, 0], [200, 0], [200, 100], [100, 100]] }];
assert.strictEqual(E.wallSegs(rooms).length, 8);
assert.strictEqual(E.wallSegs(rooms, (r, i) => r.key === 'a' && i === 0).length, 7);

// moving the shared wall (100,0)-(100,100) drags both rooms' corners
const g = E.wallGroup(rooms, [100, 0], [100, 100]);
assert.strictEqual(g.length, 4);
E.applyDelta(g, 20, 10);
assert.deepStrictEqual(rooms[0].pts, [[0, 0], [120, 10], [120, 110], [0, 100]]);
assert.deepStrictEqual(rooms[1].pts, [[120, 10], [200, 0], [200, 100], [120, 110]]);
E.applyDelta(g, 0, 0);   // delta is always from the originals, so it restores
assert.deepStrictEqual(rooms[0].pts[1], [100, 0]);

// delta snap: to another wall (either end), else to the grid
const other = [[[300, 0], [300, 100]]];
let d = E.snapDelta([100, 0], [100, 100], 196, 3, other, 10, 10);
assert.strictEqual(d.dx, 200); assert.strictEqual(d.dy, 0);   // the far end snaps onto the corner (300,100)
assert.ok(d.hit && d.hit.kind);
d = E.snapDelta([100, 0], [100, 100], 23, 7, null, 10, 10);
assert.deepStrictEqual([d.dx, d.dy, d.hit], [20, 10, null]);
d = E.snapDelta([100, 0], [100, 100], 23.04, 7.06, null, 10, 0);
assert.deepStrictEqual([d.dx, d.dy], [23, 7.1]);

// doorway survives the editor's parse / write round trip
const way = '<line data-doorway="arch" x1="10" y1="20" x2="10" y2="60"/>';
assert.ok(E.floorSvg({ rooms: [], raw: [], doors: [], windows: [], ways: [{ id: 'arch', x1: 10, y1: 20, x2: 10, y2: 60 }] }).includes(way));
assert.ok(!E.floorSvg({ rooms: [], raw: [], doors: [], windows: [] }).includes('doorway'));   // old drafts without ways

// draft check
assert.ok(E.validDraft({ plan: { floors: [{ slug: 'g', title: 'G', svg: '<svg/>' }], rooms: {} } }));
['x', null, {}, { plan: { floors: [], rooms: {} } }, { plan: { floors: [{ slug: 'g' }], rooms: {} } }].forEach((x) => assert.ok(!E.validDraft(x)));
console.log('ok');
