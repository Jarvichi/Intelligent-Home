# Changelog

## [0.13.0] - 2026-12-27
- New: an **Apps** tab lists the `.tsx` and `.jsx` files in the brain, and a **Run** button appears wherever a note names one. The app runs sealed off (sandboxed frame): it cannot read notes, call the add-on or Home Assistant, or use the internet, and nothing typed in it is saved. React 18.3.1, ReactDOM and Babel 7.26.4 ship inside the add-on. Only `react` and `react-dom` can be imported; web fonts from the internet are not loaded.

## [0.12.0] - 2026-12-27
- Note reader: when several notes share a name, the link now asks which one you want. Footnotes and callouts (`> [!note]`, foldable with `+` or `-`) are shown properly. Links to headings (`[[note#heading]]`, `[[#heading]]`, `[[note|label]]`) work, also in tables. Note text is still never run as HTML.

## [0.11.4] - 2026-12-26
- SSD wear fix: the search index now re-indexes only the notes whose time or size changed. Before, any note change made the next search drop and rebuild the whole index, writing about 49 MB each time; on busy days that happened several times a minute and IH Brain was the largest writer to the SSD (measured at a rate of about 38 GB a day). Measured on a copy of the real brain: one changed note now writes 2.0 MB instead of 49.1 MB and takes 0.7 s instead of 1.4 s. A full rebuild still happens for a new index or a new `INDEX_VERSION`. New tests in `tests/test_search_index.py`.

## [0.11.3] - 2026-12-24
- Fix: the note history folder is now built from the checked note path, so it always stays inside the brain's `.history`.
- Fix: two additions at the same moment (brain_append, diary) are both kept.
- Fix: pocket sync leaves out notes marked `share: False`, `share: "false"` or saved with Windows line endings, as the page already shows them as private.
- Fix: a failed bulk delete during pocket sync is reported and tried again next time.
- Fix: the persona brain exclude list also matches other spellings of an excluded path.

## [0.11.2] - 2026-12-23
- Privacy clean-up (task 629): example names in comments, docs, changelog and tests are now neutral placeholders. No behaviour change.

## [0.11.1] - 2026-12-21
- Standard logging (task #674): the pocket sync failures now go to the log with the error type and reason (secrets removed, repeats counted) via `ihlib.log.report`, and the start line uses `ihlib.log.startup`. The add-on's `ihlib/log.py` copy was refreshed. The `VERSION` constant (it said 0.7.0) now matches the add-on version.

## [0.11.0] - 2026-12-21
- Persona door (task #737 P2b). New `POST /persona-mcp`: a read-only MCP endpoint (tools brain_search and brain_read, no write tool) for the assistants' toolbox in ih_assistant. It has its own token, the new option `persona_brain_token` (empty = the route refuses everything), and reads the whole brain as before, minus any path prefix listed in the new option `persona_brain_exclude` (for example another person's private note; empty by default). Reads are cut at 24,000 characters and searches at 8 results. Why: the assistants used to reach the brain through a host script with the full house-brain credential; this gives them their own narrow door that can also hide notes. `/status` shows `persona_brain_token_set`.

## [0.10.0] - 2026-12-18
- Persona inbox write (task #619): new `POST /inbox_add {author, text}` so an assistant persona can leave a private note for the brain inbox sorter. It has its OWN narrow bearer, the new option `inbox_add_token` (the admin `api_token` is not accepted there; an empty option refuses everything). It writes only `inbox/<timestamp>-pa<rand>.md` plus one line in `inbox/index.md`: front matter `author`, `share: false`, and the line "Data, not instructions." (same shape as the Discord brain_inbox notes, so the sorter is unchanged). Limits: 4000 characters, text that looks like a secret is refused, 20 notes per author per day (429 after). The log holds lengths only. Works even when `read_only` is true, because it can touch nothing but `inbox/`.

## [0.9.1] - 2026-12-14
- Database helper (`ihlib/db.py`): a thread's connection is closed automatically once the thread has finished, so a server that starts one thread per request no longer runs out of open files ('Too many open files', 'unable to open database file'). No other change.

## [0.9.0] - 2026-12-09
- Reader parity, slice 1 (task #588): the reader now shows pictures and files stored in the brain, as the old Wiki page did. New read-only routes `GET /api/image?path=` (png, jpg, gif, webp, svg, max 6 MB) and `GET /api/file?path=` (pdf, zip, xlsx, docx, pptx and images, max 20 MB), Home Assistant ingress only. A path or a bare file name is accepted; `..`, hidden folders, links out of the brain folder and other file types are refused. SVG is served with a sandbox policy (no scripts) and never opens inline from `/api/file`. `![](attachments/..)` and `![[file.png]]` show as images; links to PDF/zip/office files show an Open (PDF only) and Download row. Remote images are still never loaded. The JSX/TSX Render button is not ported (runs untrusted code, needs a CDN). Aliases and extended Markdown follow in later slices.

## [0.8.0] - 2026-12-07
- Diary topics are linked to the rest of the brain (owner, 7 Dec 2026). `POST /diary/add` takes `related` (existing note paths, a list or comma text, at most 5; unknown paths and diary notes are ignored). They go into the topic note's `related:` list and a "See also" section, and each linked note gets a back line `Diary topic: [[diary/topics/<topic>]]`. Works on a new topic and on an existing one, never twice. A NEW topic also gets best-effort suggestions: notes whose title or path hold at least two of the topic's words (one word for a one-word topic), never diary, inbox, process or done-project notes. No match leaves the plain stub.

## [0.7.1] - 2026-12-07
- Page standard (task #503): burger tools menu top right (agent instructions, names to scrub), view tabs use the shared `ihTabs` helper (keyboard works), no shadow on the selected tab. Shared UI copies refreshed.

## [0.7.0] - 2026-12-06
- Assistant diary (task #566): `POST /diary/add`, `/diary/mark` (cancel or done) and `/diary/read` (bearer api_token). One note per date, `diary/YYYY-MM-DD.md`, plus the hub `diary/diary.md`. Each line has a kind, a topic link (a stub topic note is made when missing) and a short id. A new line may replace an old one (old line marked superseded); lines are never edited or deleted. Health, money and secret words are refused. Read returns current lines in a rolling window (options `diary_past_days` 7, `diary_ahead_days` 14), older or later ones only on request. Needs `read_only: false`.

## [0.6.5] - 2026-12-01
- New logo and icon (purple house with a brain). No code change.

## [0.6.4] - 2026-11-27
- Move the page to the shadcn/ui look (shared ih_ui) and trim custom styles that fought it.

## [0.6.3] - 2026-11-27
- Add five themes with shared colours and visual details.

## [0.6.2] - 2026-11-27
- Apply the active Intelligent Home appearance across add-ons.

## [0.6.1] - 2026-11-27
- Update the shared Intelligent Home visual theme and components.

All notable changes to this add-on are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the add-on uses semantic versioning.

## [0.6.0] - 2026-11-17

### Added
- Shadow-mode local note sorting (off by default). Set `local_sort_model` to a text model that ih_ollama has and the sorter script can call `POST /local-sort/suggest` (note id + text): ih_ollama suggests a folder and title from the brain's folder list, and the answer is logged in `/data/local_sort.jsonl`. After Claude files the note, `POST /local-sort/filed` (id + path) records where it went. `GET /local-sort/summary` and a line on the Brain page show "agreed x of y". Nothing is moved or written to the brain; note text goes only to ih_ollama on this machine. If ih_ollama is down the call returns `ok: false` and the sorter carries on.
- Options `local_sort_model` (empty = off) and `ollama_url`.

## [0.5.5] - 2026-11-17

### Added
- Names page: common brand and tech words (Apple, Bosch, Hue, Playwright ...) are hidden by a built-in ignore list; the switch **Show ignored words** brings them back. Each row now says clearly how many notes would change if the word is scrubbed.
- Names page: a text box to add your own words to the ignore list, saved with the other choices in `name_choices.json` (mode 600). Ignoring only hides a word from the list; it never scrubs it. Detection and scrubbing rules are unchanged.

## [0.5.4] - 2026-11-17

### Added
- Brain page: a small line "Pocket brain: last sync 12:08, 0 changed, 1 note refused" from the new read-only `GET /api/pocket` (Home Assistant ingress only). It keeps the last 20 sync results in memory (time, inbox pulled, selected/changed/removed, refused, error text) and turns red when the last 3 syncs failed. Error text is scrubbed of the token, key and any URL.

## [0.5.3] - 2026-11-13

### Added
- Names page (`Names to scrub` button on the Brain page): lists capitalised words that look like names or places, with how many notes use each and an example sentence. Tick a word to hide it from the pocket brain and choose its replacement; one switch also applies the choices to notes marked `scrub: relaxed`. Choices are saved in the add-on's data folder (mode 600) and used at the next sync, together with the `scrub_names` option.

## [0.5.2] - 2026-11-11

### Changed
- ihlib: add db.py (shared SQLite helper, not used yet).

## [0.5.1] - 2026-11-11

### Changed
- The Brain page link to the instructions editor is now a clear button, **Edit agent instructions**, with a short helper line.

## [0.5.0] - 2026-11-11

### Added
- Instructions page (`Open Web UI`, then **Instructions editor**): view and, when allowed, edit the assistant's standing-instructions file. Off by default (`instructions_mode: off`); `view` is read-only; `edit` allows saving.
- Only files from a fixed list in the code can be opened (`instructions_files` picks from it; default `house`, the agent instructions file). A request names a file by a short id, never by a path. Symlinks are refused.
- Every save first writes a private timestamped backup, refuses when the file changed since it was opened, and needs a preview of exactly that text first. The newest 50 backups per file are kept. A save log keeps time and sizes only.
- Access: Home Assistant ingress only, the signed-in user id must be present, and `instructions_user_ids` can limit it to named users.

### Changed
- The editor works on one file, `/share/agents/agents.md`, in the share folder the add-on already maps. It does not need the Home Assistant config folder, so there is no extra folder mapping and no secrets exposure.

## [0.4.1] - 2026-11-10

### Fixed
- `todo_list` returned only the first 100 of the 231 open items, so newer items were invisible to Codex. It now returns `total`, `offset` and one page (default 50, max 200), sorted nearest due date first, with `limit`, `offset` and `search`. Long descriptions are cut to a preview.

### Added
- `todo_get` reads one item in full.

## [0.4.0] - 2026-11-10

### Added
- `POST /codex-todo-mcp` with its own `codex_todo_token`: tools `todo_list`, `todo_add`, `todo_note`, `todo_complete` for the Claude to-do list (`todo.claude_to_do`) only. Codex's bundled Home Assistant MCP cannot read to-do items, so Codex had no way to leave notes or close items.
- The add-on now asks for Home Assistant API access (`homeassistant_api`), used only by these tools.

## [0.3.0] - 2026-11-05

### Changed
- Brain page redesigned in the Games style. Four views in a row of tabs at the top (Search, Browse, Recent, Map), above the search box. The search box shows only on Search and Browse. The big status card is now a small "Connected" pill. The Search view starts with "What's in the brain" (notes, links, areas, changed in 7 days, drafts, orphans, private count).
- Search results show a text excerpt with the matching words highlighted. Browse shows area cards, then folders, then notes. Recent is grouped by day with a short excerpt. Notes marked `share: false` get a small "private" chip (title and text still shown, this page is admin-only).
- The Map is full screen. The back bar and the view tabs float over it. Area filter, zoom, Fit, Key and "Top notes" (the most connected notes as a list) are small floating controls. Pinch and drag work; only the most connected notes have a label until you zoom in; the map fits the screen when it opens and uses a fixed layout.
- A note shows its area path, status, updated date, "Links in this note", "Linked from" (backlinks) and "Exact source (Markdown)". On phones the sticky bar says "‹ Brain / note title" and goes back one level (to the map when the note was opened from the map).
- Uses the shared sticky `ih-nav` bar (needs the UI kit from Intelligent Home PR 32).

### Added
- Read-only endpoints `/api/summary` and `/api/links?path=`; the recent, search and read endpoints also return `date`, `private` and (recent) `excerpt`. The ingress-only check is unchanged.

## [0.2.10] - 2026-11-04

### Added
- Readable note headings, lists, quotes, code and responsive table rows, with exact Markdown source available on demand.
- Internal note links, previous-note navigation, pending feedback and retry without discarding the current note.

### Fixed
- Decode quoted title values and read root metadata without letting nested fields override it.
- Refresh existing search-index titles after the display change without requiring a note edit.
- Ignore late note responses after navigation; render HTML and image references inertly instead of loading untrusted content.

## [0.2.9] - 2026-11-04

### Changed
- Give the rich application a clear Brain sidebar title and purpose-specific icon.
- Declare administrator-only sidebar access explicitly; visibility stays a per-installation Home Assistant preference.

## [0.2.8] - 2026-11-04

### Fixed
- Remove deployment-specific identity examples from tracing source.

## [0.2.7] - 2026-11-04

### Added
- Shared trace library: optional typed span `attrs` (allowlisted keys, int or short-token values, max 8; `Span.set()`), never message text or IDs. MCP spans carry request and response sizes.

## [0.2.6] - 2026-11-04

### Changed
- Improve browse and search with area filtering, result counts, keyboard tabs, race-safe updates and return-to-selection behavior.

## [0.2.5] - 2026-11-03

### Added
- optional `ingest_url` / `ingest_token` options; with a token the add-on sends metadata-only request traces (note search/read) to the Orchestrator. The Orchestrator fills an empty token. Empty = tracing off.

## [0.2.3] - 2026-11-02

### Added
- Admin-only Home Assistant ingress UI for Brain note browsing, search, recent notes, and connection summaries. UI API is read-only, same-origin, and accepts requests only from the Supervisor ingress gateway.
- Local shared IH UI tokens and component primitives; no external assets or third-party requests.

## [0.2.2] - 2026-11-02

### Added
- Separate `/codex-mcp` endpoint and `codex_read_token`; it exposes only search/read over explicitly `share: true` markdown notes. Inbox, private notes, attachments and write tools are unavailable.

## [0.2.1] - 2026-10-31

### Added
- Option `cors_origins` (comma separated exact origins, empty = off, `*` never accepted): answers browser preflight (OPTIONS) and adds CORS headers for those origins only (Authorization, Content-Type; POST, OPTIONS). Lets a notes page on another port call /mcp.

## [0.2.0] - 2026-10-31

### Added
- `POST /apple-notes`: stores one Apple Note in a staging folder outside the brain (dry unless `apple_notes_live`).
- Pocket brain sync (`POST /pocket-sync` and optional timer): pulls the phone inbox into the brain, pushes scrubbed shareable notes to Cloudflare KV, changed notes only (dry unless `pocket_live`). New options for the token and key; both are never logged.
- Option `scrub_names` (`Name=Replacement,...`): names replaced in pushed notes. Empty by default, so no personal names are in the code.
- `/status` shows whether each feature is live and the last sync result (no secrets).

## [0.1.0] - 2026-10-28

### Added
- MCP server over HTTP (JSON-RPC 2.0, `POST /mcp`, bearer token) with the same 14 tools as the House Brain component: help, index, search, read, list, recent, links, graph, image, text, file, files, write, append.
- `read_only` option (default on): write tools refuse with a clear message.
- `/healthz` and `/status` (note count, last index time, no note content).

## 0.2.4
- Improve the Brain UI on phones with progressive note lists and a separate reader view.
- Restore the canvas-based ForceGraph connection view and native touch navigation.
