"""Data coordinator for Atomberg Home devices (fans, purifiers, locks)."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import (
    ConfigEntryAuthFailed,
    ConfigEntryNotReady,
    HomeAssistantError,
)
from homeassistant.helpers.storage import Store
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
    CONF_DEVICES,
    CONF_LOCAL_DEVICES,
    CONF_LOCAL_UDP,
    LOCAL_POLL_S,
    CONF_SCAN_INTERVAL,
    DEFAULT_ANALYTICS_INTERVAL_HOURS,
    DEFAULT_SCAN_INTERVAL_MIN,
    DEVICE_TYPE_FAN,
    DEVICE_TYPE_LOCK,
    DEVICE_TYPE_PURIFIER,
    DOMAIN,
    FAN_CMD_TO_STATE,
    FAN_TIMER_HOURS,
    LOCAL_STATE_MAX_AGE_S,
    LOCAL_STATE_RETRY_S,
    PURIFIER_LOCAL_ONLY,
    SUPPORTED_TYPES,
    TDS_THRESHOLD_MAX,
    TDS_THRESHOLD_MIN,
)
from .local import (
    FILTER_LIFE,
    READ_COMMAND,
    LocalDevices,
    local_device_info,
    purifier_filter_health,
)

_LOGGER = logging.getLogger(__name__)

STORED_TOKEN = "access_token"
LOCAL_ONLY_STATE = frozenset(
    {
        "bypass_water_check",
        "local_uv_runtime_hours",
        "local_lifetime_liters",
        "local_water_saved_liters",
        "local_tank_level_liters",
        "filling",
        "local_filter_health",
        "local_counters",
        "local_seen_at",
        "diagnostic_faults",
    }
)
STORED_TOKEN_AT = "access_token_at"
FILTER_STORE_VERSION = 1


@dataclass
class DeviceData:
    """Everything known about one device."""

    info: dict[str, Any]
    state: dict[str, Any] = field(default_factory=dict)
    analytics: dict[str, Any] = field(default_factory=dict)

    @property
    def type(self) -> str:
        return self.info.get("device_type", "")

    @property
    def commands(self) -> set[str]:
        return {c.get("command") for c in self.info.get("supported_commands") or []}


# Kept for readability in purifier platforms.
PurifierData = DeviceData

type AtombergConfigEntry = ConfigEntry[AtombergCoordinator]


class AtombergCoordinator(DataUpdateCoordinator[dict[str, DeviceData]]):
    """Polls get_device_state (device_id=all, one call) and, less often, analytics.

    Fans also update in real time from local UDP broadcasts when enabled.
    """

    config_entry: AtombergConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: AtombergConfigEntry,
        api: AtombergApi | None,
    ) -> None:
        # No api: local-only setup, everything over the home network.
        self.cloud = api is not None
        interval = (
            timedelta(minutes=entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_MIN))
            if self.cloud
            else timedelta(seconds=LOCAL_POLL_S)
        )
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=interval,
        )
        self.api = api
        self._analytics_every = timedelta(
            hours=entry.options.get(
                CONF_ANALYTICS_INTERVAL, DEFAULT_ANALYTICS_INTERVAL_HOURS
            )
        )
        self._analytics_at: datetime | None = None
        self.devices: dict[str, dict[str, Any]] = {}
        self.all_devices: dict[str, dict[str, Any]] = {}
        self.local: LocalDevices | None = None
        # Purifier id -> (when we last asked for its status, unanswered requests)
        self._local_asked: dict[str, tuple[float, int]] = {}
        self._local_wanted = not self.cloud or entry.options.get(CONF_LOCAL_UDP, True)
        # Filter replacements: purifier id -> part -> {at, counters, previous}.
        # Kept outside the config entry, so it survives removing and re-adding it.
        self._filter_store: Store[dict[str, dict[str, Any]]] = Store(
            hass, FILTER_STORE_VERSION, f"{DOMAIN}.filter_replacements"
        )
        self._replaced: dict[str, dict[str, Any]] = {}

    @property
    def local_enabled(self) -> bool:
        return self._local_wanted

    def heard_locally(self, device_id: str) -> bool:
        return bool(self.local and self.local.ip_for(device_id))

    def of_type(self, device_type: str) -> list[str]:
        return [
            d for d, i in self.devices.items() if i.get("device_type") == device_type
        ]

    async def _async_setup(self) -> None:
        self._replaced = await self._filter_store.async_load() or {}
        if not self.cloud:
            await self._async_setup_local()
            return
        try:
            devices = await self.api.async_get_devices()
        except AtombergAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except AtombergError as err:
            raise UpdateFailed(f"Could not list devices: {err}") from err
        finally:
            self._persist_token()
        self.all_devices = {
            d["device_id"]: d
            for d in devices
            if d.get("device_type") in SUPPORTED_TYPES and d.get("device_id")
        }
        selected = self.config_entry.options.get(CONF_DEVICES)
        self.devices = {
            k: v
            for k, v in self.all_devices.items()
            if selected is None or k in selected
        }
        _LOGGER.debug(
            "Found devices: %s",
            {k: v.get("device_type") for k, v in self.devices.items()},
        )
        purifiers = set(self.of_type(DEVICE_TYPE_PURIFIER))
        if self._local_wanted and (self.of_type(DEVICE_TYPE_FAN) or purifiers):
            self.local = LocalDevices(
                self._on_local_state, purifiers, self._on_local_beacon
            )
            try:
                await self.local.start()
            except OSError as err:
                _LOGGER.warning(
                    "Local UDP disabled, could not listen on port 5625 (%s). "
                    "Another integration may be using it",
                    err,
                )
                self.local = None

    async def _async_setup_local(self) -> None:
        """Local-only setup: devices were found on the LAN during setup."""
        stored = self.config_entry.data.get(CONF_LOCAL_DEVICES) or []
        self.all_devices = {d["device_id"]: local_device_info(d) for d in stored}
        self.devices = dict(self.all_devices)
        self.local = LocalDevices(
            self._on_local_state,
            set(self.of_type(DEVICE_TYPE_PURIFIER)),
            self._on_local_beacon,
        )
        try:
            await self.local.start()
        except OSError as err:
            self.local = None
            raise ConfigEntryNotReady(
                f"Could not listen for Atomberg devices on UDP 5625: {err}"
            ) from err

    async def async_shutdown(self) -> None:
        if self.local:
            self.local.stop()
        await super().async_shutdown()

    def _stored_threshold(self, device_id: str) -> Any:
        for record in self.config_entry.data.get(CONF_LOCAL_DEVICES) or []:
            if record.get("device_id") == device_id:
                return record.get("tds_threshold")
        return None

    @callback
    def _remember_threshold(self, device_id: str, threshold: Any) -> None:
        """Local-only: keep the TDS threshold, the safe value to re-send after a restart."""
        if not isinstance(threshold, (int, float)) or threshold == self._stored_threshold(
            device_id
        ):
            return
        entry = self.config_entry
        devices = [
            {**r, "tds_threshold": int(threshold)} if r.get("device_id") == device_id else r
            for r in entry.data.get(CONF_LOCAL_DEVICES) or []
        ]
        self.hass.config_entries.async_update_entry(
            entry, data={**entry.data, CONF_LOCAL_DEVICES: devices}
        )

    @callback
    def _on_local_state(self, device_id: str, state: dict[str, Any]) -> None:
        if not self.data or device_id not in self.data:
            return
        if not self.cloud and "tds_threshold" in state:
            self._remember_threshold(device_id, state["tds_threshold"])
        if self.data[device_id].type == DEVICE_TYPE_PURIFIER:
            # Local purifier state lacks cloud-only keys; merge, don't replace.
            state = {**state, "local_seen_at": int(datetime.now(UTC).timestamp())}
            self._local_asked.pop(device_id, None)
        self.data[device_id].state.update(state)
        self._update_filter_health(device_id)
        self.async_update_listeners()

    @callback
    def _update_filter_health(self, device_id: str) -> None:
        """Recalculate health, counting only usage since each part was replaced."""
        state = self.data[device_id].state
        if not (counters := state.get("local_counters")):
            return
        state["local_filter_health"] = purifier_filter_health(
            counters,
            {
                part: record["counters"]
                for part, record in self._replaced.get(device_id, {}).items()
            },
        )

    def filter_replaced_at(self, device_id: str, part: str) -> datetime | None:
        record = self._replaced.get(device_id, {}).get(part)
        return datetime.fromtimestamp(record["at"], UTC) if record else None

    async def async_filter_replaced(self, device_id: str, part: str) -> None:
        """Count a part's life from now. Nothing is sent to the purifier."""
        if part not in FILTER_LIFE:
            raise HomeAssistantError(f"Unknown purifier part: {part}")
        device = (self.data or {}).get(device_id)
        counters = device.state.get("local_counters") if device else None
        if not counters:
            raise HomeAssistantError(
                "The purifier hasn't reported its usage over the local network yet. "
                "Try again in a minute."
            )
        parts = self._replaced.setdefault(device_id, {})
        previous = parts.get(part)
        parts[part] = {
            "at": int(datetime.now(UTC).timestamp()),
            "counters": dict(counters),
            "previous": {k: previous[k] for k in ("at", "counters")}
            if previous
            else None,
        }
        await self._async_filters_changed(device_id)

    async def async_undo_filter_replaced(self, device_id: str, part: str) -> None:
        """Take back the last replacement of a part (one step)."""
        parts = self._replaced.get(device_id, {})
        if part not in parts:
            raise HomeAssistantError("There is no replacement to undo for that part")
        if previous := parts[part].get("previous"):
            parts[part] = {**previous, "previous": None}
        else:
            del parts[part]
        await self._async_filters_changed(device_id)

    async def _async_filters_changed(self, device_id: str) -> None:
        # Another account may use the same file: only change this purifier's part.
        stored = await self._filter_store.async_load() or {}
        stored[device_id] = self._replaced.get(device_id, {})
        await self._filter_store.async_save(stored)
        if self.data and device_id in self.data:
            self._update_filter_health(device_id)
            self.async_update_listeners()

    @callback
    def _on_local_beacon(self, device_id: str, newly_seen: bool) -> None:
        """A device announced itself on the LAN (about once a second)."""
        if not self.data or device_id not in self.data:
            return
        self._request_local_state(device_id)
        if newly_seen:
            if not self.cloud:
                self.data[device_id].state["is_online"] = True
            self.async_update_listeners()

    @callback
    def _request_local_state(self, device_id: str) -> None:
        """Make a purifier broadcast its full status if we have no recent one.

        Purifiers stay quiet until asked. {"read": 1} makes a W2 answer within
        a second (checked 10 of 10 on firmware 4.2.4). If reads go unanswered,
        re-sending the TDS threshold it already has also makes it report.
        """
        device = self.data[device_id]
        if not self.local or device.type != DEVICE_TYPE_PURIFIER:
            return
        now = datetime.now(UTC).timestamp()
        if now - device.state.get("local_seen_at", 0) < LOCAL_STATE_MAX_AGE_S:
            return
        asked_at, tries = self._local_asked.get(device_id, (0.0, 0))
        wait = min(
            LOCAL_STATE_RETRY_S * 2 ** min(max(tries - 1, 0), 10), LOCAL_STATE_MAX_AGE_S
        )
        if tries and now - asked_at < wait:
            return
        if not self.local.send(device_id, READ_COMMAND):
            return
        self._local_asked[device_id] = (now, tries + 1)
        if tries < 2:
            return
        threshold = device.state.get("tds_threshold")
        if threshold is None and not self.cloud:
            threshold = self._stored_threshold(device_id)
        if (
            isinstance(threshold, (int, float))
            and TDS_THRESHOLD_MIN <= threshold <= TDS_THRESHOLD_MAX
        ):
            self.local.send(device_id, {"tds_threshold": int(threshold)})

    def _persist_token(self) -> None:
        """Keep the access token across restarts so we don't spend quota on it."""
        if not self.api:
            return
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

    async def _async_update_local(self) -> dict[str, DeviceData]:
        """Local-only: state comes from broadcasts; ask purifiers for theirs."""
        first = self.data is None
        previous = self.data or {}
        result: dict[str, DeviceData] = {}
        for dev_id, info in self.devices.items():
            prev = previous.get(dev_id)
            state = prev.state if prev else {}
            state["is_online"] = self.heard_locally(dev_id)
            result[dev_id] = DeviceData(info=info, state=state)
        if first:
            # Replies must find their device while setup is still running.
            self.data = result
        for dev_id in self.of_type(DEVICE_TYPE_PURIFIER):
            if self.local:
                # Readings every poll; the threshold fallback stays rate-limited.
                self.local.send(dev_id, READ_COMMAND)
        if first and self.local:
            # Give purifiers a moment to answer, so setup starts with readings.
            for _ in range(20):
                await asyncio.sleep(0.2)
                if all(
                    "local_seen_at" in d.state
                    for d in result.values()
                    if d.type == DEVICE_TYPE_PURIFIER
                ):
                    break
        return result

    async def _async_update_data(self) -> dict[str, DeviceData]:
        if not self.devices:
            return {}
        if not self.cloud:
            return await self._async_update_local()
        previous = self.data or {}
        want_analytics = any(
            i.get("device_type") != DEVICE_TYPE_LOCK for i in self.devices.values()
        )
        try:
            states = {
                s.get("device_id"): s for s in await self.api.async_get_state("all")
            }
            now = datetime.now(UTC)
            analytics: dict[str, dict[str, Any]] | None = None
            if want_analytics and (
                self._analytics_at is None
                or now - self._analytics_at >= self._analytics_every
            ):
                try:
                    analytics = {
                        a.get("device_id"): a
                        for a in await self.api.async_get_analytics("all")
                    }
                except AtombergQuotaError:
                    raise
                except AtombergError as err:
                    _LOGGER.debug("Analytics not available: %s", err)
                self._analytics_at = now
        except AtombergAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except AtombergQuotaError as err:
            raise UpdateFailed(
                f"Atomberg API quota exhausted (resets 00:00 UTC): {err}"
            ) from err
        except AtombergError as err:
            raise UpdateFailed(str(err)) from err
        finally:
            self._persist_token()

        result: dict[str, DeviceData] = {}
        for dev_id, info in self.devices.items():
            prev = previous.get(dev_id)
            state = states.get(dev_id) or (prev.state if prev else {})
            if prev and state is not prev.state:
                # Keep values only the local broadcast provides.
                state = {
                    **{k: v for k, v in prev.state.items() if k in LOCAL_ONLY_STATE},
                    **state,
                }
            result[dev_id] = DeviceData(
                info=info,
                state=state,
                analytics=(
                    analytics.get(dev_id, {})
                    if analytics is not None
                    else (prev.analytics if prev else {})
                ),
            )
        return result

    async def async_send(self, device_id: str, command: dict[str, Any]) -> None:
        """Send a command (locally over UDP for fans when possible) and update optimistically.

        We do not poll right after a cloud command, to save quota; the next
        scheduled refresh confirms it. Fans confirm via their UDP broadcast.
        """
        info = self.devices.get(device_id, {})
        is_fan = info.get("device_type") == DEVICE_TYPE_FAN
        local_only = not self.cloud or bool(PURIFIER_LOCAL_ONLY & command.keys())
        if local_only:
            if not (self.local and self.local.send(device_id, command)):
                raise HomeAssistantError(
                    "The device hasn't been heard on the local network (UDP 5625). "
                    "Check that it is powered on and that Home Assistant can receive "
                    "LAN broadcasts."
                    if not self.cloud
                    else "This setting only works over the local network, and the "
                    "purifier hasn't been heard on UDP 5625. Check that local UDP is "
                    "enabled and that Home Assistant can receive LAN broadcasts."
                )
            sent_locally = True
        else:
            sent_locally = bool(
                is_fan and self.local and self.local.send(device_id, command)
            )
        if not sent_locally:
            try:
                await self.api.async_send_command(device_id, command)
            except AtombergDeviceOffline as err:
                raise HomeAssistantError(f"Device is offline: {err}") from err
            except AtombergQuotaError as err:
                raise HomeAssistantError(
                    f"Atomberg API quota exhausted: {err}"
                ) from err
            except AtombergAuthError as err:
                self.config_entry.async_start_reauth(self.hass)
                raise HomeAssistantError(f"Authentication failed: {err}") from err
            except AtombergError as err:
                raise HomeAssistantError(f"Command failed: {err}") from err
            finally:
                self._persist_token()

        if self.data and device_id in self.data:
            st = self.data[device_id].state
            if is_fan:
                for k, v in command.items():
                    if k in FAN_CMD_TO_STATE:
                        st[FAN_CMD_TO_STATE[k]] = v
                    elif k == "timer":
                        st["timer_hours"] = FAN_TIMER_HOURS.get(v, 0)
                        st["timer_time_elapsed_mins"] = 0
            else:
                st.update(command)
            self.async_update_listeners()

    async def async_lock_pin(
        self, device_id: str, start: int | None = None, end: int | None = None
    ) -> dict[str, Any]:
        if not self.api:
            raise HomeAssistantError("Guest PINs need an Atomberg account")
        try:
            return await self.api.async_get_lock_pin(device_id, start, end)
        except AtombergQuotaError as err:
            raise HomeAssistantError(f"Atomberg API quota exhausted: {err}") from err
        except AtombergError as err:
            raise HomeAssistantError(f"Could not create guest PIN: {err}") from err
        finally:
            self._persist_token()


def token_from_entry(data: dict[str, Any]) -> AccessToken | None:
    token = data.get(STORED_TOKEN)
    at = data.get(STORED_TOKEN_AT)
    if not token or not at:
        return None
    try:
        return AccessToken(token, datetime.fromisoformat(at))
    except ValueError:
        return None
