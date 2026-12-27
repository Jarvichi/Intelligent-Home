# Lifestyle Shopping

This add-on provides a Home Assistant ingress page for the existing shopping list, with day, shop and added ordering, a store selector, add/tick/undo, quantities, quick-add staples and spending summaries. Store layouts and aisle rules are private and stored in the add-on's `/data/shopping.db`; no household-specific layouts are shipped with the image.

`list_writes_enabled` defaults to false. Read-only browsing and layout setup are available; adding, ticking, changing quantities or applying a meal-shopping preview require deliberately enabling list writes. The add-on uses the configured Home Assistant to-do list so existing UIDs, completed items and sync continue to work. It does not send notifications. Multi-item operations are not atomic: if a call is unconfirmed, reload and review the list instead of retrying blindly.

Set `cooking_url` and `cooking_api_token` to the existing Cooking service to read staples and review the meal-plan shopping list. Applying a review requires Cooking to advertise a verified meal-ledger capability. Set `groceries_url` to the existing Groceries service for spend, due-again and price summaries. Missing data is shown as unavailable; weeks without receipts are not treated as zero spend.

The API uses a unique `api_token` and is not published on the LAN. The ingress page is open to every signed-in household user (`panel_admin: false`) and the ingress listener accepts only the Supervisor gateway. The existing family-access Lifestyle dashboard and all legacy shopping, receipt and meal-plan paths must remain active until access, parity and cutover are independently verified.

To validate the private existing store and aisle files without changes, run `python3 tools/import_layouts.py --stores <stores.json> --aisles <aisles.json>`. After backing up the add-on and verifying the target is empty, add `--apply --url <internal-api-url>` and supply `SHOPPING_API_TOKEN` in the environment. The import is atomic and refuses a nonempty target. If interrupted, inspect the target before retrying. Do not migrate while a shop is in progress or within the household's shopping-freeze window.

Known gaps before retirement of the old dashboard include family access, live validation of the integrations, reconciliation of staple data, existing receipt intake and notification workflows, and a coordinated switch of all writers. No dry-run or local test proves a live shopping action.

## Broker (optional)

Set `broker_url` (the Orchestrator address) and `broker_key` (this add-on's module key) to read the Cooking and Groceries tokens and addresses from the broker. The Orchestrator must also:
- allow this add-on the secret names `ih_cooking_token` (from `ih_cooking.api_token`) and `ih_groceries_token` (from `ih_lifestyle_groceries.api_token`);
- hold this add-on's registration (`app/manifest.json`, which declares those names). The add-on does not send the registration itself.

A broker token is used only when it matches your option, or your option is empty. If it differs, your options are used and the log says `differs`. The address is taken from the broker only when the token is, and only when it is on the API port (Cooking 8809, Groceries 8801). Keep `cooking_url` and `groceries_url` set: the broker may not know the API port, and then your address is used. With the broker off or not answering, the options are used. Leave `broker_url` and `broker_key` empty to keep things as they are.

## Receipts and tick log (0.2.0)
- `POST /receipts/apply` with `{"result": <result.json>, "dry": false}` ticks matching open items by uid, returns `summary` text for the caller to post, writes the shop log (`shop_log_path`) and posts the ledger to Groceries (`groceries_url` + `groceries_api_token`). `dry: true` only reports. Live runs need `list_writes_enabled`.
- Reading receipt photos stays outside the add-on; the caller sends the finished result.
- `tick_log_enabled` allows trip logging. `POST /ticklog/start` (`{"minutes": 120}`) starts a trip; ticks during it go to `/data/tick_log` and relearn aisle order and item ranks (layouts document, and `aisles_path` when set). `POST /ticklog/stop`, a real receipt apply or the time limit ends it. `GET /ticklog` shows whether one is running.
- `POST /ticklog/import` (`{"date": "YYYY-MM-DD", "text": "HH:MM:SS<tab>item lines"}`) adds an older log.
- `GET /aisles` returns the learned `order`, `rank` and `match` rules.
- Set `shop_log_path` to a file under `/share` to have receipts written to a shop log.
