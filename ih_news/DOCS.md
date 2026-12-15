# Intelligent Home - News

## What it does
- Every `interval_min` minutes (15) it asks the ih_data hub for BBC News UK headlines. If that fails or is empty it asks for Guardian UK. There is no direct RSS reading any more.
- Only HTTPS links on bbc/guardian hosts are followed (pictures and article pages). Pictures larger than 4 MB are skipped.
- Each new story keeps headline, summary, link, published time, a `seen` flag and a Kindle picture: grey, contrast stretched, centre-cropped to `image_width` x `image_height`, Floyd-Steinberg dithered to 1 bit, stored as PNG in its own table.
- Full text: each poll opens up to 10 article pages for stories that have none (https, bbc.co.uk / bbc.com / theguardian.com only, redirects checked, 1.5 MB cap, short pause between pages) and keeps the paragraphs in table `articles`. If the page cannot be read the page's meta description is kept instead (`full: false`); after 3 failed tries a story is left alone. Set `fetch_articles: false` to turn it off.
- Old stories (and their text) are removed after `keep_days` and above `max_stories`.

## Mode
`dry` (default): fetches and makes pictures, logs the result, stores nothing; the page shows the last fetch. `live`: stores stories. Nothing outside the add-on is ever changed in either mode.

## Options
`mode`, `api_token` (you choose it; empty = API locked), `interval_min`, `data_url`, `data_token` (both required), `image_width` (600), `image_height` (400), `keep_days`, `max_stories`, `fetch_articles` (true), `max_article_chars` (20000).

## API (port 8860, header `Authorization: Bearer <api_token>`; `/healthz` is open)
- `GET /stories?limit=30&unseen=1` -> `{"stories":[{id,source,title,summary,link,published,seen,has_image,has_text,image}],"unseen":N}`
- `GET /story/<id>` -> `{id,title,summary,paragraphs:[...],chars,source,link,published,full}` (empty `paragraphs` until the text is fetched; 404 for an unknown id)
- `GET /unseen_count` -> `{"unseen":N}`
- `GET /image/<id>.png` -> the dithered picture
- `POST /seen` with `{"ids":[1,2]}` or `{"all":true}`
- `GET /status`

## Install
1. `ha store reload`, install `ih_news`. Boot auto and watchdog come from the config.
2. Supervisor: turn on auto-update for the add-on.
3. Set `api_token`, set `data_url` and `data_token`, check the log shows `poll primary: 30 stories`, then set `mode: live`.

## Data and restore
Own database `/data/ih.db`, snapshot every day in `/data/backup` (live mode). Stories are public news and refill within 15 minutes, so a lost file costs nothing: stop, delete `ih.db*`, start.

## Not build-tested
The image needs Pillow 11.0.0 (installed in the Dockerfile). Pillow could not be installed in the build environment, so decoding real pictures is untested until the first container build: check the log for `image failed` lines after the first start.

**Headlines come only from the ih_data hub.** Set `data_url` and `data_token` (an entry for this add-on in ih_data `clients`). If they are unset, or the hub is down, refuses the token or returns nothing, the poll stores nothing and the status/log says why (for example `primary: ih_data hub unreachable or sent bad data (URLError)`). Old options `primary_url` and `fallback_url` are gone. Pictures and article text are still fetched here.
