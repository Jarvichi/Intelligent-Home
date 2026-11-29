# Intelligent Home - News

## What it does
- Every `interval_min` minutes (15) it reads `primary_url` (BBC News UK). If that fails or is empty it reads `fallback_url` (Guardian UK).
- Only HTTPS links on bbc/guardian hosts are followed (feeds and pictures). Pictures larger than 4 MB are skipped.
- Each new story keeps headline, summary, link, published time, a `seen` flag and a Kindle picture: grey, contrast stretched, centre-cropped to `image_width` x `image_height`, Floyd-Steinberg dithered to 1 bit, stored as PNG in its own table.
- Old stories are removed after `keep_days` and above `max_stories`.

## Mode
`dry` (default): fetches and makes pictures, logs the result, stores nothing; the page shows the last fetch. `live`: stores stories. Nothing outside the add-on is ever changed in either mode.

## Options
`mode`, `api_token` (you choose it; empty = API locked), `interval_min`, `primary_url`, `fallback_url`, `image_width` (600), `image_height` (400), `keep_days`, `max_stories`.

## API (port 8860, header `Authorization: Bearer <api_token>`; `/healthz` is open)
- `GET /stories?limit=30&unseen=1` -> `{"stories":[{id,source,title,summary,link,published,seen,has_image,image}],"unseen":N}`
- `GET /unseen_count` -> `{"unseen":N}`
- `GET /image/<id>.png` -> the dithered picture
- `POST /seen` with `{"ids":[1,2]}` or `{"all":true}`
- `GET /status`

## Install
1. `ha store reload`, install `ih_news`. Boot auto and watchdog come from the config.
2. Supervisor: turn on auto-update for the add-on.
3. Set `api_token`, check the log shows `poll primary: 30 stories`, then set `mode: live`.

## Data and restore
Own database `/data/ih.db`, snapshot every day in `/data/backup` (live mode). Stories are public news and refill within 15 minutes, so a lost file costs nothing: stop, delete `ih.db*`, start.

## Not build-tested
The image needs Pillow 11.0.0 (installed in the Dockerfile). Pillow could not be installed in the build environment, so decoding real pictures is untested until the first container build: check the log for `image failed` lines after the first start.
