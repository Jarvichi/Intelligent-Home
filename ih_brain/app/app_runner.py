"""Runs a .tsx/.jsx file from the brain as a sealed page: one self-contained document, nothing fetched.

The page holds only the app's own source and the bundled libraries. Its CSP header sandboxes it (opaque origin, so no
cookies, storage or access to the Brain page) and allows no network requests. Because a sandboxed frame cannot send the
ingress cookie, the libraries are written into the page instead of being loaded from separate URLs.
"""
import json
import re
from pathlib import Path

LIB_DIR = Path(__file__).resolve().parent / "apprunner"
LIBS = ("react.production.min.js", "react-dom.production.min.js", "babel.min.js")
TYPES = {".tsx": "text/plain", ".jsx": "text/plain"}
MAX_APP = 1024 * 1024
CSP = ("sandbox allow-scripts; default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval'; style-src 'unsafe-inline'; "
       "img-src data: blob:; font-src data:; connect-src 'none'; frame-src 'none'; worker-src 'none'; object-src 'none'; "
       "form-action 'none'; base-uri 'none'; webrtc 'block'; frame-ancestors 'self'")

# Runs before the app. CSP does not cover WebRTC in every browser, so the constructors are removed as well.
BOOT = """(function () {
  var out = document.getElementById("err");
  function show(x) { out.textContent = String((x && (x.message || x)) || "The app stopped with an error."); }
  window.addEventListener("error", function (e) { show(e.error || e.message); });
  ["RTCPeerConnection", "webkitRTCPeerConnection", "RTCDataChannel"].forEach(function (k) {
    try { Object.defineProperty(window, k, {value: undefined, configurable: false, writable: false}); } catch (_) {}
  });
  window.ihRunApp = function (source, name) {
    try {
      var code = Babel.transform(source, {filename: name, presets: ["react", ["typescript", {isTSX: true, allExtensions: true}]],
        plugins: ["transform-modules-commonjs"]}).code;
      var libs = {"react": React, "react-dom": ReactDOM, "react-dom/client": ReactDOM};
      var need = function (m) {
        if (Object.prototype.hasOwnProperty.call(libs, m)) return libs[m];
        throw new Error('Cannot run: this file imports "' + m + '". Only React is available here.');
      };
      var module = {exports: {}};
      new Function("require", "module", "exports", "React", code)(need, module, module.exports, React);
      var App = module.exports.default;
      if (!App) throw new Error("Cannot run: the file has no default export.");
      ReactDOM.createRoot(document.getElementById("root"), {onRecoverableError: show}).render(React.createElement(App));
    } catch (x) { show(x); }
  };
})();"""

HEAD = ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta http-equiv="x-dns-prefetch-control" content="off">'
        '<meta name="viewport" content="width=device-width,initial-scale=1"><title>App</title>'
        '<style>body{margin:0;background:#fff;color:#111;font-family:system-ui,sans-serif}'
        '#err{white-space:pre-wrap;color:#b00020;padding:0 12px;font:13px/1.4 ui-monospace,monospace}</style></head>'
        '<body><div id="root"></div><div id="err" role="alert"></div>')


def script_string(text):
    """A JavaScript string literal that cannot end the surrounding <script> element."""
    return json.dumps(text).replace("<", "\\u003c")


def page(source, name):
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name)
    parts = [HEAD]
    parts += ["<script>%s</script>" % (LIB_DIR / lib).read_text(encoding="utf-8") for lib in LIBS]
    parts.append("<script>%s</script>" % BOOT)
    parts.append("<script>ihRunApp(%s,%s)</script></body></html>" % (script_string(source), script_string(name)))
    return "".join(parts)


def app_title(path):
    stem = re.sub(r"^\d+-", "", Path(path).stem).replace("-", " ").replace("_", " ").strip()
    return stem[:1].upper() + stem[1:] if stem else Path(path).name


def list_apps(base):
    root = Path(base).resolve()
    rows = []
    for f in root.rglob("*"):
        if f.suffix.lower() not in TYPES:
            continue
        rel = f.relative_to(root).as_posix()
        real = f.resolve()
        if any(p.startswith(".") for p in rel.split("/")) or not real.is_file() or root not in real.parents:
            continue
        rows.append({"path": rel, "title": app_title(rel)})
    return sorted(rows, key=lambda r: (r["title"].casefold(), r["path"]))
