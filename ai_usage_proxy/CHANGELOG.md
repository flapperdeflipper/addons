# Changelog

## 2.3.0

- **Fixed:** a Reset sensor turned unavailable whenever its window had no reset time, although the reading was current (Claude's 5-hour window while no session runs, both z.ai windows always). It reads unknown now; unavailable is left for a provider without a current reading or a window that is gone
- **Fixed:** z.ai reset times: the Monthly MCP quota's `nextResetTime` (epoch milliseconds) fills its Reset sensor and dashboard row
- **Add:** whether a window runs: `active` in each window of the JSON state, retained topic `ai/usage/<provider>/windows/<id>/active` (`true`/`false`) and a `<provider> <window> Active` binary sensor for rolling windows. A rolling window is active once it has a reset time or usage above 0%; calendar windows always are
- **Changed:** the dashboard shows a window that waits for first use with its full length, for example `Resets in 5h 0m (not active)`
- **Removed:** `bucket_id` from the windows in the JSON state; it was always `default`

## 2.2.2

- **Changed:** internal restructuring with no change to MQTT topics, payloads, Home Assistant entities or the dashboard: typed provider views and options, window definitions separate from readings, and the MQTT side split into broker lookup, topic names, payloads, discovery and retained-topic tracking. Home Assistant receives every discovery config once more after the upgrade (same content, new key order)

## 2.2.1

- **Fixed:** the dashboard's links take the standard `X-Forwarded-Prefix` header that Home Assistant Ingress sends since 2026.12; `X-Ingress-Path`, which Ingress stops sending in 2027.12, stays as the fallback for older versions

## 2.2.0

- **Removed:** the OpenAI / Codex provider. This add-on ships Claude and z.ai only: no OpenAI card, no `ai/usage/openai/*` topics and no OpenAI Home Assistant entities
- **Breaking:** a display subscribed to `ai/usage/openai/...` has to drop that feed
- The bundled Codex account service binary is gone from the image. A connected OpenAI card polled it every `poll_interval`, which is why the add-on resolved `chatgpt.com` around the clock
- **Changed:** at start, the credentials the OpenAI card had stored (`/data/providers/openai/`) are deleted, and the retired provider's retained MQTT topics and Home Assistant discovery configs are cleared from the broker

## 2.1.6

- **Changed** — automated dependency update (Renovate).

## 2.1.5

- **Fixed** — the image now really uses Python 3.14: 2.1.4 bumped only the Dockerfile default, while the builder takes `build.yaml`'s `build_from` and kept shipping `3.13-alpine3.21`. Both now pin `amd64-base-python:3.14-alpine3.24`.

## 2.1.4

- **Changed** — Python 3.14 base image (`amd64-base-python:3.14-alpine3.21`) (Renovate #308).

## 2.1.3

- **Fixed:** `<provider>/last_update` (and the Last Update sensor and the dashboard age) only advanced on a successful fetch, so unchanged usage throttled by the endpoint (Claude's usage endpoint answers 429 while nothing changed) eventually turned every display red - a completed round that is throttled while a reading is held now re-confirms the reading, and `last_update` means "confirmed current at" instead of "fetched at"
- **Change:** rate-limit backoff is capped at 600s (a longer `Retry-After` is honoured only up to that cap) and discovery `expire_after` is at least 900s, so confirmed readings keep Home Assistant sensors alive between throttled rounds

## 2.1.2

- **Fixed:** the process status sensor showed `starting` for the whole uptime - it now publishes `ok` once connect-time bootstrap (discovery + view republication) finishes; `proxy offline` via the last will is unchanged
- **Fixed:** doubled entity name `AI Usage Proxy AI Usage Proxy Status` - the discovery name is now plain `Status`, which the device-name prefix completes to `AI Usage Proxy Status`

## 2.1.1

- **Add:** per-provider diagnostic sensors - `<provider> Status` (`ai/usage/<provider>/status`), `<provider> Last Update` (timestamp, null-safe template), and a `<provider> Online` connectivity binary sensor (`ai/usage/<provider>/availability`) - so every published topic has a Home Assistant entity

## 2.1.0

- **Breaking:** the process last will and status moved from the legacy `claude/usage/status` to `ai/usage/status` (the shared `ai_topic_prefix` root)
- **Breaking:** removed the `topic_prefix` option and the `claude/usage/*` compatibility topics; Claude publishes only `ai/usage/claude/*` like every other provider
- **Breaking:** Claude session/weekly sensors now use the `ai_usage_proxy_*` identity (window-based, like OpenAI/z.ai) instead of the preserved `claude_usage_proxy_*` entities; stale legacy topics and discovery messages are cleared from the broker automatically from the publish inventory
- **Add:** `AI Usage Proxy Status` diagnostic sensor on `ai/usage/status`, replacing `Claude Proxy Status`

## 2.0.1

- **Fixed:** reset-time sensors raised a Home Assistant template error (`int got invalid input 'None'`) on every publish while a provider reports `resets_at: null` (z.ai does until a reset time is known); discovery value templates now render the string `None` so the sensor reads as unknown without logging, instead of relying on availability alone - HA renders `value_template` for every state payload even when the entity is offline.

## 2.0.0

- Rename Claude Usage Proxy to AI Usage Proxy, with one modular application for Claude, OpenAI/Codex, and z.ai connections.
- Add a responsive Ingress dashboard with provider cards, usage bars, reset times, and separate connection panels. Every percentage means **used**.
- Preserve Claude OAuth renewal, legacy MQTT topics, and Home Assistant discovery identities; migrate existing private token files.
- Add managed OpenAI device login and subscription quota polling through a checksum-pinned Codex account service.
- Add z.ai Coding Plan key validation and confirmed legacy quota mappings; report unverified current credit formats explicitly as unsupported.
- Isolate provider polling, credential actions, errors, backoff, and stale readings. Add provider-specific MQTT topics, retained cleanup, and availability.
- Add regression, HTTP, subprocess, and optional browser tests.
- Log INFO and below to stdout and only warnings and errors to stderr, so Docker's journald driver no longer files routine messages at error priority.
- The slug changes to `ai_usage_proxy`; follow the README migration steps for an existing installation.

## 1.0.6

- **Fixed:** refuse to start (or degrade loudly) when an option is still a literal `!secret …` reference — a secrets.yaml key was missing at container start; a reference string must never be used as a credential
- enforced in the options parser for every string option

## 1.0.5

- **Fix**: find the Supervisor token under both `SUPERVISOR_TOKEN` and the legacy `HASSIO_TOKEN` name, in the environment or in s6's `/run/s6/container_environment/` - the base image's s6-overlay runs CMD without the Docker env, which silently broke MQTT service discovery.

## 1.0.4

- **Fix**: Ingress URLs - the renewal form posted to an absolute path that escaped the Ingress prefix (both `/api/hassio_ingress/...` and `/app/...`) and 404'd; internal links now honour `X-Ingress-Path`.
- **Diagnostics**: MQTT service discovery failures were silent; the add-on now reports whether `SUPERVISOR_TOKEN` exists and what `/services/mqtt` answers (throttled to once per 30s).
- **Add**: store icon + logo (Claude asterisk).

## 1.0.3

- **Fix**: renewal exchange rejected with "Invalid request format" - the Claude token endpoint requires the OAuth `state` to equal the PKCE code verifier (as the CLI does), not an independent random state.

## 1.0.2

- **Fix**: image namespace is `flapperdeflipper/addon-claude-usage-proxy` (CI publishes under the GitHub org, not `fliphess/`).

## 1.0.1

- **Fix**: option schema must not use spaces inside `int(min,max)` - the Supervisor rejected the add-on's config with `int(1, 65535)?`.

## 1.0.0

- **Initial release.** Central Claude usage poller replacing the per-device OAuth flow of the ESPHome `claude_usage` component.
- **Single-page browser renewal** via Ingress using the Claude Code authorization-code + PKCE flow; one renewal covers all displays.
- **Central token loop**: refreshes and rotates access/refresh tokens before expiry, persisted in `/data/tokens.json`.
- **MQTT metrics**: retained session/week percentages, reset epochs, status and last-update under `claude/usage/*`, with optional Home Assistant discovery sensors.
- **Force-refresh command topic** `claude/usage/command/refresh` so device buttons can trigger an immediate poll.
