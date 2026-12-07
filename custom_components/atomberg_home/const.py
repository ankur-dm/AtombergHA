"""Constants for the Atomberg Home integration (fans, water purifiers, smart locks)."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "atomberg_home"
MANUFACTURER: Final = "Atomberg"

API_BASE: Final = "https://api.developer.atomberg-iot.com/v2"

CONF_API_KEY: Final = "api_key"
CONF_REFRESH_TOKEN: Final = "refresh_token"
CONF_SCAN_INTERVAL: Final = "scan_interval"
CONF_ANALYTICS_INTERVAL: Final = "analytics_interval"
CONF_LOCAL_UDP: Final = "local_udp"
# Device ids to load; missing means all devices on the account.
CONF_DEVICES: Final = "devices"
# "local": no Atomberg account, everything over the home network.
CONF_CONNECTION: Final = "connection"
CONNECTION_LOCAL: Final = "local"
# Local setup: [{device_id, device_type, series, ip}], found by listening for beacons.
CONF_LOCAL_DEVICES: Final = "local_devices"
# Local setup: how often to ask purifiers for their status.
LOCAL_POLL_S: Final = 30
# How long setup listens for device beacons (they come about once a second).
DISCOVERY_S: Final = 6

# The free plan allows 100 calls/day (failed calls count too).
# 1 token + 72 state reads + 4 analytics reads leaves ~20 for commands.
DEFAULT_SCAN_INTERVAL_MIN: Final = 20
MIN_SCAN_INTERVAL_MIN: Final = 15
DEFAULT_ANALYTICS_INTERVAL_HOURS: Final = 6

TOKEN_LIFETIME: Final = timedelta(hours=23)

DEVICE_TYPE_FAN: Final = "fan"
DEVICE_TYPE_PURIFIER: Final = "water_purifier"
DEVICE_TYPE_LOCK: Final = "lock"
SUPPORTED_TYPES: Final = (DEVICE_TYPE_FAN, DEVICE_TYPE_PURIFIER, DEVICE_TYPE_LOCK)

# Local UDP (fans per Atomberg docs; W2 purifiers observed). Beacons + state on 5625, commands to 5600.
# Purifier commands that only work locally (not in the public API).
PURIFIER_LOCAL_ONLY: Final = frozenset({"bypass_water_check"})
UDP_LISTEN_PORT: Final = 5625
UDP_COMMAND_PORT: Final = 5600
BEACON_TIMEOUT_S: Final = 30
# Ask a purifier for its local status when none has arrived for this long.
LOCAL_STATE_MAX_AGE_S: Final = 15 * 60
# UDP requests can get lost: retry after this long, doubling up to the max age.
LOCAL_STATE_RETRY_S: Final = 10

FAN_SPEED_COUNT: Final = 6
# {"timer": val} -> hours
FAN_TIMER_HOURS: Final[dict[int, int]] = {0: 0, 1: 1, 2: 2, 3: 3, 4: 6}
FAN_TIMER_OPTIONS: Final[dict[int, str]] = {
    0: "off",
    1: "1h",
    2: "2h",
    3: "3h",
    4: "6h",
}
# light_mode <-> colour temperature (K) for HA's light entity
FAN_COLORS_K: Final[dict[str, int]] = {"warm": 2700, "daylight": 4000, "cool": 6500}

# Command key -> state key, for optimistic updates after a command.
FAN_CMD_TO_STATE: Final[dict[str, str]] = {
    "power": "power",
    "speed": "last_recorded_speed",
    "sleep": "sleep_mode",
    "led": "led",
    "brightness": "last_recorded_brightness",
    "light_mode": "last_recorded_color",
    "rev_mode": "rev_mode",
    "buzzer_status": "buzzer_status",
}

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
FALLBACK_MODES: Final[dict[int, str]] = {
    k: v for k, v in MODES.items() if k in (0, 2, 3, 4)
}

# Parts per million. HA's CONCENTRATION_PARTS_PER_MILLION constant goes away in 2027.8.
PPM: Final = "ppm"

TDS_THRESHOLD_MIN: Final = 100
TDS_THRESHOLD_MAX: Final = 300

# Purifier: default daily sleep window used when switching sleep on with no stored window.
DEFAULT_SLEEP_START: Final = "23:00:00"
DEFAULT_SLEEP_STOP: Final = "06:00:00"
