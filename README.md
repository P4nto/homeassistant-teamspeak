[![Latest release](https://img.shields.io/github/v/release/P4nto/homeassistant-teamspeak?style=for-the-badge)](https://github.com/P4nto/homeassistant-teamspeak/releases)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg?style=for-the-badge)](LICENSE)

_Component to integrate a [TeamSpeak 3 Server](https://www.teamspeak.com/en/) with Home Assistant._

_DISCLAIMER: This project is a private open source project and is not affiliated with TeamSpeak Systems, Inc._

> This repository is a fork of [Larsiiii/homeassistant-teamspeak](https://github.com/Larsiiii/homeassistant-teamspeak),
> available on [GitHub](https://github.com/P4nto/homeassistant-teamspeak) for the Home Assistant
> Marketplace (formerly HACS).
> The original work is licensed under the MIT License.

Release notes are listed in [CHANGELOG.md](CHANGELOG.md).

## Requirements

- Home Assistant **2026.11** or newer
- Python **3.14** (provided by Home Assistant)
- A reachable TeamSpeak 3 Server with the ServerQuery interface (default port **10011**, configurable during setup)
- A ServerQuery account with permission to query the virtual server

## Security

TeamSpeak's ServerQuery protocol uses an **unencrypted Telnet connection** on
port `10011` by default. Do not expose this port to the internet. Restrict it to Home
Assistant, your local network or a VPN, and use a dedicated ServerQuery account
with only the permissions required to query the virtual server. The integration
cannot encrypt this connection.

- **Update the server to TeamSpeak 3 Server 3.13.9 or newer.** Version 3.13.8
  (TS-SA-2026-001) fixes CVE-2026-4390, CVE-2026-4391 and CVE-2026-4392, and
  3.13.9 fixes a remaining variant of CVE-2026-4391 in ECC key parsing. Older
  servers are vulnerable even if they are only reachable locally.
- **Restrict port `10011` to the Home Assistant host.** Use a host firewall and
  TeamSpeak's `query_ip_allowlist.txt` so only Home Assistant's IP address may
  open ServerQuery connections.
- **Do not use `serveradmin` for Home Assistant.** Create a dedicated ServerQuery
  login (for example with the query permissions `b_serverquery_login`,
  `i_serverquery_login` and read-only query permissions on the target virtual
  server). Rotate the `serveradmin` password if it was previously sent over an
  untrusted network, because query logins travel unencrypted.

## Platforms

Platform | Description
-- | --
`sensor` | Shows the status, client count and uptime of the configured TeamSpeak 3 Server.

The integration creates the following sensors:

Sensor | Description
-- | --
Server status | Virtual server status (`online`, `offline`, `starting` or `stopping`)
Clients online | Number of active voice clients. ServerQuery connections such as `serveradmin` are not counted.
Uptime | Server uptime as a number in seconds (`s`), with device class `duration` and state class `measurement`. Home Assistant formats it for the UI language and records long-term statistics.

For the server status sensor, `states('sensor...')` keeps the raw status string
(`online`, `offline`, `starting`, `stopping`) so automations do not break, while
`state_translated('sensor...')` and the UI show the localized label.

The server status sensor exposes the following `serverinfo` fields directly as
attributes.

### Serverinfo

Attribute | Description
-- | --
`unique_identifier` | Unique identifier of the TeamSpeak server
`status` | Online status
`name` | Server name
`platform` | Platform the server is hosted on (for example Linux)
`port` | Voice port the server listens on
`version` | Installed TeamSpeak version
`maxclients` | Maximum number of simultaneous client connections
`reservedslots` | Number of reserved slots
`clientsonline` | Number of connections (including ServerQuery clients)
`active_clients` | Number of active voice clients (excluding ServerQuery clients)
`clientconnections` | Number of connected clients
`channelsonline` | Number of available channels
`created` | Unix timestamp of the server creation date
`uptime` | Seconds since the server started

### Clients and channels

The `clients` and `channels` attributes are no longer exposed on the status
sensor. This keeps client nicknames, channel names and large lists out of state
objects, state-change events, the WebSocket API and template contexts. Only the
small scalar `serverinfo` fields listed above are exposed as attributes.

**Upgrading from 0.5.x (breaking changes for templates):** If an automation or
dashboard uses the formatted uptime string, switch it to numeric seconds (or use
`state_translated` / the frontend formatting). If a template reads
`attributes.clients`, `attributes.channels` or `attributes.serverinfo.<field>`,
use the flat `<field>` attributes (or query `serverinfo` via the attributes table
above) instead. Uptime statistics start recording with the new numeric unit.

<!-- ha-marketplace:exclude-start -->
## Installation

Add this repository as a custom integration repository in the Marketplace, or
install manually by copying `custom_components/teamspeak/` into your Home
Assistant installation.

### Marketplace

Home Assistant 2026.11 replaces HACS with the built-in Marketplace. Existing
HACS repositories are migrated automatically when Home Assistant starts, so
HACS no longer needs to be installed separately.

1. Open **Settings -> Marketplace**.
2. Select **Add from link** and enter
   `https://github.com/P4nto/homeassistant-teamspeak` with category
   **Integration**.
3. Search for **Teamspeak 3 Server** and install it. Home Assistant opens the
   setup flow directly; a restart is only needed after a manual update.

Adding a custom repository requires a GitHub connection. The Marketplace
only reads public repository information.

### Manual

1. Download the latest release from the
   [GitHub releases page](https://github.com/P4nto/homeassistant-teamspeak/releases),
   or copy the files from `custom_components/teamspeak/` in this repository.
2. Place the `teamspeak` directory in your Home Assistant
   `custom_components` directory.
3. Restart Home Assistant.
4. In the Home Assistant UI go to **Settings -> Devices & services -> Add
   integration** and search for **Teamspeak 3 Server**.

The result should look like this:

```text
custom_components/teamspeak/
├── __init__.py
├── api.py
├── brand/
│   ├── icon.png
│   ├── icon@2x.png
│   ├── logo.png
│   └── logo@2x.png
├── config_flow.py
├── const.py
├── coordinator.py
├── entity.py
├── manifest.json
├── sensor.py
├── strings.json
└── translations/
    ├── de.json
    └── en.json
```

The integration uses a native asynchronous ServerQuery client and has no
external Python dependencies to install.
<!-- ha-marketplace:exclude-end -->

## Configuration

Configuration is done in the UI:

1. Go to **Settings -> Devices & services -> Add integration** and search for
   **Teamspeak 3 Server**.
2. Enter the host, the ServerQuery port (default `10011`), the virtual server ID
   (ServerQuery `sid`, default `1`) and the ServerQuery credentials. On a
   TeamSpeak instance hosting several virtual servers, set the `sid` of the
   virtual server you want to monitor; leave `1` for single-server instances.
3. The generated credentials for the ServerQuery admin account are shown in the
   TeamSpeak server log after the first start. The values below are
   placeholders; use the values from your own server log:

```text
------------------------------------------------------------------
               Server Query Admin Account created
         loginname= "serveradmin", password= "<generated-password>"
------------------------------------------------------------------
```

The `apikey` printed by TeamSpeak is not used by this integration.

If the credentials stop working, Home Assistant starts a re-authentication
flow. The sensor becomes unavailable while the server cannot be queried.

To change the host, ServerQuery port or virtual server ID (`sid`) of an existing
entry without deleting it, open **Settings -> Devices & services -> Teamspeak 3
Server**, open the three-dot menu on the integration entry and choose
**Reconfigure** (Neu konfigurieren). The integration validates the new settings
with the stored credentials and reloads the entry. To change the ServerQuery
username or password, use **Re-authenticate**.

<!-- ha-marketplace:exclude-start -->
## Local development

The repository includes a Visual Studio Code devcontainer with Python 3.14,
Home Assistant 2026.12.4, the integration dependencies, Ruff, mypy, Bandit and
the test dependencies. See [.devcontainer/README.md](.devcontainer/README.md)
for details.

```bash
git clone https://github.com/P4nto/homeassistant-teamspeak.git
cd homeassistant-teamspeak
code .
```

Reopen the folder in the container and run the
`Run Home Assistant on port 9123` task. Home Assistant is then available at
<http://localhost:9123>.

Useful commands:

```bash
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/mypy
.venv/bin/bandit -r custom_components/teamspeak
.venv/bin/pytest
.venv/bin/hass -c .devcontainer --script check_config
```

Development checks: Ruff, mypy, Bandit, pytest and Hassfest. These `mypy`,
`bandit` and `ruff` versions come from `requirements-dev.txt`, which is also the
single source of pins for the GitLab CI lint jobs. Sections marked with
`ha-marketplace:exclude-start` / `ha-marketplace:exclude-end` are shown on
GitHub but omitted from the Home Assistant Marketplace README (HA 2026.12+).
<!-- ha-marketplace:exclude-end -->

## Contributions

If you want to contribute, please read the
[contribution guidelines](CONTRIBUTING.md).

## Credits

- Original integration by [Larsiiii](https://github.com/Larsiiii).
- The generic headset brand icon and logo are based on
  [Material Design Icons](https://pictogrammers.com/library/mdi/) (`mdi-headset`),
  licensed under Apache-2.0. They are not the TeamSpeak logo.
