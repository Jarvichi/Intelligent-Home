# Changelog

## [0.4.0] - 2026-12-27
- New optional `broker_url` and `broker_key` options: the Cooking and Groceries tokens and addresses are asked from the Orchestrator broker first (secret names `ih_cooking_token` and `ih_groceries_token`). A broker token is used only when it matches the option (`cooking_api_token`, `groceries_api_token`), or that option is empty. Otherwise, and when the broker is off or gives no answer, the options are used as before. A broker address is used only with a broker token and only on the API port (8809, 8801). The log says only `broker`, `option` or `differs`. The add-on's own `api_token` does not change.

## [0.3.0] - 2026-12-26
- The tick log now records only during a shop trip: `POST /ticklog/start` (`minutes`, default 120), `POST /ticklog/stop`, `GET /ticklog`. A real receipt apply ends the trip first, so its bulk ticks are not logged. With `tick_log_enabled` alone nothing is logged any more.
- Fix: a trip of fewer than 3 ticks with no earlier history no longer blanks the saved item order, and items not in the logged trips keep their rank.
- Add `POST /ticklog/import` (`date`, `text`) to bring in older tick logs.
- Add `GET /aisles` (`order`, `rank`, `match`) so a caller can update a shop card file the add-on cannot reach.

## [0.2.2] - 2026-12-24
- Fix: adding a meal shop of more than about 15 items hit Cooking's 60 requests a minute limit, leaving a part-filled list, no meal ledger and the 2-hour shopping freeze. Apply now asks Cooking a fixed number of times. A plan change during the adds is now noticed after them (the ledger is still not written).

## [0.2.1] - 2026-12-10
- Add icon, logo and `options.example.json` (clean-install check). No code change.

## [0.2.0] - 2026-12-07
- Add `POST /receipts/apply`: takes a receipt result, ticks the matching OPEN items by uid (duplicate names and a completed twin are safe), returns the summary, writes the shop log and posts the ledger to Groceries `/receipts`. `dry: true` changes nothing. Real runs need `list_writes_enabled`.
- Add an optional tick log (`tick_log_enabled`): notes each newly ticked item and relearns the aisle order and item ranks into the layouts document (and `aisles_path` if set). Replaces the host `tick_order.py` and `learn_order.py`.
- New options `groceries_api_token`, `shop_log_path`, `tick_log_enabled`, `aisles_path`. The add-on now maps `/share` read-write (for the shop log). All default off.

## [0.1.7] - 2026-12-07
- Page standard (task #503): heading with a burger tools menu (list order inside), section tabs use the shared `ihTabs` helper. Shared UI copies refreshed.

## [0.1.6] - 2026-12-01
- Open the sidebar page to the whole household (`panel_admin: false`) so the old Lifestyle Shopping tab can be retired. The ingress listener still accepts only the Supervisor gateway.

## [0.1.5] - 2026-11-28
- Move the page to the shadcn/ui look (shared ih_ui) and trim custom styles that fought it.

## [0.1.4] - 2026-11-27
- Add five themes with shared colours and visual details.

## [0.1.3] - 2026-11-27
- Apply the active Intelligent Home appearance across add-ons.

## 0.1.2
- Update the shared Intelligent Home visual theme and components.

## 0.1.1

- Use the published prebuilt image for installation and updates.

## 0.1.0

- Add an admin-only Shopping page with private store layouts, list actions, meal-shopping review and Groceries spending summaries.
- Keep live list writes disabled until deliberately enabled.
