#!/bin/bash
# House files add-on. Reads /data/options.json. Exports ONLY /share/files/* and /share/brain.
# DRY_RUN=1 OPTIONS=<file> CONF_OUT=<file> prints the smb.conf and exits (no users, no folders).
set -e
OPTIONS="${OPTIONS:-/data/options.json}"
CONF="${CONF_OUT:-/etc/samba/smb.conf}"
ROOT=/share/files
CAP=$(jq -r '.guest_cap_gb' "$OPTIONS"); DAYS=$(jq -r '.guest_days' "$OPTIONS")
# smb.conf and the login names come from the options (see make_conf.py)
USERS=$(python3 "${MAKE_CONF:-/app/make_conf.py}" "$OPTIONS" "$CONF" "$ROOT")
[ "${DRY_RUN:-0}" = 1 ] && { echo "dry run ok: cap=$CAP days=$DAYS"; exit 0; }
# read-only UI page on the ingress port (answers only the Supervisor gateway); restarted if it ever stops
( while true; do IHF_UI_PORT=8826 python3 /app/ui_server.py >/dev/null 2>&1; sleep 2; done ) &

mkdir -p /var/log/samba "$ROOT"/{family,guest} "$ROOT/_samba_log"; chmod 700 "$ROOT/_samba_log"
for u in $USERS; do mkdir -p "$ROOT/$u"; done
addgroup -S hf_family 2>/dev/null || true
addgroup -S hf_guest 2>/dev/null || true
for u in $USERS guest; do
  id "$u" >/dev/null 2>&1 || adduser -D -H -s /sbin/nologin "$u"
done
for u in $USERS; do adduser "$u" hf_family; adduser "$u" hf_guest; done
adduser guest hf_guest
# passwords: from options only, never printed
set_pw() { printf '%s\n%s\n' "$2" "$2" | smbpasswd -s -a "$1" >/dev/null; }
for u in $USERS; do
  pw=$(jq -r --arg n "$u" '.users[] | select(.name==$n) | .password' "$OPTIONS")
  [ -n "$pw" ] && [ "$pw" != "REPLACE_ME" ] && set_pw "$u" "$pw" || echo "user $u has no password set: login disabled"
done
gpw=$(jq -r '.guest_password' "$OPTIONS")
[ "$gpw" != "REPLACE_ME" ] && set_pw guest "$gpw" || echo "guest has no password set: login disabled"
for u in $USERS; do chown "$u:$u" "$ROOT/$u"; chmod 700 "$ROOT/$u"; done
chown root:hf_family "$ROOT/family"; chmod 2770 "$ROOT/family"
chown root:hf_guest "$ROOT/guest"; chmod 2770 "$ROOT/guest"
chmod 755 "$ROOT"
# clear stray ACL entries (the + on ls -l) that make Apple clients see read-only
for d in $USERS family; do setfacl -R -b "$ROOT/$d" 2>/dev/null || true; done
# guest clean-up every 15 minutes
echo "*/15 * * * * /cleanup.sh $ROOT/guest $DAYS $CAP >> /var/log/cleanup.log 2>&1" > /etc/crontabs/root
crond -b -L /var/log/crond.log
/cleanup.sh "$ROOT/guest" "$DAYS" "$CAP" || true
exec smbd --foreground --no-process-group --debug-stdout
