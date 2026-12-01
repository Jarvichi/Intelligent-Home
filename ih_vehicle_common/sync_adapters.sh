#!/bin/sh
set -eu
root=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
mode=${1:-}
[ -z "$mode" ] || [ "$mode" = "--check" ] || { echo 'Usage: sync_adapters.sh [--check]' >&2; exit 2; }
copy_one() {
  if [ "$mode" = '--check' ]; then
    cmp -s "$1" "$2" || { echo "Stale adapter file: $2" >&2; exit 1; }
  else
    cp "$1" "$2"
  fi
}
for slug in ih_car_mini ih_car_vw ih_car_vauxhall ih_car_polestar; do
  for file in main.py vehicle.py ihlib/ha.py ihlib/__init__.py ui/index.html ui/ui.css ui/ui.js ui/ih-ui.css ui/ih-ui.js ui/ih-entity-picker.css ui/ih-entity-picker.js; do
    copy_one "$root/ih_vehicle_common/app/$file" "$root/$slug/app/$file"
  done
done
printf 'Vehicle adapter files %s\n' "${mode:---synced}"
