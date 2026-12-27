# Intelligent Home - Speaker

## What it does

A small tool that speaks a message on a house speaker (HomePod) through Home Assistant text-to-speech. It does **not** write messages: an assistant decides what to say and sends the text here. Dry-run by default.

## Requires

- For Discord voice clips: a Discord bot token that can DM the user (the user shares a server with the bot).
- No other Intelligent Home add-on is required.
- Home Assistant OS or Supervised, with a `tts.piper` and/or `tts.kokoro` entity and the speaker as a `media_player` entity.

## Set-up

1. Install **Intelligent Home - Speaker**.
2. Set `api_token` and the lists below, then start it. It starts in dry mode: every request only reports what it would do.
3. Send a request with `dry_run` and read the answer. When it looks right, set `mode` to `live`.

## Options

| Option | What it is |
|---|---|
| `mode` | `dry` (default) plays nothing; `live` speaks. |
| `api_token` | Bearer token callers must send. Empty = everything refused. |
| `timezone` | Time zone for the quiet hours. |
| `default_volume` | Volume while speaking (0.2). The earlier volume is restored afterwards. |
| `quiet_start`, `quiet_end` | Only alerts are spoken in this window (default 00:00 to 07:00). |
| `night_start` | Start of "night" for `night_deny` (default 22:00; it ends at `quiet_end`). |
| `alert_personas` | Personas whose `urgency: alert` passes the quiet hours. |
| `speakers` | `name=media_player.entity` entries. |
| `voices` | `name=Piper voice id` entries (the name can be a persona). Only these voices can be used. |
| `permissions` | `persona=speaker1,speaker2` (or `*`). A persona that is not listed may not speak. |
| `night_deny` | `persona=speaker` entries the persona may not use between `night_start` and `quiet_end`. |
| `keep_volume_speakers` | Speakers whose volume is never touched (a group leader). |
| `discord_token` | Discord bot token used to send voice clips (secret). Empty = Discord sending is refused. |
| `discord_users` | `name=numeric Discord user id` entries. Callers use the name only. |
| `discord_permissions` | `persona=name1,name2` (or `*`): who a persona may send voice messages to. A persona that is not listed may not send. |
| `engines` | TTS entities in order of preference. The voice option is passed to Piper only. |
| `queue_max`, `queue_ttl_s` | Longest waiting line per speaker, and how long a message may wait. |
| `cache_mb` | Size cap of the clip cache in MB (default 1024). Least recently used unpinned clips go first. |
| `cache_days` | Unpinned clips not used for this many days are deleted (default 30). Pinned clips never expire. |
| `base_url` | Address a speaker can fetch clips from, for example `http://<home assistant host>:8831`. Needed for fillers and for playing cached clips. |
| `auto_pin_uses` | A clip used this many times within `auto_pin_days` is pinned automatically (default 5; 0 = off). A clip you unpinned yourself is never auto-pinned again. |
| `auto_pin_days` | Window in days for `auto_pin_uses` (default 30). |
| `seed_fillers` | Make the pinned filler phrases for each voice (default on, live mode only). |

Example entries (placeholders): `discord_users: ["alex=123456789012345678"]`, `discord_permissions: ["hearth=alex"]`, `speakers: ["bedroom=media_player.bedroom_speaker"]`, `voices: ["hearth=voice_id_here"]`, `permissions: ["hearth=*", "guest=kitchen"]`, `night_deny: ["guest=bedroom"]`.

## Broker (optional)

Set `broker_url` (the Orchestrator address) and `broker_key` (this add-on's module key) to ask the broker for the shared Discord bot token. The Orchestrator must also allow this add-on the secret name `discord_bot_token`, and must hold this add-on's registration (`app/manifest.json`, which declares that name). The add-on does not send the registration itself.

- The broker token is used only when it matches your `discord_token` option, or the option is empty. If it differs, your option is used and the log says `differs`.
- With the broker off, unset or not answering, the option is used. It is asked again every minute.
- `discord_tokens` (per persona) and `api_token` are never asked from the broker.

Leave `broker_url` and `broker_key` empty to keep things as they are.

## Calling it

`POST http://<host>:8831/speak` with header `Authorization: Bearer <api_token>` and a JSON body:

```json
{"text": "Hello", "persona": "hearth", "speaker": "bedroom", "voice": "hearth", "volume": 0.2, "urgency": "normal", "skip_if_playing": true, "dry_run": true}
```

The call returns when the message has been spoken (allow up to about two minutes while other messages are ahead). `status` is one of `spoken`, `dry`, `blocked`, `skipped`, `queue_full`, `expired`, `fallback` (play your old clip), `error`. `GET /status` lists recent results (no message text; each has `via`, `cached clip` or `tts.speak`, and the trimmed `error` text). `GET /healthz` is open.

### Prepare a clip ahead: `POST /prepare`

Same body and bearer token as `/speak` (`text`, `persona`, `speaker`, optional `voice`, `dry_run`). It renders the message and keeps it in the cache, so a later `/speak` of the same text plays at once. Nothing is played and no volume is changed. It answers `{"status": "prepared" | "cached" | "dry" | "blocked" | "error", "reason": "...", "duration_s": 12.3}`; calling it again for a cached clip does no work. The text limit and the persona/speaker permission rules apply; quiet hours do not (it is silent). It can take as long as the render (long Piper text: tens of seconds), so callers should run it in the background with a long timeout.

Messages longer than 120 characters are played only from the cached clip (by link, needs `base_url`). If the clip is not ready within 90 s the answer is `error` with reason `clip not ready: ...` and nothing is played; use `/prepare` earlier, or send `"filler": "one moment"` so the speaker is not silent while the clip finishes. Short messages may still fall back to `tts.speak`. Without `base_url` the old `tts.speak` path is used for every length (set `base_url`).

A clip larger than 57,344 bytes (about a sentence of Piper MP3) is served to the speaker as FLAC, converted when it is fetched. Home Assistant streams the link with pyatv, which cannot start a larger MP3 (`failed to init decoder`). The `tts.speak` fallback does not go through this, so set `base_url`.

## Voice clip to Discord

Add `"to": "discord"` (or `"both"`) and `"discord_user": "alex"` to the request. The message is rendered by Home Assistant text-to-speech (same engine and voice as the speaker, nothing is played), converted with ffmpeg to ogg/opus and sent as a Discord **voice message** DM (round player bubble, with duration and waveform). A voice message cannot carry text; `"caption": true` sends the text as a second message. If Discord refuses the voice message the clip goes as a plain audio file (`delivery: attachment`). `status` is `sent` when delivered. Quiet hours do not apply (a DM is silent); the `discord_permissions` rule does. With `both`, the speaker result is the main answer and the Discord result is under `discord`. The speech text leaves the house to Discord: keep it free of private details.

`dry_run` (or `mode: dry`) renders and measures the clip and returns `duration_s`, `audio_bytes` and `waveform_bytes`, and sends nothing.

## Clip cache and fillers

Usage and auto-pin: each real cache hit (a played or sent message, a played filler) is logged with its time. A dry run, a page action (generate, listen, play) and seeding are not uses. When a clip reaches `auto_pin_uses` uses within `auto_pin_days` days it is pinned and shown with an `auto` badge. If you unpin a clip it stays unpinned.

Every message that is rendered is kept in `/data/cache/<engine>/<voice>/<sha1 of the normalised text>.<ext>` (excluded from backups; the index is in `/data/ih.db`). Case and spacing do not matter. The same phrase with another voice or engine is a separate clip. A request that is in the cache plays at once; otherwise it is rendered, stored and played. Over `cache_mb`, the least recently used unpinned clips are deleted; unpinned clips unused for `cache_days` expire; pinned clips stay.

Add `"filler": "one moment"` to a `/speak` request to play a cached phrase (matched by its label, case ignored) immediately while the real message renders. It finishes, or is stopped, before the real clip starts. The seeded labels are `one moment`, `just checking`, `alarm armed`, `alarm disarmed`, `good morning`. A clip you generate on the page can have any label. A filler that is not cached for that voice is skipped (`filler: skipped: ...` in the answer).

`dry_run` answers include `cache`: `status` (hit or miss), sizes and `would_evict` (clips a store would remove, no text). The Speaker page (sidebar, admin only) lists the clips: search, filter by voice and engine, listen, play on a speaker, pin (Pinned filter and column), delete, and generate a new clip. A bar shows the cache space used of `cache_mb`; the table shows how often each clip was used (total and last 30 days) and every column sorts. Listen plays through the page itself (no signed link needed). Playing on a speaker follows the add-on mode (dry plays nothing).

A file named `STOP` in the add-on data folder refuses every request.

## Not tested here

No real speaker playback has been heard (neither tts.speak nor playing a cached clip by link), the signed clip link has not been fetched by a real speaker, the page has not been opened inside Home Assistant (so Listen in a real browser behind ingress is untested; the Range fix is tested at the HTTP level only), no real Discord voice message has been sent and ffmpeg has not been run in the built image (the tests use fakes). Test with `dry_run` first, then one real message.
