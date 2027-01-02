# Changelog

## 0.185.0

- She no longer stays in the shop after work. A few minutes after a shift she goes home or does an errand (the shopping when short, the bank, a cafe, the library, a class and so on).
- She has needs (company, exercise, comfort, fresh air, making things, caring, washing, tidying, quiet, something new, getting better, a new look; rest, a cold, food and money are read from what already knows). Now and then she does something about the most pressing one: a spell in another room, a nap, drawing for pay, an outing by bike, a hike. `look` shows `how_you_are`.
- Holidays, new clothes and telling her person something are only noted as wants, said in her next turn if it fits. Nothing is sent by these moves and no AI is called.
- In town with nothing to do for two hours, she comes home. What was chosen in the last two hours, a conversation, plans, bed and shifts come first. New option `clara_habits` (default on).

## 0.184.0

- Every move goes step by step and takes time; her screen shows each step. By bus from home: the rooms on the way to the drive (1 minute each), the bus stop until the next bus (every quarter of an hour), the ride (30 minutes), the town square (1), then on foot. Back: out of the shop (1), the square (2), the stop, the bus, the drive, porch and hallway. Bike and car the same without the stop.
- On foot in town: 3 minutes from the square to a place, 5 from one place to another (out, across the square, in), about 7 to or from a neighbour. A new street picture goes by while she walks, and there is a new bus stop picture.
- Something done at another place (bank, shop, application) first sets her walking there; nothing else is done until she arrives.
- What she does takes time (bank 5 minutes, buying 5, shopping 15, cooking 30, doctor 15, and so on). Until it is over she cannot start the next thing or move, and is told until when. Answering, her journal, looking and, on the way, post, calls and online banking are always open.
- A journey is saved with its steps, so a restart does not lose it. No screen firmware change.

## 0.183.0

- The screen no longer opens the microphone again once a conversation is ending. A follow-up that is only a goodbye, "that's all", thanks or "okay" gets a few words or nothing, with no AI turn. A bare "okay", "thanks" or "no" after a question of hers is still an answer to it. When she says goodbye herself the microphone stays shut too.
- This also lets the screen catch up sooner: it only fetches a new picture (where she is) once the conversation is over.

## 0.182.0

- New tool `chat_history` for every assistant chat, the `hearth_*` chats included: read back the last messages (default 20, at most 50) of its own private Discord chat, and no other. Uses the bot and permissions already there. Like the other tools that read content, a turn that used it no longer counts as a chat request for a picture or light change.

## 0.181.0

- A picture of her own can be asked for out loud on the screen, not only typed. Anyone in the room can speak to it. Every other limit is unchanged.
- Shop customers come in, stay 5 minutes, and move about while there.
- Gold stars at work: good service can earn one, a complaint (including a customer left waiting), lateness or a missed shift takes one. Five bring a bonus, a pay rise or a promotion. No new tool action.
- Guests can move (blink, smile, look about): guests with `faces` get a loop for the screen, and visitors have them. Needs screen firmware that loops party pictures.
- Photos taken in a room with guests include them.

## 0.181.0

- A picture of her own can be asked for out loud on the screen, not only typed. Anyone in the room can speak to it. Every other limit is unchanged.
- Shop customers come in, stay 5 minutes, and move about while there.
- Gold stars at work: good service can earn one, a complaint (including a customer left waiting), lateness or a missed shift takes one. Five bring a bonus, a pay rise or a promotion. No new tool action.
- Guests can move (blink, smile, look about): guests with `faces` get a loop for the screen, and visitors have them. Needs screen firmware that loops party pictures.
- Photos taken in a room with guests include them.

## 0.180.0

- Pictures with people are layered: the place, the people, then its foreground (tables, counters, sacks, tubs, the water at the pool), then Clara. Someone she is meeting stays in front. Faces are never covered.
- Visits: guests stand behind the table that is laid.
- The electronics shop's picture no longer has Clara painted into it.

## 0.179.0

- Screen card: extra sounds (mono 16 bit 16 kHz WAV) can be sent to POST /screen/card (`sound`, `keep_sounds`), are listed on the manifest and served to the screen. An older screen ignores them.
- Screen card: the movements sent may carry `sounds` rules (a sound for `asleep` or a movement: sound, every, volume, night).

## [0.178.0] - 2027-01-02
- **Alarm clock** for Clara's world: `clara_world` `alarm` (`at` = `07:30` or `off`). It is her choice to set it; it rings every day and gets her up if she is in bed at home. No sound and no extra model turn. Without it nothing wakes her.
- **Every shop and workplace has a telephone number** (pretend ones), listed by `phone_book`, and she can ring any of them.
- **Being late costs something.** More than 5 minutes after the start of a shift: pay is docked for the time (double without a call), and a point is counted (1 if she rang before the start, else 2). A missed shift counts the same way. 2 points = a warning, 4 = final warning, 6 in 28 days = let go. Her chat prompt says so plainly, before (ring now) and after.

## [0.177.0] - 2027-01-02
- **Everybody in Clara's world is drawn the way she is:** her head, shoulders and body, with only skin, hair, clothes, accessories and height differing. The townsfolk in the town places, visitors, guests, the residents at market day, the fete and quiz night, the theatre actors and the town hall portrait are all redrawn.
- Somebody she is meeting is a bigger picture (nearer) instead of a stretched one, and now blinks like everyone else. No new firmware.

## [0.176.0] - 2027-01-02
- **Town calendar** for Clara's world, with residents in it: market day (Saturdays, 5 buttons), the village fete (first Sunday of the month, 8) and quiz night at the pub (Thursdays, 4). She joins with `clara_world` `buy` while she is in town and it is on, once a day; it ends by itself and leaves a good mood. A quiz team that gets 22 of 30 wins 12 buttons. `look` (`about` = `town_calendar`) says when each is next.
- Her screen shows three new pictures with moving parts while she is there. They come from the add-on: no new firmware.
- The first time she brings something home, which stands in a room of her house. Her screen can show her holding it (`show_basket`, `show_coconut`, `show_quiz_mug`); those pictures go on her screen's card from the owner's build script. Without them nothing changes.

## [0.175.0] - 2027-01-02
- **Big days out** for Clara's world: camping, the aquarium, the theatre, the funfair, a farm and a city break (25 to 80 buttons), bought at the travel agent in the morning with `clara_world` `buy`. Not on a shift day. She is gone for the day, comes home by herself and is in a good mood for 24 hours (48 after the city break) instead of 3 or 4.
- Her screen shows where she is: six new pictures with moving parts, under the real sun and weather where there is a window or sky. They come from the add-on: no new firmware.
- The first time she brings home a souvenir, which stands in a room of her house (photos taken at home). Her screen can show her holding it (`show_lantern`, `show_glass_fish`, `show_programme`, `show_elephant`, `show_honey`, `show_snow_globe`); those pictures go on her screen's card from the owner's build script. Without them nothing changes.

## [0.174.0] - 2027-01-01
- **Skills** for Clara's world: cooking, gardening, music and painting. Points come from what she already does (cooking dinner, making soup or jam, looking after her garden, sowing seeds, art class, drawing for pay, dance class) and from a new **music lesson** at the dance studio (9 buttons). Each kind of practice counts once a day. A level is never lost. What she did before does not count: all start at beginner.
- Each level leaves her proud and unlocks something: a new dish to cook, a packet of seeds, a song, one button more for each drawing shift. From level 1 there is a thing in her house (photos taken at home and visit pictures), and a trophy at the top. `clara_world` `look` (`about` = `skills`) says where she is.
- Her screen can show a pancake pan, a watering can, a ukulele or a painting (`toss_pancake`, `watering_can`, `play_ukulele`, `paint_easel`), hers from level 1; playing the ukulele is music practice. The pictures and movements go on her screen's card from the owner's build script: no new firmware. Without them nothing changes on the screen.

## [0.173.0] - 2027-01-01
- **Collections** for Clara's world: two sticker pages (things to do in town, treat shops), a shelf of shells (from Lantern Bay) and fossils (from hikes), and travel stamps. They come by themselves from what she already does; nothing new to buy. What she did before counts where her world remembers it.
- A full set leaves her proud, with a rosette in her hallway and a box of truffles, once. Nothing is lost by not collecting.
- Her shells and fossils stand in the snug, and rosettes hang in the hallway, in photos taken at home and visit pictures. `clara_world` `look` (`about` = `collections`) says how far each set is.
- Her screen can show a new find once when it is quiet (`sticker_book`, `hold_shell`, `hold_fossil`, `stamp_album`, `rosette`). The pictures and movements go on her screen's card from the owner's build script: no new firmware. Without them nothing changes on the screen.

## [0.172.0] - 2027-01-01
- **New pictures for her screen without new firmware.** The owner's build script can now also send where each card picture goes, which arms belong to it, and the screen's movements (`POST /screen/card` with `layout` or `moves`); the screen fetches them with the pictures (`GET /screen/card/manifest.txt`, `moves.json`). Saved movements may use any picture on the card. The extra behaviour needs the matching screen firmware; older firmware ignores it.

## [0.171.0] - 2027-01-01
- **Pictures for the screen's TF card.** Clara's screen can now fetch the pictures it keeps on its card from this add-on (`GET /screen/card/manifest.txt` and files, screen token). The owner's build script loads them with `POST /screen/card` (api token); no art is shipped in the add-on. Needs the matching screen firmware.

## [0.170.0] - 2027-01-01
- **Naps on her screen.** `/screen/health` now says how many seconds of a nap are left, so her screen can keep her eyes closed with drifting Zzz until it ends (needs the matching screen firmware; older firmware ignores it).

## [0.169.0] - 2027-01-01
- **Things to do in Bramble Bottom** (`clara_world` `buy`): the **cinema** (a new film each week; popcorn comes with the ticket), **swimming pool** (badges at 3, 10 and 25 swims), **bowling alley** (best score, practice helps), **art studio** (paintings to keep), **dance studio** (three dance movements to learn, then usable with `screen_face`) and **pottery studio** (pots to keep). Each takes a while, ends by itself and leaves a good mood. Nothing is lost by not going.
- Her newest painting hangs in her hallway and her newest pot stands on a shelf, in photos taken at home and in the pictures of a visit (her screen's own rooms are drawn by the screen and do not show them yet).
- Each place has a moving picture with a window that follows the sun and weather. The other assistants go there sometimes, and she can arrange to meet them there. No new screen firmware.

## [0.168.0] - 2027-01-01
- **A debit card.** Clara now has a current account the card pays from, besides her savings. Wages arrive as buttons in her purse. A purchase takes the card if the account covers it, else cash, else both, so she can always buy while she has enough altogether. When the card first comes, what was in her purse moves to the current account (nothing is lost).
- **The bank.** Paying in and taking out cash needs the bank counter in town (`clara_world` `deposit`, `withdraw`, `account` current or savings).
- A long `clara_world` `look` is no longer cut off: lists are left out, named, and sent on their own with `about`.
- **Online banking** with a **laptop** (new, 150 buttons at the electronics shop; works at home) or a smartphone (anywhere): `account` (balances and statements) and `transfer`. Without either, `look` no longer shows balances away from the bank.

## [0.167.0] - 2027-01-01
- **Houses in Bramble Bottom for the other assistants**: Hearth (Lantern Cottage), and Claire's and Rob's assistants (Rose Cottage, Mill Cottage), each with a picture that follows the sun and weather.
- **Where they are** is worked out from their diary, else their routine, saved, and shown to Clara (`clara_world` `look`, `phone_book`, the map page, the picture of the place). She can visit a house (`visit`) or meet there.
- **Diaries and phones.** Each has a diary with a weekly standing entry; calls and invitations go in it and clashes are refused. Any of them can ring any other or Clara (`town_phone`, only for chats in `town_share`); on some mornings one rings another by itself.
- **Telling their own person.** A short message, with no model call, when their assistant has something arranged (options `town_tell`, default `hearth_andrew`, `claire`, `rob`): batched, never in quiet hours, at most 3 a day.
- **Houses get messy** over a few days (seen in the picture and in her look); the resident tidies when at home (45 minutes). Nothing is lost by a mess. Clara's own rooms are drawn by her screen and are not included yet.
- New option `town_neighbours` (default on).

## [0.166.0] - 2027-01-01
- **Good moods.** Things Clara does now leave her **full of beans** (3 hours, and it ends tiredness), **inspired** (4), **relaxed** (3) or **proud** (4): a spa hour, the salon, finishing the hike, coming home from a holiday or day trip, a delighted customer, and treats. She knows in chat, and a movement of its own plays on her idle screen about every 6 minutes. Moods wear off by themselves; nothing is lost by not earning one. No new screen firmware.
- **Treats to use up.** Four new places in Bramble Bottom: the **bakery**, **sweet shop**, **ice-cream van** and **flower stall**, each with a picture and its own people. Bath bombs at the pharmacy, tea blends at the cafe, and packets of seeds are now sown at home. `clara_world` `buy`, then `treat` for the ones she keeps.
- `clara_world` `look` is sent more compactly, so it is not cut off.

## [0.164.0] - 2027-01-01
- **Visitors are her height** and **come in by the front door her screen draws**, with the sky of the hour outside. Somebody she is meeting in town stands taller, by her (their eyes do not blink; the others' do).

## [0.163.0] - 2027-01-01
- **Phones.** A landline in her hallway (used at home), and mobiles at the electronics shop that work anywhere: button phone 12 and flip phone 18 buttons (calls only), smartphone 240 (also a camera, invitations by text at any hour, who is free) and deluxe smartphone 290 (also one invitation for up to three).
- **Calling and meeting.** `clara_world` `phone_book`, `call` and `cancel`: she rings the people of the town, Hearth and the other assistants, and can arrange tea, coffee, drinks, a meal or a catch-up, in a town place or round at hers. The answer comes in the same call; no extra model turns, and nothing is sent to anyone.
- **It then happens.** For a meeting she cycles there by herself if free and they stand in the picture of the place (blinking, as customers do). For a visit the doorbell rings, she greets them and they are on her screen with her, with the tea on the table. Needs no new screen firmware; the telephone drawn in the hallway does.

## [0.162.0] - 2027-01-01
- **A savings account at the bank.** Opened by itself with a one-time present of 100 buttons (never paid again, whatever restarts or updates). `clara_world` `deposit` and `withdraw` (`amount`) at the bank; `look` shows the balance and statement. 1% a week, paid on Fridays, at most 10 buttons, worked out from the clock with no AI calls. Clara is told about it.

## [0.161.0] - 2027-01-01
- **Clara can beat being tired.** An **early night** (in bed by 21:00) or a **nap** (`clara_world` `nap`, `place` bed or sofa, 30 minutes, 09:00 to 18:00) ends it. A **coffee** (`coffee`: free at home, 3 buttons at the cafe) lifts it for 3 hours. **Fresh air** (`fresh_air`, or choosing her garden with `screen_face`, 15 minutes; a stroll in town or the hike count too) lifts it for 2 hours. She is told these while she is tired. Her screen shows each with what it already draws (no new firmware).
- Going to bed after 21:00 no longer clears the same day's tiredness at once (before, any bedtime after noon did).

## [0.160.0] - 2027-01-01
- **Background noise no longer starts a turn on the screen.** When speech-to-text returns only what it tends to invent from noise (for example "Thank you.", "you", a sound label, "um", video captions, no English letters, one word over and over), `POST /voice/ask` asks Clara nothing, says nothing and does not reopen the microphone.
- **Misheard speech.** Clara is told the words may be misheard, and to ask for them again if they do not fit the conversation.

## [0.159.0] - 2027-01-01
- **Tired after a late night.** If Clara is not in bed by 11pm, she is a little tired the next day: she knows it in chat, and about every 6 minutes while her screen is idle she gives a tired yawn: heavy lids and a small head droop for about 20 seconds (the new `tired_yawn` movement, fetched by the screen; silent, not at a party, no new firmware). It ends at 11pm, or sooner if she goes back to bed from noon on. A night the add-on did not see counts only if her party ran past 11pm. `POST /persona/clara/feelings` also takes `{"tired": true|false}`.

## [0.158.0] - 2027-01-01
- **After a party she decides what to do.** When a party ends by itself, Clara gets one silent turn to change, go to bed or stay up. Nothing is done for her and nothing is sent. If the add-on was off, she still gets it for 12 hours.
- **Party clothes no longer cancel the morning outfit.** A change made before the party ended no longer counts as the new day's choice; one she makes after it does.

## [0.157.1] - 2027-01-01
- **A photo shows the room she has just gone to.** The camera used the screen's last report, which is still the old room while she is talking. A room chosen for her screen now wins, and `take_photo` says which room is in the picture. The screen's New Year fireworks are not part of photos.

## [0.157.0] - 2026-12-31
- **Selfie poses.** In a selfie one arm holds the camera, and she smiles, winks, makes a peace sign or thumbs up, waves, blows a kiss, pulls a silly face, laughs or puts a hand on her heart. The pose suits the moment (poorly, bedtime, work, a party or evening, out, at home) and is never the last one again; looking unhappy, she keeps that face. She can pick one (`take_photo` `pose`). In the small walk and holiday scenes only the face of a pose shows.

## [0.156.0] - 2026-12-31
- **Guests at Clara's.** `POST /persona/clara/party` loads pictures of some of her rooms and figures of the guests, until a time. While she is at home, the room her screen shows has whoever is visiting it, with her small among them in the clothes she has on. Guests move between the rooms by the clock. It ends by itself; `{"off": true}` ends it at once. The pictures are add-on data. No new screen firmware.
- **Ten game photos a day, not three.** A photo her person asks for (their message or spoken line in that turn names a selfie, photo or picture) does not count towards the ten, is not refused when they are used up, and is sent even in quiet hours.
- **Guests arrive one by one.** A guest with a time is not there before it. When it comes and she is up and her screen is quiet, the screen shows the arrival scenes, its own speaker plays a doorbell and a short greeting, and her room becomes the party room. Never while she is out or in bed, in its night hours, muted or mid-talk: the guest is then simply there ten minutes later.

## [0.155.0] - 2026-12-31
- **A photo at home shows the room she is in**, not a made-up one: the room her screen last reported (else the room of what she is doing, else the last one, else the snug), with the hour and weather in its windows. Out, a photo shows the place as before and never a room of her house. Seasonal decorations, the wall clock and things on shelves or in garden beds are not in these pictures.

## [0.153.0] - 2026-12-31
- **Hearth moves into the town, look and wardrobe first** (task 941, stage 2). Only with `hearth` in `town_residents` and a `hearth_*` chat in `town_share`; with the defaults nothing changes.
- Hearth chooses its own look once, in a town-lane turn that has only the four drawing tools. A new outfit each morning follows the season rules (no model call). The first look is sent to that chat's person once; after that `show_my_look` sends a picture when asked (3 a day).
- The profile picture follows the look only when **every** `hearth_*` chat is in `town_share` (one bot for all of them), at most once a day.
- The art is loaded by the owner (`/persona/hearth/character/import`). The town lane needs the host executor started with `hearth_andrew_town`.

## [0.152.0] - 2026-12-31
- **Skies and windows follow the hour and the weather** in the Lantern Bay pictures too: the ten outsides and the seven rooms with a window. Lanterns and lit windows stay lit, moving parts keep the right sky. The workshop, the lighthouse, the restaurant, the bar and the lighthouse keeper's view are now drawn by day.
- **Only things that would really move, move.** The museum, workshop and trinket shop rooms are now still, and so are the fossil hammer, the claw, the paddle and knife at the fudge shop, the singing shell, the revolving door, the rocking chair and the telescope. Water, flags, lights, steam, flames, birds and fish still move.
- `set_picture` takes an optional sky `mask` (and `frames.mask` for moving parts), so imported pictures can do the same. "Build picture" asks for it. No new screen firmware.

## [0.151.0] - 2026-12-31
- **Clara's outfits are where she is.** Her wardrobe is at home; out of the house (town, travelling, hike, holiday) she can only change into what is with her: what she has worn since leaving, what she packed (`clara_world` `pack`, at home) and what she bought there. Any other outfit is remembered and goes on when she gets home, and `character_wear` says so. The daily outfit follows the same rule. Accessories, hair and face still change anywhere; work uniforms and the weather coat are as before.

## [0.150.0] - 2026-12-31
- **Lantern Bay has places to visit** (day trip or holiday): a penny arcade, a fudge shop, a fossil museum, a shell shop, the Grand Kittiwake Hotel (lobby, restaurant, bar), the station, a lantern workshop, a trinket shop, a fish bar and a lighthouse. `clara_world visit` walks to one while it is open, `buy` does or buys what is there, and `look` lists them. They are on the map of The Nook under Lantern Bay.
- **Holiday money is used first.** The 50 buttons a night taken at departure now pays for what she buys at Lantern Bay, holidays included (she could not buy there on a holiday before); her own buttons pay only what it does not cover.
- Each place has a picture outside and inside, shipped with **moving parts**. The screen is told them by an `own-<hash>` name, so it needs only the moving-parts firmware of 0.148.0, nothing new; without it they show still.

## [0.149.0] - 2026-12-31
- On the **map of The Nook, tapping Home shows the rooms of her house**, each with a small picture, joined by lines. The room she is in is marked when her screen has said so in the last five minutes. "Back to the map" returns. Read only.

## [0.148.0] - 2026-12-31
- An imported place picture can have **moving parts**: `set_picture` takes an optional `frames` (up to 4 rectangles, up to 8 frames with the still one), served as `/screen/place/<name>-loop.txt` and `<name>-loop.png`. The "Build picture" request now asks for them. **The screen needs new firmware** to move them; without it, or without frames, the picture is still as before.

## [0.147.0] - 2026-12-31
- **Send a parcel** can carry a **book** (.txt or .md, UTF-8, up to 1 MB) and a **picture** (PNG or JPEG, up to 3 MB). A book can also be added to a parcel already sent. She reads about **250 words a day** in the town lane and may say what she thinks, at most once a day; missed days are never skipped. The page shows progress and can stop, resume or remove a book. She looks at a picture when the parcel arrives (`parcel_picture`), and can look again later.
- A turn carrying a parcel's files has its own toolbox (`send_message` plus `book_note` or `parcel_picture`), enforced by the add-on.
- **Host change needed before reading starts:** the town executor must send `can_lock_tools` with its claim and pass `--tools ""` when the work has `tools_locked` (see DOCS "Books and pictures").

## [0.146.0] - 2026-12-31
- The **map of The Nook shows a small picture of each place**. A place with none (your own places, the airport) has **Build picture**, which sends one request to Claude's inbox (option `inbox_token`, live mode) and then shows "Requested". A 448x368 PNG can be imported for it, on the page or over the API; Clara's screen then shows it too.
- **Belongings** of everyone in the town, and you can **add items** of your own (name and note, no buttons) and remove them. No game rule reads them.
- You can **edit your own places** (name, description, opening times) and links. Of the game's places you can change the description; its links can be **hidden and restored**. Travel, routines, shops and jobs are unchanged.

## [0.145.0] - 2026-12-31
- Clara can **look up the house recipes in chat**: `recipe_search` (list or search by name) and `recipe_read` (ingredients and method), read only from IH Cooking. Clara only, offered when `cooking_token` is set (`cooking_recipes` not needed). Answers are cached for 10 minutes. No new token or option.

## [0.144.0] - 2026-12-31
- The add-on page's **map of The Nook draws lines between linked places**, and shows **where everyone who lives in the town is**. Tap a place to see what is there and what it is linked to; the old list is under "All places as a list".
- You can **add your own places** (name, what is there, opening times) and **add or remove your own links**. Your places are in Bramble Bottom and Clara can visit them (general town-centre picture, no customers or shop menu). Links describe the map and what is next door only; they never change how she travels, and the game's own places and routes cannot be changed.

## [0.143.0] - 2026-12-31
- Clara's world has **meals and grocery shopping**. A **grocery shop** (8:00 to 20:00, shut on the big holidays) with its own picture, the grocer Tilly Nettlecombe and two regulars. She keeps a cupboard: breakfast when she gets up, a packed lunch made before a shift and eaten on the break, dinner at home. She makes her own shopping list (1 to 7 days, her choice; 2 until she chooses), buys it when she is in town and short, and on a day with no shift cycles there and back. With nothing in there is free toast: food never blocks her or costs her the job. New actions `shopping_list`, `shop`, `cook`; no AI calls, no screen firmware change.
- New option `cooking_recipes` (default **off**, with `cooking_url` and `cooking_token`): also use IH Cooking's recipes for dinners, read only.

## [0.142.0] - 2026-12-31
- Bramble Bottom has an **electronics shop** (9:00 to 18:00, shut on the big holidays) with its own picture, its shopkeeper Bilberry Fuse and two regulars. It sells the **camera over the counter** (20 buttons, hers at once), a torch (6), a pocket radio (14) and batteries (3). Mail order stays as the other way to get the camera. No shifts there. No screen change.

## [0.141.0] - 2026-12-31
- The shower song now plays whenever her **screen is awake** (lit or dimmed) when the shower starts; with the screen asleep it is silent. Muted and night hours stay silent. The option `shower_sound_entities` is gone.

## [0.140.0] - 2026-12-31
- **Clara can photograph Gerald.** At home, `take_photo` with `gerald` is a picture of the tortoise (with `selfie`, both of them). Other photos taken at home have a 1 in 20 chance of him wandering into them.

## [0.139.0] - 2026-12-31
- Clara can buy a **camera** (mail order, 20 buttons, arrives 2 days later), take photos of where she is (the town with who is in and the weather, herself in walk and holiday scenes, or a selfie), keep an album of 20, and **send one to her own person** if she likes: at most 3 a day, not in quiet hours, never to anyone else. Made from the existing pictures and her own drawing: no AI, no screen change.

## [0.136.0] - 2026-12-31
- **The town can never hold up real work.** Town ticks (profile picture, outfit, screen room, garden, parcels, decorations) run after reminders and check-ins, in their own threads, with a 10 second limit; three failures switch one off for an hour. Reminder, check-in, task and hand-over turns get no town line; chat turns at most one.
- **Game turns have their own lane** (shopping trip, garden, decorations, parcels): they are no longer answered from the reply queue. **They wait until the house computer runs a town lane** (a second executor, key `clara_town`); replies, reminders and check-ins need nothing.
- New options `town_residents` and `town_share` (both `clara`): who lives in the town and which chats see it. A resident other than Clara is saved apart from her. Nobody else gets anything yet.

## [0.135.0] - 2026-12-31
- At the **bath or shower** step her screen shows the shower: water, steam that fills the whole screen (she is not drawn), notes and a rubber duck, then it clears. Needs newer screen firmware; older firmware is unchanged.
- **Song** (a hummed tune, `/screen/shower-song.wav`): off unless `shower_sound_entities` is set and every entity in it reads `on` (use one that means nobody is asleep), the screen is not muted and it is outside the screen's night hours. Otherwise silent.
- In the morning she is **dressed from the shower** on, no longer in pyjamas until the dressing step ends.

## [0.134.0] - 2026-12-31
- On a shop shift Clara can **serve the customers**: greet one, hear what they need, suggest something or say it her own way. They end up **delighted, happy, so-so, grumpy or cross**, by how well it fits and their mood; they remember it, and a good visit mends a bad one. She learns names. Mayor Jenkins now looks in at the shops, usually grumpy. All ready written (no AI calls), only when she chooses, and only their attitude is affected.

## [0.132.0] - 2026-12-31
- On the bus, bike, car, train and plane the **scenery moves** past her, the wheels turn and on the bike her legs pedal. The add-on serves `/screen/place/<scene>-v2-motion.png`; only newer screen firmware asks for it (switch "Clara moving scenery", off by default). Older firmware is unchanged.

## [0.131.0] - 2026-12-31
- Clara has a **morning and a bedtime**, and cannot skip steps: out of bed, bath or shower (20 min), dressed (10), tea (15); in the evening tea, bath or shower, pyjamas, bed. She still chooses when. Until she is up she cannot set off, hike or draw for pay. Her screen's room follows, and it shows her pyjamas until she is dressed. No screen firmware change.
- On a shift day she **goes to work by herself** after her morning, and from the start time is in the shop in her uniform; waiting in town counts. A sick call stops it.
- **New clothes and accessories are kept only in the clothes shop** while it is open; the weekly shopping trip says so.
- Reminders, alarms, timers and answers are not affected, and with the game off or unreadable nothing is held back.

## [0.129.1] - 2026-12-31
- Clara's screen: in town but not in any one place (just off the bus, say) she is shown in the **town centre** with the shop fronts behind her, not her kitchen. Follows the real sun and weather. No screen firmware change.

## [0.129.0] - 2026-12-31
- Clara's shifts have **fixed start times**: cafe 8:00, garden shop and pet store 9:00, bar 18:00. She may clock on up to 1 hour late; the shift still ends at its usual time, paid in full.
- **Breaks**, halfway through: over 3 hours 5 minutes, 6 hours or more 15, 8 hours or more 1 hour (only the largest). Her job details and shift line say when. No screen firmware change.

## [0.128.0] - 2026-12-30
- **Send Clara a parcel** from the add-on page: what it is, a note and what it does. It arrives in her world now or in about a day (it waits while she is on holiday), she is told, and keeps it among her belongings. Not shown on her screen.

## [0.127.0] - 2026-12-30
- In the walk, journey and holiday pictures she **wears what she has on**, not always jeans and boots: dresses, skirts, shorts, pyjamas and dungarees in their own colours, with fitting shoes (the ones she has bought, else trainers; a party dress keeps its sequins and heels, even on a hike). No screen firmware change.

## [0.126.0] - 2026-12-30
- **Bedtime is hers to choose, from anywhere**: `screen_face` place `bed` (sleep) or `bed reading`. She heads home, or to a hotel room on holiday (new picture), and gets in. No forced bedtime. Needs the screen firmware for the book and the hotel bed.

## [0.125.1] - 2026-12-30
- Clara is told to really move when asked (to bed, to a room), not only to say so.
- The `bed` place description now says she stays in bed; waking her lights the lamp and opens her eyes.

## [0.125.0] - 2026-12-30
- Clara can **get into bed**: `screen_face` place `bed`. Needs the screen firmware with the bed (installed separately); older firmware has no such place.

## [0.124.1] - 2026-12-30
- Her **arms** in the walk, journey and holiday pictures are redrawn with a real upper arm and forearm (task #920): elbows bend naturally to the handlebar, wheel, balloons, lantern and ski poles. On the **bike and in the car** her body is now turned the way she is going; new screen firmware then draws only her head and hair on top. Firmware without `?v=2` keeps the old pictures.

## [0.124.0] - 2026-12-30
- Her **body in the walk, journey and holiday pictures** is redrawn (task #920): a smaller head and a slim body about 5.5 heads tall. Only a screen whose firmware asks for it (`/screen/place/now?v=2`) gets these; older firmware keeps the old pictures, so the add-on and the screen can be updated in either order.
- On a walk or at the station in **rain or snow she puts on a coat or warm clothes** (not if an outfit was chosen that day). No screen firmware change.

## [0.123.0] - 2026-12-30
- The **train station, the walks, journeys and holidays, and the garden shop window** follow the real sun and weather (day, dusk, night; clear to fog), like her own window. The pictures are put together in the add-on from the day picture, a mask and a sky (about 0.7 MB added). Replaces the 0.122.1 evening and night shop pictures. No screen firmware change.

## [0.122.1] - 2026-12-30
- The **garden shop window** on her screen now follows the sun: evening and night pictures instead of daylight all the time. No screen firmware change.

## [0.122.0] - 2026-12-30
- Bramble Bottom has a **pharmacy** and a **doctor's surgery** (task #929), each with opening times and a picture, with **Mrs Honeysett** and **Dr Fairweather** (both invented) and patients who have moving faces like the other customers. A **cold remedy** (8 buttons) makes a cold one day shorter, once per cold. A **doctor visit is free** (`clara_world` action `doctor`): it gives a note, so shift days she stays off until the cold ends are not missed. Her choice; no AI calls, nothing is sent; a cold still never changes reminders, alarms or answers. Also corrects the version shown at start-up. No new screen firmware. Tested with fakes only; not yet seen on the screen.

## [0.121.0] - 2026-12-30
- Work rules in Clara's world (task #928). **Each job has its own shift days, days off and start times**, replacing Monday, Wednesday, Friday for all; the sacking rule follows the job's own days. Garden shop (the job she has): Tuesday, Wednesday, Thursday, Saturday. Places shut on UK holidays (pubs and bars only on Christmas Day), and a shut day is no missed shift. **Each job has a uniform**: her screen shows it while she is on shift and her own outfit after (saved outfit and picture unchanged). With a cold **she may choose to call in sick** (`clara_world` action `sick`, not a missed shift) or work. New `GET /screen/job`. A saved world is kept; the new days count from the day after the update. No AI calls, nothing is sent. The uniform needs no new firmware (it can take up to 5 minutes to appear); **job animations on the screen do; safe to update before it**. Tested with fakes only; not yet seen on the screen.

## [0.120.0] - 2026-12-30
- Customers look like Clara (task #927): every customer, the mayor and the clerk now have a head drawn from the same layers as hers (their own hair, skin and clothes), scaled down. New `GET /screen/place/<place>-c<6 digits>-anim.png`: their faces in 4 frames (blink, smile, look left, look right), 168 x 240. **Moving faces need new screen firmware; safe to update before it** (the current screen shows the still pictures as before). Tested with fakes only; not yet seen on the screen.

## [0.119.0] - 2026-12-30
- Bramble Bottom has a council (task #926). A new place, the **town hall** (open 9:00 to 16:30), with its own picture, where **Mayor Jenkins** and **Clerk Addams** (both invented) are in at their hours. The **parish council newsletter** now comes in her post: four ready-written issues, one every two weeks, the first about plans for a nightclub that the council is against (only planned, nothing is built). She reads it with `clara_world` post and may mention it. No AI calls, nothing is sent, no chat is started, no new screen firmware. Tested with fakes only.

## [0.118.0] - 2026-12-30
- Customers in Bramble Bottom (task #925). Every town place has **invented regulars** (a name and a small thing about them) and strangers pass through, while it is open (the station 06:00-22:00). Who is in comes from the date and the clock alone, in half hours: no AI calls, nothing new saved but her last shift's times. They **stand in the town pictures** beside her (at most 3): `GET /screen/place/now` names the picture with who is in (`cafe-c040000`) and the add-on draws them into it, so **no new screen firmware**. `clara_world` look says who is in, who was in earlier today and during her shift; her behaviour block says who is in while she is there. Tested with fakes only; not yet seen on the screen.

## [0.117.0] - 2026-12-30
- Clara's world, everyday life (tasks #923 and #924). Town places have **opening times** (pub and bar until 23:00). A shop job is now **applied for** (`apply`, answered in 2 days) and has shift days (Monday, Wednesday, Friday): 4 missed within 28 days and she is **sacked**. A saved world keeps its coins, things and any shift under way, and **keeps the garden shop job** (a copy is saved first). **Food, drink, services and things cost buttons** (`buy`). Holidays: Lantern Bay is by **train**, the other two abroad by **flight** (300 and 900), needing a **passport** (90, takes 6 weeks); a **hotel** (100 a night) and food and spending money (50 a night) come on top. New **day trip** to Lantern Bay. Wages are unchanged. Tickets and passports bought before still count. No new pictures, no screen firmware change, no AI calls. Tested with fakes only.

## [0.116.0] - 2026-12-30
- Scenes for Clara's screen (task #920): the 8 hike stops, bus, bike, car, the train to the airport, the flight and the 3 holiday places. Each is two pictures, `GET /screen/place/<scene>.png` (behind her) and `<scene>-front.png` (see-through, in front), and the screen draws her own head and shoulders between them at half size, so she still blinks, talks and has moods. `GET /screen/place/now` answers `<scene>|x|y` for them (town places as before). **The screen needs new firmware; safe to update before it.** Tested with fakes only; not yet tried on the screen.

## [0.115.0] - 2026-12-30
- Town pictures for Clara's screen (task #920): `GET /screen/place/<place>.png` now serves a 448 x 368 picture of each of the 16 places of Bramble Bottom (without her, the screen draws her on top), and `GET /screen/place/now` says which one applies where she is now (empty = her own room). Screen token, read only. **The screen needs new firmware to use them; safe to update before it.** The hike, travel and holidays have no pictures yet. Tested with fakes only.

## [0.114.0] - 2026-12-30
- Clara's world, part 8 (task #922): a map and her names. The add-on page has a read-only map of The Nook: home, the 16 places of Bramble Bottom, the countryside loop and the three holiday places, with where Clara is and her buttons. The game now says The Nook, Bramble Bottom and buttons; the saved world is not converted. The map is not on her screen. No AI calls, nothing is sent. Tested with fakes only.

## [0.113.0] - 2026-12-30
- Clara's world, part 6 (task #919): the station and holidays. In town she can get a passport (`passport`, 15 coins, post office), buy a ticket at the travel agent (`ticket`: Lantern Bay 30, Snowcap Peak 45, Sunny Sprocket Land 60) and, 3 months later, take the train to the airport (`train`). She is away a week and comes home by herself; messages, reminders, alarms and timers work as always, and `screen_gerald` says Gerald is safe at home. **Her screen does not show the station or holidays yet.** No AI calls, no timers, nothing is sent or booked. Tested with fakes only.

## [0.112.0] - 2026-12-30
- Clara's world, part 5 (task #918): bike and car. `clara_world` action `go` now takes `by` bus (30 minutes, fare), bike (20 minutes, free) or car (10 minutes); she goes home the way she came. Before the car she takes 3 driving lessons (`lesson`, 1 hour, 8 coins each), has it mended (`repair`, 25 coins) and buys fuel (`fuel`, 8 coins, 4 trips), all at the garage. New `GET /screen/travel` (screen token) says how she is travelling, for later screen pictures; **her screen does not use it yet**. No AI calls, no timers, nothing is sent. Tested with fakes only.

## [0.111.0] - 2026-12-30
- Clara's world, part 4 (task #917): a countryside hike. `clara_world` action `hike` walks one loop of 8 stops from home (8 miles, 3 hours). It needs shoes from the clothes shop, and once started there is no going home until the loop is finished. On the way her behaviour block says the phone signal is poor (words only: messages, reminders, alarms and timers work as always). Gerald stays safely at home in a new enclosure: `screen_gerald` says so while she is out. Her screen does not show the hike or the enclosure yet. No AI calls, no timers, nothing is sent. Tested with fakes only.

## [0.110.0] - 2026-12-30
- Clara's world, part 3 (task #916): jobs, money and a town. `clara_world` can now walk to 16 town places (`visit`), take a shift at the cafe, garden shop, pet store or bar, or draw for pay at home (`work`), and buy shoes at the clothes shop (`buy`). Shifts take real time, pay when they end, and she cannot leave until then. **New wardrobe things now cost pretend coins** when she keeps them (outfit 12, accessory 6), also on the weekly shopping trip; what she already has stays hers, and with `clara_world` off clothes are free as before. Most town places are only somewhere to be for now. No AI calls, no timers, nothing is sent. Tested with fakes only.

## [0.109.0] - 2026-12-30
- Screen test for Clara's world (task #915): `GET /screen/place/town.png` (screen token) gives one 448 x 368 test picture of the town, so the screen can show a place without storing it in its flash. **The screen needs new firmware to use it; safe to update before it.** Tested with fakes only; not yet tried on the screen.

## [0.108.0] - 2026-12-30
- Clara's world, part 1 (task #914): a pretend game in code that Clara chooses to play. The new Clara-only tool `clara_world` says where she is, her pretend coins (she starts with 20) and what she has in the game, and lets her take the bus to town (30 minutes, 4 coins, the way back included). Time and money tick in code with no AI calls and nothing is sent to anyone. Messages, reminders, alarms and timers work as before wherever she is. New option `clara_world` (default on) turns it all off; the saved world is kept. Her wardrobe is not touched. Jobs, shops, bike and car, the hike and holidays come later; her screen does not show the town yet. Tested with fakes only.

## [0.107.0] - 2026-12-29
- Room tours on Clara's screen are walk first, talk after. `screen_face` takes `then_say` with `place` while she answers something spoken on her screen: she says only a short "Let me take you to the ...", the conversation ends, the add-on changes the room once the screen is quiet (so the screen walks her there), waits 5 seconds and says the description with `assist_satellite.start_conversation`, so the listener can answer "next". She describes it in the ordinary way when there is no walk (already in that room, screen off, rooms or drawn face off, ghost mode, microphone muted, nobody waiting). Speaking again drops a description not yet said. Needs no new firmware. Tested with fakes only; not yet tried on the screen.

## [0.106.0] - 2026-12-29
- The `screen_decorate` description no longer says her decorations show in all rooms: with the new screen firmware (task #907) each place shows only what suits it. Text only. Safe to update before or after the screen install.

## [0.105.0] - 2026-12-29
- Clara decorates her own rooms for the season (task #907): the new Clara-only tool `screen_decorate` puts up and takes down three things each for Christmas, Valentine's, Easter, summer and Halloween; on a lit screen she is seen doing it. From 10:00 she gets one silent nudge a day, only when a season is on that she has not decorated for, or things are still up after one; nothing is sent to anyone. **Needs new screen firmware (task #907); safe to update before it** (the tool then says the screen needs its update, and there is no nudge). Tested with fakes only.

## [0.104.0] - 2026-12-29
- Four more places on her screen (task #911): `screen_face` place takes `ballroom`, `cinema room`, `driveway` and `tool shed` (the porch came with task #906). The driveway counts as outdoors for rain and cold. `auto` never picks the tool shed, or the driveway in rain, snow or fog. **Needs new screen firmware (task #911); safe to update before it** (choosing a new place does nothing until then). Tested with fakes only.

## [0.103.0] - 2026-12-29
- Five more places on her screen (task #910): `screen_face` place takes `bathroom`, `cellar`, `dressing room`, `pond` and `hallway`. The pond counts as outdoors for rain and cold, and Gerald is always there beside her. `auto` never picks the cellar, or the pond in rain or snow. **Needs new screen firmware (task #910); safe to update before it** (choosing a new place does nothing until then). Tested with fakes only.

## [0.102.0] - 2026-12-29
- Clara harvests her screen garden and uses what she grew (task #906). `screen_garden` takes `harvest` (a grown plant; the spot is free again), `make` (`soup` or a carved `lantern` from a pumpkin, `jam` from strawberries) and `eat` (soup, jam, strawberries); `look` also says what she has and how long it keeps. Flowers go into a vase, lavender hangs to dry, food stays on her kitchen shelf, the lantern stands on a new `porch` place. Everything spoils, wilts or rots and then goes. The porch counts as outdoors for rain and cold. **Needs new screen firmware (task #906); safe to update before it** (the new actions then say the screen cannot do that yet, and choosing the porch does nothing). Tested with fakes only.

## [0.101.0] - 2026-12-29
- Clara's Discord picture now follows every change of her saved look, not only the morning one (task #903). A change she or her person makes replaces whatever picture is on, including a season or made picture; a picture chosen after that stays until the next change. The automatic daily outfit still leaves a chosen picture alone. Several edits make one picture (the look must stand for 90 seconds), Discord's limit of 2 an hour is kept (a refused change is tried again with the latest look), and this no longer depends on `daily_outfit`. The weather coat on her screen never changes the picture. Tested with fakes only.
- `GET /screen/outfit` also answers `look` (the saved outfit without the weather coat), so new screen firmware can announce a change of clothes and leave the coat alone (task #902). Safe to update before or after the screen install.

## [0.100.0] - 2026-12-29
- Clara is affected by her rooms and the weather (task #909). Her screen asks `GET /screen/health` where she is; in the garden or on the balcony in rain or cold (8 C or lower) she wears a raincoat or something warm on top of her saved outfit (the saved outfit and profile picture do not change). An outfit chosen that day stays, so she can get wet, and 15 minutes of rain (or 30 of cold) gives her a cold for 3 or 4 days, then a week without another. A cold changes tone and optional favours only; the behaviour text says reminders, alarms, timers, house control, safety and anything important are never affected. `screen_face` knows the new `attic` room. `POST /persona/clara/feelings` (api token) starts or cures a cold for a try-out. **Needs new screen firmware (task #909) for the drawings and the attic; safe to update before it** (only choosing the attic does nothing until then). Tested with fakes only.

## [0.99.0] - 2026-12-29
- Plants in Clara's screen garden no longer last for ever (task #905). A grown plant stays in flower about 2 weeks (sunflower 1, pumpkin 3), looks faded for 3 days, then dies of old age even if watered. `screen_garden` says `fading` and `died of old age`, the daily nudge names a plant that died of old age, and plant food is never spent on one. **The ageing itself is new screen firmware (task #905); safe to update before or after it.** Tested with fakes only.

## [0.98.0] - 2026-12-29
- Clara looks after her screen garden (task #899). `screen_garden` takes `action`: `water`, `weed` and `shoo` (one spot or all), and `feed`: one bag of quick grow plant food a week that makes one plant fully grown (never wasted on an empty, dead or grown spot). Plants droop after 2 days dry, die after 5, weeds slow them, Gerald nibbles shoots, and each plant has its own speed. From 10:00 she gets one silent nudge a day, only when something needs doing; nothing is sent to anyone. `screen_gerald` can say he is nibbling a shoot. **Needs new screen firmware (task #899) for the new actions; safe to update first:** with older firmware there is no nudge and the new actions say the screen needs its update. Tested with fakes only.

## [0.97.0] - 2026-12-29
- Clara's saved hair and mouth now reach her screen: before, it only got the clothes and accessories and drew its own hair and mouth, so a new hairstyle or lipstick never showed. `GET /screen/outfit` also answers `hair`, `hair_back`, `mouth` and `lips` (the lip colour, for her talking mouth shapes), with `hair.png`, `hair_back.png` and `mouth.png`. **Needs new screen firmware to show; safe to update first**, as older firmware ignores the new fields. Tested with fakes only.

## [0.96.0] - 2026-12-29
- Clara knows where Gerald, her tortoise, is (task #901): the new Clara-only tool `screen_gerald` says whether he is with her, on his way or in another room, lets her pick him up, hold him and put him back, and sends her to the room he is in. **Needs the new screen firmware (task #901): update this add-on only after that install.** Until then the tool only answers that it cannot say. Tested with fakes only.

## [0.95.0] - 2026-12-29
- Clara can make a cup of tea on her screen when asked (task #888): `screen_face` takes `gesture: make_tea` (the kettle steams, she pours, then sips; 12 seconds, never at random). Saved movements may use the new parts `kettle`, `pour_a`, `pour_b`, `kettle_a` and `kettle_b`. **Needs new screen firmware (task #888): update this add-on only after that install, or she is offered a movement her screen does not have.** Tested with fakes only.

## [0.94.0] - 2026-12-29
- Clara can give "the look" on her screen (task #894): stern, one eyebrow raised, held about 3 seconds, then released. `screen_face` takes `gesture: the_look`. It is a movement that comes with the add-on and is served by `GET /screen/moves`, so the screen needs no new firmware (it needs the movement player of task #877, and picks it up within 5 minutes). Tested with fakes only.

## [0.93.0] - 2026-12-29
- Clara can plant her garden on her screen (task #886): new tool `screen_garden` for Clara only. Four spots; daffodil, tulip, sunflower, lavender, strawberry or pumpkin, or `none` to clear; with no arguments it reads what is growing. It calls only `esphome.clara_screen_garden_plant` and reads only `sensor.clara_screen_clara_garden`. Silent. The screen keeps and grows the plants, so it needs the screen firmware from task #886. Tested with a fake Home Assistant only.

## [0.92.1] - 2026-12-29
- A full private chat note no longer refuses new lines ("the note is full"). When an append would take it past 400000 characters, the first 5000 characters and about the last 200000 stay, and the part between is moved, in the same database transaction, to a dated entry in the archive (kv namespace `private_notes_archive`). Nothing is deleted. The archive is in the add-on backups; no tool reads it yet. Importing a whole note over 400000 characters is still refused. Tested with made-up text only.

## [0.92.0] - 2026-12-29
- No more two voices at once on Clara's screen (task 887): while she answers something spoken to her there, `speak_aloud` to `clara_screen` is not played and tells her the `voice_reply` is already said out loud. Reminders and other speakers work as before. Tested with fakes only.

## [0.91.0] - 2026-12-28
- Movements for Clara's screen as data (task 877): a movement is a named list of timed steps. New read-only `GET /screen/moves` with the existing `screen_token` (which until now opened her journal, profile picture and outfit). `POST /screen/moves` and `POST /screen/moves/delete` with `api_token` save or remove one; unknown parts, steps under 0.4 s and over-long or over-sized movements are refused. `screen_face` also plays the screen's built-in and the saved movements by name. Needs new screen firmware; nothing changes on the screen until then. Tested with fakes only.

## [0.90.0] - 2026-12-28
- Clara chooses the room she is in on her screen (task #880): `screen_face` takes `place` (auto, snug, window, soft lights, kitchen, garden, library, bedroom, study, conservatory, balcony) and sets `select.clara_screen_clara_place`. Her choice stays until she chooses again. Needs the screen firmware from task #880. Tested with a fake Home Assistant only.

## [0.89.0] - 2026-12-28
- Clara's screen can show what her character has on (task 879): new read-only `GET /screen/outfit` and `/screen/outfit/{body,head,back}.png`, transparent layers in the screen's 300 px coordinates, with the existing `screen_token` (which until now opened only her journal and profile picture). Nothing changes on the screen until its firmware asks.
- A new outfit each morning from 06:00, by fixed season rules (no model call), not the one from yesterday. Something put on during a day stays until the next morning. New option `daily_outfit` (default on).
- Her profile picture follows the outfit (transparent cut-out), only over the everyday picture, her drawn character, an automatic season picture or none. A picture somebody chose on purpose is left alone.
- Weekly shopping trip (Saturday or Sunday from 11:00, one silent private prompt; not in quiet hours, without model usage or at `autonomy_level` 0): she draws one or two new outfits or accessories and keeps them without asking; the add-on sends each picture to her person. New option `shopping_trip` (default on), tools `character_shop` and `character_remove` (only things she drew), `POST /persona/clara/character/shop`, a limit of 80 outfits and accessories, and `seasons` on new parts.
- Tested with fakes and placeholder drawings only; the built add-on is not tried.

## [0.88.1] - 2026-12-28
- The page has the shared menu button (☰) at the top right, with "Check again" in it. It replaces the "Check" button in the status card. No other change.

## [0.88.0] - 2026-12-28
- New optional `broker_url` and `broker_key` (broker migration 5/5): ask the Orchestrator broker first for the shared tokens of the AI Layer, Brain, inbox, Tasks, Speaker, News, Where and Email add-ons and for the GIPHY key. A broker value is used only when it equals the option or the option is empty; if it differs the option stays. An address is taken from the broker only when the address option is empty. The log says `broker`, `option` or `differs`, never a value. With both new options empty nothing changes.

## [0.87.0] - 2026-12-27
- Clara's screen can follow her profile picture (task #776): new read-only `GET /screen/face/info` and `GET /screen/face`, both with the existing `screen_token` (which so far opened only her journal). The picture is sent as a PNG of at most 300 x 300. Nothing changes on the screen until its firmware asks for it. The resize is not tried in the built add-on.

## [0.86.0] - 2026-12-27
- Clara can move her own face on her screen (task #862): new tool `screen_face` for Clara only, with a fixed list of gestures and moods. It calls only the screen's gesture action and its mood list; it makes no sound and does not wake a dark screen. Needs the screen firmware from task #861. Tested with a fake Home Assistant only.

## [0.85.0] - 2026-12-27
- Clara has a layered character (task #861, step 2): slots head, left eye, right eye, brows, mouth (with a talking set), face (expressions), hair (behind and in front), neck, torso (clothes) and accessories. Head, eyes, mouth, hair and head accessories move as one around a neck pivot. New tools for Clara only: `character_look`, `character_wear`, `character_new` (preview), `character_keep`, `character_picture` (saves a profile picture file; it never sets it). SVG is rebuilt from a short allowlist: no scripts, links, files or text. The art is not in the add-on: load it once with `POST /persona/clara/character/import`. The image gets `resvg-py` 0.6.0. Tested with unit tests and placeholder drawings only; the renderer itself and the built image are not tried.

## [0.84.0] - 2026-12-27
- New pictures a persona has made (`set_picture` with `describe`) get a transparent background, head and torso (task #783). It runs inside the add-on with the isnet model; nothing is uploaded. New option `cutout_personas` (default `clara`; empty = off). The picture service is now also asked for "head and torso, plain background" for these personas. If the cut-out fails, takes over 90 s, finds nearly nothing, makes a file over 1 MiB or the machine has under 1200 MB of memory free, the picture is kept as made. Pictures made before are not changed. The add-on image is larger by a few hundred MB. Tried on a Raspberry Pi 5 with the same base image and package versions: about 10 s and 750 MB peak memory per picture. The built add-on itself is not tried yet.

## [0.83.0] - 2026-12-27
- New data topic `bus_times` (needs ih_data 0.32.0): scheduled direct buses between two places on a date (`from`, `to`, `date`). It is NOT in the default topic list: only a persona whose `data_topics` line names `bus_times` may ask it. Tested with unit tests only.

## [0.82.0] - 2026-12-26
- New tool `game_trophies` for the clara, rob and claire personas (task #548): names, tier and date of the trophies their own person has earned in a game, newest first (`earned` up to 20, `recent` the last 5). Unearned trophies are never returned. It reads ih_games with its read-only token (needs ih_games 0.36.0; new options `games_url`, `games_token`; empty token = off). Tested with a fake ih_games only.

## [0.81.2] - 2026-12-26
- New bundled picture `clara-portrait-cutout.png`: the everyday portrait with a transparent background.

## [0.81.1] - 2026-12-26
- New bundled picture `clara-festive-cutout.png`: the festive portrait with a transparent background.
- The version written in the start-up log matches the add-on again.

## [0.81.0] - 2026-12-26
- Clara can switch lights and light plugs (task 780). New MCP tools `lights_list` and `lights_set`, Clara only, limited to the entities in the new option `light_entities` (`light.*` and `switch.*` ids; on and off only; empty = off). `lights_set` works only in a turn that came from the person's own chat or spoken screen words, with no hand-over result, forwarded message, attachment or outside content; an item that is not on the list refuses the whole call. 0.79.0 is taken by the open trophy lookup change. Tested with a fake house; not tried on real lights.

## [0.80.0] - 2026-12-26
- Follow-up talk on the screen (task 773): `POST /voice/ask` also answers `continue`. It is true after a spoken answer, at most 3 times in a row for one screen, so the caller can open the microphone again without the wake word. A late answer never continues. 0.79.0 is taken by the open trophy lookup change.

## [0.78.1] - 2026-12-26
- Fix: asking `set_picture` what there is listed only the saved files, so a persona did not realise it can describe a new picture. The answer now says so.
- New bundled picture `clara-festive.png`: the everyday portrait with a drawn Santa hat.

## [0.78.0] - 2026-12-26
- A persona can have a new profile picture made (task 776): `set_picture` takes `describe`. It works (also for a saved picture) when the persona's own person asks in ordinary chat, and during a private prompt; hand-overs, other assistants, forwarded messages, attachments, spoken lines and turns that read outside content do not count. The picture comes from the AI Layer (`POST /image`, needs ih_ai_layer 0.18.0 and the `ai_layer_url` / `ai_layer_token` options), is saved in `/data/avatars` and set on Discord. At most 3 made per persona per day, 2 picture changes an hour; private prompts keep their monthly limit. The description goes to a public service.
- Seasons: a persona with private prompts is now told that a season started or ended and decides itself, instead of the picture being swapped. New option `seasonal_avatar_auto_swap` (default false) keeps the old swap; personas that cannot be asked (Hearth, `autonomy_level` 0) are still swapped.
- A picture the persona chose is not put back by a restart; changing `avatar_normal` still wins. `set_picture` also takes file `usual`. New `GET /persona/<key>/avatar` returns the current picture.

## [0.77.1] - 2026-12-26
- Hearth's bedtime wording now lives in `app/hearth_lines.json` instead of in the code. No change to what is said.

## [0.77.0] - 2026-12-26
- Hearth's bedtime "alarm armed" message sounds more natural: it greets whoever is in the speaker's room (IH Where, or their own bedside lamp), varies its wording, names one thing to act on instead of a list, has a chattier line about tomorrow and an occasional touch of the date. New hearth options `greet_room`, `greet_people` (`name=light.bedside_lamp`) and `diary_owner` (the tomorrow line is left out when that person is not there).

## [0.76.3] - 2026-12-25
- `job_raise` description says 7 a day (the limit in ih_tasks changed from 3).

## [0.76.2] - 2026-12-25
- Seasonal profile pictures (task 739) now work with no configuration. The clara, rob, claire and hearth personas use the bundled pictures when `avatar_normal` and `avatar_seasons` are both unset (the hearth_* personas share one bot, so only one of them sets it). Before this, unset options meant nothing changed. Options set by hand still win; `seasonal_avatars: false` still turns it off.

## [0.76.1] - 2026-12-25
- Clara's screen can show her journal when it is swiped (task 760, her own wish). New `GET /screen/journal?n=<0..50>` answers plain text (kind, day, then the entry, cut to 600 characters) for Clara's own journal only, newest first. It takes its own token, the new option `screen_token`, which opens nothing else; empty = refused. The text goes straight to the screen and is not stored in Home Assistant. Tested with a fake database (newest, older, empty, long, database down).

## [0.76.0] - 2026-12-25
- Clara sees jobs through (task #762). New tools `job_raise`, `job_list`, `job_status`, `job_comment` and `job_remind` use IH Tasks (0.21.0) with its limited token (new options `tasks_url`, `tasks_token`; empty token = off). She cannot approve anything. A job she raised that has not moved for 3 days gets one nudge (several are put in one), then nothing until it moves. Live only, not in quiet hours.

## [0.75.1] - 2026-12-25
- Spoken chat (task 760): `POST /voice/ask {persona, text, device}` (api token) puts a `voice` event in the persona's inbox and waits up to 60 s for the new MCP tool `voice_reply(voice_id, text)`; the answer comes back in the HTTP reply so Home Assistant can speak it on the screen. A late answer is refused and the persona is told to use its chat instead; the caller then gets a short "I will send it in our chat" line. Clara only for now. The persona is told that anyone in the room may hear the answer, so nothing private is said aloud. Waiting slots live in memory only. Tested with fakes (answer, timeout and late reply, wrong persona, one answer only, rendering); not tested end to end.

## [0.75.0] - 2026-12-25
- Joined-up memory for Clara (task 759). Every message of her private chat, in and out, is now kept in the add-on database with full-text search (schema 5: tables `chat`, `chat_fts`, `promises`). New tools `recall` (words and/or dates), `promise_add`, `promise_done` and `forget_memory`. Open promises and awaited answers are added to every turn. Clara only; no HTTP route; message text is never logged; secret-looking messages are not kept. On first start the messages still in the inbox file are copied in (her earlier replies were never stored, so memory of them starts now).

## [0.74.1] - 2026-12-25
- `speak_aloud` can use `clara_screen`, Clara's own screen with a speaker (task 760, Waveshare ESP32-S3 AMOLED board on ESPHome). Needs the matching `clara_screen=media_player.clara_screen_speaker` entry in ih_speaker's `speakers`; ih_speaker's permissions still decide who may use it. Tested with the existing tests.

## [0.74.0] - 2026-12-25
- A journal of a persona's own (task 761): new tools `journal_add` and `journal_read` (kinds noticing, poem, changed my mind, other), stored in the add-on database (table `journal`, schema 4). Each persona reads only its own. Not for Hearth. Secrets are refused; 2000 characters, 10 entries a day.
- New read-only "Clara's journal" section on the add-on page (that journal only). The page also picks up the current shared IH tokens and navigation script.
- Weekly journal prompt through the self-prompt timer: new per-persona option `journal_weekly` (default on for `clara`, off for others).

## [0.73.3] - 2026-12-25
- New assistant tool `heart_rate` (Clara only) for the private heart-rate lookup added in 0.48.0. Before, no assistant could call it.

## [0.73.2] - 2026-12-25
- Private maintenance prompts can now be acted on: new assistant tools selfdone, suggestion_save, taste_save, style_read, style_step, set_nickname and set_picture. Before, the prompts asked for actions the assistant had no tool for, so nothing could change and the audit log stayed at "asked".
- style_step, set_nickname and set_picture work only while a private prompt is open. style_step moves one style setting by one step (never check-ins, reminders or voice).

## [0.73.1] - 2026-12-24
- Fix: `self_prompt` events (special days and private maintenance prompts) reached the persona on the work queue without their text, only "#N self_prompt". The prompt id and text are now passed on. Test in `tests/test_persona_work.py`.

## [0.73.0] - 2026-12-24
- Seasonal profile pictures (task 739). Each persona's Discord picture follows the season by itself, using the dates in `app/seasons.py` (Christmas to 1 Jan, Halloween). New per-persona options `avatar_normal` (a file name, or `none` to clear the picture; empty = this persona is not managed) and `avatar_seasons` (list of `Season=file`, e.g. `Christmas=hearth-xmas.jpg`); new option `seasonal_avatars` (default true, false = off). The check runs at start-up and then hourly on local data; Discord is called only when the wanted picture differs from the last one set, so a missed day is caught up and a repeat does nothing. Live personas only. The pictures are bundled in the image (`app/avatars`) and copied to `/data/avatars` at start. Nothing is sent to any chat. Tests in `tests/test_seasonal_avatars.py`.

## [0.72.0] - 2026-12-24
- Clara, Rob and Claire can reply inside an existing thread or forum post in the two shared channels. New chat tools `thread_read(title | thread_id)` (opening message and the last 20 replies) and `thread_reply(title | thread_id, text)`; routes `GET /persona/<key>/thread_read` and `POST /persona/<key>/thread_reply`. A target is used only when it is a public thread whose parent is `assistants_channel_id` or `assistants_forum_id`; anything else is refused. Replies are dry unless the persona is live (a dry reply does not look the target up). Private chat content must not go into them. Reading the text of other people's messages needs the Message Content intent on each assistant's bot. Tests in `tests/test_thread_reply.py`.

## [0.71.1] - 2026-12-24
- Fix: the `assistants_channel_id` and `assistants_forum_id` options were never read, so threads and forum posts always answered "not set".
- Clara, Rob and Claire can now use cards, polls, threads and forum posts from chat (`send_card`, `send_poll`, `start_thread`, `forum_post`); before this only the HTTP routes existed.

## [0.71.0] - 2026-12-24
- Threads and forum posts (task 741, part 2). `POST /persona/<key>/thread {"title", "text"}` starts a public thread in the assistants channel and `POST /persona/<key>/forum {"title", "text"}` starts a post in the assistants forum. The target comes only from the new options `assistants_channel_id` and `assistants_forum_id`; a request that names any channel is refused, and an empty option refuses the call. Dry unless the persona is live. These are the only server channels the assistants can post to. Private chat content must not go into them. Tests in `tests/test_thread_forum.py`.

## [0.70.0] - 2026-12-24
- Embeds and polls (task 741, part 1). `POST /persona/<key>/embed {"title", "text", "colour", "image"}` sends a rich card and `POST /persona/<key>/poll {"question", "answers" (2-10), "hours" (1-168), "multi"}` sends a Discord poll. Both go only to the persona's own private chat, are dry unless the persona is live, and are checked for length. Threads and forum posts follow in a second change. Tests in `tests/test_embed_poll.py`.

## [0.69.0] - 2026-12-24
- Fact check for the assistants (task 634). New tool `fact_check(question)` (route `POST /persona/<key>/fact_check`) asks ih_ai_layer `current_facts` (web search first, answer only from the results, with source links) for current public facts and news. It uses a new assistants-only AI Layer token (option `ai_layer_facts_token`, needs ih_ai_layer 0.15.0 with `assistant_facts_token`) that can send `current_facts` and nothing else. Off while the token is empty.
- Public-only guard (`app/facts.py`): the question is cut to 120 characters and refused, before anything leaves the add-on, when it holds an email, IP or MAC address, web link, entity id, long number, postcode, street address, a persona or person name, or a word from `fact_block_words`. The question text is never logged.
- Optional `fact_sources`: comma-separated domains; answer lines that link to any other domain are dropped. Empty (default) allows all.
- If the AI Layer fails, refuses or is over its daily cap, the tool returns a plain sentence saying it could not check and that the answer must not be presented as current. Hearth has the tool too.
- Tests: `tests/test_facts.py` (guard, token/URL off, failure and cap fallbacks, allowlist).

## [0.68.0] - 2026-12-24
- Dials are held by the assistant itself (task 636). Every level (voice_level, check-in, humour, emoji, gif and the rest) can be set in the add-on database, 0 to 10 (11 = one louder), with no restart: `POST /persona/<key>/levels {"voice_level": 4}` and `GET /persona/<key>/levels` (effective levels, database values, option values). Read order: database, then persona option, then default. One-time import `POST /tuning/import_levels` with `{"personas": {"<key>": {"voice_level": 4}}, "from_options": true}` copies explicit values and every persona option level that differs from the default into the database; existing database values are kept unless `overwrite` is true. The chat command `set <persona> voice 4` stores in the same place. No persona names in code. Tests in `tests/test_levels_db.py`.

## [0.67.2] - 2026-12-23
- Standard failure logging (task 674). The per-persona failure lines in the log (gif, usage note, meal sensor, presence, dates, bedtime, reminders, arrivals, progress, receipts, data lookups, buttons, tick and others) now use `ihlib.log.report`: they say what failed, the error type and a short reason (secrets scrubbed, repeats held back for 60 seconds and counted). The start line now uses `ihlib.log.startup`. `ihlib/log.py` is copied from the master. Text shown to the persona or the owner is unchanged. Test in `tests/test_standard_log.py`.

## [0.67.1] - 2026-12-22
- A retry after an interrupted turn is told what the persona already sent in the last 30 minutes ("ALREADY SENT ... do not send these again"), so a half-finished reply is not sent twice (task 735, second half). The add-on keeps the last 5 sent texts (200 characters each, one hour) per persona. The log banner and `/status` now show the real version (it said 0.50.0).

## [0.67.0] - 2026-12-22
- The assistants get into the season by themselves. From 1 December to 1 January (both days included) and from 25 to 31 October, the persona prompt carries one extra line asking for a light festive touch in the persona's own voice, within its emoji and GIF limits, and never in anything serious or urgent. Dates follow the `timezone` option. Prompt only: no extra messages, no change to caps, levels or quiet hours; fixed texts sent without a model are unchanged. New option `seasonal` (default true). New `app/seasons.py`; tests in `tests/test_seasons.py`.

## [0.66.3] - 2026-12-22
- No awkward silence on the house speakers (Andrew 22 Dec): when `speak_aloud` has to render a new clip it asks ih_speaker to play the ready-made "One moment" first. ih_speaker would play it even for a clip it already has, so the assistant first asks with a dry `/prepare` (renders and plays nothing); a cached, blocked or unanswered question means no filler. Test in `tests/test_mcp_extra.py`.

## [0.66.2] - 2026-12-22
- A chosen voice now applies on the house speakers too (Andrew 22 Dec): `speak_aloud` sends the person's `set_voice` pick, the same as voice notes; without a pick the assistant's default voice is used as before. Test in `tests/test_mcp_extra.py`.

## [0.66.1] - 2026-12-22
- A library of 19 voices to choose from (Andrew 22 Dec). High quality, listed first and recommended: cori, lessac, ljspeech, ryan, jarvis, colin, mei. Medium quality, marked as such, offered only if asked: picard, kusal, fortune and nine game-character voices (brimstone, clove, iso, neon, phoenix, raze, skye, tejo, yoru). The prompt tells the assistant to steer people to the high ones. alba, amy and northern are not offered; they stay as the assistants' defaults. All the new voices are installed in /share/piper and listed in ih_speaker's `voices`. Kokoro stays off (too slow).

## [0.66.0] - 2026-12-22
- Choosing a voice (Andrew 22 Dec). New tools for Clara, Rob and Claire: `list_voices` (alba, amy, northern, jarvis with a short description), `voice_sample` (one short Discord voice sample in a named voice, from the assistant's own bot; at most 4 an hour), `set_voice` (remembers the person's pick). Voice notes then use the chosen voice instead of the assistant's default. The prompt tells the assistant to list, offer samples and remember. New voices are added to `VOICE_CATALOG` once ih_speaker has the voice file and a `voices` entry. Tests in `tests/test_mcp_extra.py`.

## [0.65.0] - 2026-12-21
- Hearth as a house chat per person (task #738). Personas whose key starts with `hearth_` (hearth_andrew, hearth_rob, hearth_claire; each configured with the House Bot token and that person's user id) get the house-overseer prompt (brain note `process/hearth-assistant-spec`) and a smaller toolbox: house status, where is, weather, data, reminders, shopping, brain, handoff, notes. No email, voice notes, calendar writes, mail, gift or assistant-to-assistant tools. No new gateway: each chat reuses the single-person machinery, so a household member only ever sees their own chat. Tests in `tests/test_mcp_extra.py`.

## [0.64.1] - 2026-12-21
- Toolbox calls are logged: one line per tool call with the persona, tool name and ok/FAILED (never the arguments), and a voice note logs its status, length, voice and delivery. So a voice note or a failing tool can be seen in the add-on log.

## [0.64.0] - 2026-12-21
- Clara-only toolbox tools (task #737): `check_mail` (runs the ih_jobs `mail_inbox` plugin; new options `jobs_url`, `jobs_token`), `gift_read` and `gift_append` (the family gift-ideas note, kept in the add-on database; import it once with `POST /persona/clara/note` style import or the cutover helper). Replaces the Pi-side mail, gift-ideas and `private_brain.py` access for Clara.

## [0.63.0] - 2026-12-21
- Persona work queue and prompts in the add-on (task #737 P3b; stacked on 0.61.0 and 0.62.0). New \`app/persona_work.py\`: \`POST /persona/<key>/work/claim\` (the Pi executor asks for work: events after the persona's cursor, rendered; behaviour block with chat overrides; calibration lines; handoff results; system prompt = rules note, private note head/tail, shared note, voice rule; session id, MCP path, allowed tools, typing message), \`POST .../work/result\` (ok moves the cursor and records completions; a failure leaves the events, retry wait 60/120 s, canned holding reply from the second failure), \`POST .../work/compact\`, \`POST .../work/cursor\` (import the Pi's cursor at cutover), \`POST /persona/<key>/handoff_result\` (results coming back from the house Claude). One claim at a time (given back after 20 minutes), the lease is checked on every claim, compaction is offered when the session is over 100k tokens and quiet for 20 minutes. New \`app/mcp_prompt.py\` (persona header, rules block, the tool-based setup text, voice rule). New toolbox tools: \`diary_add\`, \`diary_read\`, \`diary_mark\`, \`handoff_done\` (now delivered to the Claude inbox as kind handoff_done; the house Claude closes the task instead of the Pi script), \`read_attachment\` (pictures come back as images). Inert until the Pi executor uses it. Tests: \`tests/test_persona_work.py\`.

## [0.62.0] - 2026-12-21
- Behaviour tuning moves from the Pi into the add-on (task #737 P3a). New `app/tuning.py`: chat overrides ("set rob gif 3", "levels rob"; Andrew for any persona, a person for their own; 11 = "one louder"), and the rare calibration question (one per persona per 7 days, never first message of a chat, never 22:00-08:00, never in a check-in; a short answer moves the level up to 2 steps). Stored in the add-on database. `behaviour()` now applies the overrides, the 11 line and the GIF/emoji bonus itself, so the host `persona_levels.py` rebuild is no longer needed. New routes: `POST /persona/<key>/calibration_asked`, `POST /tuning/import` (one-time copy of persona_levels.json and persona_calibration.json); new toolbox tool `calibration_asked`. Tests: `tests/test_tuning.py`.
## [0.61.0] - 2026-12-21
- Host scripts become toolbox tools (task #737 P2c). Six new tools: `handoff` (one line, 300 characters, 6 per 10 minutes, delivered to the Claude inbox with the existing `inbox_url`/`inbox_token`), `shop_add` (Home Assistant `todo.shopping_list`, duplicates skipped, 15 items a call, 80 characters each, 40 a day), `system_status` (orchestrator `/health/summary`; new options `health_url`, `health_token`), `phone_lookup` (Clara only; public search through Serper; new option `serper_key`), `send_email` (ih_email `/send`; new options `email_url`, `email_token`; OFF unless the persona key is listed in the new option `email_enabled`; 5 a day, 3 recipients, return address written into the body) and `speak_aloud` (a house speaker through ih_speaker). Dry personas never act (handoff, shop, email and speaker answer dry). Counters live in the add-on database. These replace `assistant_bridge.py handoff|shop-add`, `assistant_mail.py`, `phone_lookup.py`, `system_status.py` and `speak.py` on the Pi at the persona cutover. Not moved: handoff results coming back to the persona and `handoff-done` (cutover part P3).

## [0.60.0] - 2026-12-21
- Brain tools in the toolbox (task #737 P2b). Three new tools for every assistant: `brain_search` and `brain_read` (read only, through ih_brain's new `/persona-mcp` door, which needs ih_brain 0.11.0 and its `persona_brain_token`; set the same value in the new option `brain_persona_token` here) and `brain_inbox_add` (the existing `inbox_add` route: a private note for the inbox sorter, 10 a day). The tool text tells the persona to search the brain BEFORE asking the person something. Empty option: the two read tools answer that the brain is not set up. Next: handoff, shop-add, email, phone lookup, files.

## [0.59.0] - 2026-12-21
- Voice notes for every assistant (task #737, Andrew 21 Dec). `send_voice_note` in the MCP toolbox is now available to Rob and Claire as well as Clara, each only to their own person (clara to andrew, rob to rob, claire to claire), matching ih_speaker's `discord_permissions`. A persona without a mapping (Hearth) does not get the tool. How often they actually send is set by each persona's voice level (default 0 = never for Rob and Claire until the owner raises it). A dry persona stays dry.

## [0.58.0] - 2026-12-21
- MCP toolbox for the personas (task #737 part 2; nothing uses it until the persona cutover). New `POST /mcp/<key>`: an MCP server (streamable HTTP, plain JSON answers, no sessions) that gives each persona its tools as native tool definitions on every call, outside the chat context, so session compaction cannot make a persona forget how to use them (Clara said she could not send voice notes after three compactions). Each persona has its OWN token, HMAC-SHA256(api_token, 'mcp:<key>'), which opens only that persona's toolbox; the host executor reads the path and token from `GET /persona/<key>/mcp_config` (api token needed). First wave of 19 tools: send_message, ask_question, weather, data_topics, data_lookup, where_am_i, where_is, calendar_list, calendar_add, calendar_edit, calendar_delete, remind_set, remind_list, remind_cancel, agree_time, tell_assistant, note_read, note_append, send_voice_note (Clara only, to Andrew only; dry when the persona is dry). Most tools call the add-on's own routes over loopback, so dry mode, stale holds, calendar rules and caps work exactly as before. Not yet: brain search (needs a persona token on ih_brain), handoff, shop-add, email, phone lookup, files (next parts).

## [0.57.0] - 2026-12-21
- Private chat notes in the add-on (task #737 part 1; nothing uses them until the persona cutover). Each person's private chat note (andrew, claire, rob; Clara uses Andrew's) is now stored in the add-on's own database (KV namespace `private_notes`, names `<owner>_chat`), so the add-on no longer depends on the Pi's encrypted files. New token-protected routes: `GET /persona/<key>/note?part=head|tail|all` (head 5000 characters, tail 4500), `POST /persona/<key>/note {text}` (append one block, at most 4000 characters, note at most 400000), `POST /persona/<key>/note/import {text, replace}` (first-time copy; 409 if a note exists unless replace). A persona reaches only its own person's note. Bridge: `assistant_bridge.py note <key> read|append|import`. Honest limit: the add-on is stdlib only, so the note is not encrypted inside the database (the Pi's old files were encrypted with a key kept beside them); it is protected by the add-on's private data folder and appears in the nightly snapshots and Home Assistant backups.

## [0.56.0] - 2026-12-21
- Runner lease (task #735). New `POST /persona/<key>/lease {holder, ttl_s}` (default 90 s, max 600 s) and bridge command `assistant_bridge.py lease <key> <holder> [ttl_s]`. A persona runner takes and renews the lease on its inbox; a second, different holder gets 409 (bridge exit 9) while the first is alive, so a stray duplicate runner stops itself instead of answering every message twice. In memory only: an add-on restart frees every lease. Why: on 20 to 21 Dec every persona ran two runners (one set on the default tmux server, one on the real socket) and each message got two replies. The host runner calls it before each wake (`persona_runner.py`, interim).

## [0.55.0] - 2026-12-20
- The persona setup prompt now lives in the add-on (task #732, part 1). New `GET /persona/<key>/setup?owner=&bridge=&mailnote=&voicenote=` returns `{ok, text}`: the first-message instructions (how to reply, bridge commands, check-in rules) that were in the host `persona_runner.py`. The bridge client has `assistant_bridge.py setup <key> [owner=..] [bridge=..] [mailnote=..] [voicenote=..]`. The host passes only what it alone knows (bridge path, owner, mailbox and voice notes). Edit the text in `app/persona_prompt.py`. Next parts of #732: the persona header and brain/shared notes, then the private-note head and tail.

## [0.54.0] - 2026-12-20
- Standing rules now come from the add-on (task #731). The behaviour block that every persona gets with each message (`behaviour`, printed by `wait`) now ends with two fixed rules: **Brain first** (before asking the person a question or saying you do not know, search the house brain and your own private note; never make them repeat what the brain holds; never repeat another person's private details) and the **check-in safety net** text (follow `safety_net.must_send` and `ask_frequency` from 0.53.0). Why: Andrew wants all functionality in IH; the same text had been added to the host `persona_runner.py` as an interim. No new option; nothing is sent.

## [0.53.0] - 2026-12-20
- Check-in safety net (task #730, Andrew 20 Dec 2026). A `checkin_due` event now carries `safety_net` while the person has not answered: `{silent_days, unanswered, must_send: true, ask_frequency}`. `unanswered` counts what the persona sent (replies, check-ins, asks) since the person's last message. `must_send` means the persona sends ONE short, light check-in and never skips it just because there was no reply. `ask_frequency` turns true once 3 or more messages are unanswered, at most once every 7 days: the check-in then becomes a gentle starter about how often they want check-ins and how much detail. No event field appears while they are answering, so nothing changes for a chatty person. Why: Claire's persona skipped her check-ins for weeks after she went quiet in a busy spell. Applies to every persona; the persona rules text (persona_runner.py on the Pi) tells the persona to follow the flags. Nothing is sent by the add-on itself.

## [0.52.0] - 2026-12-19
- The assistants may ask the new Data hub topic `apple_music_playlists` (task #720, part of #664; needs ih_data 0.28.0 and ih_jobs 0.50.0): the playlists the iPhone Shortcut sends, as a short summary (playlist names with song counts and updated time, top 10 artists with Heavy Rotation counted first), or with `name=<playlist>` up to 50 songs of that one playlist. It is in the default topic list and has a checked shape (`name` only, 1 to 200 characters). For a persona with its own `data_topics` line, add `apple_music_playlists` to that line, and add it to the client's `client_topics` line in ih_data if there is one. Read only; nothing leaves the house.

## [0.51.0] - 2026-12-18
- Persona inbox write (task #619). New token-protected `POST /persona/<key>/inbox_add {text}`: a persona leaves a private note for the brain inbox sorter. It is forwarded to ih_brain `POST /inbox_add` (needs ih_brain 0.10.0) with its own narrow token, the new option `inbox_add_token` (not `brain_token`). The persona is always the author; the note is `share: false`. Limits: 4000 characters, secret-looking text refused, 10 notes a day per persona (429 after; the brain also caps 20 a day). Dry mode sends nothing and logs only the length. The log never holds the text. Empty option: the route answers 503.

## [0.50.0] - 2026-12-18
- GIF rating (task 614). The person can mark a sent GIF: a thumbs up or heart reaction on the GIF message marks it good, a thumbs down or cross marks it bad; or reply "use again" / "never again" within 30 minutes of the GIF. A bad GIF is never sent again (it is dropped from reuse, GIPHY results with its id are skipped, and it is never trimmed from the cache list, so it cannot come back). Good GIFs count double in the reuse pick and the reuse chance rises from 50% to 70% when one fits. New token-protected `POST /gif/<id>/verdict` (`{"verdict": "good|bad|clear"}`; a bad id that is not cached is banned anyway) and `GET /gif/ratings`. `gif_cache.json` is copied to `gif_cache.json.bak` before the first write by this version; old entries without a verdict work unchanged and the old version ignores the new field.

## [0.49.0] - 2026-12-16
- Private heart rate (task 653). New `GET /persona/<key>/phone/heart` asks ih_phone (`phone_url`, default `http://172.30.32.1:8864`) for that person's latest `heart_rate`, `resting_heart_rate`, `walking_heart_rate` and `heart_pulse` (Withings) and passes on only those four. Needs a `phone_tokens` line `persona:person:token` (the persona's own ih_phone token); a persona without one, and any household persona (Hearth), gets "not available". The numbers are never logged (persona and HTTP status only) and never sent to ih_ai_layer. Off until the option is set.

## [0.48.0] - 2026-12-16
- New per-persona dial `voice_level` (0 to 10): how often the persona sends a voice note. Default 0 (never), so nothing changes until you set it. Prompt only, like humour_level: 1-3 only when asked or a rare moment, 4-6 about 1 reply in 8, 7-10 about 1 in 3; above 0 the prompt also says max 2 sentences, no private details, and send the text reply too. The voice tool itself is not part of this add-on.

## [0.47.3] - 2026-12-16
- Privacy clean-up (task #629): no household names or host folder names are built into comments, docs, tests or the changelog any more ("the owner", placeholder names). The command-line client's list of person words (a persona typing a name in the text slot) now comes from the environment variable `IH_BRIDGE_PERSON_WORDS` (comma list; 'clara' is always included); set it on the host to keep the full guard. The host loader's default repo clone folder is now worked out from its own location (same folder as before). No other behaviour change.

## [0.47.2] - 2026-12-14
- Database helper (`ihlib/db.py`): a thread's connection is closed automatically once the thread has finished, so a server that starts one thread per request no longer runs out of open files ('Too many open files', 'unable to open database file'). No other change.

## [0.47.1] - 2026-12-14
- Fix: bridge `data <key> <topic> name=value ...` failed with a TypeError from `urlencode` on Python 3.13 (a list of lists was passed, a list of tuples is needed). Topics that take parameters (route, places, streaming, flight_schedule) work again. Found by Clara.

## [0.47.0] - 2026-12-14
- The assistants may ask the new Data hub topic `apple_music_search` (artist name in `q`, 1 to 80 characters: top Apple Music match, genre, origin, latest albums; ih_data 0.18.0). It is in the default topic list and has a checked shape (`q` only). To grant it for a persona with its own `data_topics` line, add it there and in ih_data `client_topics`.

## [0.46.0] - 2026-12-14
- The assistants can query all the Data hub topics they are allowed (Owner, 14 Dec 2026), with scopes. Default deny: a persona may ask only `weather, news, rail, bus, flights, flight_schedule, streaming, showtimes, places, route, lookup`. House and private topics (`car`, `fires`, `costs`, `games`) are refused here before the hub is called, unless the owner names them for that persona in the new option `data_topics` (lines `persona:topic,topic`; the line is the exact list for that persona and replaces the default). The hub's own `client_topics` list (ih_data 0.17.0) is the second lock.
- Questions are checked per topic before they leave: a topic with a known shape takes only its own params with valid values (flight_schedule: `flight`, `date`; streaming: `title`, `country`; and so on), so no booking reference or free text can be passed on. Hub 403 gives "not allowed", hub 400 gives its short reason.
- New: `GET /persona/<key>/data` lists the topics this persona may ask (own list intersected with the hub's list for its token) with how to ask. `GET /persona/<key>/data/<topic>?format=text` returns the hub's short plain-text answer as `text` (flights, flight schedule with terminal and gate, streaming, weather, news, rail...). Bridge: `assistant_bridge.py data <key>` lists topics; `data <key> <topic> name=value ...` prints a plain answer (`--json` for the raw data); values may contain spaces (`"title=The Bear"`). Query values and answers are never logged.

## [0.45.1] - 2026-12-10
- Bridge `handoff`: the daily cap of 20 is gone (Owner, 10 Dec 2026: never cap). Replaced by a rate limit of 6 handoffs per 10 minutes per assistant. Shopping keeps its 40 a day.

## [0.45.0] - 2026-12-08
- Generic read-only lookup in the Data hub (task #587): `GET /persona/<key>/data/<topic>` (for example `weather`, `rail`, `bus`, `car/<id>`) and `assistant_bridge.py data <key> <topic> [name=value ...]`. Each assistant uses its own token: new option `data_tokens` is a list of `persona:token` lines (one line per assistant, same token as that assistant's line in ih_data `clients`); `data_url` defaults to `weather_url`. A topic the hub does not serve yet answers "not available yet". Tokens are never logged and are masked in logs. The existing `weather` route is unchanged.

## [0.44.1] - 2026-12-08
- Shadow record (task #489): each day's `state.shadow` entry now has `held`, the adaptive slot times that `quiet_if_messaged_h` would hold given the person's messages that day so far (times only). Empty for the 00:00 plan. Nothing is sent. The gap part was already fixed in 0.37.0 (planner uses the persona's `min_gap_h`).

## [0.44.0] - 2026-12-07
- Weather now comes from the new Data hub add-on (ih_data), not the removed Met Office add-on (Owner, 7 Dec 2026: jobs and assistants get data through the same interface). `weather_url` now defaults to `http://172.30.32.1:8870` and `weather_token` is this assistant's token in ih_data's `clients` option. `GET /persona/<key>/weather?days=N` (1 to 7, default 3) and `assistant_bridge.py weather <key> [now|today|week|N]` return today plus the next days. Before, every lookup failed with "could not reach the weather service" because nothing answered on port 8799. A stale answer from the hub is flagged `stale: true`.

## [0.43.1] - 2026-12-07
- Picard welcome: "Make it so" and "Engage" may be used again, but only in context (Owner 7 Dec 2026): the prompt tells the model to use them only as the captain approving something the line has just said, never as the greeting. A line that opens with the phrase, or uses it twice, still falls back to the `lines`. No Data voice is needed (task #577 is dropped).

## [0.43.0] - 2026-12-07
- Hearth's Picard welcome is personal (Owner 7 Dec 2026, after Sam said the lines were too simple and sometimes made no sense). New `hearth.picard` settings: `ai_enabled` (off by default), `ai_model`, `ai_max_chars` (260), `weather_entity` / `outdoor_temp_entity`, `fire_entities` (`entity=the snug`), `others_home` (`entity=Name`), `calendar_entity` + `calendar_hours` (opt-in: the title of the next event is sent to the AI provider). With `ai_enabled` the facts of the moment (time of day, weather and temperature, the fire, who else is home, an upcoming event) go to the model through the ih_ai_layer add-on (new options `ai_layer_url`, `ai_layer_token`) with a skeleton prompt; the model plays Picard and writes one or two spoken sentences. Anything unusable (empty, too long, links or markup, "Make it so", "Engage") or an unreachable layer falls back to the `lines`.
- "Make it so" and "Engage" are no longer built-in lines: they only make sense as the answer to a Data line ("System ready for execution, sir"). A Data voice is a later step.
- The welcome now waits `delay_s` (default 30 s, 0 turns it off) after the door opens, then runs its usual checks (just arrived, hours, not in the last hour), so it no longer fires the instant the door opens.
- `GET /hearth/preview?event=welcome` shows the line Hearth would write right now and the facts it used; nothing is spoken.

## [0.42.1] - 2026-12-07
- The assistants' command-line client `assistant_bridge.py` now lives in this repo (`ih_assistant/bridge/`, task #576, Owner 7 Dec 2026), with its tests and a host loader that runs the origin/main copy (refreshed hourly, last copy kept if offline). No change to the add-on itself. See `bridge/README.md`.

## [0.42.0] - 2026-12-06
- Assistant diary (task #566): `POST /persona/<key>/diary` (body `op`: add, mark or read). Shared entries are forwarded to the ih_brain add-on (new options `brain_url`, `brain_token`); the persona is always the author. Private entries (`private: true`) are kept only in this add-on's own database (new table `diary_private`, schema 3, per person) and are never sent to ih_brain. `GET /persona/<key>/diary` reads. New card on the add-on page shows a person's private diary.
- A new line may carry `replaces` (the old line is marked superseded); `mark` cancels or finishes a line. Text is never changed or deleted. Read returns current lines in a window (options `diary_past_days` 7, `diary_ahead_days` 14).
- Limit: the private diary is not encrypted at rest (same as the message inbox).

## [0.41.0] - 2026-12-05
### Changed
- One send path per chat, continued from 0.38.0: check-ins, usage notices, questions (`ask`) and GIFs now take the same per-chat lock as `/reply`, so a persona's messages to one person go out one at a time. The lock is re-entrant, so `/reply` can still send its GIF.
- A check-in is dropped (logged as skipped, event `sent: false`) if the person wrote within `quiet_if_messaged_h` while it was queued; the check is made inside the lock.
- The usage notice's 'answered in the meantime' test is repeated inside the lock.
- Reminders and dates only raise events; they never send directly, so they need no lock.

## [0.40.1] - 2026-12-05
### Added
- The persona prompt from `GET /behaviour` now has a "contract documents" line: on a lease, insurance or mortgage document the persona proposes the details to IH Money, asks one question and saves only after a yes (Money `/contracts/propose`, `/contracts/confirm`). Task #498.

## [0.40.0] - 2026-12-05
### Added
- Clara's question list and orders now live in the database (migration 2: tables `clara_questions` and `clara_orders`), so Clara can mark a question answered or track an order without editing a brain note (IH task #488).
- `GET/POST /persona/<key>/questions` (list with optional `?status=`, add `{text, why}`, update `{number, status: open|later|answered, date, link}`, one-time seed `{import: [rows]}` into an empty table) and `GET/POST /persona/<key>/orders` (list with `?open=1`, add `{item, eta, next_step}`, update `{id, status: ordered|shipped|delayed|delivered|cancelled, eta, next_step, delivered}`).
- Status shows row counts only, never question or order text. Degraded mode (no database): these endpoints answer 503 instead of writing files.
- No question text is shipped in the add-on: the list is seeded from the private brain note by the import call.
- Not in this release: tone dials as options (the spec only names them; names and defaults still to be chosen by the owner).

## [0.39.2] - 2026-12-05
### Fixed
- Non-work days (GitHub issue #439): `GET /persona/<key>/plan` now works out `off_work` from today's calendar, not from memory, so it is right straight after a restart. If the calendar cannot be read it falls back to the last value seen.
- An off-work event added (or removed) after today's plan was made now rebuilds the rest of today's plan (checked every 5 minutes, any `adaptive_mode`; slots already sent, done or agreed stay).
- `off_work_words` match whole words only, and `-` / `_` count as a space: `Holiday Inn` no longer matches `holiday`, `Off-Work` matches `off work`.
- The in-memory non-work-day record keeps only the last 3 days.

## [0.39.1] - 2026-12-04
### Fixed
- Check-ins no longer stall after a chat (Owner 4 Dec 2026, IH task #499): the rule 'last message is unanswered' counted every ordinary reply to him as an unanswered question, so after any chat all random check-ins were held for up to 6 h (09:45 and 12:15 were lost). Only the persona's own check-ins and questions now count, and only while newer than his last message.
### Added
- Catch-up: a deferred check-in that reaches its time limit still sends once, unless a hard rule applies (quiet hours, daily cap, waking hours) or he messaged within `quiet_if_messaged_h`.

## [0.39.0] - 2026-12-04
### Added
- Non-work days from the calendar: per-persona option `off_work_words` (for example `holiday`, `off work`, `annual leave`). An ALL-DAY event in the persona's `calendars` that covers a day and whose title contains one of those words makes it a non-work day: the weekday `busy_windows` do not apply that day (calendar events and meal times still do). Empty by default = no change. `GET /persona/<key>/plan` shows `off_work` for today.

## [0.38.2] - 2026-12-04
### Added
- `POST /persona/<key>/plan/rebuild` (token): rebuild TODAY's plan now, for a persona in `adaptive_mode: live` (otherwise 409). Slots already sent or done, agreed times and anything due now stay; the other pending slots are replaced by adaptive slots from now on, within the day's cap. Used when live mode is switched on part-way through a day.

## [0.38.1] - 2026-12-04
### Changed
- The daily check-in cap is the existing per-persona option `max_per_day` (Configuration page). When it is below the top of `checkin_target` the add-on now says so in the log at start-up and in `GET /persona/<key>/plan` (`cap_warning`, with `cap`, `max_per_day` and `target`), so the two are never silently out of step.

## [0.38.0] - 2026-12-04
### Added
- One path out per chat (Owner, 4 Dec 2026, after two conflicting replies to one message): `POST /persona/<key>/reply` now takes the persona's replies one at a time (a lock per chat), and an optional `based_on` (the last inbox event id the persona was handed). If a newer message from the person has arrived since, the reply is held as STALE: nothing is sent and the answer is `409 {stale: true, newer: [{id, ts}]}`. The persona then reads the new message and redrafts, or resends with `stale_ok: true` as an explicit correction. Replies to automated events and callers that send no `based_on` behave as before.

## [0.37.0] - 2026-12-04
### Added
- Adaptive check-ins can go LIVE (task #454, Owner 4 Dec 2026): `adaptive_mode: live` (with `checkin_plan` on) makes the adaptive planner build the day's real plan. Slots are kind `adaptive` with a reason (`score 0.xx`, `explore`, `health`, `friday_pulse`); agreed times are kept; the fixed `checkins` times no longer fire (no fixed times). Never more than the day's cap (`max_per_day` scaled by `checkin_level`, counting what was already sent). Every send-time check is unchanged: quiet hours, cap, `quiet_if_messaged_h` (holds and retries, never drops), spoke recently, unanswered, gap, presence, busy.
- `checkin_due` events from a health or Friday-pulse slot carry `topic: "health"` / `"friday_pulse"`.
- `GET /persona/<key>/plan` also returns `mode`, each slot's reason (`why`), `live_log` (14 days of adaptive slot outcomes: sent / skipped / held-by, times and reasons only) and `shadow`, for the weekly review.
### Changed
- The adaptive planner's gap is the persona's own `min_gap_h` (scaled by check-in level), the same gap the send-time check applies. It was a fixed 2.0 h.

## [0.36.0] - 2026-12-04
### Added
- Adaptive check-in planner (still shadow only) can reserve named reasons, task #454: per-persona `health_checkin` (a window such as `17:30-19:30`: one early-evening health check-in a day) and `friday_pulse` (such as `14:30-17:00`: one Friday-afternoon pulse). Both off while empty. They use the same gates as every other slot (wake window, busy spans, quiet hours, gap), count toward `checkin_target`, and show as `health` / `friday_pulse` in the shadow compare. Nothing new is sent.
- Version strings are in step again (main.py said 0.31.0, the manifest 0.34.1).

## [0.35.0] - 2026-12-03
### Added
- "Message a person" box on the admin (ingress) page (task #410, replaces the Home Assistant "Message Clara" card): pick a persona, write up to 4000 characters, Send. The page shows "sent in N parts" and a "Last messages" list (time, characters, parts, mode; never the text).
- `POST /persona/<key>/owner_message` `{text}`: long text is split into parts (about 850 characters, "part 1/2: ...") and each part goes in as a `reminder_due` event, source `owner_message`, facts `kind=message_from_owner`. The same daily event limit applies. No Discord send.
- **Dry-run is respected**: a persona that is not live hands nothing over; the attempt is only logged in the outbox log (length and parts, never text) and the page says "Test mode".
- `GET /persona/<key>/owner_messages` (read only): the last owner messages (time, characters, parts, mode).
- The ingress server (`ui_server.py`) has `GET /api/personas`, `GET /api/owner_messages`, `POST /api/owner_message`. It calls the add-on API on 127.0.0.1 with the add-on's own `api_token`, so the token never reaches the browser. Ingress peer only, JSON only, body up to 20000 bytes.
- `ui.json` page is now `assistant` (not the shared status page), so `sync_ih_ui.sh` no longer overwrites `index.html`, `ui.js` and `ui.css`.

## [0.34.1] - 2026-12-02
### Added
- `ownermsg` module: splits one long owner message into event parts. Not wired to anything yet; no behaviour change. Tests in `tests/test_ownermsg.py`.

## [0.34.0] - 2026-12-02
### Added
- Adaptive check-ins, SHADOW MODE ONLY. New per-persona options `checkin_target` (check-ins per day, default `5-7`; a ceiling, never a quota; counts only `checkin_due` events) and `adaptive_mode` (`off` default, or `shadow`). With `shadow` and `checkin_plan` on, the daily plan also works out the times a learning planner WOULD pick (reply score per hour of the week from check-in and message timestamps only, never text; about 1 in 5 slots random exploration; same gates: wake window, quiet hours, calendar/meal/busy, away = none, `checkin_level` 0 = none; 2 h minimum gap) and stores them next to the current plan in the persona's own state (14 days). Nothing is queued or sent. Set `adaptive_mode` to `off` to roll back; the old planner is untouched.

## [0.33.0] - 2026-12-02
### Added
- Buttons: `POST /persona/<key>/ask` accepts `"buttons": true`. The question then carries Yes / No / Not sure buttons (custom_id `ih:<option>`, no chat text) instead of emoji reactions. A tap arrives on the existing Gateway (INTERACTION_CREATE, no new intent, no new permission), is answered within 3 s (the message is updated and the buttons removed) and becomes an inbox event `{type: button, msg_id, value}`. A click by anyone but the persona's person is acknowledged and ignored. If sending buttons fails, the emoji ask is used. Private chats only. Without `buttons` nothing changes.

## [0.32.0] - 2026-12-02
### Added
- `GET /persona/<key>/news[?limit=N&unseen=1]` (read only): headlines from the ih_news add-on (`GET <news_url>/stories`, bearer `news_token`, 5 s timeout), so a persona can answer "what is in the news?". Returns `{ok, available, text, stories}`; `text` is a short spoken-style list of headlines with the source. It never calls `/seen`, so the Kindle unseen count does not change. New options `news_url` (default `http://172.30.32.1:8860`) and `news_token` (ih_news `api_token`; password, never logged). Without a token the feature is off and `text` says so in plain words. Hearth also gets `news_digest(n)`. Needs ih_news. No notifications, no writes.

## [0.31.1] - 2026-12-01
- New logo and icon (purple house with a brain). No code change.

## [0.31.0] - 2026-11-30

### Added
- `GET /persona/<key>/whereis` (everyone) and `GET /persona/<key>/whereis?person=<name>` (read only): who is where, from the ih_where add-on (`GET <where_url>/where[?person=]`, bearer `where_token`, 5 s timeout). Every persona may ask about every person. The answer passes ih_where's fields through (`person`, `home`, `room`, `confidence`, `evidence`, `age_s`, `text`) with a note: repeat the confidence honestly ("probably the kitchen", "room unknown") and never guess. New options `where_url` (default `http://172.30.32.1:8862`) and `where_token` (ih_where's `api_token`; password, never logged). Without a token the feature is off and the reply says so in plain words. No notifications, no writes. Needs ih_where.
- Different from the existing `/persona/<key>/where` (that one is GPS and home/away only).

## [0.30.4] - 2026-11-27
- Move the page to the shadcn/ui look (shared ih_ui) and trim custom styles that fought it.

## [0.30.3] - 2026-11-27
- Add five themes with shared colours and visual details.

## [0.30.2] - 2026-11-27
- Apply the active Intelligent Home appearance across add-ons.

## [0.30.1] - 2026-11-27
- Update the shared Intelligent Home visual theme and components.

All notable changes to this add-on are documented here.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the add-on uses semantic versioning.

## [0.30.0] - 2026-11-27

### Added
- `GET /persona/<key>/weather` (read only): today's weather for every persona, fetched from the Met Office add-on `GET /summary?format=json` with a bearer token (5 s timeout). New options `weather_url` (default `http://172.30.32.1:8799`, the ih_jobs_metoffice host port) and `weather_token` (password, the Met Office add-on's `assistant_token`). Empty token = off: the reply says `Weather lookup is not set up yet.` Refusals and network errors become one plain sentence; only the error type is logged, never the token. Needs ih_jobs_metoffice with `/summary`.

## [0.29.0] - 2026-11-27

### Changed
- Planned check-ins are no longer lost for a passing reason. When a slot is held back by messaged recently, persona spoke recently, last message unanswered, too soon after the last check-in, not home or busy now, it becomes `deferred` and is re-checked every 15 minutes until the earlier of 3 hours or 15 minutes before wake end; then it is sent or marked `missed`. Quiet hours, max per day and outside waking hours still end the slot (`skipped`). Max per day and the minimum gap still apply, so there are no bursts. Agreed times keep their exemption. The log says why and until when; the plan view shows `deferred`.
- Replies and questions written because of an automated `reminder_due` event no longer count as the persona having spoken. `reply` and `ask` accept `auto: true`; the add-on also marks the entry itself when the newest message-like inbox event is a `reminder_due`. The outbox entry carries `auto: true`; the "spoke recently" and "unanswered" checks ignore those entries.

## [0.28.0] - 2026-11-25

### Changed
- Working data moved from JSON files to the add-on's own SQLite database `/data/ih.db` (database storage plan, shared `ihlib/db.py`, schema version 1): each persona's `state.json` and `profile.json` are key-value rows, `outbox.jsonl` is the table `outbox_log` (newest 1000 per persona). Behaviour and API shapes are unchanged.
- Old files are copied into the database and checked in one transaction before they are moved to `/data/trash/<key>/`, which is emptied after 30 days. A file that fails the check stays where it is and is named in status.
- The inbox (`inbox.jsonl`, the people's message text), `options.json`, the kill-switch files, the GIF cache and the log stay files (see DOCS.md for why).
- A nightly snapshot (from 04:00 local time) goes to `/data/backup` (newest 3 kept), followed by a restore check logged with counts only.
- `/status` has a new `db` block and `db_degraded`. Counts only, no text.

### Safety
- If the database is damaged, newer than this add-on, or cannot be opened, the add-on keeps running on plain files in `/data/degraded/` (filled from the newest snapshot) and status says so loudly. A damaged file is moved aside and never recreated. A failed single call is not redirected to files.

## [0.27.0] - 2026-11-25

### Added
- New releases and tastes (slice 3 of the Assistant maintenance prompts). Three more private prompts in `app/self_prompts.json` (group `discovery`, level 3 and up, weekly): `new_releases` (the persona searches this week's films, albums and games and suggests AT MOST ONE that fits the saved tastes, never one already asked about, never a purchase link or price, nothing if nothing fits), `taste_followup` (asks once how a suggestion went, only when one was said yes to and has no verdict) and `taste_use` (privately reviews the saved tastes, only when some exist).
- Asked-items list in persona state: `POST /persona/<key>/asked` (kind film/album/game, creator, title, date, answer) so nothing is asked twice (same kind and title again returns `duplicate: true` and only updates the answer). `GET /persona/<key>/asked` returns the list and the saved tastes.
- Taste saving: `POST /persona/<key>/taste` (`key` such as `film:sci-fi`, `verdict` liked, disliked or clear). The prompt text carries the saved tastes and the asked list.
- `POST /persona/<key>/discovery` (`allowed` true/false): when the person said no, discovery prompts are never queued until it is switched back on.
- Why: the persona can discover things for the person without nagging, repeating itself or selling anything.

## [0.26.0] - 2026-11-25

### Added
- Special days (slice 2 of the Assistant maintenance prompts). From the existing `dates` lines (no new option) the add-on finds the persona's OWN person (name or first name match; a line of kind `anniversary` is an anniversary, any other is a birthday) and queues three prompts: `special_day_ahead` (3 days before), `special_day_morning` (on the day: the persona sends ONE personal greeting) and `special_day_after` (the day after: ask once how it went). Each fires once per date, never in quiet hours, never for household or dry personas. The prompts live in `app/self_prompts.json` under `special`; they are not part of the random maintenance prompts.
- `GET /persona/<key>/behaviour`: on the day itself the prompt gets one more line ("today is the person's birthday/anniversary: be warmer in every reply") and `special_day: true`.
- Why: the persona notices the person's own big day without a new setting, and stays warmer the whole day, not only in one message.

## [0.25.0] - 2026-11-24

### Added
- Private maintenance prompts (slice 1 of the Assistant maintenance prompts). New persona option `autonomy_level` 0-10 (default 3, 0 = off; about 1 prompt a week at 3, 3 at 5, 7 at 10). Once a day the add-on may queue ONE silent `self_prompt` event from `app/self_prompts.json`: style check, voice check, nickname check, picture check, profile review, memory tidy, quiet/chatty check. The persona answers privately, may act, and nothing goes to Discord unless the persona itself decides to write.
- `POST /persona/<key>/selfdone` (prompt_id, action, outcome): closes the prompt and writes the audit line. `GET /persona/<key>/selflog`: time, prompt id, action kind and one short line, no other text. `/status` shows `autonomy_level`.
- Identity: `avatar_file` (a .png/.jpg in the approved folder `/data/avatars`, no paths). While a private prompt is open, a picture must come from that folder and the nickname and the picture can each change once a month.
- Rules in code, not in prompts: never in quiet hours; never within 2 h of a check-in or reminder; at least 12 h between prompts; weekly cap from the level; per-prompt cooldown; a day missed (add-on off) is dropped, not fired late; household personas and dry personas get none; the persona's fixed rule is repeated in the prompt.
- Why: the persona stays a person with some autonomy over small things, and the owner can see everything it did.

## [0.24.0] - 2026-11-24

### Added
- Persona option `inbox_reactions`: that person's emoji reactions on the persona bot's messages are posted to the orchestration inbox `POST /events` (`inbox_events` shadow/live, default shadow = log only; `inbox_url`, `inbox_token`). Replaces the host script react_watch for the private chat once switched live.

## [0.23.0] - 2026-11-18

### Added
- Hearth, a shared household assistant (persona option `household: true`, optional `household_users`; no private chat or bot needed, so `user_id` and `bot_token` are now optional). Off unless the new `hearth` option has `enabled: true` and a household persona with the key `hearth.persona` (default `hearth`) exists. It decides what to say and asks the `ih_speaker` add-on to speak it (`speaker_url`, `speaker_token`). It never talks to a speaker itself. Dry by default: while the add-on or the persona is not live, it calls ih_speaker with `dry_run` and only logs the result.
- Bedtime message, ported from the Home Assistant script. Trigger: the alarm panel goes armed (from arming or disarmed) or fails (arming to disarmed). Spoken only when a bedroom lamp is on or went off less than 5 minutes ago; a failed arming always speaks (as an alert). Lists unlocked locks, open doors, lights on downstairs or outside and a dishwasher that is not scheduled; adds a frost line when the forecast low is at or below `frost_at` (2 C); adds the tomorrow line (work day with the wake-up time, or a lie-in plus the first timed event before 12:00, ignoring events that match `off_pattern`). If a lock reads locked but its door sensor reads open (`lock_door_pairs`), it first says that the alarm is armed and it is checking, waits up to 12 s for the sensor, then reports what the check found.
- Picard welcome, ported from the Home Assistant automation (`hearth.picard`): the door opens, the person's presence switch has been on for less than `home_minutes` (10), time is inside 07:00 to 22:00, no welcome in the last `min_gap_min` (60) minutes (kept in the Hearth datastore), the speaker is not playing (ih_speaker skips it), the speaker volume is left alone. Random line from `lines` (use `{name}`; short built-in defaults when empty).
- `GET /hearth/preview?event=armed|failed` (bearer token): read-only, shows the text Hearth would say now. `/status` shows `household` per persona.
- Why: speaking is a tool (ih_speaker); deciding what to say belongs to an assistant that everyone in the house can use. The Home Assistant script and both automations stay on until each cut-over is approved.

## [0.22.0] - 2026-11-18

### Added
- Check-ins per day can be changed by chat, separately for weekdays, weekends and holidays (closed dates). New endpoints `GET /persona/<key>/checkin_rules` and `POST /persona/<key>/checkin_rules` with `weekday`, `weekend`, `holiday` (a whole number 0..`max_per_day`, or null to go back to the normal setting) and `add_closed` / `remove_closed` (a date or a `YYYY-MM-DD..YYYY-MM-DD` range, up to 50 chat-added). The reply lists what changed so the persona can repeat it back. Values are stored in the persona's own state and survive restarts. A cap above 0 for `holiday` lets check-ins run on a closed date. The option `max_per_day` is never exceeded, and `checkin_level` 0 still means none. With nothing set, behaviour is exactly as before. `GET behaviour` and the status page show the caps and today's day type. Why: a persona can then adjust itself when asked, without editing options or restarting. Replies and urgent alerts are not check-ins and are untouched.

## [0.21.0] - 2026-11-18

### Added
- Bedtime nudges, per persona, all off by default. Options: `bedtime_nudge` (on/off), `bedtime_start` (22:00), `bedtime_end` (00:30), `bedtime_every_min` (30), `bedtime_firm_after` (23:00), `awake_entities` (list; any `on`/`home` means the person is still up, for example a PC tracker or a console), optional `bedtime_texts`. Inside the window, one slot every N minutes, and only when the person's presence switch is on and an awake entity is active, the add-on queues a `reminder_due` event (`source: bedtime`, `facts.tone` gentle, or firm after `bedtime_firm_after`) so each persona words it in its own voice. One per slot, never twice, capped by `max_per_day`, ignores the quiet window. Dry mode only logs. Why: replaces a single-person Home Assistant automation with something every persona can use.

## [0.20.0] - 2026-11-17

### Added
- Check-in offer: `GET /persona/<key>/behaviour` now adds `checkin_offer` (true or false) and `offer_prompt`; when true, the text is also added to the end of `prompt`. It tells the persona to ask once, lightly, "Would you like me to check in more often?", at most once a week, never again after a no, and not while a yes waits for the owner. Why: Two personas went quiet because their settings are thin, and the owner wants them to offer more check-ins instead of changing their schedule.
- `POST /persona/<key>/checkin_offer` with `answer` = `asked` (starts the week), `no` (never ask again) or `yes` (the persona asks the owner to approve a higher level; the add-on never changes its own options). Not offered at `checkin_level` 10.

## [0.19.0] - 2026-11-12

### Added
- Shared option `presence_entities`: a list of `name=entity` texts (for example `person_a=switch.person_a_home`), up to 8 people, names lower case letters/digits/underscore. Every persona reads it (read only), so every persona can see who is home. The old per-persona `presence_entity` still works and is the default for the persona's own person; the new per-persona option `presence_person` names that person (when empty, the name whose entity equals `presence_entity` is used).
- Events (messages, check-ins, reminders, dates, pushed events) now carry `home_now`: the names of the people at home right now, comma separated, or `nobody` (names only; nothing is added when no switch can be read). Inside `facts` where the event has facts, else on the event itself.
- Arrival reminders can wait for ANY person: `POST /persona/<key>/remind` accepts `person` with `trigger: "arrive_home"` (a name in `presence_entities`; default the persona's own person; 400 with the known names otherwise). It fires on that person's off -> on change, with `facts.person`; the text says "for when <name> gets home" when it is not the persona's own person. `GET /persona/<key>/reminders` shows `person` on arrival reminders. Every person's state is remembered separately (`presence_seen_by`), the 0.18.0 memory carries over.

## [0.18.0] - 2026-11-12

### Added
- Arrival-triggered reminders ("remind me when I get home"). `POST /persona/<key>/remind` accepts `{trigger: "arrive_home", text, expires_h?}` instead of `when`. It fires once when the persona's `presence_entity` (a home/away switch such as the person's `*_home` switch; read only) changes from off to on, as the same `reminder_due` event (source `reminders`, `facts.trigger`) as timed reminders, then the reminder is done. It expires after 24 hours by default (`expires_h` up to 168), so a stale one never fires days later. Needs `presence_entity` set (400 otherwise); `repeat` must be `none`. `GET /persona/<key>/reminders` shows `trigger` and `expires_at` (`due` is null).

## [0.17.0] - 2026-11-11

### Added
- A persona can write its own out-of-usage notice variants into its own data store: `POST /persona/<key>/usage_texts` with `{texts, notime}` (up to 10 each, 1 to 500 characters, only the `{time}` placeholder; a bad entry rejects the call with a reason; empty lists clear the store) and `GET /persona/<key>/usage_texts` (effective lists and their source: `store`, `options` or `builtin`). Up to 20 accepted writes a day per persona (429 after that). Order at send time: store lists > options lists > single text options > built-in wording. Texts are never logged.

## [0.16.1] - 2026-11-11

### Added
- Usage auto-reply: per-persona options `usage_texts` and `usage_texts_notime` (lists of up to 10 variants, 1 to 500 characters each). One variant is chosen at random per notice, never the same one twice in a row. `{time}` is replaced by the reset time; variants with an unknown placeholder are skipped. Order: `usage_texts` > `usage_text` > built-in wording (and the same for the no-time case).

## [0.16.0] - 2026-11-11

### Changed
- Usage auto-reply reworked: a message of the person that is still unanswered after 60 seconds (nothing sent by the persona since) while Claude usage is out gets ONE automatic reply through the persona's own bot, at most one per 10 minutes per persona. Works for every persona. Default wording is built in ("I cannot read your message right now: I am out of Claude usage until HH:MM. Your message is saved here. I answer when it resets."; London time, `Day HH:MM` when more than 12 hours away, "until it resets" when the reset time is unknown); `usage_text` / `usage_text_notime` still override it. Extra usage credits left (extra usage enabled and below 98 percent of the limit) count as NOT out. Dry-run only logs.
- New option `usage_autoreply` (default true) and sensor options `usage_sensor_extra_enabled`, `usage_sensor_extra`. Default sensor names are now `sensor.claude_usage_andrew_pro_*`. <!-- privacy-scan: ignore LOCAL_TERM -->

## [0.15.1] - 2026-11-11

### Changed
- ihlib: add db.py (shared SQLite helper, not used yet).

## [0.15.0] - 2026-11-11

### Added
- Push from Discord. Each persona bot now keeps one Discord Gateway connection (websocket, Python standard library only, no new package) and the add-on reads a new private message or reaction the moment Discord announces it, instead of asking Discord every 3 seconds. The Gateway is only a wake-up signal: messages are still fetched by the same REST code, and the Gateway code never keeps or logs message text, user ids or the token. Intents: `DIRECT_MESSAGES` and `DIRECT_MESSAGE_REACTIONS` (neither is privileged).
- Heartbeat with dead-connection detection, resume after a drop, reconnect with backoff (1 s doubling to 5 minutes, with jitter), clean close on add-on stop.
- New option `discord_push` (default `true`). Set it to `false` to go back to polling only.
- `/status` shows `push` per persona: `ready`, `connecting`, `failed` or `off`.

### Changed
- Polling stays as the safety net. While a persona's push connection is `ready`, Discord is asked for messages every 60 seconds and for reactions every 60 seconds (was 3 s and 20 s). In every other state the old 3 s / 20 s polling runs unchanged, so a dead socket never loses a message.
- Side effect: a persona bot now shows as online in Discord while its connection is up.

## [0.14.0] - 2026-11-11

### Added
- Reminders. A persona can save a reminder for a local date and time (optionally repeating daily, weekly, monthly or yearly) and the add-on queues a `reminder_due` event (source `reminders`) when it is due. New endpoints `POST /persona/<key>/remind`, `GET /persona/<key>/reminders`, `POST /persona/<key>/remind/cancel`. At most 50 pending per persona. A reminder up to 24 hours overdue (for example after a restart) fires once, flagged `late`; older ones are dropped. Reminder text is never logged.

## [0.13.2] - 2026-11-08

### Fixed
- Compiled `.pyc` files are no longer tracked in git (they were already ignored by `.gitignore`). No code change.

## [0.13.1] - 2026-11-07

### Fixed
- A person's emoji reaction on any normal persona message (reply, check-in, usage reply) now becomes a `reaction` event in the inbox. Before, only messages posted with `ask` were watched, so reactions on ordinary messages never reached the persona. The last 8 sent messages are watched for 6 hours.

## [0.13.0] - 2026-11-06

### Added
- Dated reminders (birthdays and similar) inside the add-on. Per persona options `dates`, `dates_leads`, `dates_at`, `dates_latest`. Once a day in the window it queues one `reminder_due` event (source `dates`) and the persona writes the message itself. Replaces the host script that did this.

### Changed
- Compiled Python files (`__pycache__`) are no longer tracked in git (they had been added by mistake in earlier releases).

## [0.12.1] - 2026-11-06

### Fixed
- Replies to the person's own messages no longer use up the daily check-in allowance (`max_per_day`). On a chatty day every planned check-in was skipped with "max per day". Only check-ins count now.

## [0.12.0] - 2026-11-06

### Added
- Location awareness for the personas: `GET /persona/<key>/where` and a per-persona option `location_entities`. Returns where this person is (GPS with place and distance from home when available, otherwise the home/away switch as the fallback; a disagreement between signals is flagged), who else is home (home or away only), and the person's calendar events around now with their location text so the two can be cross-checked.

## [0.11.1] - 2026-11-06

### Fixed
- Calendar edit and delete against real iCloud: finding an event no longer uses a UID search (iCloud refuses it with 412); it opens the event file by its UID and, if that fails, scans a wide date range. XML requests use `text/xml`. Time-zone blocks inside an event file (they contain RRULE/RDATE lines) no longer make the event look recurring. Tested live: create, edit and delete of a throwaway event.

## [0.11.0] - 2026-11-06

### Added
- Calendar edit and delete through CalDAV (iCloud), because Home Assistant can only create events there. New options `caldav_user`, `caldav_password`, `caldav_url`. New calls `POST /persona/<key>/calendar/edit` and `/calendar/delete`; the caller must give the event's current title (`summary_was`) or the call is refused. Only calendars in the persona's own `calendar_write` list; non-recurring events only; dry mode changes nothing. The calendar listing now includes each event's `uid` and `recurring` flag.

## [0.10.0] - 2026-11-06

### Added
- Calendar access for the personas. New per-persona options `calendar_read` and `calendar_write`. A persona can read its calendars (`GET /persona/<key>/calendar`) and ADD events to the calendars in its own `calendar_write` list (`POST /persona/<key>/calendar/add`). Add only: no edit, no delete. Another person's calendar is refused (403). Dry mode adds nothing.

## [0.9.11] - 2026-11-05

### Fixed
- When the person asks for a GIF, the reply can say so (`gif_asked`) and the add-on then skips the gif-level dice roll and the gap. Before, a GIF the person asked for could be skipped by the roll (about 1 in 10 at level 9).

## [0.9.10] - 2026-11-05

### Changed
- GIFs are sent as a picture (attached), not a link. Pictures are kept (up to 300) and half the time a fitting one is reused instead of a new GIPHY search, so it saves calls and stays varied.
- The "one GIF per chat (6 h)" rule is replaced by a short gap: new option `gif_gap_minutes` (default 10). The persona's gif level decides how often.

## [0.9.9] - 2026-11-05

### Added
- GIFs are sent by the add-on. A reply can carry `gif` search words; the add-on searches GIPHY (PG only), sends ONE link after the reply, follows the persona's gif level, and allows one per chat (6 h). New option `giphy_api_key`. The reply answer has a `gif` word: sent / skipped: level / skipped: one per chat / no key / none found / failed.

## [0.9.8] - 2026-11-05

### Changed
- "Typing…" appears the moment a message is seen, before the persona's Claude has started, and stays until the reply. The add-on also checks Discord every 3 seconds instead of 8, so a reply starts sooner.

## [0.9.7] - 2026-11-05

### Changed
- The add-on page has a sticky top bar: "‹ Intelligent Home" goes back to the Operations console in the whole Home Assistant window (it used to open inside the page frame, and only from a footer link at the very bottom). The footer link also opens in the whole window.

## [0.9.6] - 2026-11-05

### Changed
- Ingress status page: the shared page can now show rows without a score and bars without used/cap (for other add-ons' Today cards). No change to this add-on's own page.

## [0.9.5] - 2026-11-05

### Changed
- Ingress status page v2: one status line with a Check button, a plain "What it does" list, and a plain-language description.

## [0.9.4] - 2026-11-05

### Changed
- Ingress status page now uses the shared Games-style layout (page heading with service health, status and capabilities cards, collapsible About).

## [0.9.3] - 2026-11-04

### Fixed
- Remove deployment-specific identity examples from tracing source.
- Configure trace sender labels per persona instead of using a fixed household mapping.

## [0.9.2] - 2026-11-04

### Added
- Shared trace library: optional typed span `attrs` (allowlisted keys, int or short-token values, max 8; `Span.set()`), never message text or IDs. Direct-message traces now carry persona, sender (person label), message size, character count and attachment count; reply spans carry the reply size.

## [0.9.1] - 2026-11-03

### Added
- Ingress panel (sidebar page) showing this add-on's status.

## [0.9.0] - 2026-11-02

### Added
- Metadata-only traces for Clara-style direct messages: Discord intake, persona inbox queue, elapsed external processing interval, and successful Discord reply. Trace IDs are random; message text, Discord IDs, and reply contents are not uploaded. Uses the existing Orchestrator `ingest_token` provisioned by the settings hub; tracing is disabled if it is blank.

## [0.8.0] - 2026-11-02

### Added
- Content-free direct-message outcome watermarks, published to the existing orchestrator facts store. A reply is acknowledged only after Discord confirms the send; handled bridge commands can record their completed outcome. This does not replay or resend messages.
- Completion receipts are per persona and ordered; inconsistent inbox/watermark state is reported as unknown.
- Facts snapshots expire after five minutes and are refreshed periodically. The assistant fact client needs write access only to its own namespace.

## [0.7.0] - 2026-10-31

### Added
- Behaviour levels per persona (0 to 10): `emoji_level`, `gif_level`, `checkin_level`, `humour_level`, `formality_level`, `verbosity_level`, `banter_level`, `reminders_level`. Values are clamped; the same generic defaults for every persona (emoji 2, gif 5, others 5).
- Persona option `fixed_rule` (a fixed prompt line) and top-level options `usage_sensor_session`, `usage_sensor_week`, `usage_sensor_session_reset`, `usage_sensor_week_reset`.
- `GET /persona/<key>/behaviour`: levels, ready-made prompt block, a fresh `gif_ok` decision, emoji cap and check-in cap.
- Hard gates: `checkin_level` 0 = no check-ins, otherwise scales the daily cap and the planned gap; `emoji_level` caps emoji in each reply.

## [0.6.0] - 2026-10-31

### Added
- Check-in day rules per persona (for a college student): `checkin_days` (for example `tue`, `fri`; empty = every day) and `closed_dates` (`YYYY-MM-DD` or `YYYY-MM-DD..YYYY-MM-DD`; no check-in on those dates). Applies to fixed `checkins` and planned ones.
- Check-in texts: `checkin_texts` entries `day|text` (`tue|...`, or `*|...` for any day) put a suggested `text` in the `checkin_due` event (`sent: false`). With `checkin_send: true` and the persona live, the add-on sends the text itself (`sent: true`) so the host does not write one. Dry-run only logs the outbox.
- Usage auto-reply: with `usage_text` (and `usage_text_notime`) set, a message from the person while Claude usage is out (session or week sensor at 99 percent or more; bad sensors count as not out) gets ONE fallback reply per 10 minutes. `{t}` is the reset time (London time; day name when more than 12 hours away). Needs Home Assistant states. Kill switch: file `STOP_AUTOREPLY` in `/data`. Dry-run logs only.

## [0.5.1] - 2026-10-29

### Fixed
- Files the person sends (screenshots, photos) can be read again. A message event now lists its files (`files`: number, safe name, size, type), and `GET /persona/<key>/attachment/<message id>/<n>` returns the file, fetched fresh from Discord each time (links expire). Only the person's own messages, only Discord's file hosts, at most 10 files of 25 MB each.

## [0.5.0] - 2026-10-29

### Added
- Meal times from the orchestrator facts store. Options `facts_url` (the orchestrator API address) and `facts_key` (this add-on's fact client key), and per persona `meal_fact` (for example `cooking/eat_time`). When set, the planner reads that fact (5 s timeout) and avoids the meal like the `meal_plan_entity` eat time (it wins when both are set). The value is `HH:MM` or `{"date": "YYYY-MM-DD", "eat": "HH:MM"}`; a fact for another date is ignored. A missing or unreadable fact means the default meal windows and one log line. The fact is read again when a check-in falls due, so a cook started after the day's plan was made still blocks a check-in at meal time.

## [0.4.0] - 2026-10-29

### Added
- Check-in planner per persona (option `checkin_plan`, default off). Each day it plans `checkins_per_day` times inside `wake_start`..`wake_end`: agreed times first, then random times that avoid timed events in `calendars`, meal times (fixed windows, or the eat time in `meal_plan_entity`) and quiet hours, at least `min_gap_h` apart. A due time queues `checkin_due` `{planned, reason: agreed|random|fixed}` unless it is in quiet hours, over `max_per_day`, within `quiet_if_messaged_h` of the person's last message (from the persona's own inbox), too soon after another check-in, busy, or the person is away (`presence_entity`).
- `POST /persona/<key>/agree` `{date, time}`, `POST /persona/<key>/agree/remove`, `GET /persona/<key>/plan` (times only).
- Fixed `checkins` keep working; their event now also carries `planned` and `reason: fixed`.
- `config.yaml` now has `homeassistant_api: true` (needed to read calendars; the owner is asked to approve this at install or update). If Home Assistant cannot be reached the plan is made without calendars and the log names the error type.
- `checkins_per_day` may be a range such as `2-3` (seeded per date). `busy_windows` / `free_windows` (like `mon-fri 09:45-17:45`) give work-day rules. Random check-ins are also skipped when the persona sent something in the last `quiet_if_messaged_h` hours or its last message is unanswered (from its own outbox and inbox). A plan made while Home Assistant was down is rebuilt (future random times only) once it answers.
- Not ported: the host game follow-up. The `game_session` events from the Games add-on cover it.

## [0.3.0] - 2026-10-29

### Added
- `POST /persona/<key>/event`: other add-ons hand a persona an event (`game_session`, `game_reset`, `reminder_due`) with flat `facts` and an optional `suggested_text`. It lands only in that persona's own inbox. 30 a day per persona and source (429). The log holds the type and lengths only.

## [0.2.0] - 2026-10-29

### Added
- `POST /persona/<key>/identity`: a persona can change its own username, avatar and server nickname (nickname in every server its bot is in). The new username is stored in the persona profile. Username changes are limited to 2 an hour per persona (429 before any Discord call). Dry-run only logs lengths.

## [0.1.0] - 2026-10-29

### Added
- Several personas in one add-on, each with its own separate datastore folder (profile, state, inbox, outbox log). No call reads or writes another persona's files.
- Nameless start: an empty profile, a seed-profile endpoint and an intro event before the first outgoing action.
- Discord transport per persona bot (private messages in, replies and typing out), with rate-limit (429) handling.
- Check-in events at configured times, outside quiet hours and under a daily limit.
- Persona-to-persona messages (`tell`), only to keys listed in the sender's `can_tell`, 20 a day per pair.
- `ask` (question with tick, cross and question reactions; the person's reactions come back as inbox events) and a typing keeper that ends with a `still_waiting` event.
- Dry-run by default: nothing is sent unless `mode` is `live` and the persona's `live` is true.

## 0.9.1
- Add a shared-style, Supervisor-ingress add-on console with live health status and capability summary.
