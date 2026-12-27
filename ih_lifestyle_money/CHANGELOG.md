# Changelog

## [0.9.0] - 2026-12-27
- New optional `broker_url` and `broker_key` options: the Assistant token and address are asked from the Orchestrator broker first (secret name `ih_assistant_token`). The broker token is used only when it matches `assistant_token`, or that option is empty. Otherwise, and when the broker is off or gives no answer, the options are used as before. The log says only `broker`, `option` or `differs`. The add-on's own `api_token` does not change.

## [0.8.3] - 2026-12-24
- Fix: a renewed contract (end date moved on) is reminded again. Before, the first term's reminder stopped every later one. Moving an end date by up to 14 days still counts as the same term. Existing reminder history is kept, including for contracts already renewed before this update. Terms are kept in a new table, so rolling back to 0.8.2 still works with the same database.

## [0.8.2] - 2026-12-10
- Add icon, logo and `options.example.json` (clean-install check). No code change.

## [0.8.1] - 2026-12-07
- Page standard (task #503): heading with a burger tools menu (planner backup), section tabs use the shared `ihTabs` helper. Shared UI copies refreshed.

## [0.8.0] - 2026-12-05
- New `POST /contracts/propose` (dry run: checks the fields, finds an existing contract with the same name and kind, returns a preview and a 15-minute single-use confirm code; saves nothing) and `POST /contracts/confirm` (saves only with that code). Task #498.

## [0.7.0] - 2026-12-02
- Contracts can have a settlement date (needs a settlement figure): from that date the balance is £0 and graphs drop to 0.
- Contracts can have a collection date: the car shows as collected and the mileage allowance stops growing.
- Car leases can hold miles per year and an excess mileage charge (pence per mile, inc VAT). The published rows include the allowed miles so far.

## [0.6.8] - 2026-11-28
- Move the page to the shadcn/ui look (shared ih_ui) and trim custom styles that fought it.

## [0.6.7] - 2026-11-27
- Add five themes with shared colours and visual details.

## [0.6.6] - 2026-11-27
- Apply the active Intelligent Home appearance across add-ons.

## 0.6.5
- Update the shared Intelligent Home visual theme and components.

## 0.6.4

- Group planner income, spending, savings and mortgage inputs by purpose, explain unfamiliar terms and allow new savings pots to be added.

## 0.6.3

- Apply the selected monthly overpayment in full before and after a move, and warn when the entered budget cannot support it.

## 0.6.2

- Show the savings-pot monthly total and let planner spending be itemised as bills, loans, car payments or other costs, with optional start and end months.

## 0.6.1

- Redesign the move planner around the target balance, mortgage journey, moving costs and grouped, interactive assumptions.

## 0.6.0

- Add a move planner with private SQLite storage, JSON import and backup, editable assumptions and a mortgage/equity projection.

## 0.5.1

- Show the agreed mortgage deal in green and the remaining-term illustration in grey, with planned overpayments in blue.

## 0.5.0

- Record account details and dated loan changes, and compare planned one-off or monthly overpayments against a projection without them.

## 0.4.1

- Put the add action beside the selected section and name it for the kind of record.
- Expand insurance cards to show recorded policy details, including optional provider, policy number and cover notes.

## 0.4.0

- Add interest rates and illustrative loan and mortgage balance graphs.

## 0.3.3

- Show a labelled scheduled-payment projection on eligible lease cards.

## 0.3.2

- Make contract type a dropdown while retaining custom types.

## 0.3.1

- Support contracts with unknown dates and show dated loan balances without applying lease calculations.

## 0.3.0

- Add an admin-only Money page for viewing and editing private contracts.

## 0.2.1

- Build and use prebuilt images for both supported architectures.

## 0.2.0

- Publish dashboard-compatible contract progress and provide a checked legacy migration tool.
- Add optional per-recipient reminder delivery with durable uncertain-delivery review.

## 0.1.0

- Add private contract records, balance projections and an authenticated migration endpoint.
- Preserve legacy reminder history during import; reminder delivery remains with the existing owner.
