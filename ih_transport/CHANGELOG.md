# Changelog

## 0.2.1
- New option `api_admin_token` (empty = off). A client that sends it as a bearer token on port 8864 may use every `api/` route the admin page uses (add, change and remove cars and saved items, bus settings, entity list), so the add-on can be set up without the page. `api_token` stays read-only.

## 0.2.0
- Cars are now set up inside Transport (Settings > Cars): add a car, choose a source, suggest and check its entities, turn it on or off. Several cars may share a source. Sources are small files in `app/car_sources/` (vag_connect, bmw_cardata, polestar_api, ha_entities); DOCS.md explains how to add a car or a source and what to change when an integration changes.
- The separate vehicle add-ons (ih_car_*, ih_vehicle_common) and ih_polestar are removed. The Cars page no longer discovers add-ons; it reads the car list in Transport.
- New tables: `cars` in `transport.sqlite`. New API: `GET api/cars/config`, `GET api/cars/suggest`, `POST/PUT/DELETE api/cars/config`.

## 0.1.14
- Restore the page styles. The previous release replaced `ui.css` with the vehicle panel script, so the whole page lost its styling (white on white). The old stylesheet is back, with new styles for the vehicle panel (tabs, card, gauge, tyres, history) that use the shared theme colours.

## 0.1.13
- Discover vehicle adapters and render a shared car panel with supported controls.

## 0.1.12
- Sort weekly bus days in calendar order.

## 0.1.11
- Improve mobile layouts for bus and train information, show train destinations, remove the redundant heading and make navigation tabs span the page.
- Fix bus import after an empty database is created, and explain why a handover is blocked.

## 0.1.10
- Show the existing Transport dashboard bus views and controls in the Buses tab.

## 0.1.9
- Fix Cars dashboard card rendering and add charging-period totals.

## 0.1.8
- Remove the separate Other cars view and use the existing Cars dashboard.

## 0.1.7
- Reuse the Overview Cars dashboard in the Transport Cars tab.

## 0.1.6
- Add a searchable Home Assistant entity picker for transport settings.

## 0.1.5
- Try exchanging a refresh token when the default access setting is rejected.

## 0.1.4
- Cache a public station directory and clarify train authentication errors.

## 0.1.3
- Move transport setup and editing into a dedicated Settings tab.

## 0.1.2
- Show selectable station results and lookup errors in the route editor.

## 0.1.1
- Find train stations by name in searches and saved routes.

## 0.1.0
- Introduce IH Transport with bus migration, Realtime Trains, vehicle and flight views.
