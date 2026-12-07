#!/usr/bin/env python3
"""Standalone tester for the Atomberg Intellon API client (no Home Assistant needed).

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
  python scripts/atomberg_cli.py set mode tastetune_75_125
  python scripts/atomberg_cli.py set tds 200 --dry-run
  python scripts/atomberg_cli.py set sleep on 23:00 06:00
  python scripts/atomberg_cli.py set sleep off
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
sys.path.insert(0, str(HERE.parent / "custom_components" / "atomberg_intellon"))

import aiohttp  # noqa: E402
import sleep_window  # noqa: E402
from api import AccessToken, AtombergApi, AtombergError  # noqa: E402
from const import API_BASE, FALLBACK_MODES, MODES, TDS_THRESHOLD_MAX, TDS_THRESHOLD_MIN  # noqa: E402

TOKEN_CACHE = Path.home() / ".atomberg_token.json"
PURIFIER = "water_purifier"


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


def summarize(dev: dict, st: dict, an: dict) -> None:
    tz = local_tz()
    print(
        f"\n== {dev.get('name')}  [{dev.get('model')} {dev.get('series')}]  id={dev['device_id']}"
    )
    if not st:
        print("  (no state returned)")
        return
    ts = st.get("ts_epoch_seconds")
    print(f"  online           : {st.get('is_online')}")
    if ts:
        print(
            f"  last report      : {datetime.fromtimestamp(ts).astimezone():%Y-%m-%d %H:%M:%S %Z}"
        )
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


def parse_mode(value: str, table: dict[int, str]) -> int:
    if value.isdigit() and int(value) in table:
        return int(value)
    for k, v in table.items():
        if v == value.lower():
            return k
    raise SystemExit(f"Unknown mode {value!r}. Use one of: {', '.join(table.values())}")


def build_command(args: argparse.Namespace) -> dict[str, Any]:
    what = args.what
    v = args.values
    if what == "mode":
        return {"mode": parse_mode(v[0], MODES)}
    if what == "fallback":
        return {"fallback_mode": parse_mode(v[0], FALLBACK_MODES)}
    if what == "tds":
        n = int(v[0])
        if not TDS_THRESHOLD_MIN <= n <= TDS_THRESHOLD_MAX:
            raise SystemExit(f"TDS threshold must be {TDS_THRESHOLD_MIN}-{TDS_THRESHOLD_MAX}")
        return {"tds_threshold": n}
    if what == "idle-sleep":
        return {"idle_sleep": 1 if v[0] in ("on", "1", "true") else 0}
    if what == "sleep":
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
    raise SystemExit(f"Unknown setting {what}")


async def main() -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("token", help="fetch/verify access token (1 call if not cached)")
    sub.add_parser("devices", help="list devices and their supported commands")
    s = sub.add_parser("state", help="raw state for all devices (1 call)")
    s.add_argument("--raw", action="store_true")
    sub.add_parser("analytics", help="usage stats (1 call)")
    sub.add_parser("summary", help="devices + state + analytics, decoded (3 calls)")
    st = sub.add_parser("set", help="send a command to the purifier (1 call, +1 for device list)")
    st.add_argument("what", choices=["mode", "fallback", "tds", "idle-sleep", "sleep"])
    st.add_argument("values", nargs="+")
    st.add_argument("--device", help="device_id (default: the only purifier)")
    st.add_argument("--dry-run", action="store_true", help="print the payload, send nothing")
    args = p.parse_args()

    if args.cmd == "set":
        # Validate before any API call: failed calls still use quota.
        cmd = build_command(args)
        if args.dry_run:
            print(json.dumps({"device_id": args.device or "<purifier>", "command": cmd}))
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
                print("Access token OK, valid until", (api.token.fetched_at.astimezone()))
            elif args.cmd == "devices":
                print(json.dumps(await api.async_get_devices(), indent=2))
            elif args.cmd == "state":
                print(json.dumps(await api.async_get_state("all"), indent=2))
            elif args.cmd == "analytics":
                print(json.dumps(await api.async_get_analytics("all"), indent=2))
            elif args.cmd == "summary":
                devs = [
                    d for d in await api.async_get_devices() if d.get("device_type") == PURIFIER
                ]
                if not devs:
                    print("No water purifier on this account.")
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
                dev_id = args.device
                if not dev_id:
                    devs = [
                        d for d in await api.async_get_devices() if d.get("device_type") == PURIFIER
                    ]
                    if len(devs) != 1:
                        raise SystemExit(f"Found {len(devs)} purifiers; pass --device")
                    dev_id = devs[0]["device_id"]
                print("sending", cmd, "to", dev_id)
                print("result:", await api.async_send_command(dev_id, cmd))
                print("Accepted = sent to the device. Run `summary` in a minute to confirm.")
        except AtombergError as err:
            print(f"ERROR ({type(err).__name__}, HTTP {err.status}): {err}", file=sys.stderr)
            return 2
        finally:
            save_token(api.token)
            print(f"\n[API calls used this run: {CountingApi.calls}]", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
