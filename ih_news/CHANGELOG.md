# Changelog

## [0.2.1] - 2026-12-01
- New logo and icon (purple house with a brain). No code change.

## [0.2.0] - 2026-11-29
- Full article text (task #372). New table `articles` (migration 4, existing stories kept and back-filled). Each poll fetches up to 10 article pages for stories without text (https, bbc.co.uk / bbc.com / theguardian.com only, also across redirects; 1.5 MB cap; 0.5 s pause), extracts the paragraphs (falls back to the page's meta description) and stores them. New `GET /story/<id>`; `/stories` gains `has_text`. New options `fetch_articles` (true) and `max_article_chars` (20000). Dry mode still stores nothing. `keep_days` purge removes the text with its story.

## [0.1.0] - 2026-11-28
- First version (task #351, part of the Kindle News Reader #348). Reads the BBC News UK feed every 15 minutes (Guardian UK if the BBC fails), keeps stories in its own database with a 1-bit dithered Kindle picture, and serves them on a token API and an ingress page. DRY by default: it fetches and processes but stores nothing.
