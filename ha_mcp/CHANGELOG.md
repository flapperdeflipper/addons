# Changelog

## 1.4.10

- **Changed** — automated dependency update (Renovate).

## 1.4.9

- **Changed** — automated dependency update (Renovate).

## 1.4.8

- **Changed** — automated dependency update (Renovate).

## 1.4.7

- **Changed** — automated dependency update (Renovate).

## 1.4.6

- **Changed** — automated dependency update (Renovate).

## 1.4.5

- **Changed** — automated dependency update (Renovate).

## 1.4.4

- **Security** — cross-spawn 7.1.2 and, for the tests only, vite 8.4.4. The
  cross-spawn advisories (GHSA-ghv9-86vm-4v8m, GHSA-m6qr-m48x-3xhh,
  GHSA-w3gc-668g-rf8f) only affect Windows; vite (GHSA-p4f5-76q4-ffq7) is not
  in the image.

## 1.4.3

- **Changed** — automated dependency update (Renovate).

## 1.4.2

- **Changed** — automated dependency update (Renovate).

## 1.4.1

- **Changed** — automated dependency update (Renovate).

## 1.4.0

- **Changed** — the MCP endpoint moves from 8927 to 8931, in the container
  and on the host. Music Assistant's Sendspin server needs 8927 on the host
  network; with this add-on publishing it, Sendspin's internal websocket got
  this server's 404. Point clients at `http://<home-assistant>:8931/mcp`. A
  host port changed by hand in the Network settings keeps overriding the
  default.

## 1.3.2

- **Changed** — automated dependency update (Renovate).

## 1.3.1

- **Changed** — automated dependency update (Renovate).

## 1.3.0

- **Changed** — secrets are names only. `esphome_secrets` lists names and
  reports whether one exists (`list`, `exists`); `fingerprint`, `set` and
  `update` are gone. `esphome_api_key` only reports whether a key resolves:
  no SHA-256 fingerprint and no `set_secret` rotation.
- **Changed** — `write_config_safe` and the ESPHome file tools refuse
  `secrets.yaml` and its copies (`secrets.yml`, `secrets_*.yaml`,
  `secrets.yaml.bak.*`) in any directory.

## 1.2.3

- **Changed** — automated dependency update (Renovate).

## 1.2.2

- **Changed** — automated dependency update (Renovate).

## 1.2.1

- **Changed** — automated dependency update (Renovate).

## 1.2.0

- **Changed:** built on Home Assistant's Debian base with only what the server
  runs (Node 24.21.0, hab, zigporter, Chromium) instead of the shared
  agent-base image, which goes away. No change to the tools.

## 1.1.0

- **Added:** `mqtt_publish` accepts `verify: true` — the server subscribes to
  the exact topic on Home Assistant's own MQTT connection, waits for the
  broker to confirm the subscription, publishes, and checks the window for
  the echo, reporting `verified` in the result. This is the reliable way to
  test the MQTT publish path from an agent session: the obvious alternative
  (separate `mqtt_listen` + `mqtt_publish` tool calls) cannot observe its own
  publish, because tool requests serialize and the listen window always
  finishes before the publish fires — three false "routing is broken"
  conclusions during the mosquitto 2.1.4 upgrade verification were caused by
  exactly this.
- **Changed:** `mqtt_listen` gained an internal `onSubscribed` hook (fires
  when the broker confirms the subscription); `mqtt_publish`'s tool
  description documents the verify option and the loopback gotcha.

## 1.0.2

- **Changed** — automated dependency update (Renovate).

## 1.0.1

- The self-update guard's fallback (used when Supervisor doesn't report this
  add-on's slug) matches `ha_mcp` instead of the removed OpenCode add-on's
  slug, so `update_component` refuses to update this add-on mid-request.
- Comments describe MCP clients on other hosts instead of sibling add-ons.

## 1.0.0

- The Home Assistant MCP server from the OpenCode add-on as its own add-on:
  streamable HTTP on 8927 with a bearer token, tool profile `deployed` (every
  tool except configuration writes), configuration directory read-only. For
  agents that run outside Home Assistant.
