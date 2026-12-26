# Changelog

## [0.3.2] - 2026-12-26
- The page has the shared menu button (☰) at the top right, with "Check again" in it. No other change.

## [0.3.1] - 2026-12-24
- Fix: the guest clean-up aged files by their modification date, so a freshly copied old photo or document was deleted within 15 minutes. Age and size-cap order now use the time the file arrived on the share (change time). Files already there are aged from their last change on the share.

## [0.3.0] - 2026-12-13
- The login names are now the `users` option (any lower-case names) instead of three names fixed in the code; the example uses `person_a` and `person_b`. New option `brain_user` names the one login that may open the `brain` share (empty = no brain share). The share config is built by `app/make_conf.py`, with tests. Existing installs: set `brain_user` after updating or the brain share goes away.

## [0.2.8] - 2026-12-10
- Add `DOCS.md` and `options.example.json` (clean-install check). No code change.

## [0.2.7] - 2026-12-07
- New Filters button with search and a share-access field for connections, shares and logins, with a count (UI standard slice 3, task #504).

## [0.2.6] - 2026-12-01
- New logo and icon (purple house with a brain). No code change.

## [0.2.5] - 2026-11-27
- Add five themes with shared colours and visual details.

## [0.2.4] - 2026-11-27
- Apply the active Intelligent Home appearance across add-ons.

## [0.2.3] - 2026-11-27
- Update the shared Intelligent Home visual theme and components.

## [0.2.2] - 2026-11-25

### Added
- IH · Files page in the Home Assistant sidebar (read-only): running state and version, shares with their folders and read-only/read-write access by person, login names (never passwords or hashes), who is connected now (smbstatus), free space on the data volume and the SMB port.
- Small threaded Python server (stdlib only) on ingress port 8826; it answers only the Supervisor gateway. `python3` added to the image.
- Sharing itself is unchanged (same smb.conf, same users, same port mapping).

## [0.2.1] - 2026-11-14

### Fixed
- Image build failed: Alpine 3.20 has no `samba-vfs-modules` package. The vfs modules (`fruit`, `streams_xattr`, `catia`) ship in `samba-server`, so the package is no longer requested.

## [0.2.0] - 2026-11-14

### Added
- First IH release, ported from the local House files add-on 0.1.7.
- Apple settings: `vfs objects = catia fruit streams_xattr`, `fruit:metadata = stream`, `fruit:model = MacSamba`, `ea support = yes`.
- `setfacl -R -b` on the login folders and `family` at start.
- `samba-vfs-modules` and `acl` packages in the image.
