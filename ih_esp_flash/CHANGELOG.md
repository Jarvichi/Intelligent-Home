# Changelog

## [0.1.0] - 2026-12-21
- New add-on (task 726, Andrew 19 Dec): flashes ESP32-C6 and ESP32-S3 boards over USB with esptool.
- Board list (starts with bedroom, snug, guest bedroom, living room; chip `unknown` until set), firmware upload (.bin, size and SHA-256, "keeps the iPhone and watch BLE sensors" mark), flash page with live esptool log, every flash saved in `/data/ih.db`.
- Safety: `chip_id` first and refuse on a chip mismatch, typed board-name confirm, the current flash is saved to `/data/backups` before writing (option `backup_size_mb`, default 4, UNCONFIRMED for the C6 boards), no full erase unless ticked, a warning and tick box when the firmware is not marked as keeping the BLE sensors.
- No `devices:` and no `usb: true`: the add-on cannot see a serial port, and option `flashing_enabled` is false. A later small PR switches USB on after Andrew's OK.
- NOT tested: a real flash, the Docker build (esptool 4.8.1 is installed with pip at build time).
