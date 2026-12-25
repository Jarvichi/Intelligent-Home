# Files

Per-person Samba file shares on the Home Assistant device: one private share for each login, a `family` share, a `guest` share and a `brain` share for the owner only.

## Set-up

1. Install the add-on and open its **Configuration** tab. See `options.example.json` for the shape.
2. Change every `REPLACE_ME` password. Until you do, that login stays off, so the add-on starts safe.
3. Set `allow_hosts` to the networks that may connect (default: the home network range).
4. Start the add-on. The test port is 4451; move to the standard Samba port only after any older share is stopped.
5. Open the add-on panel to see connections, shares and logins.

## Options

- `allow_hosts`: list of networks that may connect.
- `guest_cap_gb`: size limit of the guest share (1 to 50 GB).
- `guest_days`: days before guest files are cleaned up (1 to 365), counted from when the file arrived on the share (or was last changed there), not from the file's own date. The size limit removes the earliest arrivals first.
- `users`: list of `name` and `password`. Each name (lower-case letters, digits, underscore) gets a private share and a login. The names `guest`, `family`, `brain`, `global` and `root` are not allowed.
- `brain_user`: the one login that may open the `brain` share. Leave empty to turn the brain share off.
- `guest_password`: password for the guest login.

## Notes

- Passwords are options of this add-on; none is stored in the repository.
- Version history: [CHANGELOG.md](CHANGELOG.md).
