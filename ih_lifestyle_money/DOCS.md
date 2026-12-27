# Lifestyle Money

The admin-only Money page in Home Assistant lets you add and edit contracts, lease payments, balance snapshots, settlement quotes and reminders. The page talks to the add-on through Home Assistant ingress and never needs the API token. Existing fields and reminder history are retained when a record is edited. When an end date moves on by more than 14 days (a renewal), the new term gets its own reminders. The dashboard sensor refreshes hourly.

The Move planner imports a private `ih-money-planner-v25` JSON file, stores the scenario and starting assumptions in the add-on's SQLite database, and lets you edit and save them. Download a backup before replacing an existing planner. An optimistic revision check refuses stale saves. Planner assumptions are independent of the live loan records: changing one does not update the other. Inputs and calculated outputs stay in the add-on and browser.

The Savings pots heading shows their combined monthly contribution. Under Bills and other expenditure, either imported spending total can be split into named monthly entries with optional start and end months. Splitting begins with an unallocated entry equal to the original total; reduce it as other entries are added. The breakdown replaces that total in the model. Existing mortgage, vehicle, finance and phone payments remain separate, so do not enter them again in the breakdown.

Edit the imported savings-pot amounts directly and add or remove additional named pots; their monthly contributions are included in the planner's budget and total. The income, spending, savings and mortgage sections show the inputs used by the model. Other imported reference figures remain in the saved data and backups without appearing as editable controls.

The planner uses the earlier model's monthly repayment, affordability, equity and target-age approach, with overpayments handled as described below. Its early repayment charge and residential stamp-duty bands are fixed approximations inherited from the original planner; they are not guaranteed to match a lender, current legislation, location or eligibility. Verify assumptions and figures independently. The imported v25 file contains the embedded defaults, not any separate unsaved browser changes.

The selected monthly overpayment is applied in full as a scenario assumption, even if it exceeds calculated budget headroom. After a move it is added on top of the greater of the current mortgage payment and the new contractual payment. The planner warns if the income and spending entered do not cover that assumption; it does not silently reduce the amount.

Start and end dates can be left blank when they are not known. A contract without an end date has no scheduled end reminder. A loan balance date may specify a month (YYYY-MM) when the exact day is not known.

Lease cards with a recorded balance, monthly payment and payment day show that snapshot and a dashed scheduled-payment estimate. Every point after the snapshot is an assumption, including any past payments; it is not payment history. The graph clamps the last estimate to zero, handles short months, and is omitted when information is missing or the estimate exceeds 600 payments. Payment estimates are also available as text. Settlement quotes are separate dated snapshots.

Loan and mortgage records can include an account number, provider, notes and dated changes to the balance, interest rate, payment or provider. One-off and monthly overpayments can be planned; a later monthly amount of zero stops the plan. The graph compares the plan against the same loan without planned overpayments. The initial balance, rate and monthly payment are the starting point; dated changes must be after the starting balance date. A later balance is a new recorded snapshot, not an estimate.

For mortgages, add a mortgage term end as well as the current rate or deal end to see the agreed period in green and an illustration for the remaining term in grey. The illustration carries the last known rate forward unless another rate is recorded; it is not a forecast of the future rate. Planned overpayments appear as a blue comparison line.

The graph is illustrative: it applies dated changes within their month, calculates nominal annual interest divided by 12, and assumes scheduled payments. A recorded balance replaces the entire calculation for that month. It omits fees, daily accrual and exact payment dates, so figures can differ from the lender. It stops at a known rate end unless a replacement rate starts by the following day, at contract end or after 600 months. Dates on projected points indicate months, not actual payment days.

This add-on stores private contract records in `/data/money.db`. Set a unique API token. Its internal port is not published to the LAN. The health endpoint exposes no financial data; all other endpoints require the token.

The authenticated `POST /import` accepts an object with `contracts` (a list) and `sent` (a mapping of legacy reminder keys to dates). The import is atomic and accepted only when the database is empty. Send both the existing records and reminder history together; keep the originals and verify the imported result before any cutover.

`GET /contracts` returns records with calculated lease projections. Authenticated `PUT /contracts` saves a complete contract by ID; it replaces that record and keeps reminder history. `GET /reminders` lists due reminders excluding imported sent keys. Enable `publish_sensor` to publish a separate `sensor.lifestyle_money_contracts` every hour. It defaults off and never overwrites the legacy sensor. Rows and `md` include the fields needed by the existing dashboard.

Reminder delivery defaults off. To enable it, configure `assistant_url`, `assistant_token`, and `recipient_personas` as a list of `recipient=persona` mappings for every recipient in the private records. Turn on `reminders_enabled` only after the old reminder sender is stopped. Checks run hourly after 08:00 local time. The Assistant must be live: a dry-run response is not considered delivered. Each recipient is recorded before the request; a timeout, error, dry-run or interrupted request leaves an `uncertain` delivery that will not retry automatically. Inspect `GET /deliveries` with the API token. After checking whether the person actually received it, use `POST /deliveries/resolve` with `key`, `recipient` and `resolution` set to `sent` or `retry`. Retrying an actually delivered message will duplicate it. An unmapped recipient prevents that reminder from being sent at all.

## Broker (optional)

Set `broker_url` (the Orchestrator address) and `broker_key` (this add-on's module key) to read the Assistant token and address from the broker. The Orchestrator must also allow this add-on the secret name `ih_assistant_token` (from `ih_assistant.api_token`), and must hold this add-on's registration (`app/manifest.json`, which declares that name). The add-on does not send the registration itself. The broker token is used only when it matches `assistant_token`, or `assistant_token` is empty. If it differs, your options are used and the log says `differs`. The address is taken from the broker only when the token is. With the broker off or not answering, the options are used. The broker is asked only when reminders are on, at each hourly check. Leave both options empty to keep things as they are.

## Moving from the old reminder sender

Before switching, back up the original files and add-on data. Validate locally with `python3 tools/migrate_legacy.py --contracts <path> --sent <path>`; it prints counts only. Stop the legacy sender before taking the final snapshot, so no new sent entry can be missed. Import once with the same command plus `--apply --url <internal-api-url>` and `MONEY_API_TOKEN` in the environment. The tool validates both files, imports atomically, verifies the returned records and reports counts; if interrupted after import, inspect the database before retrying. Verify the new sensor and dashboard before changing the dashboard's entity references and enabling reminders. Preserve the old files and the means to restore the old configuration. Never operate both reminder senders at once.

Projected balances assume scheduled payments were made; settlement quotes are dated snapshots. Requests and financial values are not logged. Back up the add-on data before modifying or uninstalling it.

## Settlement, collection and mileage (0.7.0)
- Settlement date: only available when an early settlement quote is filled in. From that date the balance is £0.
- Collection date: the car is handed back. The mileage allowance stops growing on that date.
- Car leases: miles per year and the excess charge (pence per mile, inc VAT). Leave the charge blank if unknown.
- The published sensor rows add `allowed_miles`, `collected` and `settled` for each contract.

## Propose then confirm (0.8.0)

`POST /contracts/propose` takes contract fields (name and kind needed; id is chosen by Money), checks them with the same rules as `PUT /contracts`, matches an existing contract with the same name and kind (then it is an update that keeps the fields not sent) and returns `action` (create or update), a plain `preview` and a `confirm_code`. Nothing is saved. `POST /contracts/confirm` with `{"confirm_code": ...}` saves it. A code works once, for 15 minutes, and is kept in memory only (lost on restart). At most 20 open proposals.
