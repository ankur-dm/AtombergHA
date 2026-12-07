# Atomberg Intellon Water Purifier for Home Assistant

A Home Assistant custom integration for the **Atomberg Intellon** smart water purifier (series W2). It uses Atomberg's official [Home Public API v2](https://developer.atomberg-iot.com).

This is an unofficial community project. It is not made or supported by Atomberg.

## What you get

| Platform | Entities |
|---|---|
| Sensor | Input TDS, Tank TDS, Current mode, Choking faults, System faults (fault codes and descriptions in attributes), Water saved (L), UV lamp runtime (h), Last report |
| Binary sensor | Online, Filter choked, Valve fault, System problem, No inlet water, Tank full |
| Select | Purification mode (RO only, Adaptive, TasteTune 50-100 / 75-125 / 100-150, Vacay), Fallback mode |
| Number | TDS threshold (100-300 ppm, decides RO vs UF) |
| Switch | Display idle sleep, Sleep window |
| Time | Sleep window start, Sleep window end (in your HA time zone) |

## Setup

1. In the **Atomberg Home** app, enable **Developer Mode** and copy the **API key** and **refresh token**.
2. Install with HACS (*Custom repositories*, add this repo URL, category *Integration*). You can also copy `custom_components/atomberg_intellon` into your HA `config/custom_components/` folder.
3. Restart Home Assistant. Then go to *Settings → Devices & services → Add integration → Atomberg Intellon* and paste the two values.

## API quota

The free plan allows **100 API calls per day**. Failed calls count, and the quota resets at 00:00 UTC. The integration keeps under that limit:

- It fetches the access token once a day and keeps it across restarts.
- It reads every purifier in **one** call (`device_id=all`), every **20 minutes** by default (72 calls/day). The minimum you can set in the options is 15 minutes.
- It reads usage stats (water saved, UV runtime) every **6 hours** (4 calls/day).
- Commands update the state in HA straight away and don't trigger an extra poll. The next scheduled poll confirms them.

That leaves about 20 calls a day for commands. If you also use the Atomberg MCP connector or other API clients, they share the same quota.

## Local control?

Atomberg's docs say local UDP (port 5625) works for fans only. Purifiers are cloud-only through the API. If you find otherwise, please open an issue.

## Test without Home Assistant

The `scripts/` folder has two standalone testers that use the same API client as the integration. They only need `aiohttp`:

```bash
python3 -m venv .venv && .venv/bin/pip install aiohttp
.venv/bin/python scripts/atomberg_ui.py                     # web UI at http://127.0.0.1:8765

.venv/bin/python scripts/atomberg_cli.py summary            # decoded state + usage (3 calls)
.venv/bin/python scripts/atomberg_cli.py set mode vacay     # send a command
.venv/bin/python scripts/atomberg_cli.py set sleep on 23:00 06:00
```

The web UI asks for your API key and refresh token on first open. It checks them with one call and saves them to `~/.atomberg_credentials.json` (mode 600). The CLI reuses that file. `ATOMBERG_API_KEY` and `ATOMBERG_REFRESH_TOKEN` env vars override it. **Keys → Delete saved keys** removes the file and the cached token.

Every click or command uses API quota. Each tool shows how many calls it has used. The access token is cached in `~/.atomberg_token.json` for 23 hours.

## Development

```bash
pip install pytest-homeassistant-custom-component
pytest
```

## License

MIT
