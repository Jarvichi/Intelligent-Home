/* Node test for attachment display in markdown.js, using a tiny fake DOM (no browser needed). */
const fs = require('fs'), path = require('path'), assert = require('assert');
class Node_ {
  constructor(tag) { this.tag = tag; this.children = []; this.attrs = {}; this.dataset = {}; this.textContent_ = ''; }
  set textContent(v) { this.textContent_ = v; this.children = []; }
  get textContent() { return this.textContent_ + this.children.map(c => c.textContent).join(''); }
  append(...n) { for (const x of n) this.children.push(typeof x === 'string' ? new Text_(x) : x); }
  replaceChildren() { this.children = []; }
  setAttribute(k, v) { this.attrs[k] = v; }
  getAttribute(k) { return this.attrs[k]; }
  get childNodes() { return this.children; }
  all(tag) { return this.children.flatMap(c => (c.tag === tag ? [c] : []).concat(c.all ? c.all(tag) : [])); }
}
class Text_ { constructor(t) { this.tag = '#text'; this.data = t; } get textContent() { return this.data; } }
global.document = { createElement: tag => new Node_(tag), createTextNode: t => new Text_(t) };
global.window = {};
global.URL = URL;
eval(fs.readFileSync(path.join(__dirname, '../app/ui/markdown.js'), 'utf8'));
const opts = {imageURL: p => 'api/image?path=' + encodeURIComponent(p), fileURL: (p, o) => 'api/file?path=' + encodeURIComponent(p) + (o ? '&open=1' : '')};
const render = src => window.IHBrainMarkdown.render(src, opts);

let a = render('![alt text](attachments/2026/pic.png)');
assert.strictEqual(a.all('img').length, 1);
assert.strictEqual(a.all('img')[0].src, 'api/image?path=attachments%2F2026%2Fpic.png');
assert.strictEqual(a.all('img')[0].alt, 'alt text');

a = render('![[pic.webp]] and ![[sub/dir/shot.JPG|caption]]');
assert.deepStrictEqual(a.all('img').map(i => i.src), ['api/image?path=pic.webp', 'api/image?path=sub%2Fdir%2Fshot.JPG']);

a = render('![remote](https://example.invalid/x.png)');
assert.strictEqual(a.all('img').length, 0);
assert.ok(a.textContent.includes('Image: remote'));

a = render('![x](../secret.png) ![y](.hidden/a.png) ![z](data:image/png;base64,AAAA) ![w](file:///etc/passwd.png)');
assert.strictEqual(a.all('img').length, 0);

a = render('See [the manual](files/manual.pdf) and [data](files/book.xlsx).');
let spans = a.all('span').filter(s => s.className === 'note-file');
assert.strictEqual(spans.length, 2);
const links = a.all('a');
assert.ok(links.some(l => l.href === 'api/file?path=files%2Fmanual.pdf&open=1' && l.textContent === 'Open'));
assert.ok(links.some(l => l.href === 'api/file?path=files%2Fmanual.pdf' && l.textContent === 'Download'));
assert.strictEqual(links.filter(l => l.textContent === 'Open').length, 1, 'only PDFs get Open');

a = render('[bad](../x.pdf) [abs](https://example.invalid/y.pdf)');
assert.strictEqual(a.all('span').filter(s => s.className === 'note-file').length, 0);
assert.ok(a.all('a').every(l => !String(l.href).startsWith('api/file')));

// Without the options (older host page) images stay labels.
a = window.IHBrainMarkdown.render('![k](pic.png)', {});
assert.strictEqual(a.all('img').length, 0);
console.log('attachments.test.js ok');
