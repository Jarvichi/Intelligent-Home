# Changelog

## [0.20.3] - 2026-12-31
- Fixed the New Year and Bonfire header: the wide Monoton font ran the day name into the text beside it. The day name now shrinks to fit, and the small header text stays in the normal font.

## [0.20.2] - 2026-12-29
- Test-only fix: the stylesheet-save test also fakes the news and story screens. No change to the add-on itself.

## [0.20.1] - 2026-12-28
- The page has the shared menu button (☰) at the top right, with "Check again" in it. It replaces the "Refresh" button. No other change.

## [0.20.0] - 2026-12-28
- The Cooking, IH Displays, News and Speaker tokens can now come from the Orchestrator broker (task #822, part of #625). New options `broker_url` and `broker_key`, empty by default: nothing changes until both are set. A broker token is used only when it matches the option or the option is empty; a broker address only when the address option is empty. The log says `broker`, `option` or `differs`, never a value. New `app/manifest.json`. Tested with a fake broker; not tested against the live broker or the Kindle.

## [0.19.0] - 2026-12-24
- Birthdays now come from the ih_jobs data source (`GET /plugin/birthdays_feed`, task #751, part of #733) instead of the Home Assistant sensor. New options `jobs_url` and `jobs_token`; the `kindle_birthdays_entity` source setting is removed (an old saved value is dropped when read, the other mappings are kept). The screen output is the same. Needs ih_jobs 0.56.0 or later; without the token the birthdays screen shows "unavailable". Tested with a fake ih_jobs; not tested against the live add-on or the Kindle.

## [0.18.4] - 2026-12-22
- Less wear on the SSD (task #744): each Chromium picture keeps its throw-away profile and screenshots in RAM (`/dev/shm`) when at least 48 MB is free there, and in the normal temp folder otherwise. Chromium starts for every picture and sets up a new profile each time, which was most of this add-on's disk writes (about 20 GB a day). Pictures look the same.

## [0.18.3] - 2026-12-18
- New read-only `GET /api/render.png?screen=main` (also `dinner`, `home`, `birthdays`) on the device listener (port 8841). It answers only when the caller is the Home Assistant host itself (exactly `127.0.0.1` or `172.30.32.1`); every other address, including other add-ons, gets 403. No token is used. Nothing else is served this way. Purpose: the dashboard safe-deploy check can render the Kindle picture without the retired screensaver add-on (task #685).
- Tests: `tests/test_host_render.py`.

## [0.18.2] - 2026-12-14
- Kindle To Do: in the two-card layout the small detail line ("Collection this morning") started about 10 px outside the card edge. It now starts at the same left edge as the title and stays inside the card (`left:21px`, `width:466.6px`). The one-line rows layout was already correct.

## [0.18.1] - 2026-12-12
- Floor buttons: a floor with the slug `top` (title "Second floor") now reads "2nd" instead of a cut-off "Second f".

## [0.18.0] - 2026-12-12
- Floor plans behind the ALARM, DOORS and HEAT tiles (task #662, step 2; needs `ih_house` 0.8.5 with `kindle_token` set). New options `house_url` (default `http://32c8114c-ih-house:8882`) and `house_token` (the `ih_house` `kindle_token`). New screens `floor_<mode>_<floor>` (mode `alarm`, `doors` or `heat`; floors read from the plan, at most three): a Chromium picture of the `ih_house` `/kindle` page with a bottom bar drawn on it, [Ground] [1st] [2nd] [BACK] at fixed positions, the current floor inverted. The three main-screen tiles open the first floor; the ALARM zone is left to COOK DINNER 16:00-19:00. Floor buttons and BACK are navigation zones whose `preview` is the target screen, so a device that caches them can switch locally.
- Off, and the tiles do nothing as before, when `house_url` or `house_token` is empty, the plan cannot be read, or the picture fails (a failed picture shows the main screen); the cause is logged once, never the address or token. Needs `renderer: html`.
- New `GET /device/v1/prefetch`: the screen ids to keep cached while charging (`dinner`, `home`, `birthdays`, then every `floor_<mode>_<floor>`). Floor pictures are kept 55 s. The device script is NOT changed here: it must be updated before the tiles are used (see DOCS).
- Tests: `tests/test_house_floors.py`.

## [0.17.7] - 2026-12-10
- Accept the new `bus` kind in the shared alert feed from IH Displays (the bus line comes from IH Data).

## [0.17.6] - 2026-12-10
- Add icon, logo and `options.example.json` (clean-install check). No code change.

## [0.17.5] - 2026-12-05
- To-do rows are split evenly across the Kindle pages and shown once each (6 rows with a maximum of 5 per page now shows 3 and 3, in the order messages, tasks, collections). Before, messages and collections were repeated on every page.

## [0.17.4] - 2026-12-05
- Taps that do not change the screen (to-do rows: messages, dishwasher, wheel; ALL OFF; refresh; dismiss a warning; Halloween) are now held on the Kindle and sent together, like the cooking rows, so tapping several things quickly no longer gives "Tap not sent" (the second tap used to be refused while the first was still being sent). Each is still done on its own after its exact entity state is rechecked. Navigation, menu and TO DO paging stay instant (task #545).

## [0.17.3] - 2026-12-05
- Tap zones on the to-do rows (messages, dishwasher, wheel) stay when a task or alert source is unavailable (an offline robot used to remove every row tap). The "sources unavailable" notice stays. Each tap still rechecks the exact entity state before it acts. TO DO paging buttons still wait for a complete list (task #544).

## [0.17.2] - 2026-12-01
- Show the Kindle renderer preview without the old comparison.

## [0.17.1] - 2026-11-29
- READ ALOUD no longer waits for audio that is still being made (task #362). When a story page 1 is drawn, the story's speech text (exactly what a READ ALOUD tap would send) is prepared ahead with `POST <speaker_url>/prepare` on `ih_speaker` (needs ih_speaker 0.5.0). The list page prepares its first three stories. Prepare runs in a background thread, once per story and voice (kept 1 h, a failure is retried after 2 min), at most two at a time; it never blocks or changes a frame and never raises. An older `ih_speaker` without `/prepare` (404) is left alone for 10 minutes and logged once. Prepare also runs in quiet hours (it is silent).
- READ ALOUD sends `"filler": "one moment"`: the speaker plays the cached filler at once while the real clip finishes. The tap still returns at once and the same story is redrawn immediately.
- Log lines `news prepare: prepared|cached|error for <speaker> (reason) <seconds>s` (never the story text).
- Tests: `tests/test_news_prepare.py`.

## [0.17.0] - 2026-11-29
- NEWS story page shows the FULL article text, paged (task #362). New `news_client.story_text(id)` reads `GET /story/<id>` from `ih_news` (cached 10 minutes, at most 12 articles kept, never raises; with no article text yet or when `ih_news` is down it falls back to the story's summary, and an outage keeps the older text). New `app/news_pages.py` pages the text to the free area by a character budget (54 characters a line, 48 px lines): breaks fall between paragraphs, else after a sentence, else between words (only a single word longer than a page is cut inside), at most 9 pages with an ellipsis at the end of a longer article.
- Layout: the headline and a smaller picture (360 x 240) only on page 1; pages 2 and later have a one-line running title and more text; a small `page 2/4` indicator at the bottom right beside the source. The text area is a flow box (`.st-flow` in `kindle.css`); `.st-sum` is gone.
- Bottom row: with several pages PREV / BACK / NEXT turn the page of the article. On page 1 PREV is labelled STORY (previous story, its page 1), on the last page NEXT is labelled STORY (next story, its page 1); stories wrap round. One-page articles keep story PREV / NEXT. Same hit areas as before (zones 220 / 488 / 220 px wide, 104 px tall). Page turns use the new tap kind `news_page` (nothing marked seen).
- The story page number is now story * 10 + article page (list taps, name and read-aloud taps follow). Page numbers past the end are clamped.
- READ ALOUD speaks the headline and the first whole sentences of the article text (at most 550 characters), else the summary.
- Tests: `tests/test_news_pages.py` (paging maths for empty, tiny, medium, huge, non-ASCII and one endless word; client fallbacks; navigation edge cases; zone sizes).

## [0.16.2] - 2026-11-29
- NEWS list page redesigned: five headlines per page (was three). Each story is a compact row: bold headline (up to two lines, clamped), a one-line source label under it, a filled black dot at the left for an unseen story (no dot once seen), and a hairline between rows. The READ summary line, the READ › label and the NEW pill are gone; no thumbnails (the list data carries no picture and a fetch per row would slow the page). Paging is now five stories a page (`NEWS_PER_PAGE`).
- PREV / BACK / NEXT on the list and story pages are a compact row, 64 px tall with smaller text, 16 px above the bottom edge (was 104 px tall with a large margin). The touch zones stay 104 px tall by reaching 40 px above the drawn buttons (y 1328 to 1432; PREV x 48 to 268, BACK 292 to 780, NEXT 804 to 1024). List rows are 236 px tall touch zones from y 124. Story page: the text area is taller and larger (picture case 34 px, text-only 37 px) and keeps up to 700 / 1100 characters.
- Fix: tapping the speaker glyph (read aloud) or the speaker name on the story page sent the Kindle back to the main screen. Both now answer with a navigate to the same story page, so the page is redrawn (the name shows the next HomePod; read aloud redraws the story, also during quiet hours when nothing is spoken).
- Fix: the read-aloud log said only `error on kitchen`. It now adds the reason, e.g. `news read aloud: error on kitchen (speaker call failed: TimeoutError)`, an HTTP error shows `HTTP 403` and the first 120 characters of the answer, and a speaker answer such as `blocked (unknown speaker)` shows its reason. Never the token or the story text. An answer with no `status` is judged by `allowed` / `error` (allowed and no error counts as spoken).

## [0.16.1] - 2026-11-29
- Story page: the big READ ALOUD button and the four HomePod chips are gone. A small speaker glyph sits at the top right next to the 1/5 counter with the chosen HomePod's name beside it. Tap the glyph to read the story aloud on that speaker; tap the name to cycle Kitchen, Dining, Snug, Bedroom (default Kitchen; the choice is kept in the add-on). Both touch areas are bigger than what is drawn (110 x 120 and 210 x 120 px). The freed space goes to the story text, which is now larger.
- Long text: what is spoken is the headline plus whole summary sentences, never over 550 characters (ih_speaker refuses over 600); the tail sentences are dropped, a text without punctuation is cut at a word, and an empty summary speaks the headline only. On screen the summary is cut at a sentence with an ellipsis and clamped to the space above the buttons, and the headline to three lines. The news client now keeps summaries up to 2500 characters (was 420) so a long summary can be cut properly.

## [0.16.0] - 2026-11-29
- NEWS screens (needs `renderer: html`, the device interface and the `ih_news` add-on). A black **NEWS** pill with a white dot while stories are unseen sits on the main screen between ALL OFF and MENU (only while charging, like the other buttons), and the Kindle menu gets a **NEWS** row above BACK. The list page shows three stories (headline, summary, NEW marker) with PREV / BACK / NEXT over up to 9 stories. Tapping a story opens its page (dithered picture, summary, READ ALOUD and four HomePod chips: Kitchen, Dining, Snug, Bedroom, default Kitchen) and marks it seen in `ih_news`; PREV / NEXT on the story page step through the stories, BACK returns to the list page that holds it.
- READ ALOUD speaks the headline and summary through the `ih_speaker` add-on, only when it is tapped and never between 23:00 and 06:00. With `speaker_url` or `speaker_token` empty nothing is sent (the request is only logged as a dry run). The speaker answer is awaited in the background so the tap returns at once; the log line carries the status and speaker, never the story text.
- New options `news_url` (default `http://32c8114c-ih-news:8860`), `news_token`, `speaker_url`, `speaker_token`, `news_voice` (`en_gb-jarvis-high`) and `news_persona` (`hearth`). An empty `news_token` or `news_url` switches the whole feature off: no pill, no menu row, no news screens. The news client only reads (`GET /stories`, `/unseen_count`, `/image/<id>.png`, cached for 30 to 60 seconds, the last good list is kept if `ih_news` is down) and its one write is `POST /seen` from a tap.
- New templates `news.html` and `story.html` (editable in the template editor), CSS in `kindle.css`; `device_http.py` and `device/ih-device.sh` accept the screens `news` and `story`. The Kindle device script (`ih-device.sh`) must be updated on the device for the new screens to open.

## [0.15.18] - 2026-11-29
- New "Edit templates" tab on the add-on page (administrators only, needs `renderer: html`). Pick a template file (`kindle.css`, `main.html`, `dinner.html` ...), edit it in a plain text box and press Preview to see the screen drawn with the unsaved text and the live data; nothing is saved by previewing. Save first draws a test picture and refuses (showing the error) if the template or Chromium fails; otherwise it writes your copy to the add-on config folder `templates/` and keeps the previous copy as a backup. Reset goes back to the built-in file; Restore swaps in the backup. Only the built-in file names are accepted and a file is limited to 64 KB.
- A copy added to or removed from `templates/` is now picked up by the next picture without restarting the add-on (the template cache is cleared on every save, reset and restore).

## [0.15.17] - 2026-11-28
- Main screen side margins cut again, from 30 px to 15 px each side (content 15 to 1057 px), as asked on 28 Nov. The normal picture's positions and widths are rescaled and the touch zones move with them. The event (birthday, Christmas ...) picture is drawn by a separate path that still had the old 48 px margins; it is now mapped to the same 15 to 1057 px (stretched about 7% sideways, text sizes otherwise unchanged).
- No weather cat on the header while an event header (birthday, Christmas, Halloween ...) is showing. The cats elsewhere on the screen are unchanged. The event line itself ('Rob's birthday today!' and its cake) is now larger (up to 38 px with the festive-font boost, was 25).

## [0.15.16] - 2026-11-28
- Festive header (birthday, Christmas, Halloween ...): the small right-hand text ('Updated', 'Plugged in', the event line) is 20% larger with extra letter-spacing, the day name and date get letter-spacing so the letters no longer touch. The condensed festive fonts were too small and cramped on e-ink.

## [0.15.15] - 2026-11-28
- The plain (SVG) fallback picture is now saved as 8-bit greyscale like the Chromium one. It was an RGB PNG, which the Kindle's eips shows stretched to about double width whenever the add-on fell back (28 Nov).

## [0.15.14] - 2026-11-27
- Now-playing box art fills the full height of its box (210 px) and is wider (190 px, was 140 x 190); the game name moves right and drops to 22 px to make room.

## [0.15.13] - 2026-11-27
- Main screen side margins cut from 48 px to 30 px on both sides (content now 30 to 1042 px, was 48 to 1024), as asked on 20 Nov. Every horizontal position and width on the main screen is scaled to the wider area (text sizes unchanged) and the touch zones move with them. The other screens (menu, dinner, cooking, birthdays) are unchanged.

## [0.15.12] - 2026-11-27
- To-do row detail text ('plug it in', 'in 3 days') is now the same size as the row title, medium weight and darker (white on the black row), as asked on 20 Nov. The sunrise/sunset text on the main screen moves down 15 px so it sits on the same line as the date (estimated from a photo of the Kindle; not rendered here).

## [0.15.11] - 2026-11-27
- Move the page to the shadcn/ui look (shared ih_ui) and trim custom styles that fought it.

## [0.15.10] - 2026-11-27
- Add five themes with shared colours and visual details.

## [0.15.9] - 2026-11-27
- Apply the active Intelligent Home appearance across add-ons.

## 0.15.8
- Update the shared Intelligent Home visual theme and components.

## 0.15.7

- The Kindle menu looks calmer: white rows with a thin outline and a small icon on the left, instead of big black buttons (a tapped row still draws pressed).
- The Refresh tap area on the main screen is now about 120x100 px around the icon (was 39x40 px, easy to miss).

## 0.15.6

- When the alert feed is incomplete because a smoke or CO alarm is offline, the picture now says which one ("Offline: Smoke alarm") instead of the generic "Alert sources unavailable".

## 0.15.5

- Stops dead Chromium helper processes piling up in the add-on (the add-on ran out of threads again on 24 Nov). The add-on had no init process, so Python was PID 1 and never cleaned up the helpers Chromium leaves behind after each picture; every refresh left a few more until nothing could start. `init: true` makes the add-on start with a tiny init that cleans them up.

## 0.15.4

- Stops the add-on running out of threads (`can't start new thread`, 22 Nov) when several pictures are drawn at once. Every panel used to start its own pool of 8 to 12 threads inside the main drawing pool, so one busy draw could hold over 100 threads. All the per-entity lookups now share one pool capped at 16 threads.

## 0.15.3

- Game art shows again while a PlayStation game is playing. A PlayStation's `entity_picture` is a full https address (Sony's image server), which the add-on refuses to fetch, so the "now playing" card had no picture. It now tries `entity_picture_local` (the same picture through Home Assistant's own proxy) first, then `entity_picture`.

## 0.15.2

- Fixes the Kindle going "Offline" when the add-on ran out of threads (`can't start new thread`, 21 Nov). When a Chromium picture timed out only the main Chromium process was killed, so its helper processes piled up. Chromium now runs in its own process group and the whole group is killed on a timeout (and swept after every run).
- A request waits at most 20 seconds for the single Chromium slot, then uses the plain picture, instead of waiting without limit. Before, every blocked request held a thread, so a hung Chromium soon stopped the add-on answering at all.

## 0.15.1

- The COOK DINNER tile on the main screen is laid out like its neighbours: small bold heading at the top-left ("COOK DINNER") with "Pick a meal" beneath, instead of centred two-line text that sat low.

## 0.15.0

- Taps held on the Kindle can be sent together: `POST /device/v1/tap` accepts several zone ids joined by commas (at most 12) and applies them in one go. Row taps on the cooking screen (DONE, DID IT, ON IT, -5, +5, prep tick) go to the cooking add-on as one request, so ticking several things off in a row works. A Kindle opts in with `&batch=1` on the frame request; only then are those zones marked `batch` in the zone list, so an old Kindle script sees no change. `device/ih-device.sh` knows `batch`, sends `batch=1` and accepts a comma list.

## 0.14.2

- Only one Chromium picture is drawn at a time. Several quick taps on the Kindle ask for several pictures at once; running them in parallel on the Pi made some time out and fall back to the plain picture.

## 0.14.1

- A tapped button now loses its fill and keeps its outline (only the button shape is inverted), instead of showing a black rectangle with the white button inside. The page around rounded corners is left alone.

## 0.14.0

- After a meal is picked on the Kindle the main screen now shows "Getting your recipe…" (for up to 2½ minutes, until the cooking screen is ready) instead of "Cooking unavailable · controls paused". No taps are offered while it shows.

## 0.13.1

- A tap the add-on refuses is now logged with a short reason (for example `stale display`, `stale frame or zone`, `cooking unreachable`), and the cooking add-on's reason is passed through, so a Kindle "Tap not sent" can be traced. No household data is logged.

## 0.13.0

- New on the device listener: `GET /device/v1/pressed/<frame>/<zone>` returns the tapped button's area of the picture on screen, inverted (black and white swapped), as a PNG. The Kindle can draw it at once on a tap so the button looks pressed and keeps its label, instead of a plain black box.

## 0.12.0

- New picture on the device listener for scripts: `GET /device/v1/card/tyres` (same bearer token) with the four tyre pressures and targets in PSI (`fl fr rl rr tfl tfr trl trr`) returns a 600 x 760 PNG of the car from above, with tyres under 90% of target drawn black. It needs `renderer: html`. This replaces the Lovelace screenshot the MINI tyre warning used.

## 0.11.0

- Weather icons are now the Meteocons monochrome set (Bas Milius, MIT; licence in `app/weather_svg/`): black line art that reads better on e-ink than the 0.10.0 set, drawn larger. Day and night versions of sunny, partly cloudy and rainy; the other conditions look the same day and night.

## 0.10.0

- Weather icons are now the Makin-Things static set (MIT licence, `app/weather_svg/LICENSE`) in place of the hand-drawn vector icons. The coloured icons are turned into dark greys when loaded so they read on e-ink. After dark there are night versions of sunny (moon), partly cloudy, rainy, pouring, snowy and fog: the current icon follows the sun entity, and each hourly icon is night when its UV index is 0. Same conditions as before (sunny, clear-night, cloudy, partly cloudy, rainy, pouring, snowy, snowy-rainy, lightning, lightning-rainy, fog, hail, windy, exceptional).

## 0.9.0

- The HTML screens are now templates: each screen has a Jinja2 template (`app/templates/*.html`) that says what is on it, and one stylesheet (`kindle.css`) that holds every position. Python only prepares the values. Positions did not change (checked against the previous version for the same data).
- You can change the layout without a release: put your own `main.html`, `dinner.html`, `home.html`, `birthdays.html`, `menu.html`, `cooking.html`, `base.html` or `kindle.css` in the add-on's own config folder under `templates/`. Your files are used before the built-in ones. A broken template falls back to the SVG picture, and the log says why. A fresh copy of the built-in files is written to `templates/default/` each time the add-on starts, to copy from.
- The add-on now maps its own private config folder (`addon_config`).
- The image installs Jinja2. The image build renders every template as a check.

## 0.8.0

- With `renderer: html` the dinner menu, who's-home, birthdays, Kindle menu and cooking screens are now HTML pages too, at the same positions as the SVG pictures so the touch zones still line up. Any screen Chromium cannot make falls back to the SVG picture.

## 0.7.0

- New option `renderer` (`svg` default, or `html`). With `html` the main Kindle screen is built as an HTML and CSS page and rendered by headless Chromium to a greyscale picture. The browser does the text layout, fonts and emoji. The cooking screen, Halloween and event-day headers still use the SVG picture automatically, and so does any picture Chromium fails to make.
- The image now includes Chromium, Noto Color Emoji and Pillow (about 400 MB larger). Chromium only runs while a picture is being made.

## 0.6.0

- Draw every Home Assistant weather condition as a clear greyscale vector icon (no font needed). Fog, lightning, hail, wind and warnings were blank or wrong before; clear nights show a moon.
- Use the original Kindle wording: condition names (Showers, Heavy rain, Thunder, Snow, Clear ...), `2–8° 1 mm rain` forecast text, `⚡ Plugged in` / `🔋 Kindle 87%`, `Locked` / `Idle` with `all locked`, `22:00 tmrw`, `Dry 3 days`, `in 5 days`.
- Split the energy row like the original: price and next rate on the left (`⚡ 31.9p now (peak) · 13.3p from 00:30`), `Today ⚡ £7.68 🔥 £5.92` on the right; saving sessions read `⚡ Saving session ...`.
- Optional `floor` on each `render_lights` group lists the lights floor by floor (Ground, 1st floor, 2nd floor, Outside). Without it the flat list is kept.
- Put an envelope in front of message rows.
- Not yet ported: the ✕ buttons that clear a message or status row (zones `clear_0` to `clear_4`).

## 0.5.1

- Restore the original Roboto typeface and weather and seasonal symbols.
- Fit long status, task, cooking and recipe text into the available space.

## 0.5.0

- Restore seasonal headers, event countdowns, cat visitors and weather scenes.
- Match warning, wind and door visuals more closely and restore the Halloween party control when available.

## 0.4.1

- Render symbol and emoji glyphs on the device and keep the first dinner-time label inside its button.

## 0.4.0

- Preview Cooking, dinner, home and birthday screens using owner-provided data.
- Add an opt-in authenticated picture and touch interface with source and generation checks.

## 0.3.0

- Match pinned task paging, power-aware preview controls and adaptive task layouts.
- Show selected music and game activity in the existing weather areas.

## 0.2.2

- Keep smoke and CO warnings visible when multiple alerts are active.

## 0.2.1

- Bring preview weather, presence and task details closer to the existing picture.

## 0.2.0

- Add a read-only portrait preview with imported display sources.

## 0.1.0

- Add an administrator-only preview of an existing Kindle picture.
