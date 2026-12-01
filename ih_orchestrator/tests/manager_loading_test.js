/* Run with node: stalled reads time out and do not block other sections. */
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const path = require('path');
const page = fs.readFileSync(path.join(__dirname, '..', 'app', 'ui', 'index.html'), 'utf8');
const code = page.slice(page.indexOf('function readJSON('), page.indexOf('function ctx()'));
let count = 0, paints = 0, headPaints = 0;
const hanging = new Promise(() => {});
const context = {
  SRC: {fast: 'fast', slow: 'slow'}, S: {}, RID: 1, ARMED: null, LASTOK: null,
  U: x => x, clock: () => 'now', AbortController,
  setTimeout: (fn, ms) => setTimeout(fn, Math.min(ms, 30)), clearTimeout,
  fetch: url => { count++; return url === 'slow' ? hanging : Promise.resolve({status: 200, json: () => Promise.resolve({value: 1})}); },
  paintHead: () => headPaints++, $: () => ({querySelector: () => null}),
};
vm.createContext(context); vm.runInContext(code, context);
(async () => {
  context.loadEach(['fast', 'slow'], 1, () => paints++);
  const inFlight = context.load('slow');
  assert.strictEqual(context.load('slow'), inFlight);
  await new Promise(resolve => setTimeout(resolve, 10));
  assert.strictEqual(context.S.fast.state, 'ok'); assert.strictEqual(context.S.slow.state, 'loading');
  assert.strictEqual(paints, 1); assert.strictEqual(count, 2);
  await inFlight;
  assert.strictEqual(context.S.slow.state, 'fail'); assert.match(context.S.slow.err, /timed out/);
  assert.strictEqual(paints, 2); assert.strictEqual(headPaints, 2);
  context.S.slow.data = {old: true}; context.S.slow.state = 'ok';
  await context.load('slow');
  assert.strictEqual(context.S.slow.state, 'ok'); assert.strictEqual(context.S.slow.stale, true);
  assert.strictEqual(context.S.slow.data.old, true);
  console.log('Stalled reads, partial progress, deduplication and stale data passed.');
})().catch(e => { console.error(e); process.exitCode = 1; });
