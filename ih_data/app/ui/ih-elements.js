/* IH page components (light DOM Web Components, no framework, no CDN). Load after components.js and elements.css.
   Pages compose these; they never restyle them. All text goes in with textContent. Documented in ih_ui/README.md.
   Pure logic (sort, filter, responsive decision, keyboard) is in window.IHElements.logic and tested with node. */
(() => {
  'use strict';

  /* ---------- pure logic ---------- */
  const isNil = (v) => v === null || v === undefined || v === '' || (typeof v === 'number' && Number.isNaN(v));
  // Ascending compare of two non-empty values: numbers numerically, everything else as case-insensitive text.
  function compareValues(a, b) {
    if (typeof a === 'number' && typeof b === 'number') return a - b;
    return String(a).localeCompare(String(b), undefined, { sensitivity: 'base', numeric: true });
  }
  // Stable sort. Empty values always go last, in both directions. dir is 'asc' or 'desc'.
  function sortRows(rows, getter, dir) {
    const sign = dir === 'desc' ? -1 : 1;
    return rows.map((row, i) => ({ row, i, v: getter(row) })).sort((x, y) => {
      const xn = isNil(x.v), yn = isNil(y.v);
      if (xn || yn) return xn && yn ? x.i - y.i : xn ? 1 : -1;
      return sign * compareValues(x.v, y.v) || x.i - y.i;
    }).map((o) => o.row);
  }
  // filter = {search, selects:{key:value}}. Empty search / empty select value means "All".
  function filterRows(rows, filter, searchOf, matchSelect) {
    const q = String((filter && filter.search) || '').trim().toLowerCase();
    const sel = Object.entries((filter && filter.selects) || {}).filter(([, v]) => !isNil(v));
    return rows.filter((row) => {
      if (q && String(searchOf(row)).toLowerCase().indexOf(q) < 0) return false;
      return sel.every(([k, v]) => matchSelect(row, k, v));
    });
  }
  // Below the breakpoint (px of the component's own width) a table becomes stacked cards.
  const isNarrow = (width, breakpoint) => Number(width) > 0 && Number(width) < (Number(breakpoint) || 640);
  const activeCount = (values) => Object.entries(values || {}).filter(([k, v]) => k !== 'search' && !isNil(v)).length;
  const resultText = (shown, total, noun) => (shown === total ? total + ' ' + (noun || 'items') : shown + ' of ' + total + ' ' + (noun || 'items'));
  // List header text: "30 jobs" with no filter active, "Showing 4 of 30 jobs" when a search or select is active.
  const listHeaderText = (shown, total, noun, active) => (active ? 'Showing ' + shown + ' of ' + total + ' ' + (noun || 'items') : total + ' ' + (noun || 'items'));
  // Next index for roving focus. horizontal lists use Left/Right, vertical menus use Up/Down. -1 = key not handled.
  function nextIndex(key, i, n, vertical) {
    if (!n) return -1;
    const fwd = vertical ? 'ArrowDown' : 'ArrowRight', back = vertical ? 'ArrowUp' : 'ArrowLeft';
    if (key === fwd) return (i + 1) % n;
    if (key === back) return (i + n - 1) % n;
    if (key === 'Home') return 0;
    if (key === 'End') return n - 1;
    return -1;
  }
  const STATUS = {
    ok: { icon: '✓', label: 'OK' }, warning: { icon: '▲', label: 'Warning' }, failed: { icon: '✕', label: 'Failed' },
    off: { icon: '○', label: 'Off' }, unknown: { icon: '?', label: 'Unknown' }
  };
  const ALIAS = { error: 'failed', fail: 'failed', warn: 'warning', healthy: 'ok', success: 'ok' };
  function chipSpec(status) { const k = ALIAS[status] || status; return Object.assign({ key: STATUS[k] ? k : 'unknown' }, STATUS[k] || STATUS.unknown); }
  const MODES = { dry: { icon: '◐', label: 'Test mode' }, paused: { icon: '❚❚', label: 'Paused' }, off: { icon: '○', label: 'Off' } };
  // A mode chip is only shown when the mode is NOT the normal one.
  const modeVisible = (mode, normal) => !isNil(mode) && mode !== (normal || 'live');
  const modeSpec = (mode) => Object.assign({ icon: '◐', label: String(mode) }, MODES[mode] || {});

  /* ---------- helpers ---------- */
  let uid = 0;
  const nextId = (p) => p + '-' + (++uid);
  const h = (tag, cls, text) => { const n = document.createElement(tag); if (cls) n.className = cls; if (text !== undefined && text !== null) n.textContent = String(text); return n; };
  const emit = (host, name, detail) => host.dispatchEvent(new CustomEvent(name, { bubbles: true, detail }));
  const toNode = (v) => (v && typeof v === 'object' && v.nodeType ? v : document.createTextNode(isNil(v) ? '' : String(v)));
  // Split a host's children into named slot children and the rest, and empty the host.
  function takeSlots(host) {
    const slots = {}, rest = [];
    for (const c of Array.from(host.childNodes)) {
      const s = c.nodeType === 1 ? c.getAttribute('slot') : null;
      if (s) { c.removeAttribute('slot'); (slots[s] = slots[s] || []).push(c); } else rest.push(c);
    }
    host.textContent = '';
    return { slots, rest };
  }
  const define = (name, cls) => { if (!customElements.get(name)) customElements.define(name, cls); };
  const FOCUSABLE = 'button:not([disabled]),[href],input:not([disabled]),select:not([disabled]),textarea:not([disabled]),[tabindex]:not([tabindex="-1"])';
  const focusables = (root) => Array.from(root.querySelectorAll(FOCUSABLE)).filter((e) => !e.hidden && !e.closest('[hidden]') && e.getAttribute('aria-disabled') !== 'true');

  /* ---------- ih-chip ---------- */
  // <ih-chip status="ok|warning|failed|off|unknown">text</ih-chip>; label attr overrides the default words.
  // hide-ok: a status chip that disappears while everything is fine.
  // <ih-chip variant="mode" mode="dry" normal="live" explain="One line"></ih-chip>: hidden when mode === normal; tap shows explain.
  class IHChip extends HTMLElement {
    static get observedAttributes() { return ['status', 'label', 'mode', 'normal', 'variant', 'explain', 'hide-ok']; }
    connectedCallback() { this._render(); }
    attributeChangedCallback() { if (this.isConnected) this._render(); }
    _render() {
      // Authored text is read once, before the first render (upgrade runs attributeChangedCallback first).
      if (this._text === undefined) this._text = this.hasAttribute('label') ? null : (this.textContent || '').trim();
      const mode = this.getAttribute('variant') === 'mode';
      let spec, tone;
      if (mode) {
        const m = this.getAttribute('mode');
        this.hidden = !modeVisible(m, this.getAttribute('normal'));
        spec = modeSpec(m); tone = m === 'off' ? 'off' : 'warning';
      } else { spec = chipSpec(this.getAttribute('status')); tone = spec.key; this.hidden = this.hasAttribute('hide-ok') && tone === 'ok'; }
      const text = this.getAttribute('label') || (!mode && this._text) || spec.label;
      const explain = mode ? this.getAttribute('explain') : null;
      this.setAttribute('data-tone', tone);
      this.textContent = '';
      const body = explain ? h('button', 'ihc-chip-body') : h('span', 'ihc-chip-body');
      const icon = h('span', 'ihc-chip-icon', spec.icon); icon.setAttribute('aria-hidden', 'true');
      body.append(icon, h('span', 'ihc-chip-text', text));
      if (explain) {
        body.type = 'button'; body.setAttribute('aria-expanded', 'false');
        const note = h('span', 'ihc-chip-note', explain); note.hidden = true; note.id = nextId('ihc-note'); note.setAttribute('role', 'note');
        body.setAttribute('aria-controls', note.id);
        body.addEventListener('click', () => { note.hidden = !note.hidden; body.setAttribute('aria-expanded', String(!note.hidden)); });
        this.append(body, note);
      } else this.append(body);
    }
  }

  /* ---------- ih-button ---------- */
  // <ih-button variant="primary|secondary|quiet|destructive" disabled loading>Label</ih-button>
  class IHButton extends HTMLElement {
    static get observedAttributes() { return ['disabled', 'loading']; }
    connectedCallback() {
      if (this._built) return;
      this._built = true;
      this.setAttribute('role', 'button');
      this.setAttribute('data-ih-component', 'ih-button');
      this.addEventListener('click', (e) => { if (this._inert()) { e.stopImmediatePropagation(); e.preventDefault(); } }, true);
      this.addEventListener('keydown', (e) => {
        if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); if (!this._inert()) this.click(); }
      });
      this.addEventListener('click', () => {
        const form = this.closest('form');
        if (!this._inert() && form && this.getAttribute('type') === 'submit') form.requestSubmit ? form.requestSubmit() : form.submit();
      });
      this._sync();
    }
    attributeChangedCallback() { if (this._built) this._sync(); }
    _inert() { return this.hasAttribute('disabled') || this.hasAttribute('loading'); }
    _sync() {
      const inert = this._inert();
      this.setAttribute('aria-disabled', String(inert));
      this.tabIndex = inert ? -1 : 0;
      if (this.hasAttribute('loading')) this.setAttribute('aria-busy', 'true'); else this.removeAttribute('aria-busy');
      const spin = this.querySelector(':scope > .ihc-spin');
      if (this.hasAttribute('loading') && !spin) { const s = h('span', 'ihc-spin'); s.setAttribute('aria-hidden', 'true'); this.prepend(s); }
      else if (!this.hasAttribute('loading') && spin) spin.remove();
    }
  }

  /* ---------- ih-card, ih-metric ---------- */
  // <ih-card heading="Title" description="One line" tone="bad"> content <ih-button slot="actions">..</ih-button> </ih-card>
  class IHCard extends HTMLElement {
    static get observedAttributes() { return ['heading', 'description']; }
    connectedCallback() {
      if (this._built) return;
      if (!this.hasAttribute('heading')) return;       // plain use: leave authored markup alone
      this._built = true;
      const { slots, rest } = takeSlots(this);
      const head = h('div', 'ihc-card-head'), titles = h('div', 'ihc-card-titles');
      this._t = h('h2', 'ihc-card-title', this.getAttribute('heading'));
      this._d = h('p', 'ihc-card-desc', this.getAttribute('description') || ''); this._d.hidden = !this.hasAttribute('description');
      titles.append(this._t, this._d);
      head.append(titles);
      if (slots.actions) { const a = h('div', 'ihc-card-actions'); a.append(...slots.actions); head.append(a); }
      const body = h('div', 'ihc-card-body'); body.append(...rest);
      this.append(head, body);
    }
    attributeChangedCallback() {
      if (!this._built) return;
      this._t.textContent = this.getAttribute('heading') || '';
      this._d.textContent = this.getAttribute('description') || ''; this._d.hidden = !this.hasAttribute('description');
    }
  }
  // <ih-metric label="Failing" value="2" unit="jobs" context="last check 09:30" tone="ok|warning|bad"></ih-metric>
  class IHMetric extends HTMLElement {
    static get observedAttributes() { return ['label', 'value', 'unit', 'context', 'tone']; }
    connectedCallback() { if (this.hasAttribute('label') || this.hasAttribute('value')) this._render(); }
    attributeChangedCallback() { if (this.isConnected && (this.hasAttribute('label') || this.hasAttribute('value'))) this._render(); }
    _render() {
      this.textContent = '';
      const v = h('span', 'ihc-metric-value', this.getAttribute('value') || '');
      const u = this.getAttribute('unit');
      const line = h('div', 'ihc-metric-line'); line.append(v); if (u) line.append(h('span', 'ihc-metric-unit', u));
      this.append(h('span', 'ihc-metric-label', this.getAttribute('label') || ''), line);
      const c = this.getAttribute('context');
      if (c) this.append(h('span', 'ihc-metric-context', c));
    }
  }

  /* ---------- ih-page-heading, ih-tools-menu ---------- */
  // <ih-page-heading heading="Jobs" description="One sentence."> <ih-chip slot="status">..</ih-chip> <ih-tools-menu slot="tools">..</ih-tools-menu> </ih-page-heading>
  class IHPageHeading extends HTMLElement {
    static get observedAttributes() { return ['heading', 'description']; }
    connectedCallback() {
      if (this._built) return;
      this._built = true;
      const { slots } = takeSlots(this);
      const row = h('div', 'ihc-heading-row');
      this._h = h('h1', 'ihc-heading-title', this.getAttribute('heading') || '');
      const end = h('div', 'ihc-heading-end');
      if (slots.status) { const s = h('div', 'ihc-heading-status'); s.append(...slots.status); end.append(s); }
      if (slots.tools) end.append(...slots.tools);
      row.append(this._h, end);
      this._p = h('p', 'ihc-heading-desc', this.getAttribute('description') || ''); this._p.hidden = !this.hasAttribute('description');
      this.append(row, this._p);
    }
    attributeChangedCallback() {
      if (!this._built) return;
      this._h.textContent = this.getAttribute('heading') || '';
      this._p.textContent = this.getAttribute('description') || ''; this._p.hidden = !this.hasAttribute('description');
    }
  }
  // <ih-tools-menu><button data-action="check">Check again</button></ih-tools-menu>; or menu.items = [{action,label,pressed}]
  // Event: ih-action {action}. Glyph button, aria-label "Tools", no shadow. Esc / outside click / Tab close it.
  class IHToolsMenu extends HTMLElement {
    connectedCallback() {
      if (this._built) return;
      this._built = true;
      const kids = Array.from(this.children).filter((c) => c.hasAttribute('data-action'));
      const items = kids.map((c) => ({ action: c.getAttribute('data-action'), label: c.textContent, pressed: c.hasAttribute('aria-pressed') ? c.getAttribute('aria-pressed') === 'true' : undefined }));
      this.textContent = '';
      this._btn = h('button', 'ihc-tools-btn', '☰'); this._btn.type = 'button';
      this._btn.setAttribute('aria-label', this.getAttribute('label') || 'Tools');
      this._btn.setAttribute('aria-haspopup', 'menu'); this._btn.setAttribute('aria-expanded', 'false');
      this._panel = h('div', 'ihc-tools-panel'); this._panel.setAttribute('role', 'menu'); this._panel.hidden = true;
      this._btn.addEventListener('click', () => (this._panel.hidden ? this.open(true) : this.close(false)));
      this._btn.addEventListener('keydown', (e) => { if (e.key === 'ArrowDown') { e.preventDefault(); this.open(true); } });
      this._panel.addEventListener('keydown', (e) => this._key(e));
      this._outside = (e) => { if (!this._panel.hidden && !this.contains(e.target)) this.close(false); };
      this.append(this._btn, this._panel);
      this.items = items;
    }
    disconnectedCallback() { if (this._outside) document.removeEventListener('click', this._outside); }
    set items(list) {
      this._items = list || [];
      if (!this._built) return;
      this._panel.textContent = '';
      for (const it of this._items) {
        const b = h('button', 'ihc-tools-item', it.label); b.type = 'button'; b.setAttribute('role', it.pressed === undefined ? 'menuitem' : 'menuitemcheckbox');
        if (it.pressed !== undefined) b.setAttribute('aria-checked', String(!!it.pressed));
        b.addEventListener('click', () => { this.close(true); emit(this, 'ih-action', { action: it.action }); });
        this._panel.append(b);
      }
    }
    get items() { return this._items || []; }
    open(focusFirst) {
      this._panel.hidden = false; this._btn.setAttribute('aria-expanded', 'true');
      document.addEventListener('click', this._outside);
      const f = this._panel.querySelector('button'); if (focusFirst && f) f.focus();
    }
    close(focusButton) {
      this._panel.hidden = true; this._btn.setAttribute('aria-expanded', 'false');
      document.removeEventListener('click', this._outside);
      if (focusButton) this._btn.focus();
    }
    _key(e) {
      const btns = Array.from(this._panel.querySelectorAll('button')), i = btns.indexOf(document.activeElement);
      if (e.key === 'Escape') { e.preventDefault(); this.close(true); return; }
      if (e.key === 'Tab') { this.close(false); return; }
      const n = nextIndex(e.key, i, btns.length, true);
      if (n >= 0) { e.preventDefault(); btns[n].focus(); }
    }
  }

  /* ---------- ih-segmented ---------- */
  // <ih-segmented label="View" value="today"><button data-value="today">Today</button>...</ih-segmented>
  // Event: change {value}. One choice always selected; arrows move and select.
  class IHSegmented extends HTMLElement {
    static get observedAttributes() { return ['value']; }
    connectedCallback() {
      if (this._built) return;
      this._built = true;
      const opts = Array.from(this.children).filter((c) => c.hasAttribute('data-value')).map((c) => ({ value: c.getAttribute('data-value'), label: c.textContent }));
      this.setAttribute('role', 'radiogroup');
      if (this.hasAttribute('label')) this.setAttribute('aria-label', this.getAttribute('label'));
      this.textContent = '';
      this.addEventListener('keydown', (e) => {
        const b = this._buttons(), i = b.indexOf(document.activeElement), n = nextIndex(e.key, i, b.length, false);
        if (n >= 0) { e.preventDefault(); this.value = b[n].getAttribute('data-value'); b[n].focus(); }
      });
      this.options = opts;
    }
    _buttons() { return Array.from(this.querySelectorAll('button')); }
    set options(list) {
      this._opts = list || [];
      if (!this._built) return;
      this.textContent = '';
      for (const o of this._opts) {
        const b = h('button', 'ihc-seg-btn', o.label); b.type = 'button'; b.setAttribute('role', 'radio'); b.setAttribute('data-value', o.value);
        b.addEventListener('click', () => { this.value = o.value; });
        this.append(b);
      }
      this._sync();
    }
    get options() { return this._opts || []; }
    get value() { return this.getAttribute('value') || ''; }
    set value(v) {
      const next = String(v), changed = next !== this.value;
      this.setAttribute('value', next);
      if (changed) emit(this, 'change', { value: next });
    }
    attributeChangedCallback() { if (this._built) this._sync(); }
    _sync() {
      const b = this._buttons(); let cur = this.value;
      if (!b.some((x) => x.getAttribute('data-value') === cur) && b.length) cur = b[0].getAttribute('data-value');
      for (const x of b) { const on = x.getAttribute('data-value') === cur; x.setAttribute('aria-checked', String(on)); x.tabIndex = on ? 0 : -1; }
    }
  }

  /* ---------- ih-collapsible-row ---------- */
  // <ih-collapsible-row heading="Title" summary="One line" open> <ih-chip slot="chip">..</ih-chip> <ih-button slot="actions">..</ih-button> detail... </ih-collapsible-row>
  // No detail children: a plain row (no chevron). Event: ih-toggle {open}.
  class IHCollapsibleRow extends HTMLElement {
    static get observedAttributes() { return ['heading', 'summary', 'open']; }
    connectedCallback() {
      if (this._built) return;
      this._built = true;
      const { slots, rest } = takeSlots(this);
      const hasDetail = rest.some((n) => n.nodeType === 1 || (n.nodeType === 3 && n.textContent.trim()));
      const head = h('div', 'ihc-row-head');
      const tog = h(hasDetail ? 'button' : 'div', 'ihc-row-toggle');
      const text = h('span', 'ihc-row-text'), line = h('span', 'ihc-row-line');
      this._title = h('span', 'ihc-row-title', this.getAttribute('heading') || '');
      line.append(this._title);
      if (slots.chip) { const c = h('span', 'ihc-row-chip'); c.append(...slots.chip); line.append(c); }
      this._sum = h('span', 'ihc-row-summary', this.getAttribute('summary') || ''); this._sum.hidden = !this.hasAttribute('summary');
      text.append(line, this._sum);
      tog.append(text);
      if (hasDetail) {
        tog.type = 'button';
        const chev = h('span', 'ihc-chevron'); chev.setAttribute('aria-hidden', 'true'); tog.append(chev);
        this._body = h('div', 'ihc-row-body'); this._body.id = nextId('ihc-body'); this._body.append(...rest);
        tog.setAttribute('aria-controls', this._body.id);
        tog.addEventListener('click', () => this.toggle());
        this._tog = tog;
      }
      head.append(tog);
      if (slots.actions) { const a = h('div', 'ihc-row-actions'); a.append(...slots.actions); head.append(a); }
      this.append(head); if (this._body) this.append(this._body);
      this._sync();
    }
    get isOpen() { return this.hasAttribute('open'); }
    toggle(force) {
      const next = force === undefined ? !this.isOpen : !!force;
      if (next === this.isOpen) return;
      if (next) this.setAttribute('open', ''); else this.removeAttribute('open');
      emit(this, 'ih-toggle', { open: next });
    }
    attributeChangedCallback() {
      if (!this._built) return;
      this._title.textContent = this.getAttribute('heading') || '';
      this._sum.textContent = this.getAttribute('summary') || ''; this._sum.hidden = !this.hasAttribute('summary');
      this._sync();
    }
    _sync() { if (!this._tog) return; this._tog.setAttribute('aria-expanded', String(this.isOpen)); this._body.hidden = !this.isOpen; }
  }

  /* ---------- ih-filter-panel ---------- */
  // <ih-filter-panel for="jobs" search-label="Search jobs" fields='[{"key":"status","label":"Status","options":[{"value":"ok","label":"OK"}]}]'>
  // Always-visible bar: search (with a small x that clears only the text), a Filters button (badge = active selects, aria-expanded)
  // and a "Reset filters" button shown only while a search or select is active. The selects collapse under the bar.
  // Event ih-filter {search, <key>: value}. With for="<table id>" it drives that ih-table, which shows the "Showing X of Y" line.
  class IHFilterPanel extends HTMLElement {
    connectedCallback() {
      if (this._built) return;
      this._built = true;
      this._fields = this._fields || this._parse();
      const row = h('div', 'ihc-filter-row');
      const box = h('div', 'ihc-filter-searchbox');
      this._search = h('input', 'ihc-filter-search'); this._search.type = 'search';
      const lab = this.getAttribute('search-label') || 'Search';
      this._search.placeholder = lab; this._search.setAttribute('aria-label', lab);
      this._x = h('button', 'ihc-filter-x', '\u00d7'); this._x.type = 'button'; this._x.setAttribute('aria-label', 'Clear search'); this._x.hidden = true;
      box.append(this._search, this._x);
      this._toggle = h('button', 'ihc-filter-toggle'); this._toggle.type = 'button';
      this._toggleLabel = h('span', '', 'Filters'); this._badge = h('span', 'ihc-filter-badge'); this._badge.hidden = true;
      this._toggle.append(this._toggleLabel, this._badge);
      this._reset = h('button', 'ihc-filter-reset', '\u21ba'); this._reset.type = 'button'; this._reset.disabled = true; this._reset.setAttribute('aria-label', 'Reset filters'); this._reset.title = 'Reset filters';
      this._panel = h('div', 'ihc-filter-fields'); this._panel.id = nextId('ihc-filters');
      this._toggle.setAttribute('aria-controls', this._panel.id);
      row.append(box, this._toggle, this._reset);
      this.append(row, this._panel);
      this._search.addEventListener('input', () => this._changed());
      this._x.addEventListener('click', () => { this._search.value = ''; this._changed(); this._search.focus(); });
      this._reset.addEventListener('click', () => this.clear());
      this._toggle.addEventListener('click', () => this._setOpen(this._panel.hidden));
      this._buildFields();
      this._setOpen(this.hasAttribute('open'));
      this._changed(true);
    }
    _parse() { try { return JSON.parse(this.getAttribute('fields') || '[]'); } catch (e) { return []; } }
    set fields(list) { this._fields = list || []; if (this._built) { this._buildFields(); this._changed(); } }
    get fields() { return this._fields || []; }
    _buildFields() {
      this._panel.textContent = ''; this._sel = {};
      for (const f of this._fields) {
        const l = h('label', 'ihc-filter-field'); l.append(h('span', '', f.label));
        const s = h('select'); const all = h('option', '', f.all || 'All'); all.value = ''; s.append(all);
        for (const o of f.options || []) { const x = h('option', '', typeof o === 'object' ? o.label : o); x.value = typeof o === 'object' ? o.value : o; s.append(x); }
        s.addEventListener('change', () => this._changed());
        this._sel[f.key] = s; l.append(s); this._panel.append(l);
      }
    }
    _setOpen(open) { this._panel.hidden = !open; this._toggle.setAttribute('aria-expanded', String(open)); }
    values() { const v = { search: this._search.value }; for (const k of Object.keys(this._sel)) v[k] = this._sel[k].value; return v; }
    // Resets the selects AND the search text.
    clear() { this._search.value = ''; for (const k of Object.keys(this._sel)) this._sel[k].value = ''; this._changed(); }
    _changed(initial) {
      const v = this.values(), n = activeCount(v), hasSearch = v.search !== '';
      this._badge.textContent = n ? String(n) : ''; this._badge.hidden = !n;
      this._toggle.setAttribute('aria-label', n ? 'Filters, ' + n + ' active' : 'Filters');
      this._x.hidden = !hasSearch; this._reset.disabled = !(n || hasSearch);
      const f = this.getAttribute('for'), target = f && document.getElementById(f);
      if (target && typeof target.setFilter === 'function') target.setFilter({ search: v.search, selects: Object.assign({}, v, { search: undefined }) });
      if (!initial) emit(this, 'ih-filter', v);
    }
  }

  /* ---------- ih-collapsible detail helpers used by tables ---------- */
  const cellNode = (col, row) => {
    const v = col.render ? col.render(row) : row[col.key];
    return toNode(v);
  };
  const sortValue = (col, row) => (col.sortValue ? col.sortValue(row) : row[col.key]);
  const textOf = (col, row) => {
    const v = col.text ? col.text(row) : col.render ? col.render(row) : row[col.key];
    return isNil(v) ? '' : String(v && typeof v === 'object' && v.nodeType ? v.textContent : v);
  };

  /* ---------- ih-table ---------- */
  // t.columns = [{key,label,sortable,sortValue(row),render(row)->Node|text,text(row),primary,chip,hideNarrow}]; t.rows = [...]
  // t.rowId = (row)=>id; t.detail = (row)=>Node|null; t.matchers = {key:(row,value)=>bool}; t.setFilter({search,selects})
  // Attributes: noun="jobs", breakpoint="640", sort="key", dir="asc|desc", empty="text". Events: ih-sort, ih-row-toggle, ih-table-count.
  class IHTable extends HTMLElement {
    connectedCallback() {
      if (this._built) return;
      this._built = true;
      this._cols = this._cols || []; this._rows = this._rows || []; this._expanded = new Set(); this._filter = this._filter || { search: '', selects: {} };
      this._sortKey = this.getAttribute('sort'); this._sortDir = this.getAttribute('dir') === 'desc' ? 'desc' : 'asc';
      this.rowId = this.rowId || ((r) => r.id);
      this._narrow = isNarrow(this.clientWidth, this.getAttribute('breakpoint'));
      if (typeof ResizeObserver === 'function') { this._ro = new ResizeObserver(() => this._resize()); this._ro.observe(this); }
      else { this._win = () => this._resize(); window.addEventListener('resize', this._win); }
      this.render();
    }
    disconnectedCallback() { if (this._ro) this._ro.disconnect(); if (this._win) window.removeEventListener('resize', this._win); }
    set columns(c) { this._cols = c || []; if (this._built) this.render(); }
    get columns() { return this._cols || []; }
    set rows(r) { this._rows = r || []; if (this._built) this.render(); }
    get rows() { return this._rows || []; }
    setFilter(f) { this._filter = f || { search: '', selects: {} }; if (this._built) this.render(); }
    sortBy(key, dir) { this._sortKey = key; this._sortDir = dir === 'desc' ? 'desc' : 'asc'; this.render(); emit(this, 'ih-sort', { key, dir: this._sortDir }); }
    _resize() {
      const n = isNarrow(this.clientWidth, this.getAttribute('breakpoint'));
      if (n !== this._narrow && this.clientWidth > 0) { this._narrow = n; this.render(); }
    }
    visibleRows() {
      const cols = this._cols, matchers = this.matchers || {};
      const q = filterRows(this._rows, this._filter,
        (row) => cols.filter((c) => c.searchable !== false).map((c) => textOf(c, row)).join(' ') + ' ' + (this.searchText ? this.searchText(row) : ''),
        (row, k, v) => (matchers[k] ? !!matchers[k](row, v) : String(row[k]) === String(v)));
      const col = cols.find((c) => c.key === this._sortKey);
      return col ? sortRows(q, (r) => sortValue(col, r), this._sortDir) : q;
    }
    collapseAll() { this._expanded.clear(); this.render(); }
    // Open one row's detail (keeps the others) and move focus to it.
    expand(id) {
      this._expanded.add(String(id)); this.render();
      const b = this.querySelector('[data-focus-key="row-' + String(id).replace(/"/g, '\\"') + '"]') || this.querySelector('ih-collapsible-row[open]');
      if (b) { if (b.scrollIntoView) b.scrollIntoView({ block: 'center' }); if (b.focus) b.focus(); }
    }
    _toggleRow(id, open) { if (open) this._expanded.add(id); else this._expanded.delete(id); emit(this, 'ih-row-toggle', { id, open }); }
    render() {
      if (!this._built) return;
      const rows = this.visibleRows(), total = this._rows.length;
      const focusKey = document.activeElement && this.contains(document.activeElement) ? document.activeElement.getAttribute('data-focus-key') : null;
      this.textContent = '';
      this._head(rows.length, total);
      if (!rows.length) { const e = h('p', 'ihc-table-empty', this.getAttribute('empty') || (total ? 'Nothing matches the filters.' : 'Nothing to show.')); this.append(e); }
      else if (this._narrow) this._renderCards(rows);
      else this._renderTable(rows);
      emit(this, 'ih-table-count', { shown: rows.length, total });
      if (focusKey) { const again = this.querySelector('[data-focus-key="' + String(focusKey).replace(/"/g, '\\"') + '"]'); if (again) again.focus(); }
    }
    // List header: "30 jobs" / "Showing 4 of 30 jobs" (live region) and, on a phone, the compact Sort by control on the right.
    _head(shown, total) {
      const f = this._filter || {}, active = !!String(f.search || '').trim() || Object.values(f.selects || {}).some((v) => !isNil(v));
      const bar = h('div', 'ihc-listhead');
      const tot = h('p', 'ihc-table-total', listHeaderText(shown, total, this.getAttribute('noun'), active)); tot.setAttribute('role', 'status'); tot.setAttribute('aria-live', 'polite');
      bar.append(tot);
      const sortable = this._cols.filter((c) => c.sortable !== false);
      if (this._narrow && sortable.length) {
        const sort = h('div', 'ihc-sortbar');
        const s = h('select', 'ihc-sort-select'); s.setAttribute('aria-label', 'Sort by');
        sortable.forEach((c) => { const o = h('option', '', c.label); o.value = c.key; if (c.key === this._sortKey) o.selected = true; s.append(o); });
        s.addEventListener('change', () => this.sortBy(s.value, this._sortDir));
        const asc = this._sortDir === 'asc';
        const d = h('button', 'ihc-sort-dir', asc ? '\u2191' : '\u2193'); d.type = 'button';
        d.setAttribute('aria-label', asc ? 'Sort direction: ascending. Switch to descending' : 'Sort direction: descending. Switch to ascending');
        d.addEventListener('click', () => this.sortBy(this._sortKey || sortable[0].key, asc ? 'desc' : 'asc'));
        sort.append(s, d); bar.append(sort);
      }
      this.append(bar);
    }
    _renderTable(rows) {
      const wrap = h('div', 'ihc-table-wrap'), table = h('table', 'ihc-table');
      const thead = h('thead'), hr = h('tr');
      this._cols.forEach((c) => {
        const th = h('th'); th.scope = 'col';
        const sortable = c.sortable !== false;
        if (!sortable) { th.textContent = c.label; hr.append(th); return; }
        const on = c.key === this._sortKey;
        th.setAttribute('aria-sort', on ? (this._sortDir === 'asc' ? 'ascending' : 'descending') : 'none');
        const b = h('button', 'ihc-sort'); b.type = 'button'; b.setAttribute('data-focus-key', 'sort-' + c.key);
        const arrow = h('span', 'ihc-sort-arrow', on ? (this._sortDir === 'asc' ? '↑' : '↓') : '↕'); arrow.setAttribute('aria-hidden', 'true');
        b.append(h('span', '', c.label), arrow);
        b.addEventListener('click', () => this.sortBy(c.key, on && this._sortDir === 'asc' ? 'desc' : 'asc'));
        th.append(b); hr.append(th);
      });
      thead.append(hr);
      const tbody = h('tbody');
      for (const row of rows) {
        const id = String(this.rowId(row)), det = this.detail ? this.detail(row) : null, open = !!det && this._expanded.has(id);
        const tr = h('tr', 'ihc-tr'); if (det) tr.classList.add('ihc-clickable');
        const did = nextId('ihc-detail');
        this._cols.forEach((c, i) => {
          const td = h('td');
          if (i === 0 && det) {
            const b = h('button', 'ihc-cell-toggle'); b.type = 'button'; b.setAttribute('aria-expanded', String(open)); b.setAttribute('aria-controls', did); b.setAttribute('data-focus-key', 'row-' + id);
            b.append(cellNode(c, row)); const ch = h('span', 'ihc-chevron'); ch.setAttribute('aria-hidden', 'true'); b.append(ch);
            td.append(b);
          } else td.append(cellNode(c, row));
          tr.append(td);
        });
        tbody.append(tr);
        if (det) {
          tr.addEventListener('click', (e) => { if (e.target.closest('a,input,select,ih-button,.ihc-sort') ) return; this._toggleRow(id, !open); this.render(); });
          if (open) { const dr = h('tr', 'ihc-detail-row'); dr.id = did; const dt = h('td'); dt.colSpan = this._cols.length; dt.append(det); dr.append(dt); tbody.append(dr); }
        }
      }
      table.append(thead, tbody); wrap.append(table); this.append(wrap);
    }
    _renderCards(rows) {
      const primary = this._cols.find((c) => c.primary) || this._cols[0], chipCol = this._cols.find((c) => c.chip), others = this._cols.filter((c) => c !== primary && c !== chipCol && !c.hideNarrow);
      const list = h('div', 'ihc-cards');
      for (const row of rows) {
        const id = String(this.rowId(row));
        const card = document.createElement('ih-collapsible-row');
        card.classList.add('ihc-card-row');
        card.setAttribute('heading', textOf(primary, row));
        if (chipCol) { const c = cellNode(chipCol, row); const s = h('span'); s.setAttribute('slot', 'chip'); s.append(c); card.append(s); }
        const first = others[0]; if (first) card.setAttribute('summary', first.label + ': ' + textOf(first, row));
        const body = h('div', 'ihc-card-detail'), dl = h('dl', 'ihc-kv');
        for (const c of others.slice(1)) { const dd = h('dd'); dd.append(cellNode(c, row)); dl.append(h('dt', '', c.label), dd); }
        body.append(dl);
        const det = this.detail ? this.detail(row) : null; if (det) body.append(det);
        card.append(body);
        if (this._expanded.has(id)) card.setAttribute('open', '');
        card.addEventListener('ih-toggle', (e) => { if (e.target !== card) return; e.stopPropagation(); this._toggleRow(id, e.detail.open); });
        list.append(card);
      }
      this.append(list);
    }
  }

  /* ---------- ih-dialog ---------- */
  // <ih-dialog heading="New task"> body <ih-button slot="actions" data-close>Cancel</ih-button> </ih-dialog>; d.show(); d.close('ok')
  // Event: close {returnValue}. IHElements.confirm({heading,message,confirm,destructive}) -> Promise<boolean>.
  class IHDialog extends HTMLElement {
    connectedCallback() {
      if (this._built) return;
      this._built = true;
      this.hidden = !this.hasAttribute('open');
      const { slots, rest } = takeSlots(this);
      const box = h('div', 'ihc-dialog-box'); box.setAttribute('role', 'dialog'); box.setAttribute('aria-modal', 'true'); box.tabIndex = -1;
      const title = h('h2', 'ihc-dialog-title', this.getAttribute('heading') || ''); title.id = nextId('ihc-dlg');
      box.setAttribute('aria-labelledby', title.id);
      const body = h('div', 'ihc-dialog-body'); body.append(...rest);
      box.append(title, body);
      if (slots.actions) { const f = h('div', 'ihc-dialog-actions'); f.append(...slots.actions); box.append(f); }
      this.append(box); this._box = box;
      this.addEventListener('click', (e) => {
        if (e.target === this) this.close('cancel');
        else if (e.target.closest('[data-close]')) this.close(e.target.closest('[data-close]').getAttribute('data-close') || 'cancel');
      });
      this.addEventListener('keydown', (e) => {
        if (this.hidden) return;
        if (e.key === 'Escape') { e.preventDefault(); this.close('cancel'); return; }
        if (e.key !== 'Tab') return;
        const f = focusables(box); if (!f.length) { e.preventDefault(); box.focus(); return; }
        const first = f[0], last = f[f.length - 1], active = document.activeElement;
        if (e.shiftKey && (active === first || active === box)) { e.preventDefault(); last.focus(); }
        else if (!e.shiftKey && active === last) { e.preventDefault(); first.focus(); }
      });
      if (this.hasAttribute('open')) this.show();
    }
    show() {
      this._returnFocus = document.activeElement;
      this.setAttribute('open', ''); this.hidden = false;
      document.documentElement.classList.add('ihc-modal-open');
      const f = focusables(this._box).filter((e) => !e.matches('[data-close]'))[0] || focusables(this._box)[0];
      (f || this._box).focus();
    }
    close(returnValue) {
      if (this.hidden) return;
      this.hidden = true; this.removeAttribute('open');
      document.documentElement.classList.remove('ihc-modal-open');
      this.returnValue = returnValue === undefined ? '' : returnValue;
      if (this._returnFocus && this._returnFocus.focus) this._returnFocus.focus();
      emit(this, 'close', { returnValue: this.returnValue });
    }
    get isOpen() { return !this.hidden; }
  }
  function confirmDialog(o) {
    return new Promise((resolve) => {
      const d = document.createElement('ih-dialog');
      d.setAttribute('heading', o.heading || 'Are you sure?');
      d.append(h('p', '', o.message || ''));
      const cancel = document.createElement('ih-button'); cancel.setAttribute('variant', 'secondary'); cancel.setAttribute('slot', 'actions'); cancel.setAttribute('data-close', 'cancel'); cancel.textContent = o.cancel || 'Cancel';
      const ok = document.createElement('ih-button'); ok.setAttribute('variant', o.destructive ? 'destructive' : 'primary'); ok.setAttribute('slot', 'actions'); ok.setAttribute('data-close', 'ok'); ok.textContent = o.confirm || 'Confirm';
      d.append(cancel, ok);
      d.addEventListener('close', (e) => { resolve(e.detail.returnValue === 'ok'); setTimeout(() => d.remove(), 0); });
      document.body.append(d); d.show();
    });
  }

  /* ---------- ih-empty, ih-loading, ih-error ---------- */
  // <ih-empty heading="No jobs" message="Why and what to do."></ih-empty>; <ih-loading message="Loading"></ih-loading>
  // <ih-error heading="Could not read" message="Plain words" retry="Check again"></ih-error> emits "retry".
  function stateClass(name, role, live) {
    return class extends HTMLElement {
      static get observedAttributes() { return ['heading', 'message', 'retry']; }
      connectedCallback() {
        if (!this._tpl && !this.hasAttribute('heading') && !this.hasAttribute('message')) return;   // authored content stays
        this._render();
      }
      attributeChangedCallback() { if (this.isConnected && (this.hasAttribute('heading') || this.hasAttribute('message'))) this._render(); }
      _render() {
        this._tpl = true;
        this.textContent = '';
        this.setAttribute('role', role); this.setAttribute('aria-live', live);
        if (name === 'ih-loading') { const s = h('span', 'ihc-spin'); s.setAttribute('aria-hidden', 'true'); this.append(s); }
        if (this.getAttribute('heading')) this.append(h('strong', 'ihc-state-title', this.getAttribute('heading')));
        if (this.getAttribute('message')) this.append(h('span', 'ihc-state-msg', this.getAttribute('message')));
        if (name === 'ih-error' && this.getAttribute('retry')) {
          const b = document.createElement('ih-button'); b.setAttribute('variant', 'secondary'); b.textContent = this.getAttribute('retry');
          b.addEventListener('click', () => emit(this, 'retry', {}));
          this.append(b);
        }
      }
    };
  }

  define('ih-chip', IHChip); define('ih-button', IHButton); define('ih-card', IHCard); define('ih-metric', IHMetric);
  define('ih-page-heading', IHPageHeading); define('ih-tools-menu', IHToolsMenu); define('ih-segmented', IHSegmented);
  define('ih-collapsible-row', IHCollapsibleRow); define('ih-filter-panel', IHFilterPanel); define('ih-table', IHTable);
  define('ih-dialog', IHDialog);
  define('ih-empty', stateClass('ih-empty', 'status', 'polite')); define('ih-loading', stateClass('ih-loading', 'status', 'polite')); define('ih-error', stateClass('ih-error', 'alert', 'assertive'));

  // <dl> of label/value pairs for row details. rows: [[label, value]].
  function kv(rows) {
    const dl = h('dl', 'ihc-kv');
    for (const [k, v] of rows) dl.append(h('dt', '', k), h('dd', '', isNil(v) ? 'Not reported' : v));
    return dl;
  }

  window.IHElements = {
    confirm: confirmDialog, kv,
    logic: { isNil, compareValues, sortRows, filterRows, isNarrow, activeCount, resultText, listHeaderText, nextIndex, chipSpec, modeSpec, modeVisible }
  };
})();
