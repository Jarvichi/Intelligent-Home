# Changelog

## [0.4.1] - 2026-12-26
- The page has the shared menu button (☰) at the top right, with "Check again" in it. No other change.

## [0.4.0] - 2026-12-15
- Hub only (task #682, part of #583). Direct RSS fetching is removed: headlines come from the ih_data hub (`/data/news`), BBC first, Guardian as fallback. Options `primary_url` and `fallback_url` are removed (Home Assistant drops them from saved options). `data_url` and `data_token` are now needed: if they are unset, or the hub is down, refuses the token or returns nothing, the poll stores nothing and the error says exactly why. Pictures and article text are still fetched here.

## [0.3.1] - 2026-12-14
- Database helper (`ihlib/db.py`): a thread's connection is closed automatically once the thread has finished, so a server that starts one thread per request no longer runs out of open files ('Too many open files', 'unable to open database file'). No other change.

## [0.3.0] - 2026-12-07
- Headlines can come from the ih_data hub (task #580). New optional options `data_url` (the hub, for example its host port 8870) and `data_token` (this add-on's entry in the hub's `clients`). When both are set, the two default UK feeds (BBC News UK, Guardian UK) are read from `GET /data/news` instead of the RSS feed; a feed with a different URL, an unset or unreachable hub, or an empty answer falls back to reading the feed directly, as before. Pictures and full article text are still fetched here. Answers are cached for 30 seconds.

## [0.2.1] - 2026-12-01
- New logo and icon (purple house with a brain). No code change.

## [0.2.0] - 2026-11-29
- Full article text (task #372). New table `articles` (migration 4, existing stories kept and back-filled). Each poll fetches up to 10 article pages for stories without text (https, bbc.co.uk / bbc.com / theguardian.com only, also across redirects; 1.5 MB cap; 0.5 s pause), extracts the paragraphs (falls back to the page's meta description) and stores them. New `GET /story/<id>`; `/stories` gains `has_text`. New options `fetch_articles` (true) and `max_article_chars` (20000). Dry mode still stores nothing. `keep_days` purge removes the text with its story.

## [0.1.0] - 2026-11-28
- First version (task #351, part of the Kindle News Reader #348). Reads the BBC News UK feed every 15 minutes (Guardian UK if the BBC fails), keeps stories in its own database with a 1-bit dithered Kindle picture, and serves them on a token API and an ingress page. DRY by default: it fetches and processes but stores nothing.
