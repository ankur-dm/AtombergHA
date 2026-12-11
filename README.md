<img src="custom_components/atomberg_home/brand/icon.png" alt="" width="96">

# Unofficial Atomberg integration for Home Assistant

[![Validate](https://github.com/ankur-dm/AtombergHA/actions/workflows/validate.yml/badge.svg?branch=main)](https://github.com/ankur-dm/AtombergHA/actions/workflows/validate.yml)
[![Release](https://img.shields.io/github/v/release/ankur-dm/AtombergHA?sort=semver)](https://github.com/ankur-dm/AtombergHA/releases)
[![Marketplace: custom repository](https://img.shields.io/badge/Marketplace-custom%20repository-41BDF5.svg)](#marketplace-recommended)

A Home Assistant custom integration for **Atomberg** smart home devices:

- **Intellon water purifiers** (series W2): TDS, modes, faults, usage, sleep schedule and the app's *skip flow check* setting.
- **Smart ceiling fans** (for example Renesa): speed, sleep mode, timer, light, colour, reverse and buzzer, depending on the model.
- **Smart locks** (G1, Azhero SL1): battery, unlock count, settings and one-time guest PINs.

<img src="images/device-page.png" alt="Intellon W2 purifier device page in Home Assistant: purification and fallback mode controls, filter health, TDS and fault sensors" width="640">

Fans and purifiers can run **entirely on your local network, with no Atomberg account or API key**. Add an account (Atomberg's official [Home Public API v2](https://developer.atomberg-iot.com)) only if you want smart locks or fan energy and runtime.

> **Unofficial.** This project is not made, endorsed or supported by Atomberg. "Atomberg" is a trademark of its owner. Use at your own risk.

---

## Contents

- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Configuration](#configuration)
- [Dashboard cards](#dashboard-cards)
- [Entities](#entities)
- [Services](#services)
- [Local network (UDP)](#local-network-udp)
- [API quota](#api-quota)
- [Testing without Home Assistant](#testing-without-home-assistant)
- [Troubleshooting](#troubleshooting)
- [Known limitations](#known-limitations)
- [Development](#development)
- [Releases and versioning](#releases-and-versioning)
- [License](#license)

## Features

| | Purifier | Fan | Lock |
|---|:-:|:-:|:-:|
| Live state | ✅ cloud + local | ✅ cloud + local | ✅ cloud |
| Control | ✅ | ✅ (local first) | Guest PIN |
| Usage stats | ✅ water saved, UV runtime, lifetime litres | ✅ energy, runtime | – |
| Works without cloud | ✅ local-only setup | ✅ local-only setup | – |

- Local-only setup: no account, no API key, no quota. Devices are found by their Wi-Fi broadcasts.
- Or one account-based entry covers the Atomberg devices on your account, and you choose which ones to load.
- Ships its own icon (Home Assistant 2026.3 or newer shows it). It's an unofficial design, not Atomberg's logo.
- UI setup with re-authentication and an options flow.
- The access token is cached across restarts, so restarts don't use quota.
- Commands update Home Assistant straight away. The next poll or local broadcast confirms them.

## Requirements

- Home Assistant **2025.3** or newer.
- Your devices on Wi-Fi, set up once with the **Atomberg Home** app.
- For local-only setup and local features: Home Assistant on the same network as your devices, able to receive UDP broadcasts. In Docker, use `network_mode: host`.
- For locks and cloud data only: an **API key** and **refresh token** from the app's *Developer Mode* (see below).

## Installation

### Marketplace (recommended)

Home Assistant 2026.11 and later have the Marketplace built in (it replaced HACS). This integration isn't in the Marketplace catalogue yet, so add it as a custom repository:

[![Open your Home Assistant instance and add this repository to the Marketplace.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=ankur-dm&repository=AtombergHA&category=integration)

Or by hand:

1. Go to **Settings → Marketplace** and choose **Add from link**.
2. Enter `https://github.com/ankur-dm/AtombergHA`. The first custom repository asks you to connect GitHub once, by device sign-in on github.com.
3. Open **Atomberg Home (Unofficial)** and select **Install**. A new install needs no restart. Updates show under **Settings → Updates** and do need one.

On Home Assistant 2026.10 or older with HACS installed, the button above still works. By hand: **HACS → ⋮ → Custom repositories**, add the URL above with type **Integration**, install **Atomberg Home (Unofficial)**, then restart Home Assistant.

### Manual

The release zip holds the integration's files with no top folder, so unzip it into a new `atomberg_home` folder:

1. Download `atomberg_home.zip` from the [latest release](https://github.com/ankur-dm/AtombergHA/releases/latest).
2. In your Home Assistant config folder (the one with `configuration.yaml`), create `custom_components/atomberg_home/`.
3. Unzip into that folder, so that `custom_components/atomberg_home/manifest.json` exists. From a shell:
   ```sh
   cd /config   # your config folder
   mkdir -p custom_components/atomberg_home
   unzip -o /path/to/atomberg_home.zip -d custom_components/atomberg_home
   ```
4. Restart Home Assistant. The log shows a "custom integration atomberg_home" warning, which is normal.
5. Add it from **Settings → Devices & services → Add integration → Atomberg Home**.

To update by hand, repeat steps 1, 3 and 4.

## Configuration

**Settings → Devices & services → Add integration → Atomberg Home** offers two ways to connect:

| | Local network (no account) | Atomberg account |
|---|---|---|
| Needs | Home Assistant on the same network as the devices (host networking in Docker) | API key + refresh token from the app's Developer Mode |
| Devices | Fans and water purifiers | Fans, water purifiers and smart locks |
| Updates | Purifier every 30 s, fans as they change | Every 20 min (100 calls a day), plus local updates |
| Works offline | Yes | Needs Atomberg's cloud |
| Not available | Smart locks, fan energy and runtime | Nothing |

### Local network (no account)

Choose **Local network (no account)**. Home Assistant listens for a few seconds for the devices' own Wi-Fi broadcasts and lists what it hears. Pick the ones to add. Devices must already be on your Wi-Fi: set them up in the Atomberg app first. Rename them in Home Assistant as you like, since the local network doesn't carry the names from the app.

Already set up with an account? Open **Configure** and tick **Switch to local only**. Your fans and purifiers keep their entities, names and history.

To add a device bought later, open **Configure**: anything heard on your network since setup is listed.

### Atomberg account

#### 1. Get your API key and refresh token

1. Open the **Atomberg Home** app and go to your profile or settings.
2. Turn on **Developer Mode**.
3. Copy the **API key** and the **refresh token**. Treat both like passwords.

#### 2. Add the integration

Choose **Atomberg account**, then paste both values. The integration checks them with one API call. If the account has more than one device, you then **choose which devices to load**. If your devices are on more than one Wi-Fi network, you first **choose the networks**, so you can leave out a second home in one go. Atomberg's API doesn't list homes, so a home with two Wi-Fi names shows up as two networks. You can change the selection later under **Configure**, and devices you deselect are removed from Home Assistant.

#### Options

**Settings → Devices & services → Atomberg Home → Configure**

| Option | Default | Notes |
|---|---|---|
| Devices to load | All | Pick devices from your account, for example only this home's purifier. |
| State poll interval | 20 min | Minimum 15 min. One call covers all devices. |
| Usage stats interval | 6 h | Water saved, UV runtime, fan energy and runtime. |
| Use the local network | On | Listens on UDP 5625 for fans and purifiers. Needed for *Skip flow check* and *Lifetime water consumption*. |
| Switch to local only | Off | Forgets the account and keeps your fans and purifiers on the local network. |

## Dashboard cards

The integration comes with three cards, which load automatically: there's nothing extra to install. Add them from **Edit dashboard → Add card**, and search for *Atomberg*.

<img src="images/cards.png" alt="Atomberg purifier, fan and lock cards" width="900">

Tap the purifier to open it and see every filter's health. The pre-filter sits on the inlet line, under the incoming TDS.

<img src="images/purifier-open.png" alt="Purifier card closed, and opened to show the filter cartridges" width="640">

| Card | Shows |
|---|---|
| `custom:atomberg-purifier-card` | Input and output TDS, the inlet tap and pre-filter with its health, a tank that fills and ripples with the water level, the mode, faults. Tap the purifier to open it and see every filter's health; tap a filter for its history. **Controls** tab: modes, TDS threshold, skip flow check, sleep. **Insights** tab: filter health, usage, health checks. |
| `custom:atomberg-fan-card` | A fan that spins at its speed, power, speeds 1-6 and sleep, timer, reverse, buzzer. **Light** tab: on/off, brightness, colour. **Insights** tab: energy and runtime. |
| `custom:atomberg-lock-card` | Battery ring, unlock count, auto-lock, passage and child lock. *Create PIN* needs two taps. |

```yaml
type: custom:atomberg-purifier-card
device: 0123456789abcdef0123456789abcdef   # optional: the first purifier if left out
name: Kitchen purifier                     # optional
tank_capacity: 8                           # optional, litres (Intellon: 8)
fill_rate: 0.58                            # optional, L/min while filling (measured on a W2: 8 L in ~14 min)
```

The tank level and the *Local* badge need the local network option. The cards are unofficial and use their own artwork, not Atomberg's.

## Entities

Entity names follow the device name in the Atomberg app, for example `sensor.kitchen_purifier_tank_tds`. Newer Home Assistant versions may also put the room name in front.

### Water purifier (Intellon W2)

| Platform | Entity | Notes |
|---|---|---|
| Sensor | Input TDS, Tank TDS | ppm |
| Sensor | Current mode | RO only, Adaptive, TasteTune 50-100 / 75-125 / 100-150, Vacay |
| Sensor | Choking faults, System faults | `ok` or fault codes. Descriptions are in the attributes. |
| Sensor | Water saved | L. Local value when available, otherwise the API's. |
| Sensor | UV lamp runtime | h. Local value when available, otherwise the API's. |
| Sensor | Lifetime water consumption | L, local network only |
| Binary sensor | Filling | On while the purifier is purifying into the tank. Local network only. |
| Sensor | Tank level | L, local network only. The purifier's own estimate. |
| Sensor | Pre-filter, Inline sediment filter, Pre-carbon filter, RO membrane, UF membrane, UV lamp, Pump and Alkaliser health | %, local network only (see [Filter health](#filter-health)) |
| Sensor | Last report | Diagnostic |
| Binary sensor | Online, Filter choked, Valve fault, System problem, No inlet water, Tank full | |
| Select | Purification mode, Fallback mode | |
| Number | TDS threshold | 100-300 ppm. Decides between RO and UF. |
| Switch | Display idle sleep, Sleep window | |
| Switch | **Skip flow check** | Local network only (see below) |
| Time | Sleep window start, Sleep window end | In your Home Assistant time zone |
| Button | Pre-filter, Inline sediment filter, Pre-carbon filter, RO membrane, UF membrane, UV lamp, Pump and Alkaliser *replaced* | Sets that part's health back to 100% (local network only) |

**Litres per day:** add a *Utility meter* helper with a daily cycle on *Lifetime water consumption*. It counts from the day you create it.

#### Filter health

The percentages are calculated from the purifier's own counters, the same way the Atomberg Home app does it. On the W2 we tested, all eight matched the app.

| Part | Rated life |
|---|---|
| Pre-filter, inline sediment filter, pre-carbon filter | 25,000 L (adjusted for water quality by the purifier) |
| RO membrane | 12,500 L (adjusted for water quality by the purifier) |
| UF membrane | 12,000 L |
| Alkaliser | 12,500 L |
| UV lamp | 6,000 h |
| Pump | 2,000 h |

- **They are estimates from usage, not measurements.** Follow the *Filter choked* sensor and the Atomberg app if they disagree.
- **Worn filters may differ from the app.** Below 85% for the three pre-filters, and below 50% for the RO and UF membranes, the app also mixes in flow measurements. This integration doesn't.
- **After you replace a filter**, press its button, for example *Pre-filter replaced*. Its health goes back to 100% and counts from there. This is stored in Home Assistant only: nothing is sent to the purifier, and the Atomberg app keeps its own record, so update it there too.
- **Pressed the wrong button?** Run the `atomberg_home.reset_filter` action with `undo: true`.

### Ceiling fan

| Platform | Entity | Notes |
|---|---|---|
| Fan | Fan | 6 speeds, *sleep* preset, direction (if the model supports reverse) |
| Light | Light | On/off, plus brightness and warm / daylight / cool where supported |
| Select | Timer | Off, 1 h, 2 h, 3 h, 6 h |
| Switch | Buzzer | If supported |
| Sensor | Energy (kWh), Runtime (h), Timer remaining (min) | |
| Binary sensor | Online | |

Entities are created only for features the fan model reports.

### Smart lock

| Platform | Entity | Notes |
|---|---|---|
| Sensor | Battery, Battery reported, Unlocks, Wi-Fi firmware, Auto-lock delay, Volume | Created only if the lock reports them |
| Binary sensor | Auto-lock, Passage mode, Child lock, Online | |
| Button | Create guest PIN | The PIN appears in a persistent notification, never in an entity state |

## Services

### `atomberg_home.create_guest_pin`

Creates a one-time PIN for a lock and returns it as a service response.

| Field | Required | Notes |
|---|---|---|
| `device_id` | yes | The lock device |
| `start`, `end` | G1: no. Azhero SL1: yes | Validity window |

```yaml
action: atomberg_home.create_guest_pin
data:
  device_id: 0123456789abcdef0123456789abcdef
response_variable: guest
```

The response contains `pin`, `valid_from`, `valid_until` and `raw`. A G1 PIN is 10 digits and lasts about 15 minutes.

### `atomberg_home.reset_filter`

Does the same as the *replaced* buttons, and can undo the last replacement of a part.

| Field | Required | Notes |
|---|---|---|
| `device_id` | yes | The purifier device |
| `part` | yes | `pre_filter`, `sediment_filter`, `pre_carbon_filter`, `ro_membrane`, `uf_membrane`, `uv_lamp`, `pump` or `alkaliser` |
| `undo` | no | `true` takes back the last replacement |

```yaml
action: atomberg_home.reset_filter
data:
  device_id: 0123456789abcdef0123456789abcdef
  part: pre_filter
```

## Local network (UDP)

Atomberg devices broadcast on UDP **5625**: a short beacon about once a second, and their state after every change. They accept commands on UDP **5600**. Atomberg documents this for fans. Intellon purifiers use the same transport, which we observed and tested on a W2.

- **Fans:** commands go over the LAN when the fan has been heard, and through the cloud otherwise. State updates arrive instantly.
- **Purifiers:** the broadcast carries 61 values. The integration decodes mode, TDS, fallback mode, TDS threshold, skip flow check, UV runtime, lifetime consumption, water saved, tank level and filter health.
- **Asking for the status:** purifiers only broadcast their full status after a command, and no read command is known. When a purifier appears on the network, or hasn't sent a status for 15 minutes, the integration resends the TDS threshold it already has. This changes nothing and triggers the broadcast.
- **Skip flow check** (`bypass_water_check`) is not in Atomberg's public API, which answers HTTP 400 for series W2. It therefore only works locally. The switch shows as *unavailable* until the purifier has been heard on your network.

The purifier's local format is undocumented, so a firmware update could change it. Please open an issue if values look wrong.

## API quota

The free plan allows **100 API calls per day**. Failed calls count too, and the quota resets at **00:00 UTC**. With the defaults the integration uses about:

| What | Calls/day |
|---|---|
| State for all devices, every 20 min | 72 |
| Usage stats, every 6 h | 4 |
| Access token, once a day | 1 |
| **Left for commands** | **~23** |

Local commands and local state updates use no quota. If you also use other API clients, such as the Atomberg MCP connector, they share the same quota. When the quota runs out, entities keep their last state and the integration retries after the reset.

## Testing without Home Assistant

`scripts/` has two standalone testers that use the same API client and local protocol code as the integration. They only need `aiohttp`.

```bash
python3 -m venv .venv && .venv/bin/pip install aiohttp

# Web UI at http://127.0.0.1:8765 asks for your keys and saves them to ~/.atomberg_credentials.json (mode 600)
.venv/bin/python scripts/atomberg_ui.py

# CLI
.venv/bin/python scripts/atomberg_cli.py devices                 # 1 call
.venv/bin/python scripts/atomberg_cli.py summary                 # decoded state + usage, 3 calls
.venv/bin/python scripts/atomberg_cli.py set mode vacay          # purifier command
.venv/bin/python scripts/atomberg_cli.py set speed 3 --device <fan id>
.venv/bin/python scripts/atomberg_cli.py pin --device <lock id>
.venv/bin/python scripts/atomberg_cli.py listen --seconds 60     # local broadcasts, no quota
.venv/bin/python scripts/atomberg_cli.py skip-flow-check off --device <purifier id>
```

Every cloud command prints how many API calls it used. `--dry-run` shows the payload without sending it. The access token is cached in `~/.atomberg_token.json` for 23 hours.

## Troubleshooting

| Problem | What to check |
|---|---|
| *Invalid authentication* | Generate a new refresh token in Developer Mode, then use **Reconfigure / Re-authenticate**. |
| Entities stop updating around midnight UTC | The daily quota is used up. Raise the poll interval in the options. |
| *Skip flow check* is unavailable | Is the local network option on? Can Home Assistant receive broadcasts (host networking, same VLAN, firewall allows UDP 5625)? |
| *Could not listen on port 5625* in the log | Another integration, such as a separate Atomberg fan integration, already uses that port. Turn one of them off. |
| A fan or purifier shows *offline* | The device lost Wi-Fi or cloud access. Check it in the Atomberg app. |

Debug logging:

```yaml
logger:
  logs:
    custom_components.atomberg_home: debug
```

## Known limitations

- **Filter health** can differ from the app for worn filters. See [Filter health](#filter-health).
- Lock control (lock and unlock) isn't offered by the public API.
- Purifier local decoding is verified on series W2 only.
- Polling is cloud-based. Fan and purifier state update instantly only when local networking works.

## Development

```bash
pip install -r requirements_test.txt
pytest -q
```

The **Validate** workflow runs `hassfest`, the HACS action and the tests on every push and pull request.

Project layout:

```
custom_components/atomberg_home/   the integration
scripts/                           standalone CLI and web tester
tests/                             pytest-homeassistant-custom-component tests
```

## Releases and versioning

The project uses [Semantic Versioning](https://semver.org). The single source of the version is `version` in `custom_components/atomberg_home/manifest.json`.

To make a release, open **Actions → Release → Run workflow** and choose `patch`, `minor` or `major`. The workflow then:

1. Runs the tests.
2. Bumps the version in `manifest.json`, commits it and tags `vX.Y.Z`.
3. Builds `atomberg_home.zip`.
4. Publishes a GitHub release with notes generated from the commits.

Pushing a tag `vX.Y.Z` by hand also works. The workflow checks that the tag matches `manifest.json` before it publishes. The Marketplace (and HACS on older versions) picks up new releases automatically.

## License

[MIT](LICENSE)
