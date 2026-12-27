# Changelog

## [0.9.0] - 2026-12-27
- New optional `broker_url` and `broker_key` options: the Discord bot token and the AI layer address are asked from the Orchestrator broker first (secret name `discord_bot_token`). The broker token is used only when it matches `discord_bot_token`, or that option is empty; if it differs, your option is kept. With the broker off, unset or not answering, the options are used as before. The log says only `broker`, `option` or `differs`. The add-on's own `api_token` does not change.

## [0.8.2] - 2026-12-26
- The page has the shared menu button (☰) at the top right, with "Check again" in it. No other change.

## [0.8.1] - 2026-12-24
- An AI layer answer "No agent is available for capability 'vision'" was read as a spend cap ("cap" is inside "capability"), which stopped all AI calls for the rest of the day with no warning message. Cap words now match whole words only, so this error is retried and reported like any other failed check.

## [0.8.0] - 2026-12-15
- A check that fails quickly (the vision agent did not answer, connection reset) is tried up to 3 times (waits 5 s and 20 s), as long as the picture is still fresh. A timeout or a spend cap is not retried.
- If it still fails, live mode posts one warning line to the Discord channel ("could not run on the front door camera picture") so a missed picture is never silent. Missed on 15 Dec: the 15:09 front door picture.

## [0.7.0] - 2026-12-14
- The verdicts table has a new "Picture sent" column: a small copy of the exact picture the AI was shown for each verdict; tap it to open it full size. Copies are kept in the add-on's own `/data/pics` (newest 200), because the original pictures are cleaned up after a few days. Verdicts from before this version show "No picture kept".
- Pictures are only served to the add-on's own ingress page (`/api/pic/<name>`, names checked), never on the API port.

## [0.6.1] - 2026-12-14
- Database helper (`ihlib/db.py`): a thread's connection is closed automatically once the thread has finished, so a server that starts one thread per request no longer runs out of open files ('Too many open files', 'unable to open database file'). No other change.

## [0.6.0] - 2026-12-13
- Live mode. With `dry: false`, a yes verdict posts one text line to the Discord channel `discord_channel_id` using `discord_bot_token` (new options). No picture is sent. Stays DRY (posts nothing) while `dry` is true, the default.

## [0.5.3] - 2026-12-10
- The AI call may now take up to `timeout_seconds` (default 300; the old fixed 20 s cap is gone). `max_age_seconds` default 600 so pictures waiting behind a slow call are still checked. Every call is timed (new table `timings`; fastest, average, 95%, slowest, timeouts) and shown on the page ("AI answer times") and at `GET /timings` on 8816, to tune the timeout from real data.

## [0.5.2] - 2026-12-10
- A picture skipped because it was too old (found within 10 minutes of being saved) or because of the spend cap now shows under Recent errors, with its file name. New `GET /errors` on port 8816 lists the 10 newest errors.

## [0.5.1] - 2026-12-10
- New `GET /verdicts` on port 8816: the 20 most recent verdicts, newest first (same list as the page data). Nothing else changes.

## [0.5.0] - 2026-12-02
- One quick try per new picture. A picture older than `max_age_seconds` (default 30) is marked done with no AI call (ends the start-up burst through old pictures). Any error, including a cap error, marks the picture done: no retry. The AI call is limited to 20 s. After a cap error no calls are made until the next day. `max_calls_per_day` (default 30) is a last ceiling, counted in the database (new table `calls`). The page data shows `calls_today`. Defaults: `poll_seconds` 5, `recheck_after_seconds` 0, `timeout_seconds` 20 (saved older values still apply, but the call is capped at 20 s).

## [0.4.4] - 2026-12-01
- New logo and icon (purple house with a brain). No code change.

## [0.4.3] - 2026-11-27
- Add five themes with shared colours and visual details.

## [0.4.2] - 2026-11-27
- Apply the active Intelligent Home appearance across add-ons.

## 0.4.1
- Update the shared Intelligent Home visual theme and components.
## 0.4.0
- New read-only page in the Home Assistant sidebar ("IH · Parcel check", ingress port 8099, answers only the Supervisor gateway): mode (DRY or live), last check time, whether the AI layer answers, counts (checked, parcel, no parcel, unsure, errors) for today and 7 days, the last 20 verdicts (time, camera, verdict, answer text, which AI answered) and recent errors. No pictures and no picture file names are shown or served. Confidence is not recorded (the model answers yes/no), so the answer text is shown instead.
- New own database /data/ih.db (ihlib.db copy) with the verdicts and the last 50 errors. On the first start the old /data/verdicts.jsonl is imported; that file is kept and still written.
- The HTTP servers are now threaded (an idle connection no longer blocks a request). Port 8816 with /healthz and /status is unchanged.
## 0.3.0
- New option `checks`: a list of yes/no questions, each with `name`, `cameras` (comma list of picture prefixes), `question` and optional `yes_means`. Every picture is asked every matching check; verdicts are logged per check (new `check` field) and /status shows the latest verdict per check under `checks`. Empty list = the old single parcel check on `cameras`, so nothing changes on update. Old log lines count as check `parcel`. Still DRY: nothing is posted. Invalid or duplicate checks are skipped.

## 0.2.0
- Asks the Intelligent Home AI layer (capability `vision`) instead of the Ollama add-on; Ollama is no longer needed (it does not run on the Pi). Options `ollama_url` and `model` are replaced by `ai_layer_url` and `api_token`. Needs AI layer 0.6.0+ and a vision provider (Gemini). With an outside provider the picture leaves the house.

## 0.1.1
- Port 8816 instead of 8798: 8798 is already used by ih_jobs_backup, so the add-on could not start ("port is already allocated").

## 0.1.0
- First version. Dry only: polls saved doorstep pictures, asks a local Ollama vision model "is there a parcel?", logs verdicts to /data/verdicts.jsonl. Posts nothing.
- Uses the Intelligent Home - Ollama add-on (ih_ollama) for the model; nothing is bundled. Waits until the engine answers and has the model.
