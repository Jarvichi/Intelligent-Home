# Changelog

## [0.7.1] - 2026-12-28
- The page has the shared menu button (☰) at the top right, with "Check again" in it. No other change.

## [0.7.0] - 2026-12-27
- New optional `broker_url` and `broker_key` options: the shared Discord bot token is asked from the Orchestrator broker first (secret name `discord_bot_token`). The broker token is used only when it matches `discord_token`, or that option is empty; if it differs, your option is kept. With the broker off, unset or not answering, the option is used as before. The log says only `broker`, `option` or `differs`. `discord_tokens` (per persona) and `api_token` do not change.

## [0.6.3] - 2026-12-26
- Fix: 0.6.2 could play a message twice on a HomePod. It now resends only when Home Assistant says the stream failed, not when the speaker was never seen 'playing'.
- Fix: a speaker stuck on 'playing' long after its clip ended no longer causes messages to be skipped.

## [0.6.2] - 2026-12-26
- Fix: a HomePod whose AirPlay link had dropped refused the message (`Failed to stream media to the Apple TV`) or never started playing. The add-on now reconnects the speaker (reloads its Home Assistant config entry), waits, and sends the message once more.

## [0.6.1] - 2026-12-22
- Fix: a HomePod could not play longer messages (`failed to init decoder`). The cause is in pyatv, which Home Assistant uses to stream the link: it cannot start an MP3 larger than 57,344 bytes (about a sentence). A clip above that size is now served to the speaker as FLAC, converted with ffmpeg when it is fetched; smaller clips and the cache are unchanged.
- `/status` and the start log report the right version (they still said 0.5.0).

## [0.6.0] - 2026-12-22
- Each persona sends its Discord voice messages from its OWN bot. New option `discord_tokens` (list of `persona=bot token`); a persona without an entry still uses `discord_token`. Before this, Rob's and Claire's voice notes arrived from Clara's bot. Tests in `tests/test_voice.py`.

## [0.5.2] - 2026-12-14
- Database helper (`ihlib/db.py`): a thread's connection is closed automatically once the thread has finished, so a server that starts one thread per request no longer runs out of open files ('Too many open files', 'unable to open database file'). No other change.

## [0.5.1] - 2026-12-01
- New logo and icon (purple house with a brain). No code change.

## [0.5.0] - 2026-11-29
- Add `POST /prepare` (same body as `/speak`): renders the message and keeps the clip in the cache. It plays nothing and never touches a volume. Answers `prepared`, `cached` (cheap, nothing rendered) or `error` with a reason, plus `duration_s`. Same text limit and persona/speaker permission rules as `/speak`; quiet hours do not apply (it is silent). Two requests for the same clip share one render. `dry` when the add-on or request is dry.
- Fix: a message longer than 120 characters is never streamed with `tts.speak` any more when `base_url` is set. The add-on waits (up to 90 s) for the clip and plays the cached clip by link; if it is not ready it answers `error`, reason `clip not ready: ...`, and plays nothing. (A HomePod that starts on audio that is still being made fails with `failed to init decoder`.) Short messages still fall back to `tts.speak`.
- A WAV clip whose header declares an unknown length (streamed audio) is repaired before it is stored, so decoders that need the real length accept it.
- A failed Home Assistant call now says `HTTP <code>: <Home Assistant message>` instead of only `HTTPError`; tokens and link signatures are removed, text is trimmed to 200 characters.
- `/status` recent results now include `via` (`cached clip` or `tts.speak`) and `error`.

## [0.4.4] - 2026-11-28
- Move the page to the shadcn/ui look (shared ih_ui) and trim custom styles that fought it.

## [0.4.3] - 2026-11-27
- Add five themes with shared colours and visual details.

## [0.4.2] - 2026-11-27
- Apply the active Intelligent Home appearance across add-ons.

## [0.4.1] - 2026-11-27
- Update the shared Intelligent Home visual theme and components.

All notable changes to this add-on are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the add-on uses semantic versioning.

## [0.4.0] - 2026-11-19

### Fixed
- The Speaker page could not play a clip in the browser (Listen). The audio route answered every request with a plain 200 and no `Accept-Ranges`/206 support; Safari, iOS and Chromium media playback start with a `Range` request and refuse such a stream. The route now supports single byte ranges (206, 416 for an unsatisfiable range), uses a relative ingress URL (never the signed `base_url` link) and sniffs m4a and aac as well. If the audio element still refuses, the page fetches the file and plays it from memory, and shows an error instead of failing silently.

### Added
- Cache space bar on the page (used MB of `cache_mb`, with %), refreshed after generate, delete and pin. `/status` and `/api/info` stats now carry `percent`, `auto_pinned`, `auto_pin_uses` and `auto_pin_days`.
- Pin column and a Pinned filter (all, pinned only, not pinned); the Pin/Unpin button was already there.
- Usage tracking: every real cache hit is one use with a timestamp (table `uses` in `/data/ih.db`, migration 2, kept 90 days or `auto_pin_days` if longer). Dry runs, the admin page (generate, listen, play) and filler seeding are not uses; a filler that is played is.
- Auto-pin: options `auto_pin_uses` (default 5; 0 switches it off) and `auto_pin_days` (default 30). A clip used at least that many times within that many days is pinned and marked `auto` (badge on the page). A pin or unpin from the page is remembered: a clip you unpinned is never auto-pinned again until you pin it yourself.
- Table shows total uses and uses in the last 30 days; every column header sorts.

## [0.3.0] - 2026-11-19

### Added
- Clip cache: every message that is rendered is kept as a file under `/data/cache/<engine>/<voice>/<sha1 of the normalised text>.<ext>` (not part of backups) with an index in the add-on database (`/data/ih.db`: engine, voice, text, label, size, created, last_used, hits, pinned). A request checks the cache first: a hit plays at once, a miss renders, stores and plays. The same phrase under two voices or engines is two entries. The Discord voice clip uses the cache too (a dry run reads it but stores nothing).
- Limits: `cache_mb` (default 1024) caps the total size; after each store the least recently used unpinned clips are deleted until it fits. Unpinned clips not used for `cache_days` (default 30) expire. Pinned clips are never deleted.
- Fillers: `POST /speak` takes `filler=<label>`. The cached phrase plays at once while the real message renders; it must finish (or is stopped) before the real clip starts. If the phrase is not cached for that voice, or playback of cached clips is not set up, the filler is skipped. `seed_fillers` (default on) makes the pinned phrases One moment, Just checking, Alarm armed, Alarm disarmed and Good morning for the engine default voice and each configured voice (at start in live mode, and on first use of a voice).
- `base_url` option: the address a speaker can use to fetch clips from this add-on (for example `http://<home assistant host>:8831`). Clips are served at `/clip/<id>.<ext>` with a signed, 10-minute link (no bearer needed, the signature uses `api_token`). Without it, messages still play through `tts.speak` as before (and are still cached), but fillers and "play on speaker" from the page are not available.
- Ingress page (admin only): table of clips with search, voice and engine filters and Clear, Listen, Play on speaker, Pin or Unpin, Delete, and a box to type a message, pick a voice, then Generate (saved) or Generate and play. In dry mode nothing is played on a speaker.
- `dry_run` answers carry `cache`: hit or miss, clip and cache size, and which clips a store would evict. `GET /status` shows cache totals.

## [0.2.0] - 2026-11-19

### Added
- Voice clip to Discord: `POST /speak` takes `to` (`speaker` default, `discord` or `both`), `discord_user` (a name from `discord_users`, never a raw ID) and optional `caption` (true = the text also goes as a separate message). The audio is rendered by Home Assistant text-to-speech with the same engine and voice as the speaker, without playing anything (no speaker, no volume change, no queue).
- It is sent as a true Discord voice message (round player bubble): ffmpeg converts the audio to ogg/opus (libopus, mono, 48 kHz), the duration and a 256-point waveform are measured, and the message is sent with flag 8192 through the three-step upload. If Discord refuses the voice message, the clip is sent as a plain `voice-message.ogg` attachment (`delivery: attachment`).
- Options `discord_token` (secret), `discord_users` (`name=numeric id`) and `discord_permissions` (`persona=name1,name2` or `*`; a persona that is not listed may not send). Quiet hours do not block a DM (it makes no sound).
- `dry_run` (or dry mode) renders and measures the clip and reports `duration_s`, `audio_bytes`, `waveform_bytes`; it sends nothing.
- ffmpeg added to the Dockerfile. New helper `send_voice_message` in the shared `ihlib/discord.py` (copied into this add-on only; other add-ons keep their copy until their next sync).
- `GET /status` lists the `discord_users` names.

## [0.1.0] - 2026-11-18

### Added
- First version: a text-to-speech tool for the house speakers. `POST /speak` takes `text`, `persona`, `speaker` and optional `voice`, `volume` (0 to 1 or `keep`), `urgency` (`alert`), `skip_if_playing` and `dry_run`. It never writes a message: callers (the assistants) do.
- Engine order from the `engines` option (default Piper, then Kokoro). The voice option is passed to Piper only. If neither engine is available, or the speaker never starts playing within 20 s, the answer is `status: fallback` so the caller can play its old clip.
- Volume: set to `default_volume` (0.2), then restored to the earlier level after the speech (wait = max(5, ceil(length / 12) + 3) s). `volume: keep`, or a speaker listed in `keep_volume_speakers` (a group leader), leaves the volume alone.
- One message at a time per speaker, first come first served, with a maximum queue length and a wait limit. A speaker that is already playing is skipped (`status: skipped`) unless the caller says `skip_if_playing: false`.
- Rules callers cannot switch off, set in the options: which persona may use which speaker, speakers a persona may not use at night, quiet hours (only `urgency: alert` from a persona in `alert_personas` passes).
- `dry_run` returns the text, engine, voice, volume plan and allowed or blocked with the reason, and plays nothing. The add-on starts in dry mode, which does the same for every request.
- Why: speaking (voice, volume, queue, quiet rules) is one job; deciding what to say belongs to the assistants.
