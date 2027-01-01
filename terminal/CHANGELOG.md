## 2.2.31

- **Changed** — automated dependency update (Renovate).

## 2.2.30

- **Changed** — automated dependency update (Renovate).

## 2.2.29

- **Changed** — automated dependency update (Renovate).

## 2.2.28

- **Changed** — automated dependency update (Renovate).

## 2.2.27

- **Changed** — automated dependency update (Renovate).

## 2.2.26

- **Changed** — automated dependency update (Renovate).

## 2.2.25

- **Changed** — automated dependency update (Renovate).

## 2.2.24

- **Changed** — automated dependency update (Renovate).

## 2.2.23

- **Changed** — automated dependency update (Renovate).

## 2.2.22

- **Changed** — automated dependency update (Renovate).

## 2.2.21

- **Changed** — automated dependency update (Renovate).

## 2.2.20

- **Changed** — automated dependency update (Renovate).

## 2.2.19

- **Changed** — automated dependency update (Renovate).

## 2.2.18

- **Changed** — automated dependency update (Renovate).

## 2.2.17

- **Changed** — automated dependency update (Renovate).

## 2.2.16

- **Changed** — automated dependency update (Renovate).

## 2.2.15

- **Changed** — automated dependency update (Renovate).

## 2.2.14

- **Removed** — the agent guard's `chattr -i` rule (Claude Code hook and OpenCode policies): the protection it guarded is gone.

## 2.2.13

- **Changed** — automated dependency update (Renovate).

## 2.2.12

- **Changed** — automated dependency update (Renovate).

## 2.2.11

- **Changed** — automated dependency update (Renovate).

## 2.2.10

- **Changed** — automated dependency update (Renovate).

## 2.2.9

- **Changed** — automated dependency update (Renovate).

## 2.2.8

- **Changed** — automated dependency update (Renovate).

## 2.2.7

- **Changed** — automated dependency update (Renovate).

## 2.2.6

- **Changed** — automated dependency update (Renovate).

## 2.2.5

- **Changed** — automated dependency update (Renovate).

## 2.2.4

- **Fixed** — the agent guard hook no longer reads a quoted regex as a glob (`grep -E '^x.*(a|b)'`: `.*` is not "every dotfile"), and ignores what a command leaves out (`--exclude`, `-not -name`, git `':!*.env'`, rg `-g '!*.env'`); a literal secrets or env name in a regex, and `--include`, still block.
- **Removed** — the guard's rules for `ha-secrets edit` and `unlock`: those commands no longer exist.

## 2.2.3

- **Changed** — automated dependency update (Renovate).

## 2.2.2

- **Fixed** — the agent guard hook treats only the installed system directories as its own configuration, so this add-on's own copy of the guard files in the repository is an ordinary file again.

## 2.2.1

- **Fixed** — the agent guard hook only checks the paths a tool touches (and the whole command for Bash), not the content of files being written, so documents that mention a secrets file can be written; and an everyday glob (a bare star, `build/` star) no longer counts as aiming at a secrets file.

## 2.2.0

- **Added** — an AppArmor profile: nothing in the container can read, copy, link, edit or delete `secrets.yaml` or a copy of it under `/homeassistant`, also not as root. Everything else Docker's default profile allows stays allowed.
- **Added** — the agent secrets guard: a Claude Code managed hook (`/etc/claude-code/`) that blocks tool calls naming secrets files, `.env` files or borgmatic configs, and OpenCode deny policies (`/etc/opencode/`).

## 2.1.1

- **Changed** — automated dependency update (Renovate).

## 2.1.0

- **Added** — the Lens plugin for OpenCode (BerriAI/litellm-lens-plugins, pinned commit), linked into OpenCode's plugin directory at start. It records a local `opencode` once `LITELLM_LENS_OPENCODE_URL` and `LITELLM_LENS_OPENCODE_API_KEY` are set in `env_vars`; `opencode-hd` sessions are traced on the server.
- **Docs** — Lens tracing: the `env_vars` for OpenCode and for Claude Code's telemetry.

## 2.0.1

- **Changed** — automated dependency update (Renovate).

## 2.0.0

- **Changed** — self-contained image on Home Assistant's Debian base; the shared agent-base image is no longer used. Same toolset, minus what nothing here used: the 1Password CLI, the Dagu CLI, the PPQ proxy, the skills snapshot. ripgrep added.
- **Added** — Claude Code (`claude`, pinned, self-update disabled).
- **Added** — `opencode-hd`: OpenCode's terminal interface attached to the OpenCode server on another host, configured through `env_vars` (replaces the separate OpenCode TUI add-on).
- **Changed** — the hab/zigporter configuration hints point at this add-on's `env_vars`.
- **Fixed** — the init service never ran (its s6 `up` file was empty): `env_vars` were never written for sessions and dotfiles never synced at start.

## 1.1.9

- **Changed** — automated dependency update (Renovate).

## 1.1.8

- **Changed** — rebuilt on agent-base 1.3.0 (certified OpenCode 2.0.29, `@opencode/cli`). No terminal-specific changes.

## 1.1.7

- **Changed** — automated dependency update (Renovate).

## 1.1.6

- **Changed** — automated dependency update (Renovate).

## 1.1.5

- **Changed** — automated dependency update (Renovate).

## 1.1.4

- **Changed** — base image pin `ghcr.io/flapperdeflipper/agent-base` -> `1.2.0`: adds the Dagu CLI (`dagu` 2.17.2, matching the Dagu server on hd) and the vendored upstream `dagu` skill in `/opt/skills`. Point the CLI at the server with `dagu context add`.

## 1.1.3

- **Changed** — align `build_from` pins with the `AGENT_BASE` roll-up (agent-base `1.1.1`) — merged without a release; catch-up bump.

## 1.1.2

- **Changed** — base image pin `ghcr.io/flapperdeflipper/agent-base` -> `1.1.1` (automated base-image update).

## 1.1.1

- **Changed** — base image pin `ghcr.io/flapperdeflipper/agent-base` -> `1.1.0` (automated base-image update).

# Changelog
All notable changes to this project will be documented in this file.

## 1.1.0

- **Changed** — built on the shared [`agent-base`](https://github.com/flapperdeflipper/agent-base) image instead of the published OpenCode add-on image: same inherited toolchain, now shared with the OpenCode and OpenChamber add-ons rather than chained behind ha_opencode's release cycle.
- **Removed** — the ~100-package apt layer and the base-service disable dance; agent-base ships all of it (and no add-on services to disable).

## 1.0.1

- **Fixed** — `hab` and `zigporter` (inherited from the OpenCode image) now authenticate through the Supervisor API (`hassio_api`): they were documented but every call failed without a Supervisor token.
- **Changed** — base image pin `addon-ha-opencode` 2.8.0 -> 2.17.0, picking up nine releases of toolchain and security updates; the disabled base services list is verified against the 2.17.0 s6 bundle.
- **Added** — store icon (`icon.png`, 128px) and logo (`logo.png`, 250px): a dark terminal square with a green >_ prompt, matching the `mdi:console-terminal` panel icon.

## 1.0.0

- **Initial release** — ingress-only bash terminal built on the OpenCode add-on image, inheriting its full toolchain (node 24, gh/glab, jq, yq, tmux, ttyd, openssh-client, chromium, hab, zigporter, 1Password CLI, opencode runtime).
- **Dotfiles and toolset sync** — both repositories are cloned or pulled into `/data` at every start and the dotfiles profile is stowed into the `/data` home, giving the same shell environment as a workstation bootstrap; `dotfiles-sync` re-runs it interactively.
- **Workstation package set** — the merged `.packages` + `config/packages` lists from the dotfiles and toolset repositories (vim, neovim, stow, fzf, bat, shellcheck, and ~70 more), every name verified against Debian trixie.
- **Python dependencies** — `/data/.venv` is created and the dotfiles `pyproject.toml` installed (ansible, esphome, ipython, kubernetes, ...), detached to the background on first start so the terminal is available immediately.
- **GitHub authentication** — the private dotfiles repository clones over HTTPS via `gh` credentials: either a `GH_TOKEN` in the env_vars option or a one-time interactive `gh auth login` in the terminal.
- **Ingress only** — no SSH server and no exposed ports; the terminal is reachable exclusively through Home Assistant, with the same ttyd clipboard/touch-scroll page and theming options as the OpenCode terminal.
