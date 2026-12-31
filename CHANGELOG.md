# Changelog

Notable changes are documented here in
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) format. Versions follow
[Semantic Versioning](https://semver.org/spec/v2.0.0.html) and match
`custom_components/teamspeak/manifest.json`.

These sections are the single source for the notes published on both GitLab and
GitHub. Earlier releases are listed on the
[GitLab releases page](https://gitlab.p4nto.de/p4nto/homeassistant-teamspeak/-/releases)
and the
[GitHub releases page](https://github.com/P4nto/homeassistant-teamspeak/releases).

## [0.6.0] - 2026-12-31

### Added

- Configurable virtual server ID (ServerQuery `sid`, default `1`) during setup
  for TeamSpeak instances with multiple virtual servers.
- Reconfigure flow to change host, ServerQuery port or virtual server ID of an
  existing entry without deleting it.
- Automatic migration of existing config entries to store `virtual_server_id: 1`
  (config entry `minor_version` 2).
- GitLab CI jobs `mypy` and `bandit` (both required for releases), an informative
  `hassfest-latest` job and an informative `pip-audit` dependency audit.
- VS Code devcontainer tasks and commands for mypy and Bandit.

### Changed

- **Breaking (templates/statistics):** The uptime sensor now returns numeric
  seconds (`s`, device class `duration`, state class `measurement`) instead of a
  preformatted text string. This enables long-term statistics and localized UI
  formatting, but automations comparing formatted strings (and existing uptime
  history) need to be adjusted.
- **Breaking (attributes):** The status sensor now exposes only the flat
  `serverinfo` fields as attributes. The `clients` and `channels` lists and the
  nested `serverinfo` wrapper key are removed to keep nicknames and large lists
  out of state events, WebSocket messages and templates.
- Built-in German and English state translations for status states (`online`,
  `offline`, `starting`, `stopping`) are provided for `state_translated` and the
  UI; the raw state strings remain unchanged for automations.
- Replaced the unmaintained `ts3` / `telnetlib` library with a native
  asynchronous ServerQuery client. Polls no longer block the executor, enforce
  one overall timeout, reuse one session per entry and close broken sessions
  immediately so the next update reconnects cleanly.
- `manifest.json` no longer installs `ts3` (and its legacy `standard-telnetlib`
  dependency) and declares `connectivity: ["network"]` for the Marketplace.
- Development dependencies updated to Home Assistant / pytest-homeassistant
  `2026.12.4` and Ruff `0.17.8` (plus pinned mypy `2.5.0` and Bandit `1.9.4`).
  `requirements-dev.txt` is now the single pin source for the CI `lint` job too.
- Hassfest CI image pinned to `2026.12.4`. `README.md` marks GitHub-only
  sections (`Installation`, `Local development`) with
  `ha-marketplace:exclude-start` / `ha-marketplace:exclude-end` so Home
  Assistant 2026.12+ hides redundant install steps in the Marketplace view.

### Fixed

- Install `pytest-homeassistant` with the `bluetooth` extra in
  `requirements-dev.txt` so test and CI environments get the pinned
  `habluetooth` version expected by its bluetooth fixtures instead of the
  latest unpinned release.

### Security

- The `mirror-github` CI job no longer writes `GITHUB_TOKEN` to
  `$HOME/.git-credentials` via `credential.helper store` (which survived
  cancellations or timeouts) and no longer embeds it in URLs. A shell
  credential helper reads the token from the environment in memory only.
- Escaped `login` parameters and unescaped responses in a single pass following
  the official TeamSpeak 3 ServerQuery table, preventing command injection and
  corrupted values containing literal `\s` sequences.
- Documented the required TeamSpeak Server update to `3.13.9` or newer
  (CVE-2026-4391 remaining variant, TS-SA-2026-001), `query_ip_allowlist.txt` /
  firewall restrictions on port `10011` and a dedicated minimal ServerQuery
  account instead of `serveradmin`.

## [0.5.3] - 2026-11-26

### Changed

- Release pipelines fail before publishing when the preflight checks do not pass.
- GitHub mirroring no longer force-pushes and reads the release notes before
  pushing a tag.
- Documentation describes the removed `v0.5.2` tag correctly.

### Fixed

- Malformed ServerQuery error responses no longer surface as unexpected errors
  during setup, reauthentication or coordinator updates.
- Non-string `virtualserver_version` values are normalized without raising.
- A failed platform setup closes the ServerQuery session instead of leaving it
  open until Home Assistant restarts.

## [0.5.2] - 2026-11-26

### Added

- Configurable ServerQuery port during setup, defaulting to `10011` for entries
  created by earlier versions.

### Changed

- Require Home Assistant 2026.11 and Python 3.14.
- Point the setup flow, manifest and documentation at the GitHub repository used
  by the Marketplace; GitLab remains the development repository.
- Release tags use the plain `X.Y.Z` format and are checked before publishing.

### Fixed

- Releases carry notes generated from this changelog on both GitLab and GitHub.
- ServerQuery sessions are closed on login, query and unload errors.
- The status sensor now has an explicit name instead of inheriting only the
  device name.

## [0.5.1]

See the
[GitLab releases page](https://gitlab.p4nto.de/p4nto/homeassistant-teamspeak/-/releases)
for the notes of this and earlier releases.
