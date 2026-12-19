# Changelog

## 1.0.1

- **Changed** — automated dependency update (Renovate).

## 1.0.0 (2026-12-17)

Initial release.

- **New:** soju 0.11 IRC bouncer (Alpine 3.25), IRC over TLS only on port 6697
- **New:** users from the add-on options, created once and never changed afterwards; passwords are stored hashed and never appear on a command line or in the log
- **New:** certificate from `/ssl` or a self-signed one (825 days, the most macOS accepts; renewed 30 days before expiry)
- **New:** users, networks and messages in one SQLite database in the add-on's own storage, with cold Home Assistant backups
- **New:** optional message expiry, and trusted proxies for the client address
- **New:** `test/smoke.py`, a Docker-based end-to-end check against a real IRC server
