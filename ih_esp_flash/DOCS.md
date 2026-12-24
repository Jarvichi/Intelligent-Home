# Intelligent Home - ESP Flash

Flashes ESP32-C6 and ESP32-S3 boards over USB with esptool. First use: Zigbee firmware for the C6 boards, which must keep the iPhone and watch BLE RSSI sensors.

## State in 0.1.0: flashing is OFF
The add-on has no `devices:` entry and no `usb: true`, so it sees no serial port. Option `flashing_enabled` is `false`. The page works (boards, firmware upload, history) but every flash and chip check is refused with a clear message. Switching USB on is a separate small PR after Andrew's OK.

## Use
1. Open the **IH · ESP Flash** panel.
2. Set each board's chip (ESP32-C6 or ESP32-S3). A board with chip `unknown` cannot be flashed.
3. Upload a `.bin` file. Tick "Keeps the iPhone and watch BLE sensors" only when that is true for the file.
4. Pick board, firmware and port. Press **Check the chip** (read only), then type the board name and press **Flash**.

## What it checks before writing
- The chip read with `chip_id` equals the board's chip. Otherwise nothing is written.
- The typed confirm equals the board name.
- The file starts with the ESP image byte 0xE9, is at most 16 MB, and its SHA-256 still matches.
- The current flash is saved first to `/data/backups/<board>-<time>.bin` (size `backup_size_mb`, default 4 MB; the real flash size of the C6 boards is UNCONFIRMED). If the backup fails, nothing is written.
- No full erase unless ticked.
- Firmware not marked as keeping the BLE sensors needs an extra tick.
- One flash at a time.

The firmware `ble-zigbee-test.yaml` is compiled but must never be flashed from here without Andrew at the PC.

## Options
| Option | Meaning |
|---|---|
| `api_token` | Bearer token for the API on port 8890 (secret). Empty = the API refuses everything. |
| `flashing_enabled` | `false` until USB is OKed. |
| `backup_size_mb` | How much flash to save before writing (1 to 32). |

## API (port 8890, `Authorization: Bearer <api_token>`; the ingress page uses the same paths)
`GET /healthz` (open), `GET /api/state`, `GET /api/job?since=N`, `GET /api/flash_log?id=N`, `POST /api/boards`, `/api/boards/delete`, `/api/firmware?name=x.bin&keeps_ble=1` (raw body), `/api/firmware/delete`, `/api/firmware/ble`, `/api/check`, `/api/flash`.

## Data
`/data/ih.db` (tables boards, firmware, flashes), `/data/firmware`, `/data/backups`. No secrets in the database. Restore: stop the add-on, copy the newest file from `/data/db_snapshots` over `ih.db`, delete `ih.db-wal` and `ih.db-shm`, start it.

After install turn on auto update in the Supervisor.
