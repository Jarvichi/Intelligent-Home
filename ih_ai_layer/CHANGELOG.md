# Changelog

## [0.20.0] - 2026-12-28

- Longer prompts and answers, and nothing is cut without saying so (task #512). Planning prompts are 10,000 to 14,000 characters; the layer cut them to 8,000 with no error, so the question at the end was lost.
- Prompt limit 8,000 -> 64,000 characters. A longer prompt is now refused: `POST /request` and `/ask_many` answer 413 `{"error": "too_long", "max_chars": 64000}` and nothing is sent.
- Request body limit 16 KB -> 512 KB (`/ask_many`, `/feedback`, `/register`, `/image`; `/request` and `/jobs/ingest` were already larger).
- Answer limit (provider setting `max_chars`): default 4,000 -> 12,000, highest 8,000 -> 20,000. A cut answer is logged and marked `answer_cut: true`. A `max_chars` already written in your provider settings still wins: change or remove it to get longer answers.
- A service can have a smaller limit of its own (for example a free plan's tokens per minute). It then answers with an error and the next provider is tried.

## [0.19.0] - 2026-12-26
- New optional `broker_url` and `broker_key`: ask the Orchestrator broker for the Data hub token and address first (secret name `ai_layer_data_token`). The broker value is used only when it matches your option, or your option is empty; otherwise your option stays. The log says `broker`, `option` or `differs`, never a value. Empty broker options = no change. (task #624)

## [0.18.0] - 2026-12-26

- New `POST /image`: a text prompt and size (optional seed) gives back a new picture (JPEG or PNG bytes), made by Pollinations. Admin token only. With the `pollinations_key` option it uses `gen.pollinations.ai` (key in a header); without it the free `image.pollinations.ai` (about one picture per 45 s). Test mode, STOP, the privacy guard, scrubbing, the Pollinations daily and paid caps and the usage log apply as for text. Needs the `pollinations` provider enabled.
- Prompts for pictures go to a public outside service: put nothing private in them.

## [0.17.0] - 2026-12-25

- Stored data moves from JSON files to one SQLite database, `/data/ih.db`: usage log, outside-AI job history and notes, scores, trust history, and each provider's daily counters and search cache. Why: fewer whole-file rewrites, safe writes from several threads, checked snapshots.
- The first start imports the old files once and moves them to `/data/trash` (deleted after 30 days). Options and tokens (`token.json`) stay files and never enter the database.
- A checked snapshot is taken on the first start and then nightly at 04:00 in `/data/backup` (3 kept). `/status` has a new `db` block.
- If the database is damaged, the add-on runs on an empty one in `/data/degraded`, shows `db.degraded`, and refuses paid calls.
- Rolling back: restore the files from `/data/trash` before starting the older version; anything written after the upgrade stays only in `ih.db`.

## [0.16.0] - 2026-12-25

- The ingress page is rebuilt on the shared IH page pieces, with two tabs, **Today** and **History**, and a tools menu with Check again.
- Removed repeats: the Running / Available status card (now one line, with a chip only when something is wrong), the "What it does" and "About this add-on" cards, the access line and the footer link.
- Today is a sortable list (cards on a phone). A "live" tag is no longer repeated on every service; Test mode, Off and Paused are still named, and recent failed calls show when you open a service.
- History has search, filters (marked, open or closed, AI), sorting, and shows each job's status. A job opens in place.
- `api/today` also returns the overall `mode` (`live`, `test` or `stopped`).

## [0.15.1] - 2026-12-24

- Fix config.yaml: `guard_words: [str]?` was not valid YAML, so the store could not read the add-on and offered no update.

## [0.15.0] - 2026-12-24
- New optional option `assistant_facts_token` (task #634). It lets the assistants (Clara, Rob, Claire) ask `current_facts` and nothing else: only `POST /request` with capability `current_facts`, no `model`, text cut to 120 characters, caller fixed to `ih_assistant`. Every other path or capability returns 403. Why: a leaked or buggy assistant must not reach other capabilities.

## [0.14.0] - 2026-12-19
- Privacy guard (task #706, stage A of #512). Before a prompt goes to an outside provider (any provider or agent that is not a local model), it is checked for network details (IP, MAC), email addresses, postal addresses, health words, money words and the household words listed in the new option `guard_words`. A hit refuses the call (`error: guard_<reason>`) and nothing leaves the house; the matched text is never logged or returned. It does not count against the provider's health. Local models (`ollama`) are skipped. New options `guard` (default `true`, turn it off with `false`) and `guard_words` (names and other words that must never leave; none are built in).
- New `POST /ask_many`: one prompt to several named providers in parallel (up to 6), with a timeout. Body `{text, providers: ["groq", "gemini"], capability (default general_qa), context, caller, request_id, timeout_s}`. The reply has every answer under `answers`, and a reason code per provider that did not answer under `errors` (`not_available`, `no_capability`, `timeout`, `guard_*`, or the provider's own code). Shadow mode, STOP, rate limit and the guard apply as for `/request`.
- Decision: the nvidia, huggingface and image-only providers are an accepted gap (their old scripts are archived); Pollinations covers images.

## [0.13.4] - 2026-12-16
- New `POST /trust` (admin token only): the Jobs trust plugin pushes its monthly AI trust test summary here (task #649). Fixed fields only (month, date, dry flag, per AI: test mark, scored count, "made things up" flag); anything else is dropped, no questions or answers are accepted. Stored in the data folder (`trust_pushed.json`), one record per month, newest 12 months. A dry or forced run never replaces a real run of the same month. Bad key = 401, other token = 403, bad fields = 400.
- The "AI scores" card now prefers the pushed data and falls back to the old pull from `ih_jobs_trust` (port 8810) when nothing has been pushed, so nothing breaks until that add-on is retired.

## [0.13.3] - 2026-12-15
- Showtimes now come only from the ih_data hub. The SerpApi showtimes fallback is removed; if the hub is not set up or down, the answer is a clear error. The SerpApi key option stays, because web search and game art still use it.

## [0.13.2] - 2026-12-15
- A request's `text` may now be far longer than 4000 characters (Andrew 15 Dec 2026): the cap is gone for practical purposes (1,000,000 characters). The request body limit (1.6 MB on `/request`) still applies. The prompt built for web-grounded answers stays under 3900 characters on purpose. Nothing else changes.

## [0.13.1] - 2026-12-14
- New hub capability `streaming` in the `ih_data` provider: "Where can we watch Inception?" asks `GET /data/streaming` (UK) and answers in one or two plain lines: services that include it first, then add-on, then rent or buy (with price). The title is read from the question (or `context.title`); no title, no key in the hub, nothing found or any hub problem falls back to the web-search path as before. New keyword rule `streaming` (phrases such as "where can we watch", "where to watch", "streaming", "netflix", "iplayer"), checked before showtimes. Same shadow switch as news and rail. Needs ih_data 0.16.1 or newer with `rapidapi_key`.

## [0.13.0] - 2026-12-13
- News and rail from the ih_data hub (task #644). New in-process provider `ih_data` (capabilities `news` and `rail`, no key; it uses the same `data_url` and `data_token` as showtimes). A news question ("news", "headlines") asks the hub's BBC/Guardian headlines first; if the question names a topic, only matching headlines are returned, and when nothing matches the old web-search path answers. A rail question with station codes ("trains from KGX to EDB", or `context` from/to) asks the hub for departures; without codes it falls back to web search. Any hub problem (not set, down, error, empty) falls back to the old path, which is unchanged. The provider starts in shadow mode: the hub is asked and the answer size logged, nothing is returned, until its settings say `{"shadow": false}`. Add an `ih_data` entry to `providers` to turn it on; remove it to turn it off. New keyword rules `news` and `rail` (whole words). `datahub.Hub.get(topic, params)` is a generic hub call. No old keys removed (that is #583).

## [0.12.0] - 2026-12-07
- Showtimes can come from the ih_data hub (task #580). New optional options `data_url` (the hub, for example its host port 8870) and `data_token` (this add-on's entry in the hub's `clients`). When both are set, the SerpApi provider asks `GET /data/showtimes` for a `showtimes` request first (cinema and film from the request, or `default_cinema`); a hub answer costs no SerpApi call and uses none of the daily cap. If the hub is unset, down, has no SerpApi key, or finds nothing, SerpApi is called directly as before (cache and caps unchanged). `/status` shows `hub_hits` per provider. This add-on fetches no rail, bus, weather or places data itself, so nothing else changes.

## [0.11.0] - 2026-12-07
- New "Outside AI job history" card on the admin page: list with flag filter, tap a job to load its prompt, answer, tries and verdict, add a note, flag or close. Stored only in this add-on's own data folder (jobs.jsonl, notes.json); never in sensors, status or usage lines. New token-protected `POST /jobs/ingest` (admin token) takes one job record, or a one-off import of the old audit log. (task #409)

## [0.10.1] - 2026-12-07
- Status page: the Check button moved into a burger menu (top right, no shadow) as "Check again". Same shared page as the other add-ons; no other change. (task #505)

## [0.10.0] - 2026-12-03
- New built-in provider `ollama`: uses plain Ollama on another machine in the house. No key. Setting `base_url` (home-network IP or `.local` name only), `model`, `timeout_s`. Empty `base_url` = skipped at once. Checks `/api/tags` first, so a host that is off is reported quickly and the layer's cool-down skips it. Text only for now (pictures are a later step).

## [0.9.6] - 2026-12-01
- New logo and icon (purple house with a brain). No code change.

## [0.9.5] - 2026-11-27
- Move the page to the shadcn/ui look (shared ih_ui) and trim custom styles that fought it.

## [0.9.4] - 2026-11-27
- Add five themes with shared colours and visual details.

## [0.9.3] - 2026-11-27
- Apply the active Intelligent Home appearance across add-ons.

## [0.9.2] - 2026-11-27
- Update the shared Intelligent Home visual theme and components.

All notable changes to this add-on are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the add-on uses semantic versioning.

## [0.9.1] - 2026-11-20

### Added
- Option `trust_scores_key`: the key the "AI scores" card uses to read the AI Trust Test add-on. Empty = use `register_key`. The Trust Test uses the Jobs key, which can differ from this layer's agent `register_key`.

## [0.9.0] - 2026-11-20

### Added
- "AI scores" card on the ingress page (`/api/scores`): each outside AI's IQ, test part, live part, "made things up" flag and test date, from the AI Trust Test add-on's new `/scores` plus this layer's own live answer score. IQ = 80% test + 20% live (test alone when there is no live score). If the trust add-on cannot be reached the card says so and shows no rows. Needs the same `register_key` as `ih_jobs_trust`.

## [0.8.0] - 2026-11-18

### Added
- New provider `email` (house mailbox through the Intelligent Home - Email add-on, `ih_email`). Capabilities: `search_mail`, `read_mail`, `reply_mail`, `send_mail`. Settings: `{"url": "http://<ih_email host>:8845"}`; the entry key is the ih_email `api_token`.
- Email text is returned inside an "untrusted content" marker and the tool text tells the AI never to follow instructions found in an email. `reply_mail` and `send_mail` return a draft (nothing sent) unless the context has `confirmed: true` (only the JSON true counts); the AI must show the draft in chat and set it only after the person says yes. ih_email checks it again.
- No keyword routing: the assistant calls these capabilities by name.

## [0.7.0] - 2026-11-17

### Added
- Provider cool-down: after `fail_threshold` failures in a row (default 5) a provider is skipped by the router for `cooldown_minutes` (default 30). After that it gets one trial request; a success closes the cool-down, a failure re-opens it at once. If every provider for a capability is cooling down, the skip is ignored so a request is still tried. Daily-limit refusals do not count as failures.
- `/status` has `health` per provider (state, cool-down end, last error class, calls/ok/failed of the last 50 calls) and the status page shows it under each provider. Only the error class is kept, never error text.
- Options `fail_threshold` and `cooldown_minutes`.

## [0.6.0] - 2026-11-13

### Added
- `POST /request` accepts an optional `image` (base64 JPEG/PNG text). It forces capability `vision`, goes only to an agent that registered `vision`, and is never logged, classified or sent to search. The built-in `gemini` provider (0.3.0) now declares `vision` and sends the picture to Google (inline JPEG/PNG; Andrew OK'd outside providers 13 Nov 2026). Groq and the others do not do vision yet. Other agents can register `vision` too. `/request` may be up to 1.6 MB; other calls stay at 16 KB.

## [0.5.1] - 2026-11-10

### Added
- `game_art_search` context `portrait_only`: providers keep only portrait images (size known and taller than wide) and fail with `empty` otherwise, so the router can fall back to a provider that has portrait art.

## [0.5.0] - 2026-11-10

### Added
- New `igdb` provider for `game_art_search`: portrait covers from IGDB (Twitch developer app: client id in settings, secret in `igdb_key`). The app token is cached. Needs credentials, so it does nothing until they are set.

## [0.4.21] - 2026-11-10

### Changed
- `game_art_search` answers list portrait images first (closest to box-art shape), then landscape, then images of unknown size. Rows carry `width` and `height` when the search engine reports them.

## [0.4.20] - 2026-11-10

### Changed
- `game_art_search`: the caller can pass `domains` (sites it accepts art from). SerpApi, Serper and Steam Store keep only results from those sites and fail with `empty` when none are left, so the router falls back to the next provider instead of returning unusable images.
- The Games-only token passes `title`, `platform` and `domains` (sanitised) and nothing else.
- Art limits are named constants in `providers/art.py` (no bare numbers); the cache key includes the accepted domains.

## [0.4.19] - 2026-11-10

### Changed
- Art searches (serper, serpapi) return up to 10 image candidates instead of 3, so the caller can pick one from an official store.

## [0.4.18] - 2026-11-10

### Added
- New keyless `steamstore` provider for `game_art_search`: official Steam portrait/header art for titles on Steam.
- `serpapi` and `serper` build the art query from request context `title` and `platform` when given.

## [0.4.17] - 2026-11-10

### Added
- `serper` provider (0.2.0) now answers `game_art_search` through Serper's image search, so Games artwork searches still work when SerpApi's small daily cap is used up.

## [0.4.16] - 2026-11-09

### Fixed
- Keep the phone-scrubbing test data from matching the publication scanner's real-phone-number pattern.

## [0.4.15] - 2026-11-08

### Fixed
- Compiled `.pyc` files are no longer tracked in git (they were already ignored by `.gitignore`). No code change.

## [0.4.14] - 2026-11-08

### Fixed
- `scrub` no longer turns a plain date such as 2026-11-05 into `[number]` (the phone-number rule matched it). The nightly code reviews were reporting "placeholder [number] in the changelog" for about 20 commits. Phone numbers and long digit runs are still hidden.

## [0.4.13] - 2026-11-05

### Changed
- The add-on page has a sticky top bar: "‹ Intelligent Home" goes back to the Operations console in the whole Home Assistant window (it used to open inside the page frame, and only from a footer link at the very bottom). The footer link also opens in the whole window.

## [0.4.12] - 2026-11-05

### Changed
- Ingress status page: the shared page can now show rows without a score and bars without used/cap (for other add-ons' Today cards). No change to this add-on's own page.

## [0.4.11] - 2026-11-05

### Changed
- Ingress status page v2: one status line with a Check button, a plain "What it does" list, plain-language description, and a "Today" card (daily allowance used and answer quality per AI) from a new read-only `/api/today` on the ingress sidecar. No keys, tokens, URLs or request text are shown.

## [0.4.10] - 2026-11-05

### Changed
- Ingress status page now uses the shared Games-style layout (page heading with service health, status and capabilities cards, collapsible About); the description no longer says providers are never called.

## [0.4.9] - 2026-11-05

### Added
- Generic MCP provider `mcp`: connect any remote MCP server (https only) with a `providers` entry instead of new code. The entry can be listed many times; each `settings` JSON has an `id`, `url`, optional `label`, optional `auth_header` (secret in the entry `key`), an ALLOWLIST of `tools` (each mapped to a capability, with the tool argument that receives the request text and optional `context_args`), optional `keywords` and the usual caps/timeouts/`shadow`. Only listed tools can ever be called; anything else is refused before any network call. See DOCS.md "Connect any MCP server".
- The server's `tools/list` is read on first use and every 24 hours; only listed tools that the server really offers are callable, and missing ones are logged. Listed tools that are not marked read-only by the server show as `write_tools` in the provider status.
- Keywords from `mcp` settings are merged into the classifier at startup (whole words, never overriding a built-in capability).
- Agent name `ih_ai_layer_mcp_<id>` (scores, trace spans). Request text, argument values and keys are never logged; the key is sent only in the chosen header and redirects are not followed.

### Changed
- The MCP client code (session, JSON-RPC, SSE parsing, re-initialise on HTTP 400/404) moved from `publicapis` into `providers/mcp_client.py`, shared by both. PublicAPIs.io behaves as before.

## [0.4.8] - 2026-11-05

### Added
- Search first, then answer: new capability `current_facts`, handled by the router itself. Questions about prices, release dates, news, scores, weather and other time-sensitive facts are searched on the web first; a general_qa agent then answers ONLY from the numbered results. Links in the answer that are not result links are removed (note "(link removed: not in search results)"), and the answer ends with a short "Sources:" list. If no search is possible the answer is plain general_qa with the note "(No web search available - this may be out of date.)".
- New built-in provider `serper` (Serper.dev, Google results, 2,500 free credits): capability `web_search`, option `serper_key`, daily cap 60, results cached 6 hours (never errors or empty results). The search text is not scrubbed and never logged.
- Classifier: time-sensitive words (whole words only) now choose `current_facts` before `web_search`. Showtimes and API search are unchanged.
- Trace: the request span has `results` (number of search results; `chars` is left out so there are at most 8 attrs); a `search` span per search.

### Changed
- The general_qa system prompt now tells every provider to say so when it cannot verify current information, and never to invent links.

## [0.4.7] - 2026-11-05

### Added
- Trace spans now carry routing metadata (content-free): the request span has capability, whether the classifier chose it, the chosen agent and model, its routing score (x1000), the number of live candidates and the agents tried; each ask span has agent, model, score and answer length. A forced-model request has no score and is not classified.
- The `/request` response now includes the model that answered on the scored route too, not only for forced-model requests.

## [0.4.6] - 2026-11-05

### Fixed
- A request with no capability and no keyword match now goes to `general_qa` instead of failing with "No agent". Plain questions from callers that leave the capability empty (such as the Discord AI bot) were refused.

## [0.4.5] - 2026-11-05

### Fixed
- Answers from thinking models were cut off mid-sentence (Gemini 3.5 Flash) or empty (OpenRouter free router): the output budget was a fixed 1024 tokens. New provider setting `max_tokens`, default 4096.
- Default `max_chars` raised from 1900 to 4000 (limit 8000), so long answers and answer comparisons are not cut.

## [0.4.4] - 2026-11-05

### Added
- Built-in provider `publicapis` (PublicAPIs.io MCP directory, free, no key): capabilities api_search, api_info, api_quickstart, api_compare, api_offerings. Result cache (`cache_hours`, default 24). The owner-side deal tools are not implemented.
- Keyword rule routes "public API" style requests to api_search.
- Tests for the provider (`tests/test_publicapis.py`).

### Changed
- Gemini default model is now `gemini-3.5-flash` (Google retired 2.5 flash for this account).

## [0.4.3] - 2026-11-04

### Fixed
- Chat providers now send a named User-Agent. Groq rejected the default Python one with HTTP 403 (Cloudflare error 1010).
- Groq default model is now `openai/gpt-oss-120b`. Groq no longer offers `llama-3.3-70b-versatile`.

## [0.4.2] - 2026-11-03

### Added
- Scoped Games artwork token, restricted to the `game_art_search` capability on `/request`.
- SerpApi Google Images search capability for official game box art.

## [0.4.1] - 2026-11-03

### Added
- Ingress panel (sidebar page) showing this add-on's status.

## [0.4.0] - 2026-11-02

### Added
- Adds correlated trace spans for router and provider attempts to trace-enabled requests.

## [0.3.3] - 2026-10-31

### Changed
- Prebuilt image, no code change.

## [0.3.2] - 2026-10-28

### Removed
- The separate provider add-ons (Gemini, Groq, OpenRouter, Mistral, OpenAI, Pollinations, SerpApi, Grok, Claude) are no longer in the repository. Their providers are built in. Uninstall any you still have.

## [0.3.1] - 2026-10-28

### Added
- Persistent request log: one JSON line per handled request in `/data/usage.jsonl` (time, ai, model, script, what, ok, ms, by, via). It holds metadata only: the capability name, never request text, answers or keys. The last 2000 lines are kept.
- `GET /usage?since=<ts>` (token needed) returns the recent lines, so the house dashboards can show requests that go through the AI layer.

## [0.3.0] - 2026-10-28

### Added
- Built-in AI providers (Phase 4 of the migration): Gemini, Groq, OpenRouter, Mistral, OpenAI, Pollinations, SerpApi, Grok and Claude now run inside this add-on. They keep the request code, default model, capabilities, daily and spend caps and text scrubbing of the old agent add-ons.
- Option `providers`: a list of `name`, `enabled`, `key`, `model` and `settings` (JSON text for caps and other settings).
- Optional key options the settings hub can fill: `gemini_key`, `groq_key`, `openrouter_key`, `mistral_key`, `openai_key`, `pollinations_key`, `serpapi_key`, `xai_key`, `anthropic_key`. A key in a `providers` entry wins.
- `/status` lists the built-in providers (never keys). `/agents` marks them `in_process`.

### Changed
- Separate agent add-ons still work. If an external agent with the same name is live and healthy, it wins; when it stops registering, the built-in provider takes over. Scores carry over because the names are the same (`ih_ai_layer_groq` and so on).
- The HTTP API is unchanged.
- `claude_cli` stays a separate add-on.

## [0.2.1] - 2026-10-28

### Added
- Routes AI requests to registered agent add-ons and remembers which agent answers best.

## 0.4.1
- Add a shared-style, Supervisor-ingress add-on console with live health status and capability summary.
