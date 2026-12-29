# Changelog

## [0.2.3] - 2026-12-29
- Refreshed the copies of the shared UI files (`ih-ui.js`, `ih-ui.css`).

## [0.2.2] - 2026-12-28
- The page has the shared menu button (☰) at the top right, with "Check again" in it. No other change.

## [0.2.1] - 2026-12-01
- New logo and icon (purple house with a brain). No code change.

## [0.2.0] - 2026-11-29
- New admin page in the Home Assistant sidebar ("IH · Kokoro"): status, version, model loaded or loading, the voices and their language, default voice and speed, the Wyoming port, a request count and the time of the last request.
- "Try it" box: renders a short phrase (up to 200 characters, a voice from the list, one request every 5 seconds) and plays it in the browser only. It never goes to a speaker. It shares the synthesis lock with Home Assistant requests. Text is never logged.
- The page is served by a small threaded web server on the ingress port (8099), which answers only the Supervisor ingress gateway. The Wyoming server on port 10210 is unchanged.

## [0.1.0] - 2026-11-14
- First version: Kokoro (v1.0 int8 model, kokoro-onnx 0.6.1) as a Wyoming text-to-speech server for Home Assistant. Model and voice files are baked into the image and checked by sha256. Not published on the network; Home Assistant reaches it at `32c8114c-ih-kokoro:10210`. Each spoken line logs how long it took compared with the length of the audio.
