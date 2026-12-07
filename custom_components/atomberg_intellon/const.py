"""Constants for the Atomberg Intellon integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "atomberg_intellon"
MANUFACTURER: Final = "Atomberg"

API_BASE: Final = "https://api.developer.atomberg-iot.com/v2"

CONF_API_KEY: Final = "api_key"
CONF_REFRESH_TOKEN: Final = "refresh_token"
CONF_SCAN_INTERVAL: Final = "scan_interval"
CONF_ANALYTICS_INTERVAL: Final = "analytics_interval"

# The free plan allows 100 calls/day (failed calls count too).
# 1 token + 72 state reads + 4 analytics reads leaves ~20 for commands.
DEFAULT_SCAN_INTERVAL_MIN: Final = 20
MIN_SCAN_INTERVAL_MIN: Final = 15
DEFAULT_ANALYTICS_INTERVAL_HOURS: Final = 6

TOKEN_LIFETIME: Final = timedelta(hours=23)

DEVICE_TYPE_PURIFIER: Final = "water_purifier"

# Purification modes accepted by {"mode": val}
MODES: Final[dict[int, str]] = {
    0: "ro_only",
    1: "adaptive",
    2: "tastetune_50_100",
    3: "tastetune_75_125",
    4: "tastetune_100_150",
    10: "vacay",
}
# Fallback mode: RO_ONLY or a TasteTune mode only.
FALLBACK_MODES: Final[dict[int, str]] = {k: v for k, v in MODES.items() if k in (0, 2, 3, 4)}

TDS_THRESHOLD_MIN: Final = 100
TDS_THRESHOLD_MAX: Final = 300

# Default daily sleep window used when switching sleep on with no stored window.
DEFAULT_SLEEP_START: Final = "23:00:00"
DEFAULT_SLEEP_STOP: Final = "06:00:00"
