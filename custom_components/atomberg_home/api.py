"""Small async client for the Atomberg Home public API (v2): fans, purifiers, locks.

Docs: https://developer.atomberg-iot.com
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import aiohttp

try:
    from .const import API_BASE, TOKEN_LIFETIME
except ImportError:  # loaded standalone by scripts/atomberg_cli.py
    from const import API_BASE, TOKEN_LIFETIME  # type: ignore[no-redef]

_LOGGER = logging.getLogger(__name__)

REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=35)


class AtombergError(Exception):
    """Base error."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status


class AtombergAuthError(AtombergError):
    """API key / refresh token rejected, or Developer Mode disabled."""


class AtombergQuotaError(AtombergError):
    """Daily quota or per-second limit hit (HTTP 429)."""


class AtombergDeviceOffline(AtombergError):
    """Device offline, command not delivered (HTTP 503)."""


@dataclass
class AccessToken:
    """Cached access token."""

    token: str
    fetched_at: datetime

    @property
    def valid(self) -> bool:
        return datetime.now(UTC) - self.fetched_at < TOKEN_LIFETIME


class AtombergApi:
    """Atomberg Home public API client.

    Every call uses one request from the 100/day quota, including failed
    calls, so this client never retries 4xx responses and reuses the access
    token for ~23 hours.
    """

    def __init__(
        self,
        session: aiohttp.ClientSession,
        api_key: str,
        refresh_token: str,
        token: AccessToken | None = None,
        base_url: str = API_BASE,
    ) -> None:
        self._session = session
        self._api_key = api_key
        self._refresh_token = refresh_token
        self._base = base_url.rstrip("/")
        self.token = token
        self._lock = asyncio.Lock()

    async def _raw(
        self,
        method: str,
        path: str,
        bearer: str,
        params: dict[str, str] | None = None,
        body: dict[str, Any] | None = None,
    ) -> Any:
        headers = {
            "x-api-key": self._api_key,
            "Authorization": f"Bearer {bearer}",
            "Accept": "application/json",
        }
        try:
            async with self._session.request(
                method,
                f"{self._base}/{path}",
                headers=headers,
                params=params,
                json=body,
                timeout=REQUEST_TIMEOUT,
            ) as resp:
                try:
                    payload = await resp.json(content_type=None)
                except (aiohttp.ContentTypeError, ValueError):
                    payload = {"message": await resp.text()}
                status = resp.status
        except (TimeoutError, aiohttp.ClientError) as err:
            raise AtombergError(f"Request to {path} failed: {err}") from err

        message = payload.get("message") if isinstance(payload, dict) else payload
        if status == 200:
            return message
        text = message if isinstance(message, str) else str(payload)
        if status in (401, 403):
            raise AtombergAuthError(text, status)
        if status == 429:
            raise AtombergQuotaError(text, status)
        if status == 503:
            raise AtombergDeviceOffline(text, status)
        raise AtombergError(f"HTTP {status}: {text}", status)

    async def async_get_access_token(self, force: bool = False) -> str:
        """Return a valid access token, fetching one only when needed."""
        async with self._lock:
            if not force and self.token and self.token.valid:
                return self.token.token
            msg = await self._raw("GET", "get_access_token", self._refresh_token)
            token = msg.get("access_token") if isinstance(msg, dict) else None
            if not token:
                raise AtombergAuthError("No access_token in response")
            self.token = AccessToken(token, datetime.now(UTC))
            return token

    async def _call(
        self,
        method: str,
        path: str,
        params: dict[str, str] | None = None,
        body: dict[str, Any] | None = None,
    ) -> Any:
        token = await self.async_get_access_token()
        try:
            return await self._raw(method, path, token, params, body)
        except AtombergAuthError as err:
            # 401 = expired/invalid access token: refresh once and retry.
            # 403 = Developer Mode disabled: retrying would only burn quota.
            if err.status != 401:
                raise
            token = await self.async_get_access_token(force=True)
            return await self._raw(method, path, token, params, body)

    async def async_get_devices(self) -> list[dict[str, Any]]:
        msg = await self._call("GET", "get_list_of_devices")
        return list((msg or {}).get("devices_list") or [])

    async def async_get_state(self, device_id: str = "all") -> list[dict[str, Any]]:
        msg = await self._call(
            "GET", "get_device_state", params={"device_id": device_id}
        )
        return list((msg or {}).get("device_state") or [])

    async def async_get_analytics(self, device_id: str = "all") -> list[dict[str, Any]]:
        msg = await self._call(
            "GET", "get_device_analytics", params={"device_id": device_id}
        )
        # The response key is device_state, not device_analytics (per docs).
        return list((msg or {}).get("device_state") or [])

    async def async_send_command(self, device_id: str, command: dict[str, Any]) -> Any:
        _LOGGER.debug("Sending %s to %s", command, device_id)
        return await self._call(
            "POST", "send_command", body={"device_id": device_id, "command": command}
        )

    async def async_get_lock_pin(
        self, device_id: str, start_time: int | None = None, end_time: int | None = None
    ) -> dict[str, Any]:
        """Create a guest PIN. G1 needs only device_id; Azhero/SL1 needs a window (epoch s)."""
        body: dict[str, Any] = {"device_id": device_id}
        if start_time is not None and end_time is not None:
            body["start_time"] = int(start_time)
            body["end_time"] = int(end_time)
        msg = await self._call("POST", "get_lock_dynamic_pin", body=body)
        if isinstance(msg, dict) and isinstance(msg.get("data"), dict):
            return msg["data"]
        # Azhero/SL1 may return its platform's own format unchanged.
        return msg if isinstance(msg, dict) else {"raw": msg}
