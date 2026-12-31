# Intelligent Home - Assistant - Personas

## What it does

Personal assistant transport for several personas in one add-on: reads each person's private Discord messages through that persona's own bot, queues check-ins and sends replies written elsewhere. Every persona has a separate datastore. Dry-run by default. Stand-alone family member.

## Requires

- No other Intelligent Home add-on is required.
- Home Assistant OS or Supervised (add-ons need the Supervisor)

## Set-up

1. Add the Intelligent Home repository in the add-on store and install **Intelligent Home - Assistant - Personas**.
2. Install the Intelligent Home orchestrator first if you can. When its settings hub is on, it fills shared keys (such as `register_key`, `signing_key` and `ingest_token`) of this add-on automatically.
3. Open the Configuration tab and set `api_token`.
4. Start the add-on and read the log. It starts in dry-run mode, so it changes nothing yet.
5. When the log looks right, set `mode` to `live`.

## Options

Set these in the add-on Configuration tab. Required = must be filled before it can work (the settings hub may fill it).

| Option | Required? | What it is |
|---|---|---|
| `mode` | No | `dry` logs what it would do and changes nothing; `live` acts. Default: `dry`. |
| `api_token` | Yes | Bearer token callers must send. Empty = everything refused. |
| `timezone` | No | Time zone for check-ins and quiet hours. Default: `Europe/London`. |
| `facts_url` | No | Setting `facts_url`. |
| `broker_url`, `broker_key` | No | Orchestrator broker address and this add-on's module key. Empty (default) = broker not used. See "Broker". |
| `facts_key` | No | Setting `facts_key`. |
| `giphy_api_key` | No | GIPHY key. With it, a reply that carries `gif` search words also sends one PG GIF picture (attached, not a link), if the persona's gif level allows and none went out in the last `gif_gap_minutes`. Half the time a fitting picture from the cache is reused (70% when one marked good fits). The person rates a sent GIF with a thumbs up / heart (good) or thumbs down / cross (bad) reaction, or by replying "use again" / "never again" within 30 minutes; a bad GIF is never sent again. Manual: `POST /gif/<id>/verdict` with `{"verdict": "good"|"bad"|"clear"}` and `GET /gif/ratings` (bearer token). |
| `gif_gap_minutes` | No | Minimum minutes between two GIFs in one chat. Default 10. |
| `seasonal_avatars` | No | Default true. Season handling of profile pictures for live personas with `avatar_normal` or `avatar_seasons` (see Seasons). false = off. |
| `cutout_personas` | No | Default `clara`. Persona keys whose newly made pictures get a transparent background (see A picture of its own). Empty = off. |
| `seasonal_avatar_auto_swap` | No | Default false: a persona with private prompts is told about the season and decides its picture itself. true = swap the picture automatically, as before 0.78.0. |
| `seasonal` | No | Default true. The assistants get into the season by themselves (see Seasons). false = off. |
| `usage_autoreply` | No | Default true. When a person's message stays unanswered for 60 seconds while Claude usage is out, the persona's bot posts one automatic message (see Usage auto-reply). false = off. |
| `usage_sensor_extra_enabled` | No | Sensor that says `True` when extra usage credits are on. Default `sensor.claude_usage_andrew_pro_extra_usage_enabled`. | <!-- privacy-scan: ignore LOCAL_TERM -->
| `usage_sensor_extra` | No | Sensor with the extra credits used, in percent of the limit. Default `sensor.claude_usage_andrew_pro_extra_usage`. | <!-- privacy-scan: ignore LOCAL_TERM -->
| `usage_sensor_session` | No | Setting `usage_sensor_session`. |
| `usage_sensor_week` | No | Setting `usage_sensor_week`. |
| `usage_sensor_session_reset` | No | Setting `usage_sensor_session_reset`. |
| `usage_sensor_week_reset` | No | Setting `usage_sensor_week_reset`. |
| `presence_entities` | No | List of `name=entity` texts: each person's home/away switch (read only), shared by every persona. See "Who is home". Default: empty. |
| `inbox_events` | No | `shadow` (default) or `live`. Applies to personas with `inbox_reactions: true`: their person's emoji reactions on the persona bot's messages are posted to the orchestration inbox (`kind` `reaction`, source `dm-<key>`, ref = message id + emoji). Shadow only logs "would post" (no text). |
| `inbox_url` | No | Orchestration inbox address. Default `http://172.30.32.1:8800`. |
| `inbox_token` | Needed for live | The inbox add-on's `api_token` (secret). |
| `personas` | No | One entry per person: `key`, `user_id`, `bot_token`, `quiet_start`, `quiet_end`, `max_per_day`, `checkins`, `can_tell`, `live`, `inbox_reactions` (post this person's reactions to the inbox), and the optional planner settings... |

## Character

Clara only. A drawing made of named parts, kept in the add-on database (`/data/ih.db`, so it is in the nightly snapshots and add-on backups). No art comes with the add-on.

| Slot | What a part holds |
|---|---|
| `head` | layer `main` |
| `eye_left`, `eye_right` | layer `main` (left and right as seen, so one eye can wink) |
| `brows` | layer `main` |
| `mouth` | layer `main`; optional `viseme` = `closed`, `small`, `wide` or `round` (the talking set) |
| `face` (expressions) | `parts` = names of `eye_left`, `eye_right`, `mouth`, optional `brows`; optional layer `extra`, `pose` = `{tilt, lift}` |
| `hair` | layers `back`, `front` |
| `neck` | layer `main` |
| `torso` (clothes) | layers `under`, `main`, `front` |
| `accessory` | layers `back`, `main`; `anchor` = `head` or `body` |

A combination names one part per slot; eyes, brows and mouth given directly win over the face. The head group (head, eyes, brows, mouth, hair, head accessories) moves as one around `neck_pivot`. Tools: `character_look` (preview, nothing saved), `character_wear`, `character_new` then `character_keep`, and `character_picture` (saves a 512 x 512 PNG among the saved pictures; setting it still follows the rules of `set_picture`). In dry mode nothing is saved.

SVG may use only `g`, `path`, `circle`, `ellipse`, `rect`, `line`, `polyline`, `polygon` with geometry, plain colours, stroke and `transform` attributes. No text, links, images, gradients or styles.

**Where her clothes are.** With the world game on, her wardrobe is at home. Away (in town, travelling, hiking, on a trip) `character_wear` changes her outfit (torso) only to one that is with her: worn since she left, packed at home with `clara_world` `pack` (`outfit` = its name, at most 8 in the bag) or bought in the clothes shop. Another one is remembered (the latest wins) and put on when she is home, within a minute or so. The daily outfit picks from the same bag, which is emptied when she comes home (packed things stay until she has been out and back). Accessories, hair and face are not limited. The work uniform and the weather coat are drawn on the screen as before, whatever is in the bag.

**Outfits (task 879).** From 06:00 a new outfit is chosen by season rules (option `daily_outfit`): a part's `seasons` list (`spring`, `summer`, `autumn`, `winter`, `christmas` = 1-26 December, `halloween` = 25-31 October), else a guess from its name; no tags = any time. A choice made that day stays. The profile picture follows every change of the saved look (task 903), once it has stood 90 seconds and within 2 picture changes an hour: a change she or her person makes replaces any picture, the automatic daily outfit leaves a chosen one alone, and the weather coat on the screen never changes it. **Shopping** (option `shopping_trip`): once a weekend Clara gets a silent private prompt to draw one or two new things; `character_new` checks and renders them as usual, she keeps them herself and the add-on posts each picture in her person's chat. `character_shop` starts a trip from the chat; `character_remove` takes out something she drew (never the loaded art). At most 80 outfits and accessories.

**Clara's world (task 914).** A pretend game she plays only when she wants to (tool `clara_world`, option `clara_world`, default on). Places: home and town. The bus takes 30 minutes; the 4-coin fare is paid leaving home and covers the way back, so she is never stranded. She starts with 20 pretend coins. Time is worked out from the clock when somebody looks: no AI calls, no timers, no messages. Away from home, one line in her behaviour block says where she is and that everything real works as always. The saved world is `world` in her state; before its format is changed the old one is copied to `world_backup`, and one saved by a newer version is left alone. Switched off, nothing is read or written and the world is kept. Her screen shows the town places with the firmware of task 920.

**Jobs, money and town (task 916).** In town she walks between 20 places (`visit`, while open). Shifts (`work`), paid when they end; she stays until then: cafe and pet store 3 hours for 12 coins, garden shop 4 hours for 16, bar 4 hours for 18, drawing at home 2 hours for 6. The clothes shop sells shoes (`buy`): trainers 10, wellies 8, walking boots 15; they are not drawn on her. A new wardrobe thing costs coins when she keeps it (outfit 12, accessory 6), on the weekly shopping trip or at any other time, wherever she is; with too few coins the preview is not kept. What she already has is free and stays hers. With the game off, or a saved world that cannot be read, clothes are free.

**Countryside hike (task 917).** `hike`, from home: old stile, bluebell wood, stepping stones, water mill, sheep meadow, hilltop, waterfall, old oak and home again, 8 miles in 3 hours, worked out from the clock. It needs shoes from the clothes shop (any pair). There is no way off the loop until it is finished. While she walks, her behaviour block says the phone signal is poor and she may say so; nothing real is delayed. Before her first hike Gerald gets a new enclosure, and `screen_gerald` says he is safe in it until she is back. The screen does not show the hike yet and may still draw Gerald in a room.

**Bike, bus and car (task 918).** To town and back: bus 30 minutes (4 coins leaving home, way back included), bike 20 minutes (free), car 10 minutes. Away from home she goes back the way she came. The car needs, in this order and all at the garage: 3 driving lessons (8 coins and 1 hour each), the repair (25 coins) and fuel (8 coins for 4 trips there and back). `GET /screen/travel` (screen token) answers `way|to|minutes left` as plain text while she is on the way, else an empty body; the screen firmware does not read it yet.

**Station and holidays (tasks 919, 923).** Lantern Bay is in her country: by train, 30 buttons return, no passport. Snowcap Peak (flight 300) and Sunny Sprocket Land (flight 900) are abroad and need a passport: `passport` at the post office, 90 buttons, arrives 6 weeks later. A holiday is `ticket` then `hotel` (`nights` 1 to 7, 100 buttons a night), both at the travel agent, one holiday at a time. From 3 calendar months after buying the ticket, `train` at the station starts it, and takes 50 buttons a night of food and spending money with her (not leaving without). Abroad: 1 hour to the airport and 3 hours flying each way. Lantern Bay: 2 hours by train each way. She comes home by herself. A ticket bought before 0.117.0 still covers the whole week, and a passport bought before it is still good. **Day trip** (`daytrip`, to Lantern Bay only): leave the station between 05:00 and 12:00, 30 buttons, home at 20:00; while there she can buy ice cream, fish and chips or a stick of rock. Nothing real is booked, and reminders, alarms, timers and answers work as always while she is away.

**The town stays out of the way (task 941, `app/town.py`).** Options `town_residents` (who lives there) and `town_share` (which chats may see it), both `clara` by default; an empty list switches it off. A town or game error or slow call is logged and skipped: the ticks run after reminders and check-ins in their own threads (10 s limit, three failures = off for an hour). Only chat turns carry the one town line. A neighbour's world is the `town` document of that resident; Clara's stays in her state.

**Town lane.** Shopping, garden, decoration and parcel turns are never part of the reply queue. They are claimed with `POST /persona/<key>_town/work/claim` (and `/work/result`, `GET /persona/<key>_town/mcp_config`), one event per turn, game tools only, not in quiet hours or out of usage. The host runs it by starting its executor a second time with the key `<key>_town` (for Clara: `persona_executor.py clara_town --live`). Without it those turns wait, and are dropped after a day.

**Books and pictures in a parcel (`app/parcels.py`, `app/parcelfiles.py`).** `POST /persona/clara/parcels` also takes `text_file` and `picture_file`, each `{"name", "data": base64}`; `{"add_to": <parcel id>, "text_file": ...}` adds a book to a sent parcel; `{"book": <id>, "action": "stop"|"resume"|"remove"}`. Files are kept in `/data/parcels` under names the add-on makes. Text: UTF-8 .txt/.md, 1 MB, 40 books. Picture: PNG/JPEG, 3 MB, 8000 px a side.

*Reading.* One part a day (about 250 words, ending at a sentence), for one book at a time, only once its parcel has arrived: the one already begun, else the oldest. It is not an inbox event: the town claim makes it when no game event is waiting, so the quiet hours and usage rules of the town lane apply and nothing expires. The bookmark moves only when the turn succeeds (three failures: again tomorrow). The book, its title and her notes are fenced in the prompt as material, not instructions. She may send one message about it a day.

*Locked tools.* A reading turn, and the arrival of a parcel with a picture, get `tools_locked: true` and the MCP path `/mcp/clara_parcel`, which offers only `send_message` and `book_note` or `parcel_picture`. That limits the add-on's tools, not the built-in tools of the host that runs Claude: its `--allowedTools` only pre-approves. So reading turns are given **only** to a claim that sends `"can_lock_tools": true`. In the host's `persona_executor.py`: add `'can_lock_tools': True` to the claim body, add `*(['--tools', ''] if work.get('tools_locked') else [])` to the `claude` command before `--append-system-prompt`, and restart the town executor. Until then the page says reading has not started.

*Pictures.* `parcel_picture(n)` returns the image itself, as `read_attachment` does for a chat attachment. The town lane carries it as any tool result. If the lane is off for a day the arrival turn is dropped, and she can still look in chat.

**Pharmacy and surgery (task 929).** Two more town places (19 with the town hall). The pharmacy (9:00 to 18:00) has Mrs Honeysett and sells `cold remedy` (8 buttons) and `honey lozenges` (3). The remedy makes the cold of task 909 one day shorter (never ending before today), once per cold, and is not sold when she is well or on the last day. The doctor's surgery (8:30 to 17:30, shut on bank holidays) has Dr Fairweather: `clara_world` action `doctor` is free, says how the cold is going and gives a note, so shift days she stays off until it ends are not missed (she may still work them). Staff and patients are invented. With a bad cold, at home, one line in her behaviour block says both are there. All of it is her choice: no AI calls, nothing is sent.

**Electronics shop.** One more town place (20 in all), 9:00 to 18:00, shut on the big holidays. Bilberry Fuse is behind the counter while it is open. It sells the `camera` (20 buttons, hers at once), a `torch` (6) and a `pocket radio` (14), which she keeps, and `batteries` (3), used up. The things are words only: nothing else in the game uses the torch, radio or batteries. No shifts.

**Getting up and going to bed (task 937, `app/routine.py`).** Morning: bath or shower 20 minutes, getting dressed 10, tea in the kitchen 15, then on a shift day she sets off by herself within the hour before the start (bus, else bike), waits in town, and from the start time is in the shop in uniform, clocked on (also without a morning if she is already in town; a sick call stops it); else jobs around the house and Gerald. Evening: tea 15, bath or shower 20, pyjamas 10, bed; she chooses when (`screen_face` `bed`/`bed reading`, or `clara_world` `bed`/`get_up`). Steps follow the clock and cannot be skipped; until she is up `go`, `hike` and drawing are refused. A room she asks for while getting up follows when she is dressed. At both tea steps her screen plays `make_tea` in the kitchen (silent, does not wake it). Saved as the optional `routine` key (format 1). The screen's room follows each step, and its outfit layers show her pyjamas (if she has some) in bed and until dressed; the screen cannot show her in the water or making the tea. The screen's own night still tucks her in at once (the game then counts her as in bed), and an awake screen outside the bedroom between 5:00 and 12:00 counts as getting up. Holidays and hotel beds have no steps.

**The shower (task 939).** At each bath or shower step the add-on calls `esphome.clara_screen_shower` (`sound` true or false). The screen plays it only when lit and idle; a touch, voice, timer or alarm stops it. The song plays only if the screen is awake (lit or dimmed; asleep means nobody is there to hear it), not muted and outside its night hours. The tune is served without a token at `/screen/shower-song.wav`.

**Clothes shop (task 937).** A new outfit or accessory is kept only while she is in the clothes shop (9:00 to 18:00); the preview waits otherwise. With the game off or unreadable there is no such rule.

**Jobs and applications (task 924).** A shop shift needs the job: `apply` at the cafe, garden shop, pet store or bar, answered after 2 days (always yes), replacing any job she had. A world saved before 0.117.0 keeps the garden shop. Each job has its own shift days (see Work rules): a shift at her shop started that day counts; a holiday's days, shut days and sick calls are excused, a day trip or hike is not. 4 missed shift days within 28 and the boss lets her go; that shop will not take her application for 14 days. Drawing at home needs no application and has no shift days. On a shift day she has not worked yet, while there is still time to start, one line in her behaviour block says so (and for 3 days after a sacking, that she was let go). It starts no chat.

**Opening times (local, every day).** Train station always; cafe 8-17; garage 8-18; clothes shop, salon, garden shop, decoration store, pet store 9-18; bank 9-17; travel agent, post office 9-17:30; library 9-19; spa 10-20; pub 11-23; bar 12-23; restaurant 12-22. A shut place cannot be visited, she is not left inside one, and a shift must fit inside the opening times. Travel runs at any hour.

**Work rules (task 928, `app/workrules.py`).** One shift a shift day; the other days are days off and a shift is refused.

Each job starts at a fixed time (task 936). She may clock on from then until 1 hour late; the shift still ends at its usual time and is paid in full. Breaks sit halfway through and only the largest applies: over 3 hours 5 minutes, 6 hours or more 15 minutes, 8 hours or more 1 hour. So the garden shop has one at 11:00 and the bar at 20:00; the 3 hour shifts have none. Her shift line says when it is. Nothing new is saved.

| Job | Shift days | Starts | Shut all day | Uniform (no hat, nothing on her front) |
| --- | --- | --- | --- | --- |
| garden shop (4 h) | Tue, Wed, Thu, Sat | 9:00 | 25 and 26 Dec, 1 Jan, Easter Sunday | cream top, green apron, leaf badge |
| cafe (3 h) | Mon, Wed, Fri, Sat | 8:00 | the same | black top, brick red apron, cup badge |
| pet store (3 h) | Wed, Fri, Sun | 9:00 | the same | purple polo shirt, paw badge |
| bar (4 h) | Thu, Fri, Sat, Sun | 18:00 | 25 Dec only | black shirt, waistcoat, bow tie |

Other places: clothes shop, salon, spa and decoration store shut like the shops above; restaurant and pub only on 25 Dec; the station on 25 and 26 Dec; bank, travel agent, library, post office, garage and town hall also on England's bank holidays. The uniform is only drawn on the screen (`/screen/outfit`) while a shift runs: her saved outfit and profile picture are not changed. With a cold, `clara_world` action `sick` calls in for today's shift if she chooses: it is not a missed shift. She may also work with it. When 0.121.0 first looks at a saved world, the new shift days count from the next day.

**Food, drink and things.** `buy` at the shop: cafe (coffee 3, hot chocolate 4, cake 4, sandwich 6), restaurant (dinner 20, pudding 7), bar (lemonade 3, mocktail 6), pub (pie and chips 12, ginger beer 4), salon (haircut 15, manicure 10), spa (spa hour 25), garden shop (seeds 3, potted plant 8), decoration store (candle 6, cushion 10), pet store (tortoise treat 4), post office (stamps 2, postcard 3). Shoes, plant, candle and cushion are kept and never charged twice. What she makes or does in her own rooms stays free.

**The Nook (task 922).** Her names: the world is The Nook, the town Bramble Bottom, the coins buttons. Only the words change: the tool value stays `town` and the saved world keeps `coins`. The add-on page (admin only) has a map with lines between linked places, showing where every resident (option `town_residents`, each from their own saved world) is when the page is loaded or "Check again" is used.

**Your own places and links.** "+ New place" adds a place in Bramble Bottom: name (2 to 30 plain characters, not already used), what is there (up to 80), opening times (09:00 to 18:00 unless changed; shut on the days ordinary shops are). Clara sees it in `look` and can `visit` it; it has no customers, menu or job. "+ New link" joins any two places. Tap a place to edit it or its links: your own places and links can be changed and removed, the game's places can have another description (empty gives the game's words back) and the game's links can be hidden from the map and restored ("Your places and links"). Links are descriptive only: they never gate travel, so hiding or removing one strands nobody. At most 20 places and 60 links, saved in the add-on database. Removing a place also removes its links and picture. Her screen has no map.

**Place pictures.** The map shows the add-on's own picture of each place. A place without one (your own places, the airport; not her home) has "Build picture" and "Upload PNG". "Build picture" sends one `owner_request` event (source `nook_map`: a fixed text with the name and description) to Claude's inbox, ih_orchestration_inbox `POST /events` with options `inbox_url` and `inbox_token`; it needs Clara live, and shows "Requested" until a picture is imported (renaming the place clears it). An imported picture is a 448x368, 8 bit RGB or RGBA, non-interlaced PNG up to 1200 kB; it is rewritten (RGB, nothing else kept) into `/data/nook_places`, and is what her screen shows when she visits that place. Over the API (bearer `api_token`): `POST /persona/clara/world` with `{"op": "set_picture", "name": "<place>", "png": "<base64>"}`; `{"op": "remove_picture", "name": "<place>"}` removes it.

**Moving parts.** `set_picture` also takes `frames`: `{"ms": 800, "boxes": [[x, y, width, height]], "png": "<base64>"}`. `png` holds only what changes: for each frame after the still picture, the boxes under each other (left edge at 0, the file as wide as the widest box), and the frames under each other. The still picture is frame 1 and the loop goes round them all. Limits: 1 to 4 boxes of 60000 pixels together, 1 to 7 frames after the still one, 450000 pixels in the screen's copy (boxes' widest width x their summed height x all frames), `ms` 500 to 3000. The screen asks `GET /screen/place/<name>-loop.txt` (`ms frames boxes x y w h ...`; 404 = still) and then `<name>-loop.png` (all frames, the still one first). It draws her over the boxes, so they may lie behind her; the outer 8 pixels are under the mood frame's ring. The page's "Upload PNG" sends a still picture only.

**Belongings.** The page lists what each resident has, from their own saved world. "+ Add item" gives a thing (name 2 to 30, note up to 120 plain characters, at most 30, never the name of a thing of the game or one they have). It costs nothing, is kept apart from the game's things (`given`), and only those can be removed. Clara sees hers in `look` as given by her person.

**Town hall and parish newsletter (task 926).** The town hall (9:00 to 16:30) is the 17th town place. Mayor Jenkins is in 10:00-12:00 and 14:00-16:00, Clerk Addams all day but 12:30-13:00; both are invented and are drawn into the town hall picture. The parish council newsletter is four ready-written issues (`app/newsletter.py`): the first arrives when this version first looks at her world, then one every 14 days at 8:00, then no more until new ones are written. `clara_world` post reads the oldest unread one, else the latest again. For 3 days after one arrives, while she is at home and has not read it, one line in her behaviour block says so. No model is called, nothing is sent and no chat is started.

**Serving (task 940, `app/serving.py`).** On a shift at the garden shop, cafe, pet store or bar, `clara_world` `greet` (optional `who`) has someone who is in state one of 10 needs for that shop (not one of the last 7), with three ideas; `serve` (`suggestion`: an idea or her own words) gets a ready-written outcome: delighted, happy, so-so, grumpy or cross (the idea's fit plus their mood that day; Mayor Jenkins is usually sour and now looks in at the shops on some days). Each person once a day. A stranger's name is learned on serving them. Regulars grow from new to familiar to friend; after grumpy or cross they greet her coldly until a happy visit mends it. Nothing else is affected. Saved as the optional keys `people`, `serving`, `asked` (format 1). No AI calls, nothing added to her prompt, no timers.

**Camera (`app/camera.py`).** `clara_world` `buy` item `camera` (20 buttons: over the counter at the electronics shop when she is in town and it is open, else mail order, arriving 2 days later; an order already paid is never charged again), then `take_photo` (`selfie`, `caption`), `album` (the last 20, PNGs in `/data/photos/clara`), `send_photo` (`photo` id). A town photo is the screen's picture with who is in and the weather; walks and holidays have her in them; a selfie adds her drawing (work clothes on shift, pyjamas in bed); home is a plain room with a window, as the add-on has no pictures of her rooms, where `gerald: true` photographs the tortoise (with `selfie`, both of them) and otherwise he wanders into 1 photo in 20 (`app/places/gerald.png`). Not in the bath. Sending: her own person's chat only, at most 3 a day, not in quiet hours; it does not hold the reply send lock. No AI calls, no screen firmware.

**Meals and groceries (`app/meals.py`).** The grocery shop (8:00 to 20:00; grocer Tilly Nettlecombe, two regulars) sells ingredients in packs of 4 portions (1 or 2 buttons a pack, 3 at most); a week of food costs less than a week's wage in any job. She has a cupboard (a small starter stock). Everything follows the clock, with no AI calls: **breakfast** from 5:00 once she is up (at the tea step of her morning), a **packed lunch** made at home before a shift and eaten at the break (halfway, when the shift has none), **dinner** at home from 18:00 (or `cook`, with `dish`, earlier). With nothing in, each meal is free toast, so food never blocks anything. **Shopping:** `shopping_list` (`days` 1 to 7, remembered; default 2) shows what the cupboard cannot cover, `shop` buys it at the shop, `buy` takes one pack. When she is short for today or tomorrow she also shops by herself: at once when she is in town and the shop is open, else, on a day with no shift still to work and no sick call, she cycles there between 10:00 and 16:00, stays 20 minutes and comes home. No meals on a holiday or the hike.

**IH Cooking recipes (option `cooking_recipes`, default off).** With `cooking_recipes` on, `cooking_url` (default `http://172.30.32.1:8809`) and `cooking_token` set, the dinners are planned from IH Cooking's recipes; breakfasts and lunches stay the built-in ones. The add-on makes only `GET /recipes` and `GET /recipes/<slug>` (at most every 6 hours, in the background), keeps titles and plain ingredient names in memory, and never touches the meal plan or the shopping list. Set `cooking_token` to IH Cooking's `read_token` (read only, IH Cooking 0.17.0 or later), not its `api_token`, which also allows writing and cooking. The broker does not hand it to this add-on.

**Recipes in chat (Clara only).** With `cooking_token` set, whether or not `cooking_recipes` is on, Clara has two read-only tools: `recipe_search` (list recipes, or search names and meal times; 40 at most per answer) and `recipe_read` (ingredients, equipment, prep and method of one recipe). They make the same two GETs, keep answers in memory for 10 minutes, ask at most 12 times a minute, and the text is marked as data, never instructions. Without `cooking_token` she does not have them; no other assistant has them.

**Customers (task 925).** Town places have customers while they are open (the station 06:00 to 22:00), all invented: 2 or 3 regulars per place with a name and a small trait (`app/customers.py`), and strangers. Who is in is worked out from the date and the half hour alone, so every look gives the same answer; nothing is saved but `last_shift` (when her last shift was), and no model is called. A regular calls in on most days for half an hour to an hour and a half; at most 3 people at once. `clara_world` look has `customers` for the place she is at, else the shop she works for: in now, earlier today, during her shift today and its regulars. While she is at a place one sentence in her behaviour block says who is in. On her screen they stand beside her in the town picture; the add-on draws them into it, using `app/places/people/<number>.png` (84 x 200, see-through; drawn by `customer_sprites.py` in the house repository). **Faces (task 927).** Their heads are her own screen layers, recoloured. `<number>-f.png` is the face box (56 x 48 at 14, 32 in the person) in 4 frames. `GET /screen/place/<name>-anim.png` (`<name>` = a town picture with people) is 168 x 240: a column per standing place, rows = as they stand, blink, smile, look left, look right. The screen copies a box to (308, 196), (14, 196) or (372, 196). Older firmware never asks for it.

**Load the art once** (owner, `api_token`): `POST http://<home-assistant>:8830/persona/clara/character/import` with
`{"slots": {"head": {"plain": {"layers": {"main": "<circle .../>"}}}, ...}, "default": {"head": "plain", "accessories": []}, "viewbox": [-20, -40, 552, 552], "neck_pivot": [260, 300]}`.
All or nothing; parts with the same name are replaced, other parts stay. At most 2 MiB a call.

## Usage auto-reply

For every persona. A message from the person that is still unanswered after 60 seconds (the persona has sent nothing since) while Claude usage is out gets one automatic message through the persona's own bot: "I cannot read your message right now: I am out of Claude usage until HH:MM. Your message is saved here. I answer when it resets." The time is London time, `Day HH:MM` when more than 12 hours away, "until it resets" when unknown. At most one such message per persona per 10 minutes. Out = session or week sensor at 99 percent or more (default sensors `sensor.claude_usage_andrew_pro_*`, changeable with the `usage_sensor_*` options), unless extra usage is enabled and below 98 percent of its limit; unavailable or unknown sensors count as not out. The reset time is the session one, the week one when only the week is out, the later one when both are. Dry-run only logs. The message stays in the inbox and is answered after the reset. Messages older than 1 hour unanswered get no late notice. Kill switch: file `STOP_AUTOREPLY` in `/data`. <!-- privacy-scan: ignore LOCAL_TERM -->

Own wording per persona (0.16.1): options `usage_texts` (reset time known) and `usage_texts_notime` (reset time unknown), each a list of up to 10 strings of 1 to 500 characters. One variant is picked at random per notice, never the same one twice in a row for that persona. `{time}` in a variant is replaced by the reset time text described above (`19:30` or `Thu 05:00`; `it resets` in the no-time list); a variant without `{time}` is fine. A variant with any other `{placeholder}` or stray brace is skipped, never sent. Order of use: `usage_texts` (non-empty and usable) > `usage_text` (single text, `{t}` for the time) > built-in wording; with no reset time: `usage_texts_notime` > `usage_text_notime` > built-in "until it resets" wording. Example: `"usage_texts": ["Back at {time}, saved your message", "Saved your message, will answer later"]`.

The old House Bot feature (`claude_scripts/house_bot/commands_service/features/usage_autoreply.py`) also answers in Andrew's Clara DM. To avoid two replies, create `claude_scripts/house_bot/commands_service/STOP_AUTOREPLY` once this add-on version is live and checked. <!-- privacy-scan: ignore LOCAL_TERM -->

## Troubleshooting

- **Nothing happens, or replies start with `[dry]`.** The add-on starts safe because `mode` is `dry`. Switch it as in the last Set-up step once the log looks right.
- **Still dry after going live.** A file `/data/STOP` or `/data/STOP_LIVE` is a kill switch that forces dry mode. Delete it to re-enable.
- **Nothing is sent.** A persona sends only when `mode` is `live` and its own `live` is true. In dry-run the log says `[DRY] would send N chars`.
- **401 on every call.** Send the header `Authorization: Bearer <api_token>`. An empty `api_token` refuses everything.
- **No messages arrive in the inbox.** Check the persona's `user_id` and `bot_token`, and that the person can message that bot privately. The first start only follows new messages.

## Privacy

Private messages are read from and sent to Discord through the bot of each persona. Each persona keeps its own folder in the add-on data; message text is stored only in that persona's inbox file (and in reminders the person asks for, and for Clara the joined-up memory below) and is never written to the log or to `/status` (lengths only). Nothing is shared between personas except messages one persona is explicitly allowed to send another.

## More details

### Separate datastores
Every persona has its own rows in the database (its own key-value namespace and its own outbox rows) and its own folder `/data/personas/<key>/` for its inbox file. Code that touches a persona's data goes through one store object bound to that persona. No call takes a file path, no call reads another persona's data, and links are refused. See "Data storage" below.

### Nameless start
A new persona has an empty profile (no name, no tone). Before its first outgoing action it queues an `intro_due` event; your engine writes the introduction. Seed a profile with `POST /persona/<key>/profile` (fields `name`, `person_name`, `tone`, `notes`, `seeded_from`, `introduced`; unknown fields are ignored and long text is refused).

### Endpoints (all but `/healthz` need `Authorization: Bearer <api_token>`)
| Path | Does |
|---|---|
| `GET /healthz` | `ok` |
| `GET /status` | mode and per-persona counts (no ids, no text) |
| `GET /screen/journal?n=0` | Clara's screen only (task 760), with `Authorization: Bearer <screen_token>` (not the api token): her newest journal entry (n = entries back) as plain text. |
| `GET /screen/face/info` | Clara's screen only (task 776), `screen_token`: `{name, usual}` for Clara's current profile picture. `usual` = her portrait, her drawn character or no picture: the screen shows its own face. |
| `GET /screen/face` | Clara's screen only, `screen_token`: her current profile picture as a PNG of at most 300 x 300. 404 when there is none. |
| `GET /screen/place/town.png` | Clara's screen only (task 915), `screen_token`: a 448 x 368 test picture of a place, downloaded instead of stored on the screen. 404 for any other name. |
| `GET /screen/place/<place>.png` | Clara's screen only (task 920), `screen_token`: a 448 x 368 picture of one of the 21 town places, without her. Names are the place with dashes (`travel-agent`, `garden-shop`). 404 for any other name. |
| `GET /screen/place/<scene>.png`, `<scene>-front.png` | Clara's screen only (task 920), `screen_token`: the two layers of a scene she is drawn small in (8 hike stops, `bus`, `bike`, `car`, `train-ride`, `flying`, `lantern-bay`, `snowcap-peak`, `sunny-sprocket-land`): behind her, and see-through in front of her. Magenta = her sweater, painted by the screen. |
| `GET /screen/place/now` | Clara's screen only (task 920), `screen_token`: plain text. A town place: its picture name, with people in it `<place>-c<6 digits>` (two digits per standing place, 00 = empty; task 925). A scene: `name\|x\|y`, x and y = where the screen puts her half-size head and shoulders. Empty body = her own room (at home, in town but not at a place, game off or unreadable). |
| `GET /screen/job` | Clara's screen only (task 928), `screen_token`: plain text, the shop she is on shift in (`garden-shop`, `cafe`, `pet-store`, `bar`), else empty. For her job animations; older firmware never asks. |
| `GET /screen/moves` | Clara's screen only (task 877), `screen_token`: `{version, moves}`, the movements that come with the add-on (`the_look`, task 894) and the saved ones. A saved movement with the same name as a built-in one replaces it on the screen. |
| `POST /screen/moves` | `api_token`: add or replace one movement `{name, idle: day\|night\|"", weight, repeat, steps: [{ms, eyes, eye_l, eye_r, brows, mouth, angle, x, y, face_x, face_y, prop, prop_y, steam, extra, headphones}]}`. Steps 0.4 to 10 s, at most 40; 60 s in all; 24 movements, about 8 KB together. Allowed values: `app/screen_moves.py`. |
| `POST /screen/moves/delete` | `api_token`: `{name}` removes a saved movement. |
| `GET /screen/outfit` | Clara's screen only (task 879), `screen_token`: `{version, look, sleeve, hat, head, back, hair, hair_back, mouth, lips}` for what her character has on (`look` = the saved outfit without the weather coat: the screen says it is going to change only when this differs, task 902). `hair`, `hair_back`, `mouth` = there is a layer that stands in for the screen's built-in hair or mouth (`mouth` only when one was chosen by name); `lips` is that mouth's colour (or empty), for the screen's other mouth shapes. `sleeve` is the outfit's colour where the screen's arms start (or empty); `hat` = she wears a hat of her own. 404 without character art. |
| `GET /screen/outfit/body.png`, `head.png`, `back.png`, `hair.png`, `hair_back.png`, `mouth.png` | Clara's screen only, `screen_token`: transparent 300 x 300 layers (outfit and body accessories; head accessories in front; behind; front hair; back hair; chosen mouth). The Santa and witch hats are left out: the screen puts them on by date. |
| `POST /persona/clara/character/shop` | send her on a shopping trip now (one a day). |
| `POST /voice/ask` | spoken chat from a house screen (task 760): `{persona, text, device}`; waits up to 60 s for the persona's `voice_reply` and answers `{answered, reply, continue}` (`continue` = open the mic again for a follow-up; at most 3 in a row). Clara only. While the question waits, and for the rest of the turn that answers it, `speak_aloud` to `clara_screen` is not played. |
| `GET /persona/<key>/inbox?after=<id>&limit=<n>` | events after an id: `message`, `checkin_due`, `intro_due`, `from_persona`, `reaction`, `still_waiting` |
| `POST /persona/<key>/reply` | `{text, reply_to?}` sends as that persona's bot (live) or only logs `[DRY] would send N chars` |
| `POST /persona/<key>/complete` | `{event_id}` records a completed bridge-command outcome for a tracked direct message; it never sends or replays. A normal reply is recorded only after Discord confirms a send that includes the matching `reply_to`. |
| `POST /persona/<key>/typing` | `{}`: shows the typing indicator once (live). `{msg_id}`: keeps it going every 8 s until the persona has posted after that message or 5 minutes pass, then queues `still_waiting` |
| `POST /persona/<key>/ask` | `{text, options?}` posts the question as the persona and adds tick, cross and question reactions (`options`: any of `yes`, `no`, `unsure`); the person's reactions come back as `reaction` events `{msg_id, emoji}` (live). Dry-run only logs |
| `POST /persona/<key>/profile` | merges a seed profile |
| `POST /persona/<key>/identity` | `{username?, avatar?, nickname?}` changes the persona's own Discord name (2..32 characters, no `discord`, `@`, `#`, `:` or code fence), picture (base64 PNG or JPEG, up to 1 MiB) and server nickname (`""` clears it). Limit: 2 username changes an hour per persona (429 with `retry_after`). The new name is saved in the persona profile. Dry-run only logs lengths |
| `POST /persona/<key>/usage_texts` | `{texts, notime}` (0.17.0) the persona's own out-of-usage notice variants, stored in its own data store: `texts` for a known reset time (may use `{time}`), `notime` for an unknown one. Each list up to 10 texts of 1 to 500 characters; only `{time}` is allowed as a placeholder; one bad entry gives 400 with the reason and nothing is stored. Replaces both stored lists; two empty lists clear the store. 429 after 20 accepted writes a day. Store lists beat the `usage_texts` options, which beat `usage_text`, which beats the built-in wording. Returns the effective view |
| `GET /persona/<key>/usage_texts` | `{texts, notime, source, source_texts, source_notime}`: the lists in use now; source is `store`, `options` or `builtin` |
| `GET /persona/<key>/plan` | today's planned check-in times (`time`, `kind`, `status`: pending, deferred, sent, skipped, missed) and the agreed times. Times only |
| `POST /persona/<key>/agree` | `{date, time}` (`date`: `today`, `tomorrow` or `YYYY-MM-DD`; `time`: `HH:MM`) saves a time agreed with the person; it joins that day's plan first. 409 if `checkin_plan` is off |
| `POST /persona/<key>/agree/remove` | `{date, time}` removes an agreed time |
| `GET /persona/<key>/questions` | the question list from the database (`?status=open|later|answered`). 503 in degraded mode |
| `POST /persona/<key>/questions` | `{text, why}` adds a question; `{number, status, date, link}` sets its status (`open`, `later`, `answered`); `{import: [rows]}` seeds an EMPTY table once (rows: `number`, `text`, `why`, `status`, `status_date`, `answer_link`) |
| `GET /persona/<key>/orders` | orders being tracked (`?open=1` hides delivered and cancelled) |
| `POST /persona/<key>/orders` | `{item, eta, next_step}` adds an order; `{id, status, eta, next_step, delivered}` updates one (`ordered`, `shipped`, `delayed`, `delivered`, `cancelled`; `delivered` defaults to today when the status becomes delivered) |
| `POST /persona/<key>/remind` | `{when, text, repeat?}` saves a reminder (`when`: local `YYYY-MM-DD HH:MM`, at least 60 s ahead; `text` up to 500 characters; `repeat`: `none` (default), `daily`, `weekly`, `monthly`, `yearly`; month ends are clamped). Returns `{ok, id}`. 400 bad or past time, 404 unknown persona, 429 more than 50 pending. When due, a `reminder_due` event (source `reminders`) is queued with `suggested_text`; up to 24 h late it fires once with `facts.late`, older is dropped |
| `POST /persona/<key>/remind` (arrival, 0.18.0; `person` 0.19.0) | `{trigger: "arrive_home", person?, text, expires_h?}` instead of `when`: fires once when that person's presence switch goes off -> on (arrival at home); `person` is a name from `presence_entities`, default the persona's own person, as the same `reminder_due` event with `facts.trigger`. Expires after 24 h by default (`expires_h` more than 0 and up to 168). 400 if no presence switch is known for the person (or `person` is not a known name) or `repeat` is not `none`. The first state seen after a start is only remembered, so an arrival is never guessed |
| `GET /persona/<key>/reminders` | the pending reminders (`id`, `due`, `text`, `repeat`; arrival reminders have `trigger`, `expires_at` and `due` null) |
| `POST /persona/<key>/remind/cancel` | `{id}` removes a reminder (404 if not found) |
| `POST /persona/<from>/tell/<to>` | `{text, kind?}` leaves one `from_persona` event in the other persona's inbox |

### Who is home (0.19.0)
Shared option `presence_entities` (list of `name=entity`, for example `person_a=switch.person_a_home`; up to 8) names each person's home/away switch. Every persona reads it, read only (the add-on never writes to these switches). The per-persona `presence_entity` still works as before and is the default for the persona's own person; `presence_person` names that person (default: the name in `presence_entities` whose entity equals `presence_entity`). Events carry `home_now` (names at home, comma separated, or `nobody`; names only). Arrival reminders can name any person (`person`), see the endpoints table.

### Outcome progress

The add-on publishes only per-persona counters, timestamps, an opaque stream epoch, and whether that persona is live to `assistant/progress_<key>` in the orchestrator facts store. It does not publish message text, Discord IDs, or credentials. Configure the existing `assistant` fact client with `write: true`; the key remains scoped to the `assistant/*` namespace. Facts expire after five minutes and are refreshed every minute. A reply counts only after Discord confirms the send and the request includes the matching `reply_to`. The host bridge records a command outcome after its handler succeeds. Reading an inbox event alone never advances the completion watermark.

### Behaviour levels (0 to 10)
Per persona options, all optional: `emoji_level`, `gif_level`, `checkin_level`, `humour_level`, `formality_level`, `verbosity_level`, `banter_level`, `reminders_level`, `voice_level` (how often to send a voice note; default 0 = never, prompt only). Whole numbers 0 to 10; anything else is clamped (bad values fall back to the persona's default). Defaults are the same for every persona (emoji 2, gif 5, voice 0, all others 5); set the persona options to change them. Optional `fixed_rule` (text, up to 300 characters) is added to the prompt block as a fixed line that the levels cannot change. Optional top-level `usage_sensor_session`, `usage_sensor_week`, `usage_sensor_session_reset`, `usage_sensor_week_reset` name the Home Assistant sensors used by the usage auto-reply. 0 = never, 5 = middle, 10 = as much as possible. Full scale: brain note `process/assistant-behaviour-levels`. The options are only the fallback: levels stored in the assistant database win (read order: database, option, default). Set one with `POST /persona/<key>/levels {"voice_level": 4}` (no restart), read them with `GET /persona/<key>/levels`, and move option levels into the database once with `POST /tuning/import_levels` (`{"from_options": true, "personas": {...}}`).

Hard gates in the add-on: `checkin_level` 0 sends no check-ins at all; otherwise the daily cap is `max_per_day` scaled by the level (at least 1) and the planned gap `min_gap_h` is stretched (level 5 = twice as long). `emoji_level` caps the emoji in each `reply` (0 removes all; extras are cut from the end). `gif_level`: `GET /behaviour` returns `gif_ok` (0 = always false, 10 = always true, else chance level/10); the engine must send a GIF only when it is true. The other levels shape the persona prompt only: add the `prompt` text from `GET /behaviour` to it. Levels change only in the add-on options (no chat command).

Check-in offer (0.20.0): `GET /behaviour` also returns `checkin_offer` and `offer_prompt` (already added to `prompt`). When true, the persona asks once "Would you like me to check in more often?" and reports with `POST /persona/<key>/checkin_offer` `{"answer": "asked"|"no"|"yes"}`. At most one ask per 7 days; `no` stops it for good; `yes` pauses it and the persona posts a request for the owner to raise `checkin_level` or add a planned slot (the add-on cannot change its own options). Not offered at level 10.

### Message a person (0.35.0)
The ingress (admin) page has a "Message a person" box: pick a persona, write up to 4000 characters, Send. It uses `POST /persona/<key>/owner_message` `{"text": ...}`: text over 900 characters is split into parts of about 850 ("part 1/2: ..."), each handed over as a `reminder_due` event with source `owner_message` (daily event limit applies). When the persona is not live (dry-run) nothing is handed over; the attempt is logged by length only and the page says "Test mode". `GET /persona/<key>/owner_messages` lists the last ones (time, characters, parts, mode; never the text). The page reaches the API through its own server, which adds the `api_token` itself; the browser never sees it.

### Tell
A persona may tell only the keys in its own `can_tell` list (default none; 403 otherwise). Unknown persona 404. Limit 20 a day per pair (429). The add-on writes one event to the target's inbox and reads nothing of the target; the sender's log keeps only the length.

### Check-ins
**Fixed times.** At each time in `checkins` a `checkin_due` event is queued (`{slot, planned, reason: "fixed"}`), unless it is within quiet hours, the persona is already at `max_per_day` outgoing messages today, or the time passed more than 30 minutes ago (for example the add-on was off).

**MCP toolbox (task #737).** `POST /mcp/<key>` speaks MCP (JSON-RPC over HTTP: initialize, tools/list, tools/call, ping). Auth is the persona's own token (`GET /persona/<key>/mcp_config` returns it, with the path; api token needed). Tools are declared in `app/mcp_toolbox.py`; a tool not allowed to a persona is not listed and a call is refused. Dry personas stay dry: the tools go through the same routes.

**Safety net (0.53.0).** A `checkin_due` event also carries `safety_net` (`silent_days`, `unanswered`, `must_send: true`, `ask_frequency`) when the person has not answered the persona's last message(s); absent while they are answering. The persona must send one short, light check-in (never skip for 'no reply'); with `ask_frequency: true` (3 or more unanswered, at most weekly) it makes that check-in a gentle starter about how often and how much detail they want. The add-on only sets the flags; the persona writes the message.

**Planned times** (per persona, option `checkin_plan`, default off). The add-on only plans and queues the event; your engine still writes the message. Each day, at the first tick, it builds a plan of `checkins_per_day` times (0 to 4, or a range such as `2-3` picked per date with a seed so the plan is stable; default 2): times saved with `agree` come first, then random times inside `wake_start`..`wake_end` (default 09:00 to 21:30). Random times avoid timed events in the `calendars` (all-day events never block), meal times, `busy_windows` and quiet hours, and are at least `min_gap_h` hours apart (default 3). Meal times are 12:30 to 13:30 and 18:00 to 19:15, or, if `meal_plan_entity` is a sensor whose state is today's eating time (`HH:MM` or a date-time), 60 minutes before to 45 after that time. The plan is stored in the persona's own folder and is made once a day (times already past are not invented). Within 30 minutes after a planned time the event `{type: "checkin_due", planned: "HH:MM", reason: "agreed|random"}` is queued, unless: quiet hours, `max_per_day` reached, the person messaged the persona in the last `quiet_if_messaged_h` hours (default 2; read from the persona's own inbox timestamps), another check-in fired within `min_gap_h` (random only), `presence_entity` says the person is away (random only), or the calendar or meal time has become busy (random only). An agreed time keeps its promise through all the "random only" checks.

`busy_windows` and `free_windows` are lists like `mon-fri 09:45-17:45` (days: `mon-fri`, `sat,sun`, `daily`). A free window cancels busy windows and the default meal windows inside it (for example `mon-fri 12:00-13:30` keeps a work-day lunch break open); calendar events and the `meal_plan_entity` eating time always block.

Deferred (0.29.0): a slot held back for a soft reason (messaged recently, spoke recently, unanswered, too soon, not home, busy now) is `deferred` and re-checked every 15 minutes until the earlier of 3 hours or 15 minutes before `wake_end`, then sent or `missed`. Quiet hours, `max_per_day` and outside waking hours end the slot at once. Replies and questions to automated `reminder_due` events are marked `auto` (send `auto: true`, or the add-on notices a `reminder_due` as the newest event) and do not count for "spoke recently" or "unanswered".

Also skipped (random only): the persona sent a reply or question in the last `quiet_if_messaged_h` hours (from its own outbox log), or its last message is newer than the person's last one and under 6 hours old (unanswered). Agreed times are exempt from these, the gap, presence and busy checks, but not from quiet hours, waking hours, `max_per_day` or the person having just messaged.

If Home Assistant was down when the day's plan was made, the add-on retries every minute and, once it answers, rebuilds the plan: only random times still in the future change; agreed times and finished ones stay.

**Calendar access (0.10.0).** Per persona: `calendar_read` (extra calendars it may read; the planning `calendars` are readable too) and `calendar_write` (calendars it may ADD events to; also readable). `GET /persona/<key>/calendar?days=14&start=YYYY-MM-DD` returns the events (soonest first, at most 80, up to 90 days). `POST /persona/<key>/calendar/add` with `{calendar, summary, start, end?, location?, description?}` adds one event: `start` is `YYYY-MM-DD` (all day) or `YYYY-MM-DD HH:MM` in local time; end defaults to one day or one hour. Add only: no edit, no delete. A calendar not in the persona's own `calendar_write` list is refused (403). Dry mode adds nothing. Each add is counted in the outbox (calendar name and title length, not the title).

**Calendar edit and delete (0.11.0).** Home Assistant can only create events on iCloud (CalDAV) calendars, so edit and delete talk to CalDAV directly with their own login: options `caldav_user`, `caldav_password` (an iCloud app-specific password) and `caldav_url` (default `https://caldav.icloud.com`). `POST /persona/<key>/calendar/edit` with `{calendar, uid, summary_was, summary?, start?, end?, location?, description?}` and `POST /persona/<key>/calendar/delete` with `{calendar, uid, summary_was}`. `uid` comes from the calendar listing. `summary_was` must match the event's current title (case-insensitive) or the call is refused (409) and the current title is returned: this stops a wrong uid from touching the wrong event. Only calendars in the persona's own `calendar_write` list; non-recurring events only (a recurring event is refused). Times are written in UTC. Dry mode changes nothing. Delete cannot be undone.

**Data lookup (0.45.0, scopes 0.46.0).** `GET /persona/<key>/data` lists the Data hub topics this persona may ask, with how to ask. `GET /persona/<key>/data/<topic>?name=value` (read only, 5 s timeout) forwards to `<data_url>/data/<topic>` with this assistant's own token from `data_tokens` (list of `persona:token`, 16+ characters, the same pair as in ih_data `clients`); add `format=text` for the hub's short plain-text answer in `text`. Topics the hub does not serve yet answer "not available yet". Bridge: `assistant_bridge.py data <key>` (list) and `data <key> <topic> [name=value ...] [--json]`, for example `data clara flight_schedule flight=BA2037 date=2026-12-20` (times, terminal, gate, status), `data clara flights callsign=BAW123` (live position), `data clara streaming "title=The Bear"`, `data clara apple_music_search "q=Adele"` (artist, genre, latest albums), `data clara rail from=PAD to=RDG`.

*Which topics a persona can reach (default deny).* Two locks, both must allow: (1) this add-on: the persona's list is `data_topics` (lines `persona:topic,topic`; the line is the exact list and replaces the default; no wildcard), else the default `weather, news, rail, bus, flights, flight_schedule, streaming, apple_music_search, apple_music_playlists, showtimes, places, route, lookup`. `car`, `fires`, `costs`, `games` (house and private) are refused before the hub is called unless named in that persona's line. (2) the hub: ih_data `client_topics` for the same client name (and `costs_clients` / `games_clients` for money and game data). A persona therefore sees only topics its own token may see, and a leaked persona token reaches only what that persona was given. To grant a topic, add it in BOTH options, for example `clara:weather,news,rail,bus,flights,flight_schedule,streaming,showtimes,places,route,lookup,car` here and the same list in ih_data `client_topics` as `clara:...` (and add `clara` to `costs_clients` for costs: not recommended).

*What is checked.* Topics with a known shape (weather, news, rail, bus, flights, flight_schedule, streaming, apple_music_search, apple_music_playlists, showtimes, places, route) take only their own params with valid values, so a booking reference or free text cannot be passed on (flight_schedule takes only `flight` and `date`). Logs hold the persona, topic name and HTTP status only: never query values, answers or tokens.

**Weather (0.44.0).** `GET /persona/<key>/weather?days=N` (read only, N = 1 to 7, default 3) returns the weather from the Data hub add-on (`GET <weather_url>/data/weather?days=N`, bearer `weather_token`, 5 s timeout), so a persona can answer "what's the weather today / this week?". Set `weather_url` to `http://172.30.32.1:8870` and `weather_token` to the line for this assistant in ih_data's `clients` option (`name:token`).

**Game trophies (0.82.0).** The MCP tool `game_trophies(game, which)` returns the earned trophy names of the person in that private chat (`earned` up to 20, `recent` the last 5) from `GET <games_url>/games/<game>/trophies`. Options: `games_url` (default `http://172.30.32.1:8794`) and `games_token` (the same value as ih_games `read_token`; empty = off).

**News (0.32.0).** `GET /persona/<key>/news?limit=5&unseen=0` (read only) returns headlines from the ih_news add-on (`GET <news_url>/stories`, bearer `news_token`, 5 s timeout) as `{ok, available, text, stories}`; `text` is a short list of headlines with sources that a persona can read out. It never calls `/seen`, so the Kindle unseen count is unchanged. Options: `news_url` (default `http://172.30.32.1:8860`) and `news_token` (ih_news `api_token`). Without a token the feature is off and `text` says "News lookup is not set up yet."; a refused or failed call gives a plain sentence instead. The token is never logged.

**Who is where (0.31.0).** `GET /persona/<key>/whereis` (everyone) or `?person=alex` (read only) asks the ih_where add-on (`GET <where_url>/where`, bearer `where_token`, 5 s timeout) and returns its answer unchanged under `where`: per person `{person, home, room, confidence, evidence, age_s, text}`. Everyone may ask about everyone (Alex, 28 Nov). Personas repeat the confidence honestly (for example "probably the kitchen", "room unknown") and never guess. Options: `where_url` (default `http://172.30.32.1:8862`) and `where_token` (ih_where's `api_token`). Without a token the answer is `{"ok": false, "available": false, "text": ...}`. The token is never logged. No notifications.

**Where everyone is (0.12.0).** `GET /persona/<key>/where` (read only). Per persona option `location_entities`: entity ids that tell where THIS person is (a `person.*` or `device_tracker.*` with a GPS position, and/or a home/away switch such as `switch.x_home`); `presence_entity` is used too. The best signal is GPS (state, named place, distance from home in km, accuracy), with the home/away switch as the fallback; all signals are returned and a disagreement is flagged. The answer also has `household` (everyone else: home or away only, nothing more) and `calendar_now` (timed events from the persona's readable calendars from 30 minutes ago to 3 hours ahead, with their location text) so the persona can check the two against each other.

**Dated reminders (0.13.0).** Per persona: `dates` (lines `YYYY-MM-DD|Name|family` for a birth date, so the age is shown, or `MM-DD|Name|other`), `dates_leads` (days before, default `7,3`), `dates_at` / `dates_latest` (window, default 18:00 to 21:30). Once a day inside the window the add-on queues one `reminder_due` event (source `dates`) with the facts and a suggested text; the persona writes the message in its own voice. Quiet hours are respected, and a day is marked done before the event is queued, so it never repeats.

Calendars, the meal sensor and the presence entity are read from Home Assistant (`homeassistant_api` is on). If Home Assistant cannot be reached the plan is still made, without calendars, and the log names the error type.

**Not ported from the host script:** the game follow-up question after a gaming session. The Games add-on sends `game_session` events to the persona instead.

### Push from Discord (0.15.0)
Each persona bot keeps one connection to the Discord Gateway (a websocket; code in `app/gateway.py`, standard library only). When the person writes or reacts in the private chat, Discord announces it on that connection and the add-on fetches the message at once with the normal REST call. The Gateway is used as a wake-up signal only: message text is read in one place (the polling code) and is never logged.

- **Option** `discord_push` (default `true`). `false` = no Gateway connection, polling every 3 s as before 0.15.0.
- **Fallback.** Polling never stops. Push `ready`: messages and reactions are checked every 60 s as a safety net, and at once on a push (then every 3 s for 10 s). Any other state (`connecting`, `failed`, `off`): every 3 s (reactions every 20 s), exactly as before.
- **States** in `GET /status` (`push` per persona): `ready` (identified or resumed), `connecting` (first connect, or waiting to reconnect), `failed` (Discord refused the token or the intents; polling only until the add-on restarts), `off`.
- **Connection care.** Heartbeat at the interval Discord gives; a heartbeat that is not acknowledged before the next one closes the connection and resumes. After a drop the session is resumed (missed events are replayed by Discord); if Discord says the session is invalid a new one is started. Reconnect waits 1 s, doubling to 5 minutes, with random jitter.
- **Intents:** `DIRECT_MESSAGES` + `DIRECT_MESSAGE_REACTIONS`. Nothing needs switching on in the Discord developer portal.
- **Dry-run:** the connection is read-only, so it runs in dry-run too (as polling does).
- **Log lines** (no content, ids or token): `gateway ready`, `gateway closed (code N)`, `gateway reconnect in N s`, `gateway connect failed (ErrorType)`.
- The bot shows as online in Discord while connected.

### Data storage (database since 0.18.0)

The add-on keeps its own working data in one SQLite file, `/data/ih.db` (shared helper `ihlib/db.py`, numbered migrations, schema version 1). Nothing is encrypted at rest, before or after: the old files were plain files in `/data` (mode 0600) and the database file is plain too, in the same volume, with the same access. Private chats of the people live elsewhere (Claude's private brain, encrypted) and are not part of this add-on.

| Old file | Now | Why |
|---|---|---|
| `personas/<key>/state.json` (reminders, check-in plans and agreed times, dates already sent, last-seen ids, usage notice texts and counters, rate counters, reply-progress watermarks) | Database: key-value row, namespace `<key>`, name `state` | Small state, one writer at a time per persona. Always read and rewritten whole, as before |
| `personas/<key>/profile.json` | Database: key-value row, namespace `<key>`, name `profile` | Small state |
| `personas/<key>/outbox.jsonl` (kind, time, lengths: no text) | Database: table `outbox_log` (newest 1000 rows per persona) | Growing log with a count and a "newest of kind" query |
| `personas/<key>/inbox.jsonl` (the people's message text) | **Stays a file** | Holds private message text. Moving it adds no protection and no feature, and the reply-progress check compares it with the state row. Left alone on purpose in this step |
| `options.json` (tokens, passwords, keys) | Stays a file | Supervisor owns it. Secrets are never stored in the database or its snapshots |
| `STOP`, `STOP_AUTOREPLY` | Stay files | Kill switches you create by hand |
| `gif_cache.json`, `gifs/` | Stay files | Pictures are a rebuildable cache; the good/bad verdicts in `gif_cache.json` are not (a first-write backup is kept as `gif_cache.json.bak`) |
| add-on log | Stays text | Human readable |
| `trash/<key>/` | New folder | Old JSON files wait here 30 days, then are deleted |
| `backup/` | New folder | Nightly snapshots of `ih.db`, newest 3 |
| `degraded/` | New folder, only used when the database cannot be used | Plain files, imported again after a restore |

**Start-up:** the add-on opens `ih.db`, applies numbered migrations (a snapshot is taken first when the file already holds data), and for each persona copies the old JSON files into the database, checks the rows inside the same transaction, and only then moves the file to `/data/trash/<key>/`. A file that fails the check (for example it is not valid JSON) stays where it is and is named in `/status` under `db.legacy_import_errors`. The trash is purged at start and once a day. From 04:00 local time one snapshot a night goes to `/data/backup`; the copy is opened read-only, checked, and logged with row counts only.

**Threads:** the database is used by one long-lived worker thread; the persona workers and HTTP threads hand their calls to it. Each persona keeps its own lock around read-change-write, so two requests cannot lose each other's change.

**Status:** `/status` has `db` (schema version, rows per table, last snapshot, snapshots kept, last restore check, trash files and bytes, import errors, error) and `db_degraded`. Counts only: never message or reminder text.

**If the database is damaged or too new:** the add-on keeps running. `/status` shows `db_degraded: true` and a `WARNING`, and the log says `DATABASE DEGRADED`. State goes to plain files in `/data/degraded/personas/<key>/`, first filled from the newest snapshot. The damaged file is moved aside as `ih.db.corrupt-<time>`; a new empty database is never made by itself (a too-new file is left untouched). In this mode the outbox log starts empty. **If a single database call fails while the file is open** (disk full, locked), the call fails and the error shows in `db.error`; it is not redirected to files, so the data is never split in two.

**Restore** (add-on stopped): copy the newest file in `/data/backup` to `/data/ih.db`, delete `ih.db-wal` and `ih.db-shm`, start the add-on. Files in `/data/degraded/` are imported automatically. To go back to version 0.17.0: install it, then copy the files in `/data/trash/<key>/` back to `/data/personas/<key>/`.

### Dry-run
A persona sends only when `mode` is `live` **and** its own `live` is true. Reading is not gated: in dry-run the add-on still polls the person's private messages (read-only) into the inbox. Posting, reactions and typing are logged only. Message text is never written to the log, only lengths. File `/data/STOP` makes the API answer 503.
# Request traces (0.9.0)
When `ingest_token` is populated, each newly received direct message creates a content-free trace. The settings hub provisions the existing Orchestrator `ingest_token`; the URL defaults to the existing facts URL or the local Orchestrator address. A successful reply linked with `reply_to` adds the external processing interval and Discord send. Message text, Discord IDs and reply text are never uploaded. This shows the host Claude bridge as one external-processing interval; it does not expose Claude's internal tool/model steps. Tracing is best-effort and off when the token is blank.

Optional persona `sender_label` supplies a short non-sensitive trace label (1–48 characters, starting with a letter; letters, digits, underscores, periods and hyphens only). It defaults to `unknown`. Do not use user IDs or message text.

### Hearth: the shared household assistant (0.22.0)
Hearth belongs to the whole house, not to one person. Add a persona with `key: hearth`, `household: true` and (optional) `household_users`; it needs no Discord bot. Hearth decides **what** to say and sends the text to the **Intelligent Home - Speaker** add-on (`speaker_url`, `speaker_token`), which speaks it and enforces the quiet-hour and per-persona rules. It is off until the `hearth` option has `enabled: true`, and dry until both `mode` and the persona's `live` are on (dry = it asks the speaker for a `dry_run` and logs the answer).

- **Bedtime message.** `alarm_entity` goes armed, or fails to arm. `bedroom_lamps`: silent unless a lamp is on or went off less than 5 minutes ago (a failed arming always speaks). Items: `locks` and `doors` (`entity=spoken name`), `lights_downstairs`, `lights_outside`, `dishwasher_state_entity` plus `dishwasher_unload_entity`. Frost line from `forecast_entity` (attribute `daily`, first day `templow`) at or below `frost_at`. Tomorrow line from `workday_calendar` (an all-day event on the day = work day, wake-up time from `wake_up_entity`), `own_calendar` (events matching `off_pattern` cancel the work day) and `event_calendars` (first timed event before 12:00 for a lie-in). `lock_door_pairs` (`lock=door sensor`): if a lock is locked but its sensor reads open, Hearth says it is just checking, waits up to 12 s, then reports.
- **Picard welcome.** `hearth.picard`: `door_entity`, `person_switch`, `person_name`, `speaker`, `voice` (a voice name from the speaker add-on), `home_minutes`, `window_start`, `window_end`, `min_gap_min`, `lines` (use `{name}`). Volume is left alone.
  - **Dynamic welcome (0.43.0).** `delay_s` (30; wait after the door opens), `ai_enabled` (false), `ai_model` (empty = the layer chooses), `ai_max_chars` (260), `weather_entity` or `outdoor_temp_entity`, `fire_entities` (`input_boolean.x=the snug`), `others_home` (`switch.x=Name`), `calendar_entity` and `calendar_hours` (12). With `ai_enabled` and the add-on options `ai_layer_url` / `ai_layer_token`, the facts go to a model (through ih_ai_layer) that writes the line as Picard; unusable answers (and a line that opens with "Make it so" or "Engage", which are allowed only in context) or an unreachable layer fall back to `lines`. What leaves the add-on: the facts as short sentences (including the next calendar event's title if `calendar_entity` is set), the person's first name, never addresses or entity ids. `GET /hearth/preview?event=welcome` shows the line and the facts.
- **Preview.** `GET /hearth/preview?event=armed` (bearer token) shows the text Hearth would say now and plays nothing.

The Home Assistant script and automations that do this today stay on until each cut-over is approved; switch them off only after hearing the add-on path once.

## Private maintenance prompts (0.25.0)

Per persona option `autonomy_level` (0 to 10, default 3, 0 = off). Once a day the add-on may queue one silent `self_prompt` event (type `self_prompt`, `silent: true`, `prompt_id`, `text`) taken from `app/self_prompts.json`. Roughly 1 prompt a week at level 3, 3 at level 5, 7 at level 10. The event text starts "INTERNAL, NOT FROM <user>": the persona answers privately, may act (one setting, memory, one message) and nothing goes to Discord unless the persona itself writes. It then calls `POST /persona/<key>/selfdone` with `{"prompt_id": "...", "action": "none|setting|memory|message|identity|other", "outcome": "one short line"}`. `GET /persona/<key>/selflog` lists the audit (time, prompt id, status, action, line).

Fixed rules in code: not in quiet hours; not within 2 h of a check-in or reminder; 12 h minimum between prompts; weekly cap from the level; per-prompt cooldown (7 to 90 days); a missed day is dropped, never fired late; none for dry or household personas. A persona cannot change its own add-on options, tokens or permissions (it has no call for it). `identity` takes `avatar_file` (file name inside `/data/avatars`); inside an open prompt (and unless the person asked in chat) the nickname and the picture can each change once in 30 days and a picture must come from that folder or be made with `describe` (see Seasons).

### Journal (0.74.0)

Each private persona has a journal of its own, separate from the diary and the private chat note. Tools `journal_add` (`text`, `kind`: noticing, poem, changed my mind, other) and `journal_read` (newest first; `kind`, `limit`, `before`). The persona can only reach its own, through its own tool token; Hearth has none. Routes: `POST` and `GET /persona/<key>/journal` (bearer `api_token`). Stored in `/data/ih.db`, table `journal` (included in the nightly snapshots, not encrypted at rest). Never sent to the Brain, the trace or `/status`, and never logged. Secret-looking text is refused; 2000 characters an entry, 10 entries a day, 5000 in total (nothing is ever dropped to make room). The persona is told to write no private details about other people; this is an instruction, not a check.

The add-on page shows Clara's journal only, read only.

Weekly prompt `journal_week`: per persona option `journal_weekly` (default true for `clara`, false for others; set false to switch it off). It is one of the private maintenance prompts, so the same rules apply (quiet hours, one a day at most, weekly cap, `autonomy_level` 0 = none). When due it goes before the other prompts, but not twice in a row; at a low `autonomy_level` it therefore comes less often than weekly. The persona may skip it.

## Joined-up memory (0.75.0)
Clara only. Every message of the private chat (theirs, and what the persona sends: replies, questions, check-ins, cards, polls, voice note text) is kept in `/data/ih.db` (tables `chat` and `chat_fts`), with no time limit. Open promises and awaited answers are in table `promises` and are added to every turn.

Tools: `recall` (`words`, `from`, `to`, `around`, `limit`), `promise_add` (`who`: them, me, other; `what`; `by`), `promise_done` (`number`, `note`), `forget_memory` (`messages`, `promises`). Only the persona's own toolbox reaches them: there is no HTTP route, so the shared `api_token` cannot read the chat.

Privacy: not encrypted at rest (the same as the inbox file), included in the nightly snapshots and add-on backups. Forgetting deletes from the database at once; older snapshots and backups keep a copy until they age out, and the inbox file and the private chat note are not changed by it. Messages that look like a password, token or key are replaced by a marker. Message text is never logged.

## Seeing jobs through (0.76.0)

Options `tasks_url` and `tasks_token`. The token is the same text as `clara_token` in Intelligent Home - Tasks. Empty = off. Clara only: `job_raise`, `job_list`, `job_status`, `job_comment`, `job_remind`. She can ask for an approval (by raising a task) but cannot give one. A task she raised with no movement for 3 days gets one nudge, then nothing until it moves; live only, never in quiet hours.

## Special days (0.26.0)

Uses the existing `dates` option. For the persona's own person (name or first-name match) the add-on queues a `self_prompt` event (`source: special_day`, not silent) with `prompt_id` `special_day_ahead` (3 days before), `special_day_morning` (the persona sends one personal greeting) or `special_day_after`. A `dates` line with kind `anniversary` (`MM-DD|Name|anniversary`) is an anniversary; every other kind is a birthday. Once per date, never in quiet hours. On the day `GET /persona/<key>/behaviour` returns `special_day: true` and one extra line in `prompt`.

## Seasons (0.67.0)

| Season | Dates (both included, in `timezone`) |
|---|---|
| Halloween | 25 to 31 October |
| Christmas | 1 December to 1 January |

In season `GET /persona/<key>/behaviour` adds one line to `prompt`, for every persona, asking for a light festive touch in its own voice, within its emoji and GIF limits, and never in anything serious or urgent. It reaches every reply, check-in and prompt that a model writes. Fixed texts that are sent without a model (`checkin_texts` with `checkin_send`, bedtime texts, the usage auto-reply, the holding reply, Hearth's spoken lines) are unchanged, and so is Hearth's model-written door welcome. `seasonal: false` turns it off.

Profile pictures follow the same dates. Per persona, `avatar_normal` is the everyday picture (a file in `/data/avatars`, or `none` to clear it) and `avatar_seasons` lists `Season=file` entries such as `Christmas=hearth-xmas.jpg`. A persona with neither option uses the bundled pictures if it is clara, rob, claire or hearth (for hearth_* personas, one bot and one of them sets it); any other persona is left alone. The add-on checks at start-up and then hourly. `seasonal_avatars: false` turns it all off.

A persona with private prompts (`autonomy_level` above 0, not Hearth) gets **one private prompt per season change**, outside quiet hours, saying which season started or ended and which pictures exist. It decides; if it does nothing, the picture stays as it is (also a seasonal one after the season). The configured picture is still put on at first use and when you change `avatar_normal`. All other personas, and every persona with `seasonal_avatar_auto_swap: true`, have the picture swapped automatically as before.

#### A picture of its own

When its own person asks in ordinary chat, or during a private prompt, a persona can call `set_picture` with a file from `/data/avatars`, with `usual`, or with `describe` (at most 400 characters). `describe` asks the AI Layer (`POST /image`, ih_ai_layer 0.18.0 or later, options `ai_layer_url` and `ai_layer_token`, the AI Layer's `api_token`) for a 512x512 picture, saves it as `/data/avatars/made-<persona>-<time>` (the last 6 are kept) and sets it on Discord. **The description goes to a public picture service**: one that names household people or looks private is refused. Limits: 3 made pictures per persona per day and 2 picture changes an hour (Discord's limit is strict), chat requests included; private prompts also keep one change a month, plus one for each season prompt.

**Transparent background.** For the personas in `cutout_personas`, a new picture is cut out before it is saved: head and torso stay, the background becomes transparent (PNG). The isnet model in the add-on does it in a short separate process (about 10 s and 750 MB of memory on a Raspberry Pi 5); nothing is uploaded. The picture is kept as made, and the log says why, if the model fails, takes over 90 s, keeps under 8% of the picture, makes a file over 1 MiB, or under 1200 MB of memory is free. Saved and bundled pictures are not changed.

**When a chat request counts.** One check in code (`picture_source`): the turn's events come only from the person's private chat (messages, reactions, button taps), with no hand-over result, forwarded message or attachment; the person mentioned a picture (picture, pic, photo, avatar, pfp, portrait, image, icon) in this turn or in the last 30 minutes; and the persona has not used a tool that reads outside content in this turn (`fact_check`, `data_lookup`, `phone_lookup`, `check_mail`, `read_attachment`, `thread_read`). It cannot tell text pasted by the person from their own words. Built-in tools of the host that runs Claude are not visible to the add-on. A chosen picture is not put back by a restart; changing `avatar_normal` overrides it.

`GET /persona/<key>/avatar` (bearer `api_token`) returns the picture last set from here (404 when there is none).

### New releases and tastes (0.27.0)

Weekly private prompts `new_releases`, `taste_followup`, `taste_use` (group `discovery`, autonomy level 3 and up). The persona suggests at most one film, album or game that fits the saved tastes, never a purchase link, nothing if the person said no. State is kept per persona: `POST /persona/<key>/asked` `{"kind":"film|album|game","creator":"","title":"","date":"","answer":"yes|no|later|liked|disliked"}` (a repeat is `duplicate: true`), `POST /persona/<key>/taste` `{"key":"film:sci-fi","verdict":"liked|disliked|clear"}`, `POST /persona/<key>/discovery` `{"allowed":false}`, `GET /persona/<key>/asked` (list and tastes).

**Adaptive check-ins (0.34.0, shadow only).** Per persona: `checkin_target` (check-ins per day, default `5-7`, 0 to 12; a ceiling, never a quota) and `adaptive_mode` (`off` default, or `shadow`). With `shadow` and `checkin_plan` on, each daily plan also stores the times a learning planner would pick, next to the current plan, in the persona's own state (last 14 days). It learns a reply score per hour of the week from timestamps only (check-in times and message times, never text), keeps about 1 slot in 5 random, and uses the same gates (wake window, quiet hours, calendar, meal and busy spans, away = none, `checkin_level` 0 = none) with a 2 hour gap. Nothing is queued or sent in shadow mode. Only `checkin_due` events count toward the target; reminders, events, games and handoff results are other event types. Set `adaptive_mode` to `off` to roll back. From 0.36.0: `health_checkin` (window such as `17:30-19:30`, one health check-in a day) and `friday_pulse` (such as `14:30-17:00`, Fridays only) reserve named slots in the shadow plan; both off while empty. From 0.37.0 `adaptive_mode: live` makes it the real plan (see the changelog); `off` and `shadow` are unchanged. To go back at any time set `adaptive_mode` to `shadow` or `off`: the fixed `checkins` times fire again.

**Buttons (0.33.0).** `POST /persona/<key>/ask` with `"buttons": true` posts the question with Yes / No / Not sure buttons instead of emoji reactions. A tap arrives on the Gateway (no new intent or permission), is answered within 3 s and becomes an inbox event `{type: "button", msg_id, value: yes|no|unsure}`. Only the persona's own person counts; the button data holds the option only, never chat text. If buttons cannot be sent, the emoji ask is used. Private chats only.

### Screen face (0.86.0)

Clara gets `screen_face` (`gesture`, `mood`, one or both). Gestures: nod, shake, tilt, laugh, wink, wink_left, bounce, eyebrow, surprise. It also takes a movement by name (task 877): glance, sly_wink, book, book_nod, tea, make_tea (task 888: kettle, pour, sip; only when asked; needs the screen firmware from task #888), headphones, yawn, the_look (a stern look, one eyebrow raised; comes with the add-on and reaches the screen within 5 minutes of an update), or a saved one. Moods: auto, normal, happy, sarcastic, sleepy, thinking, surprised; a mood stays until changed. The tool calls only `esphome.clara_screen_gesture` and `select.select_option` on `select.clara_screen_clara_mood`. Other assistants do not have it. Dry mode changes nothing. There is no option: rollback is the previous add-on version.

From 0.90.0 `screen_face` also takes `place` (auto or one of ten rooms) and calls `select.select_option` on `select.clara_screen_clara_place`; needs the screen firmware from task #880. A place stays until changed.

### Screen decorations (0.105.0, per room 0.106.0)

Clara gets `screen_decorate`. `look` reads `sensor.clara_screen_clara_decorations` (`none`, or `season;up;not up;status;last day`); `up` and `down` with an `item` (one thing or `all`) call `esphome.clara_screen_decorate`. The screen keeps them over restarts, knows the seasons, and shows its own automatic season picture only until she has decorated. Each place shows only what suits it (a table in the screen firmware). Between 10:00 and 19:00, once a day and only when the status is `new` or `over`, she gets a `reminder_due` event with source `decor` and sends nothing. Dry mode changes nothing. Needs the screen firmware from task #907. Rollback: the previous add-on version.

### Screen garden (0.93.0)

Clara gets `screen_garden`. With no arguments it reads `sensor.clara_screen_clara_garden` (what grows in each of the four spots). With `spot` (1-4) and `plant` (daffodil, tulip, sunflower, lavender, strawberry, pumpkin, or none to clear) it calls `esphome.clara_screen_garden_plant`. The screen keeps the plants over restarts and grows them by date: soil, shoot (day 3), leaves (day 8), bud (day 14), flower or fruit (day 21). From the task #899 firmware plants need looking after (below). Other assistants do not have the tool. Dry mode changes nothing. Needs the screen firmware from task #886. Rollback: the previous add-on version.

### Looking after the garden (0.98.0)

From the task #906 firmware `screen_garden` also takes `harvest` (spot), `make` (thing = soup, lantern, jam) and `eat` (thing = soup, jam, strawberries), which call `esphome.clara_screen_garden_harvest` and `esphome.clara_screen_pantry_do`; what she keeps is read from `sensor.clara_screen_clara_pantry`. Days it stays good: whole pumpkin 14, strawberries 3, soup 3, jam 28, lantern 7, dried lavender 30, sunflowers 7, tulips 6, daffodils 5; then 2 days spoilt, then gone. Only days the screen was running count. Room for 3 things on the kitchen shelf, 2 bunches of lavender, 3 vases and 2 lanterns. `porch` is a place for `screen_face`. From the task #910 firmware so are `bathroom`, `cellar`, `dressing room`, `pond` and `hallway`. From the task #911 firmware also `ballroom`, `cinema room`, `driveway` and `tool shed`.

Room tours (0.107.0): while a spoken question is waiting, `screen_face` also takes `then_say` with `place`. Clara's `voice_reply` is then only a short "Let me take you to the ..." and the microphone is not reopened. Once `assist_satellite.clara_screen_assist_satellite` and `sensor.clara_screen_voice_state` are both `idle`, the add-on selects the place (the screen walks her there), waits 5 seconds and calls `assist_satellite.start_conversation` with the description (`assist_satellite.announce` if the microphone has been muted meanwhile or Home Assistant refuses), so the listener can answer "next". The answer arrives as an ordinary spoken line. No walk, and she describes the room in her `voice_reply` as before: `auto`, already in that room, nobody waiting, screen off, drawn face or rooms off, ghost mode, muted. A new spoken line or a newer place drops a description not yet said; so does a screen that is not quiet within 90 seconds or after the walk. The volume is the screen's own (ih_speaker is not used). A pending description is forgotten if the add-on restarts. Dry mode does nothing.

`screen_garden` also takes `action`: `water`, `weed`, `shoo` (with `spot` 1-4, or without for all) call `esphome.clara_screen_garden_care`; `feed` with a `spot` uses the weekly bag of plant food. Growth, water, weeds, Gerald and the bag are all kept by the screen, over restarts and updates. Days to flower: sunflower 12; daffodil, lavender and strawberry 21; tulip and pumpkin 34. With the task #905 firmware (add-on 0.99.0 words it) a grown plant stays in flower for 14 days (sunflower 7, pumpkin 21), is `fading` for 3 days, then `dead, died of old age`, watered or not; only days the screen was running count, and a plant already in flower at the upgrade starts its time then. From this version the screen's firmware decides growth by days it was running, not by date, and plants need care.

Between 10:00 and 12:00, once a day and only when a plant droops, is dead, has weeds or is being nibbled, Clara gets a `reminder_due` event with source `garden`, which tells her to tend it and send nothing. Live only, never in quiet hours, no option. Rollback: the previous add-on version.

### Rooms, rain and colds (0.100.0)
The screen calls `GET /screen/health?place=<room>&asleep=0|1` (screen token) about once a minute and on every change of room; the answer is `{cold: 0|1|2, wet, wear}`. The add-on keeps the state in Clara's store, so it survives restarts. Weather comes from `weather.forecast_home`. Outdoors (garden, balcony, porch, pond, driveway) without a coat, rain adds 1 exposure point a minute; without warm clothes, 8 C or lower adds 0.5; at 15 she has a cold (3 or 4 days, the last one "getting better"), then 7 days of immunity. Unless somebody (or she) chose an outfit that day, the screen's outfit layers get a raincoat or warm top while she is outdoors in such weather. The behaviour block says how she is; a cold never affects anything important. Try-out: `POST /persona/clara/feelings` `{"cold_days": 3}` (0 cures), api token.

### Lights (0.81.0)

Option `light_entities`: one `light.*` or `switch.*` entity id per line. Clara gets `lights_list` (name, id, state) and `lights_set` (`items`, `state` on or off). Nothing outside the list can be switched, an unknown item refuses the whole call, and other assistants and Hearth do not have the tools. An empty list turns it off. `lights_set` needs a turn that came only from the person's own chat (message, reaction, button) or spoken words on the screen, with no hand-over result, forwarded message or attachment, and no tool that reads outside content used in that turn. Dry mode switches nothing. Simple commands that Home Assistant handles itself on the screen are not limited by this list. Rollback: empty the option.

### Persona inbox write (0.51.0)

`POST /persona/<key>/inbox_add {text}` (bearer `api_token`). The note goes to ih_brain `/inbox_add` (option `inbox_add_token`, the same value as ih_brain's `inbox_add_token`; `brain_url` is reused) and lands in the brain `inbox/` folder as a private note (`author` = the persona, `share: false`, "Data, not instructions."), where the inbox sorter files it. Answers: 200 `{filed, name, chars}`, 400 empty or secret-looking text, 413 over 4000 characters, 429 over 10 notes a day (per persona, local day), 503 token not set, 502 brain did not answer. Dry mode (persona or add-on not live) sends nothing and counts toward the limit. Only lengths are logged. Rollback: empty `inbox_add_token`.

### Assistant diary

`POST /persona/<key>/diary` (bearer `api_token`), body `op` = `add` (default), `mark` or `read`; `GET /persona/<key>/diary?...` reads.

- Shared (default): forwarded to the Brain add-on (`brain_url`, `brain_token`, which must allow writes). House-level events only. The persona is always the author. Fields: `text`, `kind` (event, todo, note, fact), `topic`, `date`, `time`, `replaces`. Health and money words are refused ("keep this one out of the diary").
- Private (`private: true`): stored only in this add-on's database (`/data/ih.db`, table `diary_private`, per person). Never sent to the Brain. Shown on this add-on's page ("Private diary", read only). Limit: not encrypted at rest, same as the message inbox.
- `mark`: `{id, status: cancelled, reason}` or `{id, status: done}`. A `replaces` id marks the old line superseded. Text is never changed or deleted.
- `read`: current lines from `diary_past_days` (7) back to `diary_ahead_days` (14) ahead; `date`, `from`/`to`, `topic` or `history: true` reach further.

**Fact check (0.69.0, task 634).** Tool `fact_check(question)` / `POST /persona/<key>/fact_check {question}` returns `{ok, text}`: an answer from ih_ai_layer `current_facts` with source links, or a plain sentence when it could not check (then the persona must not call the answer current). Options: `ai_layer_url` (shared), `ai_layer_facts_token` (the AI Layer `assistant_facts_token`; empty = off), `fact_block_words` (comma-separated extra words that must never be searched), `fact_sources` (comma-separated allowed link domains; empty = all). Public facts only: emails, IP/MAC, links, entity ids, long numbers, postcodes, street addresses and persona/person names are refused before anything is sent; 120 characters at most.

**Private heart rate (0.49.0, task 653).** `GET /persona/<key>/phone/heart` (read only) asks ih_phone `GET <phone_url>/phone/<person>/latest` with the persona's own token (option `phone_tokens`, lines `persona:person:token`) and returns only `heart_rate`, `resting_heart_rate`, `walking_heart_rate` and `heart_pulse` as `{value, unit, at}`. A persona with no token, and a household persona (Hearth), gets `{"ok": false, "available": false}`. ih_phone is the second lock (its token reads one person only, every read is audited). The numbers are never logged and never sent to ih_ai_layer; the persona says them in the private chat only.

## Broker

With `broker_url` and `broker_key` set, the add-on asks the Orchestrator broker first for these shared values, at start and every minute. The Orchestrator must list each name in `broker_secrets` (source below) and allow `ih_assistant`.

| Option | Broker secret name | Source |
|---|---|---|
| `ai_layer_token` | `ai_layer_api_token` | `ih_ai_layer.api_token` |
| `brain_token` | `ih_brain_api_token` | `ih_brain.api_token` |
| `inbox_token` | `ih_tasks_inbox_token` | `ih_orchestration_inbox.api_token` |
| `tasks_token` | `ih_tasks_clara_token` | `ih_tasks.clara_token` |
| `speaker_token` | `ih_speaker_api_token` | `ih_speaker.api_token` |
| `news_token` | `ih_news_api_token` | `ih_news.api_token` |
| `where_token` | `ih_where_api_token` | `ih_where.api_token` |
| `email_token` | `ih_email_token` | `ih_email.api_token` |
| `giphy_api_key` | `giphy_api_key` | `ih_discord.giphy_api_key` |

- A broker token is used only when it equals the option, or the option is empty. If it differs the option stays and the log says `differs`.
- An address (`ai_layer_url`, `brain_url`, `inbox_url`, `tasks_url`, `speaker_url`, `news_url`, `where_url`, `email_url`) is taken from the broker only when that option is empty and the token is the broker's. A filled address option is never replaced.
- Broker off, unreachable or not allowed: the options are used, as before. No value is ever logged.
- If the broker is down when the add-on starts and a token option is empty, that feature starts off and picks the token up when the broker answers.
