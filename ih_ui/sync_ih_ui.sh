#!/bin/sh
set -eu
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
CHECK=0
SHARED_ONLY=0
for arg in "$@"; do
  case "$arg" in
    --check) CHECK=1 ;;
    --shared-only) SHARED_ONLY=1 ;;
    *) echo "unknown option: $arg" >&2; exit 2 ;;
  esac
done
found=0
# copy_one SRC DST LABEL: copy, or in --check mode fail when DST is missing or differs.
copy_one() {
  if [ "$CHECK" -eq 1 ]; then
    cmp -s "$1" "$2" || { echo "stale or missing: $3"; exit 1; }
  else
    cp "$1" "$2"
  fi
}
for dir in "$ROOT"/ih_*/app/ui; do
  [ -d "$dir" ] || continue
  found=1
  rel=${dir#"$ROOT"/}
  for pair in "tokens.css:ih-ui.css" "components.js:ih-ui.js"; do
    src=${pair%%:*}; dst=${pair#*:}
    copy_one "$ROOT/ih_ui/$src" "$dir/$dst" "$rel/$dst"
  done
  # Optional components are synced only to add-ons that explicitly adopt them.
  for pair in "entity-picker.js:ih-entity-picker.js" "entity-picker.css:ih-entity-picker.css"; do
    src=${pair%%:*}; dst=${pair#*:}
    if [ -f "$dir/$dst" ]; then copy_one "$ROOT/ih_ui/$src" "$dir/$dst" "$rel/$dst"; fi
  done
  # Section tabs (IH Tasks pages) are synced only to add-ons that copied them in.
  for pair in "section-tabs.js:ih-section-tabs.js" "section-tabs.css:ih-section-tabs.css"; do
    src=${pair%%:*}; dst=${pair#*:}
    if [ -f "$dir/$dst" ]; then copy_one "$ROOT/ih_ui/$src" "$dir/$dst" "$rel/$dst"; fi
  done
  # IH page components (ih-table, ih-filter-panel, ...) are synced only to add-ons that copied them in.
  for pair in "elements.js:ih-elements.js" "elements.css:ih-elements.css"; do
    src=${pair%%:*}; dst=${pair#*:}
    if [ -f "$dir/$dst" ]; then copy_one "$ROOT/ih_ui/$src" "$dir/$dst" "$rel/$dst"; fi
  done
  # Pages marked "page": "status" in ui.json use the shared status page template.
  if [ "$SHARED_ONLY" -eq 0 ] && [ -f "$dir/ui.json" ] && grep -q '"page"[[:space:]]*:[[:space:]]*"status"' "$dir/ui.json"; then
    for pair in "status-page.html:index.html" "status-page.js:ui.js" "status-page.css:ui.css" "patterns.css:ih-patterns.css"; do
      src=${pair%%:*}; dst=${pair#*:}
      copy_one "$ROOT/ih_ui/$src" "$dir/$dst" "$rel/$dst"
    done
  # Other optional patterns are adopted explicitly; do not alter unrelated add-ons.
  elif [ -f "$dir/ih-patterns.css" ]; then
    copy_one "$ROOT/ih_ui/patterns.css" "$dir/ih-patterns.css" "$rel/ih-patterns.css"
  fi
done
[ "$found" -eq 1 ] || { echo "no add-on app/ui targets found"; exit 1; }
echo "IH UI assets $([ "$CHECK" -eq 1 ] && echo checked || echo synced)"
