"""Data coordinator for Atomberg Intellon purifiers."""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import (
    AccessToken,
    AtombergApi,
    AtombergAuthError,
    AtombergDeviceOffline,
    AtombergError,
    AtombergQuotaError,
)
from .const import (
    CONF_ANALYTICS_INTERVAL,
    CONF_SCAN_INTERVAL,
    DEFAULT_ANALYTICS_INTERVAL_HOURS,
    DEFAULT_SCAN_INTERVAL_MIN,
    DEVICE_TYPE_PURIFIER,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)

STORED_TOKEN = "access_token"
STORED_TOKEN_AT = "access_token_at"


@dataclass
class PurifierData:
    """Everything known about one purifier."""

    info: dict[str, Any]
    state: dict[str, Any] = field(default_factory=dict)
    analytics: dict[str, Any] = field(default_factory=dict)


type AtombergConfigEntry = ConfigEntry["AtombergCoordinator"]


class AtombergCoordinator(DataUpdateCoordinator[dict[str, PurifierData]]):
    """Polls get_device_state (device_id=all, one call) and, less often, analytics."""

    config_entry: AtombergConfigEntry

    def __init__(self, hass: HomeAssistant, entry: AtombergConfigEntry, api: AtombergApi) -> None:
        minutes = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_MIN)
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=timedelta(minutes=minutes),
        )
        self.api = api
        self._analytics_every = timedelta(
            hours=entry.options.get(CONF_ANALYTICS_INTERVAL, DEFAULT_ANALYTICS_INTERVAL_HOURS)
        )
        self._analytics_at: datetime | None = None
        self.devices: dict[str, dict[str, Any]] = {}

    async def _async_setup(self) -> None:
        try:
            devices = await self.api.async_get_devices()
        except AtombergAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except AtombergError as err:
            raise UpdateFailed(f"Could not list devices: {err}") from err
        finally:
            self._persist_token()
        self.devices = {
            d["device_id"]: d
            for d in devices
            if d.get("device_type") == DEVICE_TYPE_PURIFIER and d.get("device_id")
        }
        _LOGGER.debug("Found purifiers: %s", list(self.devices))

    def _persist_token(self) -> None:
        """Keep the access token across restarts so we don't spend quota on it."""
        tok = self.api.token
        if not tok or self.config_entry.data.get(STORED_TOKEN) == tok.token:
            return
        self.hass.config_entries.async_update_entry(
            self.config_entry,
            data={
                **self.config_entry.data,
                STORED_TOKEN: tok.token,
                STORED_TOKEN_AT: tok.fetched_at.isoformat(),
            },
        )

    async def _async_update_data(self) -> dict[str, PurifierData]:
        if not self.devices:
            return {}
        previous = self.data or {}
        try:
            states = {s.get("device_id"): s for s in await self.api.async_get_state("all")}
            now = datetime.now(UTC)
            analytics: dict[str, dict[str, Any]] | None = None
            if self._analytics_at is None or now - self._analytics_at >= self._analytics_every:
                try:
                    analytics = {
                        a.get("device_id"): a for a in await self.api.async_get_analytics("all")
                    }
                    self._analytics_at = now
                except AtombergQuotaError:
                    raise
                except AtombergError as err:
                    _LOGGER.debug("Analytics not available: %s", err)
                    self._analytics_at = now
        except AtombergAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except AtombergQuotaError as err:
            raise UpdateFailed(f"Atomberg API quota exhausted (resets 00:00 UTC): {err}") from err
        except AtombergError as err:
            raise UpdateFailed(str(err)) from err
        finally:
            self._persist_token()

        result: dict[str, PurifierData] = {}
        for dev_id, info in self.devices.items():
            prev = previous.get(dev_id)
            result[dev_id] = PurifierData(
                info=info,
                state=states.get(dev_id) or (prev.state if prev else {}),
                analytics=(
                    analytics.get(dev_id, {})
                    if analytics is not None
                    else (prev.analytics if prev else {})
                ),
            )
        return result

    async def async_send(self, device_id: str, command: dict[str, Any]) -> None:
        """Send a command and optimistically apply it to the cached state.

        We do not poll right after a command, to save quota; the next
        scheduled refresh confirms it.
        """
        try:
            await self.api.async_send_command(device_id, command)
        except AtombergDeviceOffline as err:
            raise HomeAssistantError(f"Purifier is offline: {err}") from err
        except AtombergQuotaError as err:
            raise HomeAssistantError(f"Atomberg API quota exhausted: {err}") from err
        except AtombergAuthError as err:
            self.config_entry.async_start_reauth(self.hass)
            raise HomeAssistantError(f"Authentication failed: {err}") from err
        except AtombergError as err:
            raise HomeAssistantError(f"Command failed: {err}") from err
        finally:
            self._persist_token()

        if self.data and device_id in self.data:
            self.data[device_id].state.update(command)
            self.async_update_listeners()


def token_from_entry(data: dict[str, Any]) -> AccessToken | None:
    token = data.get(STORED_TOKEN)
    at = data.get(STORED_TOKEN_AT)
    if not token or not at:
        return None
    try:
        return AccessToken(token, datetime.fromisoformat(at))
    except ValueError:
        return None
