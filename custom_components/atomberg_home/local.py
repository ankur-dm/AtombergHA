"""Local UDP protocol for Atomberg fans (documented) and Intellon purifiers (observed).

Purifiers (series W2) use the same transport: beacon + hex-JSON state on 5625,
plain-JSON commands to <ip>:5600. Their state_string is a comma list of 61
values; see PURIFIER_FIELDS. Verified on a W2 on 2026-12-07.

* Each fan broadcasts a beacon on UDP 5625 about once a second:
  ASCII "<12-hex MAC><series>", e.g. "a0764e5aee98R1".
* After every change the fan broadcasts its state on UDP 5625: an ASCII hex
  string of a JSON object with device_id, message_id and state_string.
* Commands are the same JSON as the cloud API, sent to <fan ip>:5600.

None of this uses the cloud API quota.
"""

from __future__ import annotations

import asyncio
import binascii
import json
import logging
import math
import time
from collections.abc import Callable
from typing import Any

try:
    from .const import BEACON_TIMEOUT_S, UDP_COMMAND_PORT, UDP_LISTEN_PORT
except ImportError:  # loaded standalone by scripts/
    from const import (  # type: ignore[no-redef]
        BEACON_TIMEOUT_S,
        UDP_COMMAND_PORT,
        UDP_LISTEN_PORT,
    )

_LOGGER = logging.getLogger(__name__)

TIMER_HOURS_FROM_FIELD = {0: 0, 1: 1, 2: 2, 3: 3, 4: 6}

NO_COMMAND = "No command detected in the message"

# state_string index -> API-style state key (purifier, series W2).
PURIFIER_FIELDS: dict[int, str] = {
    # 17 is the selected mode (follows a mode command at once). 5 stayed put
    # in that test: possibly the mode running right now; not used.
    17: "mode",
    6: "input_tds",
    # The app's output TDS is 41. 8 reads a little lower and drifts.
    41: "tank_tds",
    28: "fallback_mode",
    30: "idle_sleep",
    32: "tds_threshold",
    45: "bypass_water_check",
    53: "sleep_mode",
    54: "start_utc",
    55: "stop_utc",
}
# Asks a purifier to broadcast its status; changes nothing.
READ_COMMAND: dict[str, int] = {"read": 1}
PURIFIER_MIN_FIELDS = 46


def _num(text: str) -> int | float | None:
    try:
        f = float(text)
    except (TypeError, ValueError):
        return None
    return int(f) if f.is_integer() else f


# Rated life used for the health percentages: litres, or seconds for UV and pump.
LIFE_PRE_FILTERS_L = 25_000
LIFE_RO_L = 12_500
LIFE_UF_L = 12_000
LIFE_ALKALISER_L = 12_500
LIFE_UV_S = 21_600_000  # 6000 h
LIFE_PUMP_S = 7_200_000  # 2000 h


# state_string positions that count usage: mL, or seconds for UV (26) and pump (27).
_DISPENSED, _RO, _UF, _UV, _PUMP, _TOTAL_SCALED, _RO_SCALED = 19, 24, 25, 26, 27, 40, 44
COUNTERS = (_DISPENSED, _RO, _UF, _UV, _PUMP, _TOTAL_SCALED, _RO_SCALED)

Counters = dict[str, float]  # position (as text, so it survives JSON) -> value

# Part -> rated life, in the unit of its counter
FILTER_LIFE: dict[str, float] = {
    "pre_filter": LIFE_PRE_FILTERS_L * 1000,
    "sediment_filter": LIFE_PRE_FILTERS_L * 1000,
    "pre_carbon_filter": LIFE_PRE_FILTERS_L * 1000,
    "ro_membrane": LIFE_RO_L * 1000,
    "uf_membrane": LIFE_UF_L * 1000,
    "uv_lamp": LIFE_UV_S,
    "pump": LIFE_PUMP_S,
    "alkaliser": LIFE_ALKALISER_L * 1000,
}


def _used(part: str, counters: Counters, scaled: bool) -> float | None:
    """Usage that counts against a part's life."""
    if part in ("pre_filter", "sediment_filter", "pre_carbon_filter"):
        if scaled:
            return counters.get(str(_TOTAL_SCALED))
        ro, uf = counters.get(str(_RO)), counters.get(str(_UF))
        return None if ro is None or uf is None else 2 * ro + uf
    position = {
        "ro_membrane": _RO_SCALED if scaled else _RO,
        "uf_membrane": _UF,
        "uv_lamp": _UV,
        "pump": _PUMP,
        "alkaliser": _DISPENSED,
    }[part]
    return counters.get(str(position))


def purifier_filter_health(
    counters: Counters, baselines: dict[str, Counters] | None = None
) -> dict[str, int]:
    """Remaining life in percent, calculated like the Atomberg Home app does.

    Checked against all eight values in the app on a W2 (2026-12-07). The app
    rounds up. Below 85% (pre-filters) or 50% (RO, UF) it also mixes in flow
    measurements, which this does not.

    baselines: the counters at the time a part was replaced. The purifier's
    counters never reset, so usage since then is the difference.
    """
    # On a new unit the TDS-scaled counters are not meaningful yet.
    scaled = counters.get(str(_TOTAL_SCALED), 0) / 1000 > 100
    health: dict[str, int] = {}
    for part, life in FILTER_LIFE.items():
        used = _used(part, counters, scaled)
        if used is None:
            continue
        if baseline := (baselines or {}).get(part):
            used -= _used(part, baseline, scaled) or 0
        health[part] = _percent_left(used, life)
    return health


def _percent_left(used: float, life: float) -> int:
    return min(100, max(0, math.ceil((1 - used / life) * 100)))


# Fault bits, from the Atomberg Home app 7.7.2 (WpFaultCatalogue and the W2
# diagnostics table agree on all entries). The app ORs positions 22
# (choking), 23 (system) and 42 (diagnostic) and reads them with one table.
FAULT_BITS: dict[int, tuple[str, str]] = {
    0: ("RO_CHOKE", "RO membrane choked"),
    1: ("UF_CHOKE", "UF filter choked"),
    2: ("PRE_FILTER_CHOKE", "Pre-filter, sediment or pre-carbon choked, or low inlet flow"),
    3: ("POST_RO_CHOKE", "Alkaliser and taste enhancer choked"),
    4: ("SV1_FAULT", "Solenoid valve 1 faulty"),
    5: ("SV2_FAULT", "Solenoid valve 2 faulty"),
    6: ("SV4_FAULT", "Solenoid valve 4 faulty"),
    7: ("SV5_FAULT", "Solenoid valve 5 faulty"),
    8: ("FLOW_SENSOR", "Flow sensor faulty or no inlet water"),
    9: ("INPUT_TDS_SENSOR", "Input TDS sensor faulty"),
    11: ("TANK_TDS_SENSOR", "Tank TDS sensor faulty"),
    12: ("TANK_FULL_CIRCUIT", "Tank-full indication circuit faulty"),
    13: ("DIAGNOSTIC_SKIPPED", "Tank was full, so the diagnostic didn't run"),
    14: ("NO_WATER", "No water coming in"),
    15: ("SV3_FAULT", "Solenoid valve 3 faulty"),
    16: ("UV_LAMP", "UV lamp assembly faulty"),
    17: ("PUMP", "Pump faulty"),
    19: ("SV1_DRIVER", "Valve 1 driver circuit faulty"),
    20: ("SV2_DRIVER", "Valve 2 driver circuit faulty"),
    21: ("SV3_DRIVER", "Valve 3 driver circuit faulty"),
    22: ("SV4_DRIVER", "Valve 4 driver circuit faulty"),
    23: ("SV5_DRIVER", "Valve 5 driver circuit faulty"),
    24: ("PUMP_DRIVER", "Pump driver circuit faulty"),
    25: ("UV_DRIVER", "UV driver circuit faulty"),
}
_KNOWN_FAULT_MASK = sum(1 << b for b in FAULT_BITS)
_CHOKE_MASK = 0b1111  # bits 0-3
_VALVE_MASK = sum(1 << b for b in (4, 5, 6, 7, 15))
# The app shows no fault for values from bit 26 up.
_FAULT_LIMIT = 1 << 26
_CHOKING, _SYSTEM, _DIAGNOSTIC, _TANK_FULL = 22, 23, 42, 51
# The app's WP_STATE: 0 inactive, 1 active (purifying, so the tank is filling).
_STATE = 13


def decode_faults(raw: Any, *, tank_full: bool | None = None) -> dict[str, Any] | None:
    """A fault bitmask in the shape the cloud API uses."""
    if not isinstance(raw, (int, float)):
        return None
    raw = int(raw)
    value = 0 if raw >= _FAULT_LIMIT or raw < 0 else raw
    bits = [b for b in sorted(FAULT_BITS) if value & (1 << b)]
    codes = [FAULT_BITS[b][0] for b in bits]
    descriptions = [FAULT_BITS[b][1] for b in bits]
    if tank_full:
        codes.append("TANK_FULL")
        descriptions.append("Tank full")
    return {
        "raw": raw,
        "healthy": not bits,
        "codes": codes,
        "descriptions": descriptions,
        "filter_choke": bool(value & _CHOKE_MASK),
        "sv_fault": bool(value & _VALVE_MASK),
        "unknown_bits": raw & ~_KNOWN_FAULT_MASK,
    }


def decode_purifier_state(state_string: str) -> dict[str, Any]:
    """Decode a purifier state_string (comma list of ~61 numbers)."""
    if not isinstance(state_string, str):
        return {}
    parts = [p.strip() for p in state_string.split(",")]
    if len(parts) < PURIFIER_MIN_FIELDS:
        return {}
    vals = [_num(p) for p in parts]
    out: dict[str, Any] = {}
    for idx, key in PURIFIER_FIELDS.items():
        if vals[idx] is not None:
            out[key] = vals[idx]
    if "bypass_water_check" in out:
        out["bypass_water_check"] = bool(out["bypass_water_check"])
    if vals[26] is not None:
        out["local_uv_runtime_hours"] = round(vals[26] / 3600, 1)
    if len(vals) > 19 and vals[19] is not None:
        out["local_lifetime_liters"] = round(vals[19] / 1000, 1)
    if vals[29] is not None:
        out["local_tank_level_liters"] = round(vals[29] / 1000, 2)
    if vals[_STATE] is not None:
        out["filling"] = vals[_STATE] == 1
    if len(vals) > _TANK_FULL:
        choking, system = vals[_CHOKING], vals[_SYSTEM]
        full = vals[_TANK_FULL]
        if isinstance(choking, (int, float)) and isinstance(system, (int, float)):
            out["choking_faults"] = decode_faults(choking)
            # Valve faults can sit in either mask; the app reads them together.
            out["choking_faults"]["sv_fault"] = decode_faults(int(choking) | int(system))[
                "sv_fault"
            ]
            out["system_faults"] = decode_faults(
                system, tank_full=bool(full) if full is not None else None
            )
        if vals[_DIAGNOSTIC] is not None:
            out["diagnostic_faults"] = decode_faults(vals[_DIAGNOSTIC])
    counters = {str(i): vals[i] for i in COUNTERS if vals[i] is not None}
    out["local_counters"] = counters
    out["local_filter_health"] = purifier_filter_health(counters)
    if vals[16] is not None and vals[44] is not None:
        out["local_water_saved_liters"] = round(
            (3 * vals[16] + 1.5 * vals[44]) / 1000, 2
        )
    return out


def device_type_for_series(series: str | None) -> str:
    """Beacon series -> device type. Purifiers announce "_W2"; fans "R1", "I1"..."""
    return "water_purifier" if series and "W" in series.upper() else "fan"


# Fan series with a dimmable, colour-changing light (see decode_state_string).
LIGHT_SERIES = ("I1", "I5", "O1")


def local_device_info(device: dict[str, Any]) -> dict[str, Any]:
    """Device info in the cloud API's shape, for a device found on the LAN."""
    series = (device.get("series") or "").lstrip("_") or None
    kind = device.get("device_type") or device_type_for_series(series)
    commands = []
    if kind == "fan":
        commands = ["power", "speed", "sleep", "timer", "led"]
        if series in LIGHT_SERIES:
            commands += ["brightness", "light_mode"]
    label = "Water purifier" if kind == "water_purifier" else "Fan"
    return {
        "device_id": device["device_id"],
        "device_type": kind,
        "series": series,
        "name": device.get("name") or f"Atomberg {label} {device['device_id'][-4:]}",
        "supported_commands": [{"command": c} for c in commands],
    }


async def discover(seconds: float, port: int = UDP_LISTEN_PORT) -> dict[str, dict[str, str]]:
    """Listen for beacons: device_id -> {"ip", "series"}."""
    found: dict[str, dict[str, str]] = {}

    def on_state(device_id: str, state: dict[str, Any]) -> None:
        pass

    listener = LocalDevices(on_state)
    await listener.start(port)
    try:
        await asyncio.sleep(seconds)
    finally:
        listener.stop()
    for mac, (ip, _seen) in listener.ips.items():
        found[mac] = {"ip": ip, "series": listener.series.get(mac, "")}
    return found


def parse_packet(data: bytes) -> tuple[str, dict[str, Any]] | None:
    """Return ("beacon", {...}) or ("state", {...}) or None."""
    try:
        text = data.decode("ascii").strip()
    except UnicodeDecodeError:
        return None
    if not text:
        return None
    if len(text) <= 15 and not text.startswith("{"):
        mac = text[:12].lower()
        if len(mac) == 12 and all(c in "0123456789abcdef" for c in mac):
            return "beacon", {"mac": mac, "series": text[12:]}
        return None
    payload: Any = None
    if text.startswith("{"):
        try:
            payload = json.loads(text)
        except ValueError:
            return None
    else:
        try:
            payload = json.loads(binascii.unhexlify(text).decode("utf-8"))
        except (binascii.Error, ValueError, UnicodeDecodeError):
            return None
    if not isinstance(payload, dict) or "state_string" not in payload:
        return None
    return "state", payload


def decode_state_string(state_string: str, series: str | None = None) -> dict[str, Any]:
    """Decode the first field of state_string into API-style state keys."""
    try:
        value = int(state_string.split(",", 1)[0])
    except (ValueError, AttributeError):
        return {}
    out: dict[str, Any] = {
        "power": bool(value & 0x10),
        "led": bool(value & 0x20),
        "sleep_mode": bool(value & 0x80),
        "timer_hours": TIMER_HOURS_FROM_FIELD.get((value & 0x0F0000) >> 16, 0),
        "timer_time_elapsed_mins": ((value & 0xFF000000) >> 24) * 4,
    }
    speed = value & 0x07
    if speed:
        out["last_recorded_speed"] = speed
    brightness = (value & 0x7F00) >> 8
    if brightness:
        out["last_recorded_brightness"] = brightness
    cool, warm = bool(value & 0x08), bool(value & 0x8000)
    if series is None or series in ("I1", "I5", "O1"):
        if cool and warm:
            out["last_recorded_color"] = "daylight"
        elif cool:
            out["last_recorded_color"] = "cool"
        elif warm:
            out["last_recorded_color"] = "warm"
    return out


class _Protocol(asyncio.DatagramProtocol):
    def __init__(self, owner: LocalFans) -> None:
        self.owner = owner

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        self.owner.handle(data, addr[0])


class LocalDevices:
    """Listens for fan/purifier beacons and state, and sends local commands."""

    def __init__(
        self,
        on_state: Callable[[str, dict[str, Any]], None],
        purifiers: set[str] | None = None,
        on_beacon: Callable[[str, bool], None] | None = None,
    ) -> None:
        self._on_state = on_state
        self._on_beacon = on_beacon
        self.purifiers = {p.lower() for p in purifiers or ()}
        self.ips: dict[str, tuple[str, float]] = {}  # mac -> (ip, last_seen)
        self.series: dict[str, str] = {}
        self._seen_msgs: list[str] = []
        self._transport: asyncio.DatagramTransport | None = None

    async def start(self, port: int = UDP_LISTEN_PORT) -> None:
        loop = asyncio.get_running_loop()
        self._transport, _ = await loop.create_datagram_endpoint(
            lambda: _Protocol(self),
            local_addr=("0.0.0.0", port),
            reuse_port=hasattr(__import__("socket"), "SO_REUSEPORT"),
            allow_broadcast=True,
        )
        _LOGGER.debug("Listening for Atomberg devices on UDP %s", port)

    def stop(self) -> None:
        if self._transport:
            self._transport.close()
            self._transport = None

    def handle(self, data: bytes, ip: str) -> None:
        parsed = parse_packet(data)
        if not parsed:
            return
        kind, payload = parsed
        if kind == "beacon":
            mac = payload["mac"]
            newly_seen = self.ip_for(mac) is None
            self.ips[mac] = (ip, time.monotonic())
            if payload["series"]:
                self.series[mac] = payload["series"]
            if self._on_beacon:
                self._on_beacon(mac, newly_seen)
            return
        dev = str(payload.get("device_id", "")).lower()
        msg_id = payload.get("message_id")
        if msg_id:
            if msg_id in self._seen_msgs:
                return
            self._seen_msgs = [*self._seen_msgs[-50:], msg_id]
        if dev:
            self.ips[dev] = (ip, time.monotonic())
            raw = payload["state_string"]
            if raw == NO_COMMAND:
                return
            if dev in self.purifiers or raw.count(",") >= PURIFIER_MIN_FIELDS - 1:
                state = decode_purifier_state(raw)
            else:
                state = decode_state_string(raw, self.series.get(dev))
            if state:
                state["is_online"] = True
                state["ts_epoch_seconds"] = int(time.time())
                self._on_state(dev, state)

    def ip_for(self, device_id: str) -> str | None:
        entry = self.ips.get(device_id.lower())
        if not entry:
            return None
        ip, seen = entry
        return ip if time.monotonic() - seen < BEACON_TIMEOUT_S else None

    def send(self, device_id: str, command: dict[str, Any]) -> bool:
        """Send a command locally. Returns False if the device isn't seen on the LAN."""
        ip = self.ip_for(device_id)
        if not ip or not self._transport:
            return False
        self._transport.sendto(json.dumps(command).encode(), (ip, UDP_COMMAND_PORT))
        _LOGGER.debug("Sent %s to %s (%s) over UDP", command, device_id, ip)
        return True


# Backwards-compatible name.
LocalFans = LocalDevices
