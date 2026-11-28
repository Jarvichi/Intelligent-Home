# Changelog

## [0.1.0] - 2026-11-28
- First version (task #351, part of the Kindle News Reader #348). Reads the BBC News UK feed every 15 minutes (Guardian UK if the BBC fails), keeps stories in its own database with a 1-bit dithered Kindle picture, and serves them on a token API and an ingress page. DRY by default: it fetches and processes but stores nothing.
