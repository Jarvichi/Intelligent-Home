# IH UI package

The canonical, dependency-free UI tokens and native Web Component primitives for Intelligent Home add-ons. Pages load these local files from their own ingress origin; no CDN or third-party runtime is used.

Run `ih_ui/sync_ih_ui.sh` after changing canonical assets. Run it with `--check` to detect missing or stale copies in add-ons that contain `app/ui/`. Optional `patterns.css` is copied only to pages that have explicitly adopted `ih-patterns.css`; those pages must also serve and load it. Every IH add-on has an ingress page. Most use the standard status-console sidecar (`app/ui_server.py`); Cooking, Shopping, Orchestrator and Brain serve their richer page from the existing app server and expose the same assets through their Supervisor-only ingress handler.

Use `--shared-only` (also with `--check`) to sync tokens, components and adopted patterns without replacing status-page layouts or scripts that an add-on has customised.

New pages use `tokens.css` and `components.js`, relative asset/API URLs, `ih-` elements, and the requirements in the House Brain note `projects/intelligent-home/ih-ui-style-guide.md`.

The local [UI consistency plan](consistency.md) describes reusable Games patterns and their rollout across add-ons. The normative guide and durable design decisions live in the House Brain note `projects/intelligent-home/ih-ui-style-guide.md`.

## Top bar (`ih-nav`)

Every page puts `<ih-nav data-home-href="/app/32c8114c_ih_orchestrator" data-title="Name"></ih-nav>` as the first child of `<body>` (before `<ih-app>`) and loads `ih-ui.js`. It is sticky, with 44px targets. The hub omits `data-home-href`. Sub-screens call `IHNav.setTrail([{label: 'Parent', onClick: fn}], 'Title')` (empty list returns to the top-level look); `IHNav.goTop(href)` navigates the whole Home Assistant window (tested live: a plain link inside the ingress frame opens Home Assistant nested inside the frame, so links to other `/app/...` pages need `target="_top"`). Remaining adopters: Cooking, Brain, Shopping. Tests: `python3 -m unittest discover -s ih_ui/tests`.

## Look: shadcn/ui

Tokens, buttons, cards, badges, inputs, tabs, dialog, alert, table, switch, skeleton and toast follow the shadcn/ui neutral theme, rewritten as plain CSS and Web Components (no React, Tailwind or build step). Old `--ih-*` names are kept as aliases of the shadcn variables (`--background`, `--foreground`, `--card`, `--muted`, `--border`, `--input`, `--ring`, `--primary`, `--destructive`, `--radius`). Classes: `.btn` (+ `-secondary`, `-outline`, `-ghost`, `-destructive`, `-sm`), `.card` (+ `-header`, `-title`, `-description`, `-footer`), `.badge` (+ `-secondary`, `-outline`, `-destructive`), `.input`, `.label`, `.alert`, `.table`, `.switch`, `.skeleton`, `IHToast.show()`.

Licence: design tokens and component patterns adapted from shadcn/ui, Copyright (c) 2023 shadcn, MIT licence (https://github.com/shadcn-ui/ui). Fonts and icons stay local; no CDN.

## Shared interactions

`IHUI.menu(details, onClose)` gives a native details menu outside-click and Escape dismissal, restoring focus to its summary on Escape. It returns `close(focus)` and `destroy()`; call `destroy()` when removing the menu. Page code owns the content and can use `onClose` to close nested disclosures.

`IHUI.tabs(tablist, panels)` binds existing `role="tab"` buttons and their matching panels in the same order. It maintains `aria-selected`, roving keyboard focus and panel visibility, and supports Left, Right, Home and End. Give each tab `aria-controls` and each panel `aria-labelledby`. It returns `select(index, focus)`; keep the nodes in place when switching tabs so entered form values survive.

## Entity picker

The optional `entity-picker.js` and `entity-picker.css` provide a searchable picker for existing Home Assistant entities. Adopt them by copying them into an add-on UI as `ih-entity-picker.js` and `ih-entity-picker.css`, serving and loading both files, and including them in the add-on image. The UI sync script updates opted-in copies.

Call `IHEntityPicker.attach(input, loadEntities, {hints: ['battery']})`; `loadEntities` returns a promise for an array of `{id, name, state}`. The add-on supplies the directory through its own authenticated backend or Home Assistant session; the shared component never fetches or stores it. The returned `value()` gives the selected ID or manually entered text. Existing selections can be initialised by setting the input value to the saved ID. Attach once per input; hints only order results and never exclude entities.

## Page components (`elements.js` + `elements.css`)

Light-DOM Web Components. Pages compose them and add no CSS of their own for these pieces. Adopt in an add-on: copy `elements.js` / `elements.css` to `app/ui/ih-elements.js` / `ih-elements.css`, serve and load both after `ih-ui.js`, run `sync_ih_ui.sh` (it keeps opted-in copies current). `demo.html` shows every component (open it at 393px and 1440px, light and dark; serve `ih_ui/` with any static server). All text is set with `textContent`. Tests: `ih_ui/tests/test_elements.js` (sort, filter, responsive decision, keyboard, chip rules) and `test_elements.py`. Layout helpers: `<ih-stack>` (vertical gap), `<ih-grid>` (auto-fit columns, `--ih-grid-min`), `IHElements.kv([[label, value]])` returns a label/value `<dl>`.

### `ih-chip`
Status badge or mode chip, always icon plus text. Attributes: `status` (`ok|warning|failed|off|unknown`; also `error`, `warn`), `label` (text; else the element's own text, else the default word), `hide-ok` (hidden while ok). Mode variant: `variant="mode" mode="dry|paused|off" normal="live" label=".." explain="One line"` is hidden when `mode` equals `normal`; with `explain` it is a button that shows the line on tap. Example: `<ih-chip status="failed" label="2 jobs failing"></ih-chip>`.

### `ih-button`
`variant` = `primary` (default) `secondary` `quiet` `destructive`; `disabled`; `loading` (spinner, ignores clicks, `aria-busy`); `type="submit"` submits the parent form. Enter and Space work. Example: `<ih-button variant="secondary" loading>Checking…</ih-button>`.

### `ih-card`
`heading`, `description`, `tone="bad"`. Children are the body; children with `slot="actions"` go top right. Without `heading` the authored markup is left alone. Example: `<ih-card heading="Title" description="One line">content</ih-card>`.

### `ih-metric`
`label`, `value`, `unit`, `context`, `tone` (`ok|warning|bad`). Example: `<ih-metric label="Failing" value="2" unit="jobs" context="6 errors"></ih-metric>`.

### `ih-page-heading`
`heading`, `description`. Slots: `status` (chips, shown only when abnormal), `tools` (an `ih-tools-menu`). Example: `<ih-page-heading heading="Jobs" description="One sentence."><ih-chip slot="status" ...></ih-chip><ih-tools-menu slot="tools">..</ih-tools-menu></ih-page-heading>`.

### `ih-tools-menu`
The glyph button (aria-label "Tools", override with `label`), no shadow. Children `<button data-action="id">Label</button>` (add `aria-pressed` for a toggle) or `menu.items = [{action,label,pressed}]`. Event `ih-action` `{action}`. Arrows, Home/End move, Esc closes and returns focus, Tab and outside click close.

### `ih-segmented`
Sub-views of one area. `label` (aria-label), `value`; children `<button data-value="x">Label</button>` or `.options = [{value,label}]`. Event `change` `{value}`. Arrow keys move and select.

### `ih-collapsible-row`
`heading`, `summary`, `open`. Slots: `chip`, `actions` (buttons beside the row). Other children are the detail; with none it is a plain row. Method `toggle()`, event `ih-toggle` `{open}`.

### `ih-filter-panel`
One always-visible bar: search (small x inside, 44px, clears only the text), a Filters button (badge = number of active selects, `aria-expanded`) and a 44px reset button (↺, aria-label "Reset filters") that is always in the bar so nothing shifts: disabled until a search or select is active, then it resets both. The labelled selects ("All" neutral, 44px) expand under the bar with a minimal fade (off for reduced motion). `fields='[{"key","label","options":[{"value","label"}]}]'` or `.fields = [...]`, `search-label`, `open`. `for="<ih-table id>"` drives that table (`setFilter`). Methods `values()`, `clear()` (selects and search); event `ih-filter` (`{search, <key>: value}`). The result count is not in the panel: the table shows it.

### `ih-table`
Sortable columns (arrow shows direction, `aria-sort`), list header line (live region: "30 jobs", or "Showing 4 of 30 jobs" while a filter is active), row click expands the detail, never wider than its container: below `breakpoint` (default 640px, the component's own width) it becomes stacked `ih-collapsible-row` cards and the list header gains a compact Sort by control (select plus direction icon button) on the right. Set `.columns = [{key,label,sortable,sortValue(row),render(row)->Node|text,text(row),searchable,primary,chip,hideNarrow}]`, `.rows`, `.rowId`, `.detail = (row)=>Node|null`, `.matchers = {key:(row,value)=>bool}`. Attributes `noun`, `sort`, `dir`, `breakpoint`, `empty`. Methods `setFilter`, `sortBy`, `expand(id)`, `collapseAll()`, `visibleRows()`. Events `ih-sort`, `ih-row-toggle`, `ih-table-count`. Expanded rows stay open while filtering and refreshing.

### `ih-dialog`
Modal for create/edit/confirm. `heading`; children are the body; `slot="actions"` buttons (put `data-close="value"` on a button to close with that value). `show()`, `close(value)`; event `close` `{returnValue}`. Focus moves in, is trapped, Esc and backdrop click cancel, focus returns. `IHElements.confirm({heading,message,confirm,destructive})` returns a Promise of true/false.

### `ih-empty`
No data yet, with the reason and what to do. Attributes `heading`, `message`; also used by `ih-loading` and `ih-error`. Live region (`status`); toggle with `hidden`.

### `ih-loading`
Spinner plus `message` (respects reduced motion). Live region.

### `ih-error`
`heading`, `message`; `ih-error` also `retry="Button label"` and fires `retry`. Live regions (`status` / `alert`). Toggle with the `hidden` attribute. Example: `<ih-error heading="Could not read" message="Plain words" retry="Check again"></ih-error>`.
