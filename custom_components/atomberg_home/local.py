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
    5: "mode",
    6: "input_tds",
    8: "tank_tds",
    28: "fallback_mode",
    32: "tds_threshold",
    45: "bypass_water_check",
}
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


def purifier_filter_health(vals: list[int | float | None]) -> dict[str, int]:
    """Remaining life in percent, calculated like the Atomberg Home app does.

    Checked against all eight values in the app on a W2 (2026-12-07). The app
    rounds up. Below 85% (pre-filters) or 50% (RO, UF) it also mixes in flow
    measurements, which this does not.
    """
    dispensed, ro, uf = vals[19], vals[24], vals[25]
    uv_s, pump_s = vals[26], vals[27]
    total_scaled, ro_scaled = vals[40], vals[44]
    if total_scaled is not None and total_scaled / 1000 > 100:
        pre_used, ro_used = total_scaled, ro_scaled
    else:  # new unit: the TDS-scaled counters are not meaningful yet
        pre_used = None if ro is None or uf is None else 2 * ro + uf
        ro_used = ro

    def left(used_ml: int | float | None, life_l: int) -> int | None:
        return None if used_ml is None else _percent_left(used_ml / 1000, life_l)

    pre = left(pre_used, LIFE_PRE_FILTERS_L)
    health = {
        "pre_filter": pre,
        "sediment_filter": pre,
        "pre_carbon_filter": pre,
        "ro_membrane": left(ro_used, LIFE_RO_L),
        "uf_membrane": left(uf, LIFE_UF_L),
        "uv_lamp": None if uv_s is None else _percent_left(uv_s, LIFE_UV_S),
        "pump": None if pump_s is None else _percent_left(pump_s, LIFE_PUMP_S),
        "alkaliser": left(dispensed, LIFE_ALKALISER_L),
    }
    return {k: v for k, v in health.items() if v is not None}


def _percent_left(used: float, life: float) -> int:
    return min(100, max(0, math.ceil((1 - used / life) * 100)))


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
    out["local_filter_health"] = purifier_filter_health(vals)
    if vals[16] is not None and vals[44] is not None:
        out["local_water_saved_liters"] = round(
            (3 * vals[16] + 1.5 * vals[44]) / 1000, 2
        )
    return out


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
