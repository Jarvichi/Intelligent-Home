# Kindle Display

The admin page shows the Kindle renderer preview, with a selector for its screens. The image link requires a signed-in Home Assistant session. The Kindle device interface is a separate authenticated protocol and must be configured on the device; the preview URL is not a replacement for that client.


Import a validated Wall source mapping to configure read-only Home Assistant sources for the preview. To include shared tasks and alerts, configure the existing IH Displays API URL and token and enable the corresponding settings.

The new picture is an early read-only preview, with explicit unavailable labels. Import a mapping containing the Kindle battery, last-seen and page helpers to use the power-aware preview and page offset. IH Displays 0.11.0 or newer supplies task groups for pinned messages and collections; earlier versions show a grouping warning. The selected media and game sources can replace their forecast areas.

Choose a screen to preview the dinner menu, home and birthday pictures. Configure the Cooking URL and token to preview meals and an active cooking session. The ingress preview remains read-only.

The optional device interface serves pictures and their touch zones as one authenticated generation. Set `device_enabled` and a unique `device_token` of at least 32 characters, publish its port only to a trusted network, and configure the device client with that token. Use an encrypted network if the device supports it: bearer credentials sent over HTTP are not encrypted. The adapter rejects stale frames and rechecks action sources. Home Assistant helper updates are checked immediately before writing but cannot be atomic with writes from other automations.

The client is an integration component: the existing device listener, charging behaviour, cached popup handling and rollback must be verified on the actual device before switching its feed. Installing this add-on alone does not make that switch. Controls in the ingress preview do not perform actions.

The optional client `device/ih-device.sh` receives its URL, private curl configuration, state directory and drawing command through `IH_DEVICE_URL`, `IH_DEVICE_CURL_CONFIG`, `IH_DEVICE_DIR` and `IH_DEVICE_DRAW`. If configured, `IH_DEVICE_WIFI_IMAGE` points to an existing private image on the device; its contents are not sent to the add-on. A touch listener must pass actual screen coordinates to `tap-xy`. This helper does not install or replace the existing listener.

For kindle-dash v2, `device/integrate_legacy.py CURRENT COPY` generates a separate patched copy and rejects an unexpected or already patched script. Back up the current device script and settings first, then review the generated copy against the running version. The integration remains off unless `IH_DEVICE_ENABLED=true` is set in the device-local adapter settings. The existing power schedule, quiet hours, touch budget and watchdog remain in the original loop. Actual installation and device verification are separate from generating the patch.

While charging, the client can prefetch dinner, home and birthday pictures. Navigation shows a cached picture immediately, then loads the live screen. If the service is unavailable, the cached picture remains read-only and offers a local Back action. Cached pictures cannot show new alerts while offline.

Set `renderer` to `html` to use HTML pages for every Kindle screen (default `svg`): the main screen, the dinner menu, who is home, birthdays, the Kindle menu and cooking. It draws the normal screen at the same positions as the SVG picture so the tap zones still line up. Halloween and event-day headers use the SVG picture, and so does any picture Chromium cannot make. Verify the rendered output and touch zones on the device before switching its feed.

**Changing the layout.** With `renderer: html` every screen is a template in `app/templates/` plus one stylesheet, `kindle.css`, which holds every position (repeated items use `--i`, the item number). To change the layout, copy a file from the add-on's config folder `templates/default/` (rewritten at each start) up one level into `templates/` and edit it: `kindle.css` for sizes, positions and fonts, `main.html` and the other templates for what is shown. Your files are used before the built-in ones, and the next picture picks them up. A template error falls back to the SVG picture and is written to the add-on log. The tap zones are fixed positions in the device code: if you move a button, move its zone too. In Home Assistant the folder appears in the `addon_configs` share as `32c8114c_ih_display_kindle`.

**Template editor.** Instead of copying files by hand, open the add-on page and choose the **Edit templates** tab (needs `renderer: html`). Choose a file, edit the text, and press **Preview** to see the chosen screen drawn with your unsaved text next to the picture from the saved templates. **Save** draws a test picture first and refuses with the error if the template or Chromium fails. Each save keeps the previous copy; **Restore backup** swaps it back, and **Reset to built-in** removes your copy (it is kept as the backup). The tap zones are fixed in the device code, so moving a button needs a matching zone change.

Each `render_lights` group may carry an optional `floor` (for example `Ground`, `1st floor`, `2nd floor`, `Outside`). When every group has one, the Kindle lists the rooms that are on floor by floor, in two columns, like the original picture. Without floors it shows one flat list.

For the lights-off action, source mappings may provide `kindle_lights_off_floors` as Home Assistant floor IDs and `kindle_lights_off_exclude` as entity-ID substrings. The add-on resolves currently on lights from those floors when the picture is created and again when the button is pressed. A changed selection is rejected. Alternatively, `kindle_lights_off_entities` provides a fixed light list; floor mappings take precedence if supplied.

**News screens.** With `renderer: html`, the device interface on and the `ih_news` add-on running, the Kindle shows a NEWS pill on the main screen (a dot while stories are unseen), a NEWS row in the menu, a list of five stories a page (a dot marks unseen ones) with a compact PREV / BACK / NEXT row at the bottom edge and a story page with the picture and a small speaker glyph at the top right (tap = read aloud on the chosen HomePod; tap the name beside it to cycle Kitchen, Dining, Snug, Bedroom). Tapping a story marks it seen. The speech is made ahead: drawing a story page 1 (and the first three stories of a list page) asks `ih_speaker` to `/prepare` the clip in the background (needs `ih_speaker` 0.5.0; an older one just means no head start), and READ ALOUD sends the `one moment` filler so the HomePod is not silent while a long clip finishes. Reading aloud only happens on a tap, never between 23:00 and 06:00, and the text is limited to 550 characters (whole sentences).

| Option | What it is |
|---|---|
| `news_url` | Address of the `ih_news` token API (default `http://32c8114c-ih-news:8860`). Empty = news off. |
| `news_token` | The `ih_news` `api_token`. Empty = news off (no pill, no menu row). |
| `speaker_url` | Address of the `ih_speaker` add-on (for example `http://<host>:8831`). Empty = READ ALOUD is a dry run: nothing is sent. |
| `speaker_token` | The `ih_speaker` `api_token`. Empty = dry run. |
| `news_voice` | Voice name sent to `ih_speaker` (default `en_gb-jarvis-high`; it must be listed in the speaker's `voices`). |
| `news_persona` | Persona sent to `ih_speaker` (default `hearth`; it must be allowed to use the Kitchen, Dining, Snug and Bedroom speakers in the speaker's `permissions`). |

**Reading a whole article.** The story page shows the full article text from `ih_news` (`GET /story/<id>`, kept 10 minutes; while `ih_news` has no article text yet, or cannot be reached, the summary is shown instead). The text is paged to fit the free area: page 1 has the headline, a small picture and the start of the article, later pages have a one-line running title and more text, and a small `page 2/4` sits at the bottom right next to the source. A page break falls between paragraphs, else after a sentence, else between words; the paging measures by characters per line (not by asking the browser), so a page can end a little early but never overflows. At most 9 pages are shown; a longer article ends with an ellipsis. When an article has several pages the bottom row is **PREV / BACK / NEXT** and PREV / NEXT turn the page of the article. On page 1 PREV reads **STORY**: it goes to the previous story (its page 1); on the last page NEXT reads **STORY**: it goes to the next story (its page 1). The stories wrap round (the first story's PREV goes to the last story, the last story's NEXT to the first). With one story only, PREV on page 1 goes to the last page and NEXT on the last page back to page 1. An article of one page keeps PREV / NEXT = previous / next story. BACK always returns to the story list. Turning a page does not mark anything seen; opening another story does. READ ALOUD speaks the headline plus the first sentences of the article (whole sentences, at most 550 characters), or of the summary when there is no article text. The Kindle device script is not changed: the story page number it sends is now story number * 10 + article page.

The speaker names cycled by the label are the speaker names `kitchen`, `dining`, `snug` and `bedroom`: define those in the `ih_speaker` `speakers` option. The Kindle device script must be updated (`device/ih-device.sh`) to open the `news` and `story` screens.

**Floor plans (Alarm, Doors, Heat tiles).** With `renderer: html`, the device interface on and the `ih_house` add-on running with a `kindle_token`, the ALARM, DOORS and HEAT tiles open the plan of the ground floor (the first floor of the plan) drawn for e-ink, with one summary row per room. A bar at the bottom has the floor buttons (Ground, 1st, 2nd, the floor you are on shown inverted) and BACK. Pictures are made by taking a Chromium picture of the `ih_house` `/kindle` page and are kept for 55 seconds.

| Option | What it is |
|---|---|
| `jobs_url` | Address of the `ih_jobs` add-on (default `http://32c8114c-ih-jobs:8792`). The Kindle birthdays come from its `GET /plugin/birthdays_feed` data view (needs ih_jobs 0.56.0). |
| `jobs_token` | The `files_token` of `ih_jobs`. Without it the birthdays screen says unavailable. |
| `house_url` | Address of the `ih_house` Kindle port (default `http://32c8114c-ih-house:8882`). |
| `house_token` | The `ih_house` `kindle_token`. Empty = floor plans off: the three tiles do nothing, as before. |

If the floor list cannot be read or a picture fails, the tile does nothing (a failed picture shows the main screen) and one line is written to the log; the address and token are never logged. At most three floors are used.

Device protocol: the screen ids are `floor_<mode>_<floor>` (`floor_heat_ground`, `floor_doors_first`, `floor_alarm_second`; mode is `alarm`, `doors` or `heat`; the floor is the plan's floor slug). The bar zones are fixed: slots 1 to 3 are the floors, `[48,1328,280,1432]`, `[296,1328,528,1432]`, `[544,1328,776,1432]`, and BACK is `[792,1328,1024,1432]`. The floor you are on has no zone. Floor zones are navigation zones with the target screen id as their `preview`; BACK navigates to `main`. `GET /device/v1/prefetch` lists the screens to keep cached while charging: `dinner`, `home`, `birthdays`, then `floor_<mode>_<floor>` for every mode and floor. The main-screen tile zones are ALARM `[15,726,263,866]`, DOORS `[545,726,792,866]`, HEAT `[810,726,1057,866]` (ALARM is the COOK DINNER button 16:00-19:00).

The Kindle device script must be updated (`device/ih-device.sh`) before this works on the device: accept `floor_*` screen names in `refresh`, `prefetch` (read the list from `/device/v1/prefetch`), `show-cached` and navigation, and accept the new screen ids as a zone `preview` value.

## Broker (optional)

With `broker_url` (Orchestrator address) and `broker_key` (this add-on's module key) set, the add-on asks the Orchestrator broker first for these shared values, at start and every minute. The Orchestrator must hold this add-on's registration (`app/manifest.json`), list each name in `broker_secrets` (source below) and allow `ih_display_kindle`. Both options empty (default) = broker not used.

| Option | Broker secret name | Source | Address option |
|---|---|---|---|
| `cooking_token` | `ih_cooking_token` | `ih_cooking.api_token` | `cooking_url` |
| `displays_token` | `ih_displays_api_token` | `ih_displays.api_token` | `displays_url` |
| `news_token` | `ih_news_api_token` | `ih_news.api_token` | `news_url` |
| `speaker_token` | `ih_speaker_api_token` | `ih_speaker.api_token` | `speaker_url` |

- A broker value is used only when it equals the option, or the option is empty. If it differs the option stays and the log says `differs`.
- An address is taken from the broker only when the address option is empty, the token is the broker's and the port is the peer's API port. `news_url` has a default, so empty it to use the broker address.
- With the broker on, empty tokens are filled, so features that were off for lack of a token start to work. This includes READ ALOUD: it then speaks on a real speaker instead of a dry run.
- `device_token`, `house_token` and `jobs_token` stay as options.
- Broker off, not answering or not allowed: the options are used, as before.
