// node tests/door_svg.test.js : the editor writes a door in the same format as the shipped example (no browser needed for this part)
const assert = require('assert'), fs = require('fs'), path = require('path');
global.window = {}; global.document = {}; global.DOMParser = function () {}; global.XMLSerializer = function () {};
eval(fs.readFileSync(path.join(__dirname, '..', 'app', 'ui', 'house-editor.js'), 'utf8'));
const E = window.HouseEditor;
assert.strictEqual(E.doorSvg({ id: 'front', hx: 215, hy: 230, ex: 255, ey: 230, flip: false }),
  '<g data-door="front"><line class="dleaf" x1="215" y1="230" x2="215" y2="190"/><path class="darc" d="M215,190 A40,40 0 0,0 255,230"/><line class="dclosed" x1="215" y1="230" x2="255" y2="230"/></g>');
assert.ok(E.doorSvg({ id: 'b', hx: 0, hy: 0, ex: 40, ey: 0, flip: true }).includes('x2="0" y2="40"'));
const svg = E.floorSvg({ rooms: [{ key: 'a', pts: [[0, 0], [10, 0], [10, 10]] }], raw: [], doors: [], windows: [{ id: 'w', x1: 0, y1: 0, x2: 5, y2: 0 }] });
assert.strictEqual(svg, '<svg xmlns="http://www.w3.org/2000/svg"><polygon data-room="a" points="0,0 10,0 10,10"/><line data-window="w" x1="0" y1="0" x2="5" y2="0"/></svg>');
console.log('ok');
