#!/usr/bin/env python3
"""Standalone tester for the Atomberg Home API client: fans, purifiers, locks (no HA needed).

Uses the same api.py as the integration. Requires only `aiohttp`.

Credentials: ATOMBERG_API_KEY / ATOMBERG_REFRESH_TOKEN env vars, else the file
~/.atomberg_credentials.json saved by the web UI, else a hidden prompt. The access token is cached in
~/.atomberg_token.json (mode 600) for 23 h so repeat runs don't spend quota.

Every API call uses 1 of your 100/day quota (failed calls too). Each command
below prints how many calls it used.

Examples:
  python scripts/atomberg_cli.py devices
  python scripts/atomberg_cli.py summary
  python scripts/atomberg_cli.py state --raw
  python scripts/atomberg_cli.py set mode tastetune_75_125          # purifier
  python scripts/atomberg_cli.py set tds 200 --dry-run
  python scripts/atomberg_cli.py set sleep on 23:00 06:00
  python scripts/atomberg_cli.py set speed 3 --device <fan id>      # fan
  python scripts/atomberg_cli.py set color warm --device <fan id>
  python scripts/atomberg_cli.py pin --device <lock id>             # guest PIN
  python scripts/atomberg_cli.py listen --seconds 60                # local UDP, no quota
  python scripts/atomberg_cli.py skip-flow-check off --device <id>  # purifier, local only
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import json
import os
import sys
from datetime import datetime, time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "custom_components" / "atomberg_home"))

import aiohttp  # noqa: E402
import sleep_window  # noqa: E402
from api import AccessToken, AtombergApi, AtombergError  # noqa: E402
from const import (  # noqa: E402
    API_BASE,
    FALLBACK_MODES,
    FAN_TIMER_OPTIONS,
    MODES,
    SUPPORTED_TYPES,
    TDS_THRESHOLD_MAX,
    TDS_THRESHOLD_MIN,
)

TOKEN_CACHE = Path.home() / ".atomberg_token.json"
PURIFIER = "water_purifier"
FAN = "fan"
LOCK = "lock"


class CountingApi(AtombergApi):
    calls = 0

    async def _raw(self, *args: Any, **kwargs: Any) -> Any:  # type: ignore[override]
        CountingApi.calls += 1
        return await super()._raw(*args, **kwargs)


def load_token() -> AccessToken | None:
    try:
        d = json.loads(TOKEN_CACHE.read_text())
        return AccessToken(d["token"], datetime.fromisoformat(d["at"]))
    except (OSError, ValueError, KeyError):
        return None


def save_token(tok: AccessToken | None) -> None:
    if not tok:
        return
    TOKEN_CACHE.touch(mode=0o600, exist_ok=True)
    TOKEN_CACHE.write_text(json.dumps({"token": tok.token, "at": tok.fetched_at.isoformat()}))
    TOKEN_CACHE.chmod(0o600)


CRED_FILE = Path.home() / ".atomberg_credentials.json"


def saved_creds() -> tuple[str, str] | None:
    """Env vars win; otherwise the file the web UI saves (mode 600)."""
    key, ref = os.environ.get("ATOMBERG_API_KEY"), os.environ.get("ATOMBERG_REFRESH_TOKEN")
    if key and ref:
        return key.strip(), ref.strip()
    try:
        d = json.loads(CRED_FILE.read_text())
        return d["api_key"], d["refresh_token"]
    except (OSError, ValueError, KeyError):
        return None


def save_creds(key: str, ref: str) -> None:
    CRED_FILE.touch(mode=0o600, exist_ok=True)
    CRED_FILE.chmod(0o600)
    CRED_FILE.write_text(json.dumps({"api_key": key, "refresh_token": ref}))


def forget_creds() -> None:
    for f in (CRED_FILE, TOKEN_CACHE):
        f.unlink(missing_ok=True)


def creds() -> tuple[str, str]:
    c = saved_creds()
    if c:
        return c
    key = getpass.getpass("API key: ")
    ref = getpass.getpass("Refresh token: ")
    return key.strip(), ref.strip()


def local_tz():
    return datetime.now().astimezone().tzinfo


def fmt_faults(obj: Any) -> str:
    if not isinstance(obj, dict):
        return "not reported"
    if obj.get("healthy"):
        return "OK"
    return (
        "; ".join(
            f"{c} ({d})"
            for c, d in zip(obj.get("codes") or [], obj.get("descriptions") or [], strict=False)
        )
        or f"raw={obj.get('raw')}"
    )


def summarize_purifier(st: dict, an: dict) -> None:
    tz = local_tz()
    print(f"  mode             : {MODES.get(st.get('mode'), st.get('mode'))}")
    print(f"  fallback mode    : {MODES.get(st.get('fallback_mode'), st.get('fallback_mode'))}")
    print(f"  input TDS        : {st.get('input_tds')} ppm")
    print(f"  tank TDS         : {st.get('tank_tds')} ppm")
    print(f"  TDS threshold    : {st.get('tds_threshold', 'n/a (firmware)')}")
    print(f"  display idle slp : {st.get('idle_sleep')}")
    if "sleep_mode" in st:
        s = sleep_window.from_api(st.get("start_utc"), tz)
        e = sleep_window.from_api(st.get("stop_utc"), tz)
        print(f"  sleep window     : {'on' if st.get('sleep_mode') else 'off'}  {s} -> {e} (local)")
    else:
        print("  sleep window     : n/a (firmware)")
    ch = st.get("choking_faults")
    print(f"  choking faults   : {fmt_faults(ch)}")
    if isinstance(ch, dict):
        print(f"    filter_choke={ch.get('filter_choke')}  sv_fault={ch.get('sv_fault')}")
    print(f"  system faults    : {fmt_faults(st.get('system_faults'))}")
    if an:
        print(f"  water saved      : {an.get('water_saved_liters')} L")
        print(f"  UV lamp runtime  : {an.get('uv_runtime_hours')} h")
    known = {
        "device_id",
        "is_online",
        "ts_epoch_seconds",
        "mode",
        "fallback_mode",
        "input_tds",
        "tank_tds",
        "tds_threshold",
        "idle_sleep",
        "sleep_mode",
        "start_utc",
        "stop_utc",
        "choking_faults",
        "system_faults",
        "series",
    }
    extra = {k: v for k, v in st.items() if k not in known}
    if extra:
        print(f"  other fields     : {json.dumps(extra)}")


def summarize_fan(st: dict, an: dict) -> None:
    print(f"  power            : {'on' if st.get('power') else 'off'}")
    print(f"  speed            : {st.get('last_recorded_speed')} / 6")
    print(f"  sleep mode       : {st.get('sleep_mode')}")
    print(f"  light            : {'on' if st.get('led') else 'off'}", end="")
    if "last_recorded_brightness" in st:
        print(f"  brightness {st.get('last_recorded_brightness')}%", end="")
    if "last_recorded_color" in st:
        print(f"  colour {st.get('last_recorded_color')}", end="")
    print()
    if st.get("timer_hours"):
        left = st["timer_hours"] * 60 - (st.get("timer_time_elapsed_mins") or 0)
        print(f"  timer            : {st['timer_hours']} h ({left} min left)")
    else:
        print("  timer            : off")
    for k in ("rev_mode", "buzzer_status"):
        if k in st:
            print(f"  {k:<17}: {st[k]}")
    if an:
        print(f"  energy           : {an.get('power_consumption')} kWh")
        print(f"  runtime          : {an.get('runtime')} h")


def summarize_lock(st: dict, an: dict) -> None:
    print(f"  battery          : {st.get('battery')} %")
    lbt = st.get("last_battery_time")
    if lbt:
        print(f"  battery reported : {datetime.fromtimestamp(lbt).astimezone():%Y-%m-%d %H:%M}")
    for k in ("n_unlocks", "esp_fw_version"):
        if k in st:
            print(f"  {k:<17}: {st[k]}")
    if st.get("settings"):
        print(f"  settings         : {json.dumps(st['settings'])}")


def summarize(dev: dict, st: dict, an: dict) -> None:
    print(
        f"\n== {dev.get('name')}  [{dev.get('device_type')}: {dev.get('model')} "
        f"{dev.get('series')}]  id={dev['device_id']}"
    )
    if not st:
        print("  (no state returned)")
        return
    print(f"  online           : {st.get('is_online')}")
    ts = st.get("ts_epoch_seconds")
    if ts:
        print(
            f"  last report      : {datetime.fromtimestamp(ts).astimezone():%Y-%m-%d %H:%M:%S %Z}"
        )
    {PURIFIER: summarize_purifier, FAN: summarize_fan, LOCK: summarize_lock}.get(
        dev.get("device_type"), lambda s, a: print("  " + json.dumps(s))
    )(st, an)


def parse_mode(value: str, table: dict[int, str]) -> int:
    if value.isdigit() and int(value) in table:
        return int(value)
    for k, v in table.items():
        if v == value.lower():
            return k
    raise SystemExit(f"Unknown mode {value!r}. Use one of: {', '.join(table.values())}")


def _onoff(v: str) -> bool:
    if v.lower() in ("on", "1", "true", "yes"):
        return True
    if v.lower() in ("off", "0", "false", "no"):
        return False
    raise SystemExit(f"Expected on/off, got {v!r}")


def _int_in(v: str, lo: int, hi: int, name: str) -> int:
    try:
        n = int(v)
    except ValueError:
        raise SystemExit(f"{name} must be a number") from None
    if not lo <= n <= hi:
        raise SystemExit(f"{name} must be {lo}-{hi}")
    return n


# setting -> (device type, builder)
def _purifier_sleep(v: list[str]) -> dict[str, Any]:
    if v[0] in ("off", "0"):
        return {"sleep_mode": 0}
    if len(v) != 3:
        raise SystemExit("Usage: set sleep on HH:MM HH:MM   (local time)")
    tz = local_tz()
    return {
        "sleep_mode": 1,
        "start_utc": sleep_window.to_api(time.fromisoformat(v[1]), tz),
        "stop_utc": sleep_window.to_api(time.fromisoformat(v[2]), tz),
    }


def _fan_timer(v: list[str]) -> dict[str, Any]:
    names = {name: idx for idx, name in FAN_TIMER_OPTIONS.items()}
    if v[0] in names:
        return {"timer": names[v[0]]}
    return {"timer": _int_in(v[0], 0, 4, "timer (0=off,1=1h,2=2h,3=3h,4=6h)")}


SETTINGS: dict[str, tuple[str, Any]] = {
    # purifier
    "mode": (PURIFIER, lambda v: {"mode": parse_mode(v[0], MODES)}),
    "fallback": (PURIFIER, lambda v: {"fallback_mode": parse_mode(v[0], FALLBACK_MODES)}),
    "tds": (
        PURIFIER,
        lambda v: {"tds_threshold": _int_in(v[0], TDS_THRESHOLD_MIN, TDS_THRESHOLD_MAX, "TDS")},
    ),
    "idle-sleep": (PURIFIER, lambda v: {"idle_sleep": int(_onoff(v[0]))}),
    "sleep": (PURIFIER, _purifier_sleep),
    # fan
    "power": (FAN, lambda v: {"power": _onoff(v[0])}),
    "speed": (FAN, lambda v: {"power": True, "speed": _int_in(v[0], 1, 6, "speed")}),
    "fan-sleep": (FAN, lambda v: {"sleep": _onoff(v[0])}),
    "timer": (FAN, _fan_timer),
    "light": (FAN, lambda v: {"led": _onoff(v[0])}),
    "brightness": (FAN, lambda v: {"brightness": _int_in(v[0], 10, 100, "brightness")}),
    "color": (
        FAN,
        lambda v: (
            {"light_mode": v[0]}
            if v[0] in ("warm", "cool", "daylight")
            else (_ for _ in ()).throw(SystemExit("color: warm, cool or daylight"))
        ),
    ),
    "reverse": (FAN, lambda v: {"rev_mode": _onoff(v[0])}),
    "buzzer": (FAN, lambda v: {"buzzer_status": _onoff(v[0])}),
}


def build_command(args: argparse.Namespace) -> tuple[str, dict[str, Any]]:
    dtype, fn = SETTINGS[args.what]
    return dtype, fn(args.values)


async def pick_device(api: AtombergApi, device: str | None, dtype: str) -> str:
    if device:
        return device
    devs = [d for d in await api.async_get_devices() if d.get("device_type") == dtype]
    if len(devs) != 1:
        names = ", ".join(f"{d.get('name')}={d['device_id']}" for d in devs) or "none"
        raise SystemExit(f"Found {len(devs)} {dtype} devices ({names}); pass --device")
    return devs[0]["device_id"]


async def listen(seconds: int) -> int:
    """Print local UDP beacons and decoded fan states on port 5625 (no API calls)."""
    import local  # noqa: PLC0415

    seen: dict[str, str] = {}

    def on_state(dev: str, st: dict) -> None:
        print(f"{datetime.now():%H:%M:%S} STATE  {dev}: {json.dumps(st)}")

    lf = local.LocalDevices(on_state)
    orig = lf.handle

    def handle(data: bytes, ip: str) -> None:
        parsed = local.parse_packet(data)
        if parsed and parsed[0] == "beacon":
            mac = parsed[1]["mac"]
            if seen.get(mac) != ip:
                print(
                    f"{datetime.now():%H:%M:%S} BEACON {mac} series={parsed[1]['series']} ip={ip}"
                )
                seen[mac] = ip
        elif not parsed:
            print(f"{datetime.now():%H:%M:%S} OTHER  from {ip}: {data[:200]!r}")
        orig(data, ip)

    lf.handle = handle  # type: ignore[method-assign]
    await lf.start()
    print(f"Listening on UDP 5625 for {seconds}s (Ctrl+C to stop)...")
    try:
        await asyncio.sleep(seconds)
    finally:
        lf.stop()
    print(f"\nDevices seen: {seen or 'none'}")
    return 0


async def skip_flow_check(device: str, value: bool, timeout: float = 10.0) -> int:
    """Set the purifier's "skip flow check" over the LAN and wait for confirmation."""
    import local  # noqa: PLC0415

    device = device.lower()
    confirmed = asyncio.Event()
    latest: dict = {}

    def on_state(dev: str, st: dict) -> None:
        if dev == device and "bypass_water_check" in st:
            latest.update(st)
            if st["bypass_water_check"] is value:
                confirmed.set()

    ld = local.LocalDevices(on_state, purifiers={device})
    await ld.start()
    try:
        for _ in range(int(timeout * 2)):
            if ld.ip_for(device):
                break
            await asyncio.sleep(0.5)
        else:
            print(f"Purifier {device} not heard on UDP 5625 within {timeout:.0f}s.")
            return 1
        print(f"Purifier at {ld.ip_for(device)}; sending bypass_water_check={value}")
        for attempt in (1, 2):
            ld.send(device, {"bypass_water_check": value})
            try:
                await asyncio.wait_for(confirmed.wait(), timeout / 2)
                print(f"Confirmed: skip flow check is {'ON' if value else 'OFF'}")
                return 0
            except TimeoutError:
                if attempt == 1:
                    print("No confirmation yet, resending once...")
        print(f"Not confirmed. Last value seen: {latest.get('bypass_water_check', 'none')}")
        return 1
    finally:
        ld.stop()


async def main() -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("token", help="fetch/verify access token (1 call if not cached)")
    sub.add_parser("devices", help="list devices and their supported commands (1 call)")
    s = sub.add_parser("state", help="raw state for all devices (1 call)")
    s.add_argument("--raw", action="store_true")
    sub.add_parser("analytics", help="usage stats (1 call)")
    sub.add_parser("summary", help="devices + state + analytics, decoded (3 calls)")
    st = sub.add_parser("set", help="send a command (1 call, +1 to look up the device)")
    st.add_argument("what", choices=list(SETTINGS))
    st.add_argument("values", nargs="+")
    st.add_argument("--device", help="device_id (default: the only device of that type)")
    st.add_argument("--dry-run", action="store_true", help="print the payload, send nothing")
    pn = sub.add_parser("pin", help="create a lock guest PIN (1 call, +1 to look up the lock)")
    pn.add_argument("--device", help="lock device_id (default: the only lock)")
    pn.add_argument("--hours", type=float, default=1.0, help="window for Azhero/SL1 (default 1)")
    ls = sub.add_parser(
        "listen", help="watch local UDP 5625 for fan/purifier beacons and state (no quota)"
    )
    ls.add_argument("--seconds", type=int, default=60)
    sf = sub.add_parser(
        "skip-flow-check", help="purifier skip flow check over the LAN (no quota, no cloud)"
    )
    sf.add_argument("value", choices=["on", "off"])
    sf.add_argument("--device", required=True, help="purifier device_id (see `devices`)")
    args = p.parse_args()

    if args.cmd == "listen":
        return await listen(args.seconds)
    if args.cmd == "skip-flow-check":
        return await skip_flow_check(args.device, args.value == "on")

    if args.cmd == "set":
        # Validate before any API call: failed calls still use quota.
        dtype, cmd = build_command(args)
        if args.dry_run:
            print(json.dumps({"device_id": args.device or f"<{dtype}>", "command": cmd}))
            return 0

    key, ref = creds()
    async with aiohttp.ClientSession() as session:
        api = CountingApi(
            session,
            key,
            ref,
            token=load_token(),
            base_url=os.environ.get("ATOMBERG_BASE", API_BASE),
        )
        try:
            if args.cmd == "token":
                await api.async_get_access_token()
                print("Access token OK, fetched", api.token.fetched_at.astimezone())
            elif args.cmd == "devices":
                print(json.dumps(await api.async_get_devices(), indent=2))
            elif args.cmd == "state":
                print(json.dumps(await api.async_get_state("all"), indent=2))
            elif args.cmd == "analytics":
                print(json.dumps(await api.async_get_analytics("all"), indent=2))
            elif args.cmd == "summary":
                devs = [
                    d
                    for d in await api.async_get_devices()
                    if d.get("device_type") in SUPPORTED_TYPES
                ]
                if not devs:
                    print("No supported devices on this account.")
                    return 1
                states = {s["device_id"]: s for s in await api.async_get_state("all")}
                try:
                    an = {a["device_id"]: a for a in await api.async_get_analytics("all")}
                except AtombergError as err:
                    print("analytics failed:", err)
                    an = {}
                for d in devs:
                    summarize(d, states.get(d["device_id"], {}), an.get(d["device_id"], {}))
            elif args.cmd == "set":
                dev_id = await pick_device(api, args.device, dtype)
                print("sending", cmd, "to", dev_id)
                print("result:", await api.async_send_command(dev_id, cmd))
                print("Accepted = sent to the device. Run `summary` in a minute to confirm.")
            elif args.cmd == "pin":
                devs = await api.async_get_devices()
                locks = [d for d in devs if d.get("device_type") == LOCK]
                lock = next((d for d in locks if d["device_id"] == args.device), None)
                if not lock:
                    if args.device or len(locks) != 1:
                        raise SystemExit(f"Found {len(locks)} locks; pass --device")
                    lock = locks[0]
                start = end = None
                if lock.get("series") != "G1":
                    start = int(datetime.now().timestamp())
                    end = start + int(args.hours * 3600)
                data = await api.async_get_lock_pin(lock["device_id"], start, end)
                otp = data.get("otp")
                until = data.get("validEndTime")
                print(f"Guest PIN for {lock.get('name')}: {otp or data}")
                if isinstance(until, (int, float)):
                    print(f"Valid until {datetime.fromtimestamp(until):%Y-%m-%d %H:%M}")
        except AtombergError as err:
            print(f"ERROR ({type(err).__name__}, HTTP {err.status}): {err}", file=sys.stderr)
            return 2
        finally:
            save_token(api.token)
            print(f"\n[API calls used this run: {CountingApi.calls}]", file=sys.stderr)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(asyncio.run(main()))
    except KeyboardInterrupt:
        pass
