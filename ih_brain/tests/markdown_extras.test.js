/* Node test for heading links, shared names, footnotes and callouts in markdown.js (tiny fake DOM, synthetic text). */
const fs = require('fs'), path = require('path'), assert = require('assert');
class Node_ {
  constructor(tag) { this.tag = tag; this.tagName = tag.toUpperCase(); this.childNodes = []; this.attrs = {}; this.dataset = {}; this.text = ''; }
  set textContent(v) { this.text = v; this.childNodes = []; }
  get textContent() { return this.text + this.childNodes.map(c => c.textContent).join(''); }
  append(...n) { this.childNodes.push(...n); }
  replaceChildren() { this.childNodes = []; this.text = ''; }
  setAttribute(k, v) { this.attrs[k] = v; }
  all(match) { return this.childNodes.flatMap(c => (c.all ? (match(c) ? [c] : []).concat(c.all(match)) : [])); }
}
class Text_ { constructor(t) { this.textContent = t; this.childNodes = []; } }
global.document = { createElement: tag => new Node_(tag), createTextNode: t => new Text_(t) };
global.window = {};
eval(fs.readFileSync(path.join(__dirname, '../app/ui/markdown.js'), 'utf8'));
const notes = {other: 'other.md', plan: ['a/plan.md', 'b/plan.md']};
const render = src => window.IHBrainMarkdown.render(src, {resolveNote: t => notes[t.replace(/\.md$/, '')] || null});
const tag = name => n => n.tag === name, cls = name => n => n.className === name;

// Heading links, with and without labels.
let a = render('[[other#My Heading]] [[other#My Heading|label]] [[#Local Part]] [[other#^abc]] [md](other.md#My%20Heading)\n\n## Local Part');
let links = a.all(tag('a'));
assert.deepStrictEqual(links.map(l => l.textContent), ['other › My Heading', 'label', 'Local Part', 'other › ^abc', 'md']);
assert.deepStrictEqual(links.map(l => l.dataset.noteHeading), ['note-my-heading', 'note-my-heading', undefined, undefined, 'note-my-heading']);
assert.strictEqual(links[2].href, '#note-local-part');
assert.strictEqual(a.all(tag('h3'))[0].id, 'note-local-part');

// Escaped pipe inside and outside a table.
a = render('[[other\\|Lab]]\n\n| A |\n| --- |\n| [[other\\|Cell]] |');
assert.deepStrictEqual(a.all(tag('a')).map(l => [l.textContent, l.dataset.notePath]), [['Lab', 'other.md'], ['Cell', 'other.md']]);

// Shared name: no note is picked; the link carries the choices.
a = render('[[plan#Goal|the plan]]');
let link = a.all(tag('a'))[0];
assert.strictEqual(link.dataset.notePath, undefined);
assert.deepStrictEqual(JSON.parse(link.dataset.noteChoices), ['a/plan.md', 'b/plan.md']);
assert.strictEqual(link.dataset.noteHeading, 'note-goal');

// Footnotes: numbered in reading order, back links, unknown and code references stay text, uncited text is kept.
a = render(['# T', '## Head[^b]', 'One[^a] two[^a] `[^a]` [^none]', '', '```', '[^x]: in code', '```', '',
  '[^a]: First <script>x</script>', '    second line', '[^b]: Bee', '[^c]: never cited'].join('\n'));
assert.deepStrictEqual(a.all(cls('note-fnref')).map(n => n.textContent), ['1', '2', '2']);
assert.strictEqual(a.all(tag('h4')).concat(a.all(tag('h3'))).find(h => h.textContent.startsWith('Head')).id, 'note-head');
let items = a.all(cls('note-footnotes'))[0].all(tag('li'));
assert.strictEqual(items.length, 3);
assert.deepStrictEqual(items.map(i => i.id), ['fn-1', 'fn-2', undefined]);
assert.ok(items[0].textContent.startsWith('Bee'));
assert.ok(items[1].textContent.includes('<script>x</script> second line'));
assert.strictEqual(items[1].all(cls('note-fnback')).length, 2);
assert.strictEqual(a.all(tag('script')).length, 0);
assert.ok(a.textContent.includes('[^none]') && a.textContent.includes('[^x]: in code'));

// Callouts: plain, folded closed, folded open; an ordinary quote is unchanged.
a = render('> [!warning] Take **care**\n> Body <img src=x>\n\n> [!tip]-\n> Hidden\n\n> [!NOTE]+\n> Shown\n\n> just a quote');
const boxes = a.all(cls('note-callout'));
assert.deepStrictEqual(boxes.map(b => [b.tag, b.dataset.callout, !!b.open]), [['div', 'warning', false], ['details', 'tip', false], ['details', 'note', true]]);
assert.deepStrictEqual(a.all(cls('note-callout-title')).map(t => t.textContent), ['Take care', 'Tip', 'Note']);
assert.strictEqual(a.all(tag('img')).length, 0);
assert.strictEqual(a.all(tag('blockquote')).length, 1);
console.log('markdown_extras.test.js ok');

// Apps: every way of naming a .tsx/.jsx file gets a Run button, only when apps are on.
const appSrc = '![[files/a.tsx]] [[files/b.jsx]] [c](files/c.tsx) `files/d.tsx` [out](../e.tsx) `const x = 1`';
const run = window.IHBrainMarkdown.render(appSrc, {apps: true, resolveNote: () => null}).all(cls('note-run'));
assert.deepStrictEqual(run.map(b => b.dataset.appPath), ['files/a.tsx', 'files/b.jsx', 'files/c.tsx', 'files/d.tsx']);
assert.strictEqual(window.IHBrainMarkdown.render(appSrc, {resolveNote: () => null}).all(cls('note-run')).length, 0);

