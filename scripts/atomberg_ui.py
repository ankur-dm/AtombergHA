#!/usr/bin/env python3
"""Local web UI to test the Atomberg Intellon API client (no Home Assistant needed).

    python scripts/atomberg_ui.py          # then open http://127.0.0.1:8765

The server starts without credentials. Enter the API key and refresh token on
the page; they are checked (1 API call) and saved to
~/.atomberg_credentials.json (mode 600, shared with atomberg_cli.py), and are
never sent back to the browser. ATOMBERG_API_KEY / ATOMBERG_REFRESH_TOKEN env
vars override the file. The server listens on 127.0.0.1 only.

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
from atomberg_cli import (  # noqa: E402
    CRED_FILE,
    CountingApi,
    forget_creds,
    load_token,
    local_tz,
    save_creds,
    save_token,
    saved_creds,
)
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
    api: CountingApi | None = None
    session: ClientSession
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


def _make_api(key: str, ref: str, token=None) -> CountingApi:
    return CountingApi(
        S.session, key, ref, token=token, base_url=os.environ.get("ATOMBERG_BASE", API_BASE)
    )


@web.middleware
async def need_creds(req: web.Request, handler):
    if req.path in ("/api/devices", "/api/state", "/api/command") and S.api is None:
        return web.json_response(
            {"error": "Enter your API key and refresh token first."}, status=409
        )
    return await handler(req)


async def set_credentials(req: web.Request) -> web.Response:
    body = await req.json()
    key = str(body.get("api_key") or "").strip()
    ref = str(body.get("refresh_token") or "").strip()
    if not key or not ref:
        return web.json_response({"error": "Both values are required."}, status=400)
    api = _make_api(key, ref)
    try:
        await api.async_get_access_token(force=True)
    except AtombergError as err:
        return _err(err)
    save_creds(key, ref)
    save_token(api.token)
    S.api, S.devices = api, None
    _log(f"credentials checked and saved to {CRED_FILE}")
    return web.json_response({"ok": True, "calls": CountingApi.calls})


async def forget(_: web.Request) -> web.Response:
    forget_creds()
    S.api, S.devices = None, None
    _log("credentials and cached token deleted")
    return web.json_response({"ok": True})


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
            "configured": S.api is not None,
            "env_override": bool(os.environ.get("ATOMBERG_API_KEY")),
            "cred_file": str(CRED_FILE),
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
    async with ClientSession() as session:
        S.session = session
        c = saved_creds()
        if c:
            S.api = _make_api(*c, token=load_token())
        app = web.Application(middlewares=[need_creds])
        app.add_routes(
            [
                web.get("/", index),
                web.get("/api/meta", meta),
                web.post("/api/credentials", set_credentials),
                web.post("/api/forget", forget),
                web.get("/api/devices", devices),
                web.get("/api/state", state),
                web.post("/api/command", command),
            ]
        )
        runner = web.AppRunner(app)
        await runner.setup()
        await web.TCPSite(runner, "127.0.0.1", port).start()
        print(f"Atomberg tester UI: http://127.0.0.1:{port}  (Ctrl+C to stop)")
        print("Credentials:", "loaded" if S.api else "not set, enter them on the page")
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
