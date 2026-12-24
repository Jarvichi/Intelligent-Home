#!/bin/sh
# Guest folder clean-up. Usage: cleanup.sh <dir> <max_days> <cap_gb>
# 1) delete files that arrived more than max_days ago  2) delete the earliest arrivals until size <= cap  3) remove empty folders
# Age is the change time (ctime), set by this machine when a file arrives. The modification time is not used:
# phones and computers keep the original date on a copy, so a new upload of an old photo would be deleted at once.
DIR="$1"; DAYS="$2"; CAP_GB="$3"
[ -d "$DIR" ] || { echo "no such dir: $DIR" >&2; exit 1; }
case "$DIR" in /|""|/share|/share/) echo "refusing: $DIR" >&2; exit 1;; esac
CAP_BYTES=$(( CAP_GB * 1073741824 ))
[ -n "$CAP_BYTES_OVERRIDE" ] && CAP_BYTES="$CAP_BYTES_OVERRIDE"
NOW="${NOW_OVERRIDE:-$(date +%s)}"
CUTOFF=$(( NOW - (DAYS + 1) * 86400 ))   # whole days, rounded down, more than DAYS
find "$DIR" -type f -exec sh -c '
  cut=$1; shift
  for f; do t=$(stat -c %Z "$f") && [ "$t" -le "$cut" ] && rm -f -- "$f"; done
  :' sh "$CUTOFF" {} +
used() { find "$DIR" -type f -exec stat -c '%s' {} + 2>/dev/null | awk '{s+=$1} END{print s+0}'; }
U=$(used)
if [ "$U" -gt "$CAP_BYTES" ]; then
  find "$DIR" -type f -exec stat -c '%Z %s %n' {} + | sort -n | while read -r _t S F; do
    [ "$U" -le "$CAP_BYTES" ] && break
    rm -f -- "$F" && U=$(( U - S ))
  done
fi
find "$DIR" -mindepth 1 -type d -empty -delete
echo "cleanup done: $(used) bytes left in $DIR"
