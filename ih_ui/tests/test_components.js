/* Run with node ih_ui/tests/test_components.js; no browser or dependencies required. */
const assert = require('assert');
const fs = require('fs');
const vm = require('vm');
const path = require('path');
const listeners = {};
const properties = {};
const document = {
  documentElement: {hasAttribute() { return true; }, style: {setProperty(k, v) { properties[k] = v; }}},
  addEventListener(type, fn) { (listeners[type] ||= []).push(fn); },
  removeEventListener(type, fn) { listeners[type] = (listeners[type] || []).filter(f => f !== fn); },
  querySelector() { return null; }
};
const window = {};
const customElements = {get() { return true; }, define() {}};
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '..', 'components.js'), 'utf8'), {window, document, customElements, HTMLElement: class {}, setTimeout, Object, Array, String});
function node() {
  const handlers = {}, attributes = {};
  return {hidden: false, tabIndex: 0, focused: false, handlers,
    addEventListener(type, fn) { handlers[type] = fn; },
    setAttribute(k, v) { attributes[k] = v; }, getAttribute(k) { return attributes[k] || null; },
    focus() { this.focused = true; }};
}
const a = node(), b = node(), p = node(), q = node();
const tabs = window.IHUI.tabs({querySelectorAll() { return [a, b]; }}, [p, q]);
assert.equal(a.getAttribute('aria-selected'), 'true'); assert.equal(q.hidden, true);
b.handlers.click(); assert.equal(a.tabIndex, -1); assert.equal(p.hidden, true); assert.equal(q.hidden, false);
let prevented = false; b.handlers.keydown({key: 'ArrowLeft', preventDefault() { prevented = true; }});
assert(prevented && a.focused && !p.hidden && q.hidden);
tabs.select(1, false); assert(!q.hidden);
const summary = node(), menu = {open: true, contains(target) { return target === this; }, querySelector() { return summary; }};
let closed = 0;
const control = window.IHUI.menu(menu, () => closed++);
listeners.keydown[0]({key: 'Escape', preventDefault() {}});
assert(!menu.open && summary.focused && closed === 1);
menu.open = true; listeners.click[0]({target: {}}); assert(!menu.open && closed === 2);
control.destroy(); assert.equal(listeners.click.length, 0); assert.equal(listeners.keydown.length, 0);
window.IHTheme.apply({palette: 'coastal', mode: 'dark'});
assert.equal(properties['--background'], '#101b26');
window.IHTheme.apply({palette: 'sunshine', mode: 'light'});
assert.equal(properties['--radius'], '1rem');
assert.equal(properties['--primary'], '#80540b');
window.IHTheme.apply({palette: 'coastal', mode: 'dark'});
window.IHTheme.apply({palette: 'invalid', mode: 'light'});
assert.equal(properties['--background'], '#101b26');
console.log('Shared menu, tabs and theme interactions passed.');

// Page-standard helpers (task #457): burger menu, tab bar class, collapsible filter.
{
  const mkEl = (tag) => { const attrs = {}, handlers = {}, kids = [];
    const e = {tag, className: '', textContent: '', hidden: false, value: '', attrs, handlers, kids, open: false,
      classList: {add(c) { e.className += ' ' + c; }}, setAttribute(k, v) { attrs[k] = v; }, getAttribute(k) { return attrs[k] || null; },
      addEventListener(t, f) { handlers[t] = f; }, appendChild(c) { kids.push(c); return c; }, contains() { return false; }, querySelector() { return null; }};
    return e; };
  document.createElement = mkEl;
  const host = mkEl('div');
  let hit = 0;
  window.IHUI.ihMenu(host, [{label: 'Merge', onClick() { hit++; }, pressed: false}, {label: 'Go', href: '/x'}], 'Tools');
  const det = host.kids[0];
  assert.equal(det.tag, 'details'); assert.equal(det.kids[0].textContent, '☰'); assert.equal(det.kids[0].attrs['aria-label'], 'Tools');
  const items = det.kids[1].kids;
  assert.equal(items.length, 2); assert.equal(items[1].tag, 'a'); assert.equal(items[0].attrs['aria-pressed'], 'false');
  det.open = true; items[0].handlers.click(items[0]); assert(hit === 1 && !det.open);
  const bar = mkEl('nav'); bar.querySelectorAll = () => []; window.IHUI.ihTabs(bar, []); assert(bar.className.includes('ih-tabs-bar'));
  const fh = mkEl('div'); let seen = null;
  const f = window.IHUI.ihFilter(fh, {fields: [{key: 'stage', label: 'Stage', options: ['a', {label: 'B', value: 'b'}]}], onChange(v) { seen = v; }});
  assert.equal(f.panel.hidden, true); f.toggle.handlers.click(); assert.equal(f.panel.hidden, false); assert.equal(f.toggle.attrs['aria-expanded'], 'true');
  f.setCount('3 of 9'); assert.deepEqual(f.values(), {search: '', stage: ''});
}
console.log('page-standard helpers ok');
