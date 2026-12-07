# Changelog

## [0.1.0] - 2026-12-07
- New add-on (Andrew, 7 Dec 2026): the one read-only data interface for the house. Jobs and assistants get the same data through it. First topic: weather (1 to 7 days, Met Office via the Jobs job, Home Assistant weather as fallback). Per-client bearer tokens, 30 s cache, last good answer served stale for 6 h, own /data/ih.db, ingress page with the weather card.
