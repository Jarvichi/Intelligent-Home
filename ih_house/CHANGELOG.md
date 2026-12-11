# Changelog

## [0.2.0] - 2026-12-11
- UI style guide pass. Removed the Prototype banner. The status chip shows only when something needs attention. Each item under "Needs a look" has an Open button for the tab that fixes it. Status tags carry an icon as well as colour. Batteries: sortable column headers, list header "Showing x of y batteries", "Reset filters" wording, and each battery is a card on a phone instead of hidden columns.
- Reused: ih-nav, ihFilter, ih-ui tokens. New: none shared; page-local card layout for the battery table only (phone cards are not in the shared library yet).

## [0.1.0] - 2026-12-11
- First prototype. Tabs come from one registry (`TABS` in app/house.py): Status, Heating, Where, Batteries, Security, Energy (placeholder sources), Networks (Zigbee from link-quality entities; WiFi, Thread, Matter are labelled placeholders).
- Batteries is a port of the Jobs page (forecast with filters, audit with row expand, 14 stock steppers, swap log). The Jobs page is untouched.
