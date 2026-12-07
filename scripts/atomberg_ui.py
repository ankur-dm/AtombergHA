#!/usr/bin/env python3
"""Local web UI to test the Atomberg Intellon API client (no Home Assistant needed).

    python scripts/atomberg_ui.py          # then open http://127.0.0.1:8765

Credentials come from ATOMBERG_API_KEY / ATOMBERG_REFRESH_TOKEN or a hidden
prompt in the terminal. They stay in this process and are never sent to the
browser. The server listens on 127.0.0.1 only. The access token is cached in
~/.atomberg_token.json (shared with atomberg_cli.py).

The page polls nothing on its own: every API call happens when you click, and
the header shows how many calls this session used (quota: 100/day).
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import time as _time
from datetime import time
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "custom_components" / "atomberg_intellon"))

import sleep_window  # noqa: E402
from aiohttp import ClientSession, web  # noqa: E402
from api import AtombergError  # noqa: E402
from atomberg_cli import CountingApi, creds, load_token, local_tz, save_token  # noqa: E402
from const import API_BASE, FALLBACK_MODES, MODES, TDS_THRESHOLD_MAX, TDS_THRESHOLD_MIN  # noqa: E402

ALLOWED = {
    "mode",
    "fallback_mode",
    "tds_threshold",
    "idle_sleep",
    "sleep_mode",
    "start_utc",
    "stop_utc",
}
PAGE = (HERE / "atomberg_ui.html").read_text()


class State:
    api: CountingApi
    devices: list[dict[str, Any]] | None = None
    analytics: dict[str, Any] = {}
    analytics_at: float = 0
    log: list[str] = []


S = State()


def _log(msg: str) -> None:
    S.log.append(f"{_time.strftime('%H:%M:%S')} {msg}")
    S.log[:] = S.log[-50:]


def _err(err: AtombergError) -> web.Response:
    _log(f"ERROR {type(err).__name__} HTTP {err.status}: {err}")
    return web.json_response(
        {
            "error": str(err),
            "kind": type(err).__name__,
            "status": err.status,
            "calls": CountingApi.calls,
        },
        status=502,
    )


async def index(_: web.Request) -> web.Response:
    return web.Response(text=PAGE, content_type="text/html")


async def meta(_: web.Request) -> web.Response:
    return web.json_response(
        {
            "modes": {str(k): v for k, v in MODES.items()},
            "fallback_modes": {str(k): v for k, v in FALLBACK_MODES.items()},
            "tds_min": TDS_THRESHOLD_MIN,
            "tds_max": TDS_THRESHOLD_MAX,
            "calls": CountingApi.calls,
            "log": S.log,
        }
    )


async def devices(req: web.Request) -> web.Response:
    try:
        if S.devices is None or req.query.get("refresh"):
            S.devices = await S.api.async_get_devices()
            _log(f"get_list_of_devices -> {len(S.devices)} devices")
    except AtombergError as err:
        return _err(err)
    finally:
        save_token(S.api.token)
    return web.json_response({"devices": S.devices, "calls": CountingApi.calls})


async def state(req: web.Request) -> web.Response:
    tz = local_tz()
    try:
        states = await S.api.async_get_state("all")
        _log(f"get_device_state(all) -> {len(states)} items")
        if req.query.get("analytics"):
            S.analytics = {a["device_id"]: a for a in await S.api.async_get_analytics("all")}
            S.analytics_at = _time.time()
            _log("get_device_analytics(all)")
    except AtombergError as err:
        return _err(err)
    finally:
        save_token(S.api.token)
    for s in states:
        s["_sleep_start_local"] = str(sleep_window.from_api(s.get("start_utc"), tz) or "")
        s["_sleep_stop_local"] = str(sleep_window.from_api(s.get("stop_utc"), tz) or "")
        s["_analytics"] = S.analytics.get(s.get("device_id"), {})
    return web.json_response(
        {"states": states, "analytics_at": S.analytics_at, "calls": CountingApi.calls}
    )


async def command(req: web.Request) -> web.Response:
    body = await req.json()
    dev_id = body.get("device_id")
    cmd: dict[str, Any] = dict(body.get("command") or {})
    if not dev_id or not cmd or set(cmd) - ALLOWED:
        return web.json_response({"error": f"bad command {cmd}"}, status=400)
    # Sleep window times come from the page as local HH:MM.
    tz = local_tz()
    for k in ("start_utc", "stop_utc"):
        if isinstance(cmd.get(k), str):
            cmd[k] = sleep_window.to_api(time.fromisoformat(cmd[k]), tz)
    try:
        res = await S.api.async_send_command(dev_id, cmd)
        _log(f"send_command {cmd} -> {res}")
    except AtombergError as err:
        return _err(err)
    finally:
        save_token(S.api.token)
    return web.json_response({"result": res, "sent": cmd, "calls": CountingApi.calls})


async def amain(port: int) -> None:
    key, ref = creds()
    async with ClientSession() as session:
        S.api = CountingApi(
            session,
            key,
            ref,
            token=load_token(),
            base_url=os.environ.get("ATOMBERG_BASE", API_BASE),
        )
        app = web.Application()
        app.add_routes(
            [
                web.get("/", index),
                web.get("/api/meta", meta),
                web.get("/api/devices", devices),
                web.get("/api/state", state),
                web.post("/api/command", command),
            ]
        )
        runner = web.AppRunner(app)
        await runner.setup()
        await web.TCPSite(runner, "127.0.0.1", port).start()
        print(f"Atomberg tester UI: http://127.0.0.1:{port}  (Ctrl+C to stop)")
        try:
            await asyncio.Event().wait()
        finally:
            await runner.cleanup()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    try:
        asyncio.run(amain(ap.parse_args().port))
    except KeyboardInterrupt:
        pass
