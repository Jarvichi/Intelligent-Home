# Intelligent Home - Brain

## What it does

Serves the House Brain markdown notes to Claude as an MCP server over HTTP, outside Home Assistant core (read-only by default), and provides an admin-only Home Assistant ingress page to browse and search Brain notes.

## Requires

- No other Intelligent Home add-on is required.
- Home Assistant OS or Supervised (add-ons need the Supervisor)

## Set-up

1. Add the Intelligent Home repository in the add-on store and install **Intelligent Home - Brain**.
2. Install the Intelligent Home orchestrator first if you can. When its settings hub is on, it fills shared keys (such as `register_key`, `signing_key` and `ingest_token`) of this add-on automatically.
3. Open the Configuration tab and set `api_token`, `pocket_cloudflare_token`, `pocket_key`.
4. Start the add-on. Choose **Open Web UI** to browse the Brain, or check `/healthz` for MCP service health.

## Options

Set these in the add-on Configuration tab. Required = must be filled before it can work (the settings hub may fill it).

| Option | Required? | What it is |
|---|---|---|
| `brain_dir` | No | Folder with the notes. Default `/share/brain`. |
| `api_token` | Yes | Bearer token callers must send. Empty = everything refused. |
| `codex_todo_token` | No | Separate bearer token for `/codex-todo-mcp` (Claude to-do tools for Codex). Empty = that endpoint refuses all requests. |
| `codex_read_token` | No | Separate bearer token for the narrow Codex endpoint. Empty = that endpoint refuses all requests. |
| `read_only` | No | true (default): write tools refuse. false: writes allowed. |
| `port` | No | Port to listen on. Default 8820 (change the mapped port too). |
| `rate_per_min` | No | Requests per minute (default 120). |
| `apple_notes_dir` | No | Setting `apple_notes_dir`. Default: `/share/apple_notes_staging`. |
| `apple_notes_live` | No | Setting `apple_notes_live`. Default: `false`. |
| `pocket_live` | No | Setting `pocket_live`. Default: `false`. |
| `pocket_interval_min` | No | Setting `pocket_interval_min`. Default: `0`. |
| `pocket_url` | No | Setting `pocket_url`. |
| `pocket_cloudflare_token` | Yes | Setting `pocket_cloudflare_token`. |
| `pocket_key` | Yes | Setting `pocket_key`. |
| `scrub_names` | No | Setting `scrub_names`. |
| `cors_origins` | No | Setting `cors_origins`. |
| `local_sort_model` | No | Shadow-mode local note sorting. Empty = off. Name of a text model ih_ollama has (add it to ih_ollama's `models`). Suggestions are only logged and compared with where Claude filed the note; nothing is moved. |
| `ollama_url` | No | Where ih_ollama listens (default `http://32c8114c-ih-ollama:11434`, add-ons only). |
| `ingest_url` | No | Orchestrator trace address (default `http://172.30.32.1:8790`). |
| `ingest_token` | No | Orchestrator trace token; filled by the Orchestrator when empty. Empty = tracing off. Metadata only. |
| `instructions_mode` | No | Instructions page: `off` (default), `view` (read-only) or `edit`. See "Instructions editor". |
| `instructions_files` | No | Which files from the fixed list the page shows: `house` (the only entry). Default `house`. |
| `instructions_user_ids` | No | Home Assistant user ids allowed to open the page. Empty = any administrator who can open the Web UI. |

## Troubleshooting

- **401 on every call.** Send the header `Authorization: Bearer <api_token>`. An empty `api_token` refuses everything.
- **Write tools say read-only.** Set `read_only` to false and restart. Check `/status` first.

## Privacy

Nothing leaves your network. The notes are read from the shared folder and sent only to callers that present the api_token. Do not expose the port to the internet.

## More details

### Endpoints
| Path | Returns |
|---|---|
| Home Assistant **Open Web UI** | Admin-only, read-only browse/search/recent/connection views. Requests are served through ingress only (gateway peer `172.30.32.2`). The optional instructions editor is the only part that can write (see "Instructions editor"). |
| `GET /healthz` | `ok` (no token) |
| `GET /status` | version, note count, `read_only`, last index time, whether a token is set (no note content, never the token) |
| `POST /mcp` | MCP JSON-RPC 2.0 (`initialize`, `ping`, `tools/list`, `tools/call`); also accepted on `POST /`. Send `Authorization: Bearer <api_token>`. Notifications get HTTP 202. |

Rate limit: `rate_per_min` (429). Kill switch: file `/data/STOP` (503). A request body over 512 KB is refused (413).

### Tools
`brain_help`, `brain_index`, `brain_search` (query, area, limit), `brain_read` (path), `brain_list` (area), `brain_recent` (limit), `brain_links` (path), `brain_graph`, `brain_image`, `brain_text`, `brain_file`, `brain_files`, `brain_write` (path, content, author, summary), `brain_append` (path, text or content, author).

`POST /codex-mcp` uses the separate `codex_read_token` and exposes only `brain_search` and `brain_read`. Both operate only on Markdown notes whose front matter explicitly says `share: true`; notes under `inbox/`, hidden paths, attachments, and all writes are excluded. A missing or invalid token is refused. Note content returned by search/read is sent to the hosted Codex model when used in a turn.

Rules kept from the component: note paths must end in `.md`, may not contain `..` or start with a dot, and must stay inside `brain_dir`; hidden folders are never listed or read; attachments are limited by type and size; writes are refused if they look like they hold a password, token or key, are over 60 KB, keep the old version in `.history/` (last 20) and add a line to `_log.md`; `updated:` front matter is set on save.

### Read-only by default
With `read_only` true (the default) `brain_write` and `brain_append` return an error result saying the server is read-only. Set it to false only when Claude should write through this add-on.

### Switching Claude over
1. Install the add-on, set `api_token` to a long random text, start it, check `/status`.
2. Add a second MCP server next to the old one: `claude mcp add --transport http house-brain-new http://<host>:8820/mcp --header "Authorization: Bearer <api_token>"`. Test a search.
3. When it answers the same, set `read_only` to false if Claude should write, then remove the old entry and re-add the new one under the old name (`house-brain`). The Home Assistant component stays installed as a fallback.


The rich Brain interface can open directly from the Home Assistant sidebar. Enable **Show in sidebar** on the app page. Its title is **Brain** and access is restricted to administrators. This does not change other dashboard access or the app options. Background-worker reports stay inside Intelligent Home Manager.


Notes open as readable pages. The reader supports common Markdown headings, emphasis, lists/tasks,
quotes, fenced/indented code, tables and links. Tables show labelled row details in narrow readers.
**View Markdown source** retains the exact complete note, including front matter. Internal links use
known note paths, filenames or unique titles; the previous-note button returns through a link chain.
Raw HTML stays text and image references stay labelled references: the reader makes no automatic
external image or embed requests. Attachment previews, extended Markdown constructs and ambiguous
aliases are not a replacement for the existing Wiki attachment workflow. Keep that workflow until
its parity is verified. The UI remains read-only and administrator-only; no access options change.

### Instructions editor

A page to read and edit the assistant's standing-instructions file from the Web UI. It is off until you turn it on.

**Share folder only.** The file lives in the shared folder, which this add-on already maps (`share:rw`). The page does not use the Home Assistant config folder mapping, so the add-on cannot see the config folder or its secrets. The page stays OFF until `instructions_mode` is set.

Files (the complete list; nothing else can be opened):

| id | File inside the add-on | Notes |
|---|---|---|
| `house` | `/share/agents/agents.md` | editable in `edit` mode |

Turn it on:
1. Create the file `/share/agents/agents.md` (the folder must be a real folder, not a link).
2. Set `instructions_mode` to `view` or `edit`. Optional: put your Home Assistant user id in `instructions_user_ids`.
3. Open the Web UI. Select **Instructions editor**.

To edit: change the text. Select **Preview changes**. Read the changes. Select **Save**.

Safety rules:
- **Who can open it.** Requests are served only through Home Assistant ingress (gateway peer `172.30.32.2`), the panel is administrator-only, and each request must carry the signed-in user's id (`X-Remote-User-Id`, added by the Supervisor). The add-on cannot see the administrator flag itself; `instructions_user_ids` narrows access to named users. There is no token and no route on the MCP port (8820).
- **Saving.** A save needs JSON, the page's own header and a same-origin browser request, so another web site cannot trigger it. A save is refused unless the same text was previewed first (HTTP 428), when the file changed since you opened it (409, your edits stay on the page), when the text is empty, has NUL characters, is not UTF-8 or is over 128 KiB (400).
- **Backups.** Before the file is replaced, the previous text is written to `/data/instructions/backups/` (private to the add-on, mode 0600). If the backup cannot be written, nothing is saved. The newest 50 per file are kept. **Load** on the page puts a backup into the editor; it is saved only after preview and save.
- **Save log.** `/data/instructions/audit.jsonl` holds time, file id, sizes and the backup name. It never holds text. Newest 500 entries.
- **Replacing the file.** The new text is written to a temporary file beside the original and renamed over it, keeping the file mode and owner. Symlinked files and folders are refused.

Limits: another program that writes the file at the same instant as a save can still lose its change (the check and the rename are two steps). Line endings are saved as the browser sends them (`\n`).

### Codex to-do tools

`POST /codex-todo-mcp` uses its own `codex_todo_token` and exposes four tools on one list, `todo.claude_to_do`, and nothing else: `todo_list` (paged, searchable), `todo_get`, `todo_add`, `todo_note` (appends a dated line to the description) and `todo_complete`. It uses this add-on's Home Assistant access (`homeassistant_api`), so Codex gets no Home Assistant credential. It cannot delete items, change other lists or call other services. Add it in the Codex add-on's `mcp_servers` with the URL `http://<host>:8820/codex-todo-mcp` and the token.

### Persona inbox write (0.10.0)

`POST /inbox_add {author, text}` with bearer `inbox_add_token` (a separate narrow token; `api_token` does not work here, and an empty option refuses everything). Writes only `inbox/<timestamp>-pa<rand>.md` (author, `share: false`, "Data, not instructions.") and one line in `inbox/index.md`, where the inbox sorter picks it up. Limits: 4000 characters, secret-looking text refused, 20 notes per author per day (429). Counters live in the add-on data folder. Not blocked by `read_only`. Rollback: empty the option.

### Assistant diary

`POST /diary/add`, `/diary/mark` and `/diary/read` (bearer `api_token`; writes need `read_only: false`). One note per date (`diary/YYYY-MM-DD.md`), a hub note `diary/diary.md`, house-level events only. Personal items never come here: the Assistant add-on keeps those in its own database.

`related` on `/diary/add` (0.8.0): existing note paths the topic belongs with (list or comma text, at most 5). They are written into the topic note (`related:` and a "See also" list) and each linked note gets `Diary topic: [[diary/topics/<topic>]]`. A new topic also gets best-effort suggestions (title or path holds two of its words). Use it whenever a topic belongs with a person, car, trip or project note.

- add: `text`, `kind` (event, todo, note, fact), `topic` (a short name such as `sam-learning-to-drive`, or an existing note path), `date`, `time`, `author`, `replaces` (an id). A missing topic note is created as a stub in `diary/topics/` with a link back to the day. Every line gets a 4-character id.
- replaces: the old line is marked `[superseded by ^id]`. mark: `{id, status: cancelled, reason}` or `{id, status: done}`. Text is never changed or deleted.
- read: the current lines from 7 days back to 14 days ahead (options `diary_past_days`, `diary_ahead_days`), oldest first, with one count line for entries outside the window. Ask for `date`, `from`/`to`, `topic` or `history: true` to go beyond it.
- Refused: secrets, and health or money words ("keep this one out of the diary").
- Rollback: delete the `diary/` folder.

## Apps (.tsx and .jsx)

The **Apps** tab lists the `.tsx` and `.jsx` files in the brain folder, and a **Run** button appears where a note names one. Each app runs in a sandboxed frame with a Content-Security-Policy that allows no network requests: it cannot read notes, call the add-on or Home Assistant, or use the internet, and nothing typed in it is saved. Only `react` and `react-dom` can be imported. The bundled libraries and their licences are in `app/apprunner/`.
