# Changelog

## [0.18.1] - 2026-12-28
- The page has the shared menu button (☰) at the top right, with "Check again" in it. It replaces the preview "Refresh" button. No other change.

## [0.18.0] - 2026-12-28
- The Cooking and IH Displays tokens can now come from the Orchestrator broker (task #823, part of #625). New options `broker_url` and `broker_key`, empty by default: nothing changes until both are set. A broker token is used only when it matches the option or the option is empty; a broker address only when the address option is empty. The log says `broker`, `option` or `differs`, never a value. `image_api_token` stays an option. New `app/manifest.json`. Tested with a fake broker; not tested against the live broker or a display.

## [0.17.0] - 2026-12-25
- The generated wall card now takes its to-do rows and warnings from this add-on (`GET /api/rows` through ingress). It no longer runs the `todo_js` and `urgent_js` scripts. Saved configs that still hold those keys stay valid; the keys are ignored. Generate the card again to use this.
- The card says so when rows or warnings cannot be read, instead of showing an empty list.
- Fix: an active bus alert from IH Displays no longer makes every warning be dropped.

## [0.16.1] - 2026-12-24
- Add a read-only `GET /api/rows` route on the ingress port. It returns the shared to-do rows and alerts (the same ones the Kindle shows), read through the add-on, so a dashboard card needs no token. Nothing else changes; the wall card still uses its current config.

## [0.16.0] - 2026-12-13
- Add a wall card generator: a generic card template plus a stored, importable wall card config (rules, people, tap actions) with a JSON edit box on the admin page. It only builds the card text and a preview; nothing is deployed to Home Assistant.

## [0.15.1] - 2026-12-10
- Add icon, logo and `options.example.json` (clean-install check). No code change.

## [0.15.0] - 2026-12-04
- Add an optional hourly scenic wallpaper job (off by default): one 1920x1080 JPEG plus JSON in the config www folder, same file names and JSON as the old host script; the last good image is kept on any failure. Maps the config folder.

## [0.14.5] - 2026-12-01
- Preview and serve a selected wall display profile; show only the current renderer in the admin page.

## [0.14.4] - 2026-11-27
- Move the page to the shadcn/ui look (shared ih_ui) and trim custom styles that fought it.

## [0.14.3] - 2026-11-27
- Add five themes with shared colours and visual details.

## [0.14.2] - 2026-11-27
- Apply the active Intelligent Home appearance across add-ons.

## 0.14.1
- Update the shared Intelligent Home visual theme and components.

## 0.14.0

- Add an opt-in compatibility proxy for legacy display clients with fallback to the existing image.

## 0.13.0

- Match the existing television layout with large date, weather, tasks and optional local background and profile pictures.

## 0.12.0

- Add an optional authenticated PNG endpoint for the app-owned display preview.
- Include optional read-only active media and binary overlay sources in the preview.
- Import validated private source mappings through admin ingress without a restart.

## 0.11.0

- Add an optional authenticated compatibility image endpoint and more weather details.

## 0.10.0

- Add current forecast conditions and daily high/low predictions to the weather preview.

## 0.9.0

- Add an optional read-only hourly forecast preview with a fallback source and unavailable state.

## 0.8.0

- Add an optional read-only urgent alert banner to the wall preview.

## 0.7.0

- Highlight urgent items in the shared task preview without changing their source order.

## 0.6.0

- Read the shared task feed, including the optional dishwasher task.

## 0.5.1

- Label the task preview as selected sources so an empty partial migration is not presented as a complete task list.

## 0.5.0

- Optionally show configured shared display messages in the task preview.

## 0.4.0

- Combine an optional structured task feed with a to-do list and show when a source is unavailable.

## 0.3.0

- Add a side-by-side, profile-sized display rendering prototype using configured read-only Home Assistant data.

## 0.2.0

- Optionally read a wall profile from IH Displays without depending on it for picture preview.

## 0.1.1

- Use published prebuilt images for installation and updates.

## 0.1.0

- Add a private wall-display picture preview with the last successful frame retained during temporary source failures.
