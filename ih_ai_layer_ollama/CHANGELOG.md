# Changelog

## [0.1.6] - 2026-12-07
- Status page: the Check button moved into a burger menu (top right, no shadow) as "Check again". Same shared page as the other add-ons; no other change. (task #505)

## [0.1.5] - 2026-12-01
- New logo and icon (purple house with a brain). No code change.

## [0.1.4] - 2026-11-27
- Move the page to the shadcn/ui look (shared ih_ui) and trim custom styles that fought it.

## [0.1.3] - 2026-11-27
- Add five themes with shared colours and visual details.

## [0.1.2] - 2026-11-27
- Apply the active Intelligent Home appearance across add-ons.

## 0.1.1
- Update the shared Intelligent Home visual theme and components.

## 0.1.0
- First version. Agent of `ih_ai_layer` that calls an Ollama server on ANOTHER machine in the house (general_qa, summarize, vision). It never runs Ollama itself; Ollama must not run on the Raspberry Pi.
- `ollama_url` is EMPTY by default = off: the agent answers `unavailable` at once and registers as not healthy, so the AI layer skips it. Set it when a host is chosen.
- Starts in shadow mode (nothing is sent). Daily cap, kill switch (`STOP` file), no text or picture logging unless `log_payloads`.
