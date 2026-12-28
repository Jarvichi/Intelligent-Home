/* Node test of the app runner's boot script with the bundled React and Babel (fake page, synthetic app). */
const fs = require('fs'), path = require('path'), assert = require('assert'), vm = require('vm');
const lib = name => fs.readFileSync(path.join(__dirname, '../app/apprunner', name), 'utf8');
const boot = fs.readFileSync(path.join(__dirname, '../app/app_runner.py'), 'utf8').match(/BOOT = """([\s\S]*?)"""/)[1];
const err = {textContent: ''};
const ctx = {console, setTimeout, clearTimeout};
ctx.window = ctx.self = ctx;
ctx.addEventListener = () => {};
ctx.RTCPeerConnection = function () {};
ctx.document = {getElementById: id => (id === 'err' ? err : {})};
vm.createContext(ctx);
vm.runInContext(lib('react.production.min.js'), ctx);
vm.runInContext(lib('babel.min.js'), ctx);
let rendered = null;
ctx.ReactDOM = {createRoot: () => ({render: element => { rendered = element; }})};
vm.runInContext(boot, ctx);
assert.strictEqual(ctx.RTCPeerConnection, undefined);

ctx.ihRunApp('import React, { useState } from "react";\ntype P = {n: number};\nexport default function App() { const x: number = 1; return <b>{x}</b>; }', 'a.tsx');
assert.strictEqual(err.textContent, '');
assert.strictEqual(rendered.type.name, 'App');

ctx.ihRunApp('import x from "lodash";\nexport default function B() { return x; }', 'b.tsx');
assert.match(err.textContent, /imports "lodash"/);
ctx.ihRunApp('const y = 1;', 'c.jsx');
assert.match(err.textContent, /no default export/);
console.log('app_runner.test.js ok');
