"""Config flow for Atomberg Home."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
)

from .api import AtombergApi, AtombergAuthError, AtombergError, AtombergQuotaError
from .const import (
    CONF_ANALYTICS_INTERVAL,
    CONF_API_KEY,
    CONF_DEVICES,
    CONF_LOCAL_UDP,
    CONF_REFRESH_TOKEN,
    CONF_SCAN_INTERVAL,
    DEFAULT_ANALYTICS_INTERVAL_HOURS,
    DEFAULT_SCAN_INTERVAL_MIN,
    DOMAIN,
    MIN_SCAN_INTERVAL_MIN,
    SUPPORTED_TYPES,
)
from .coordinator import STORED_TOKEN, STORED_TOKEN_AT

TYPE_LABELS = {"fan": "Fan", "water_purifier": "Water purifier", "lock": "Lock"}


CONF_NETWORKS = "networks"
# Form value for devices that don't report a Wi-Fi name.
NO_NETWORK = "__unknown__"


def _network(device: dict[str, Any]) -> str:
    """Wi-Fi name of a device. The API has no homes, but this tells them apart."""
    metadata = device.get("metadata")
    ssid = metadata.get("ssid") if isinstance(metadata, dict) else None
    return ssid if isinstance(ssid, str) and ssid else NO_NETWORK


def _by_network(devices: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for device in devices:
        groups.setdefault(_network(device), []).append(device)
    # Devices without a Wi-Fi name go last.
    return dict(sorted(groups.items(), key=lambda g: (g[0] == NO_NETWORK, g[0])))


def _network_selector(devices: list[dict[str, Any]]) -> SelectSelector:
    def label(network: str, members: list[dict[str, Any]]) -> str:
        name = "Unknown Wi-Fi" if network == NO_NETWORK else network
        names = sorted(d.get("name") or d["device_id"] for d in members)
        more = f" and {len(names) - 3} more" if len(names) > 3 else ""
        return f"{name}: {', '.join(names[:3])}{more}"

    return SelectSelector(
        SelectSelectorConfig(
            options=[
                SelectOptionDict(value=network, label=label(network, members))
                for network, members in _by_network(devices).items()
            ],
            multiple=True,
            mode=SelectSelectorMode.LIST,
        )
    )


def _device_options(devices: list[dict[str, Any]]) -> list[SelectOptionDict]:
    groups = _by_network(devices)

    def label(d: dict[str, Any]) -> str:
        kind = TYPE_LABELS.get(d.get("device_type", ""), d.get("device_type", ""))
        room = f", {d['room']}" if d.get("room") else ""
        text = f"{d.get('name') or d['device_id']} ({kind}{room})"
        if len(groups) == 1:
            return text
        network = _network(d)
        return f"{'Unknown Wi-Fi' if network == NO_NETWORK else network}: {text}"

    return [
        SelectOptionDict(value=d["device_id"], label=label(d))
        for members in groups.values()
        for d in sorted(
            members, key=lambda d: (d.get("device_type", ""), d.get("name") or "")
        )
    ]


def _device_selector(devices: list[dict[str, Any]]) -> SelectSelector:
    return SelectSelector(
        SelectSelectorConfig(
            options=_device_options(devices),
            multiple=True,
            mode=SelectSelectorMode.LIST,
        )
    )


SCHEMA = vol.Schema(
    {
        vol.Required(CONF_API_KEY): str,
        vol.Required(CONF_REFRESH_TOKEN): str,
    }
)


class AtombergConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    def __init__(self) -> None:
        self._devices: list[dict[str, Any]] = []
        self._data: dict[str, Any] = {}

    async def _validate(
        self, data: dict[str, Any]
    ) -> tuple[dict[str, str], dict[str, Any]]:
        """Uses 2 API calls: access token + device list."""
        errors: dict[str, str] = {}
        extra: dict[str, Any] = {}
        api = AtombergApi(
            async_get_clientsession(self.hass),
            data[CONF_API_KEY].strip(),
            data[CONF_REFRESH_TOKEN].strip(),
        )
        try:
            devices = await api.async_get_devices()
        except AtombergAuthError:
            errors["base"] = "invalid_auth"
        except AtombergQuotaError:
            errors["base"] = "quota"
        except AtombergError:
            errors["base"] = "cannot_connect"
        else:
            self._devices = [
                d
                for d in devices
                if d.get("device_type") in SUPPORTED_TYPES and d.get("device_id")
            ]
            if not self._devices:
                errors["base"] = "no_devices"
            if api.token:
                extra = {
                    STORED_TOKEN: api.token.token,
                    STORED_TOKEN_AT: api.token.fetched_at.isoformat(),
                }
        return errors, extra

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            # Unique per API key (hashed; never store the key as an id).
            uid = hashlib.sha256(user_input[CONF_API_KEY].strip().encode()).hexdigest()[
                :16
            ]
            await self.async_set_unique_id(uid)
            self._abort_if_unique_id_configured()
            errors, extra = await self._validate(user_input)
            if not errors:
                self._data = {
                    CONF_API_KEY: user_input[CONF_API_KEY].strip(),
                    CONF_REFRESH_TOKEN: user_input[CONF_REFRESH_TOKEN].strip(),
                    **extra,
                }
                if len(self._devices) == 1:
                    return self.async_create_entry(
                        title="Atomberg Home", data=self._data
                    )
                if len(_by_network(self._devices)) > 1:
                    return await self.async_step_networks()
                return await self.async_step_devices()
        return self.async_show_form(step_id="user", data_schema=SCHEMA, errors=errors)

    async def async_step_networks(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """One account can cover several homes: pick them by Wi-Fi network."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if chosen := user_input.get(CONF_NETWORKS):
                self._devices = [d for d in self._devices if _network(d) in chosen]
                return await self.async_step_devices()
            errors["base"] = "no_networks_selected"
        return self.async_show_form(
            step_id="networks",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_NETWORKS, default=[]): _network_selector(
                        self._devices
                    )
                }
            ),
            errors=errors,
        )

    async def async_step_devices(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pick which devices on the account this Home Assistant should load."""
        errors: dict[str, str] = {}
        if user_input is not None:
            chosen = user_input.get(CONF_DEVICES) or []
            if chosen:
                return self.async_create_entry(
                    title="Atomberg Home",
                    data=self._data,
                    options={CONF_DEVICES: chosen},
                )
            errors["base"] = "no_devices_selected"
        return self.async_show_form(
            step_id="devices",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_DEVICES, default=[d["device_id"] for d in self._devices]
                    ): _device_selector(self._devices)
                }
            ),
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            errors, extra = await self._validate(user_input)
            if not errors:
                entry = self._get_reauth_entry()
                return self.async_update_reload_and_abort(
                    entry,
                    data={
                        CONF_API_KEY: user_input[CONF_API_KEY].strip(),
                        CONF_REFRESH_TOKEN: user_input[CONF_REFRESH_TOKEN].strip(),
                        **extra,
                    },
                )
        return self.async_show_form(
            step_id="reauth_confirm", data_schema=SCHEMA, errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> AtombergOptionsFlow:
        return AtombergOptionsFlow()


class AtombergOptionsFlow(OptionsFlow):
    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        coordinator = getattr(self.config_entry, "runtime_data", None)
        all_devices = list(getattr(coordinator, "all_devices", {}).values())
        if user_input is not None:
            if all_devices and not user_input.get(CONF_DEVICES):
                errors["base"] = "no_devices_selected"
            else:
                return self.async_create_entry(data=user_input)
        opts = self.config_entry.options
        device_field: dict[Any, Any] = {}
        if all_devices:
            device_field = {
                vol.Required(
                    CONF_DEVICES,
                    default=opts.get(CONF_DEVICES)
                    or [d["device_id"] for d in all_devices],
                ): _device_selector(all_devices)
            }
        return self.async_show_form(
            step_id="init",
            errors=errors,
            data_schema=vol.Schema(
                {
                    **device_field,
                    vol.Required(
                        CONF_SCAN_INTERVAL,
                        default=opts.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL_MIN),
                    ): vol.All(
                        vol.Coerce(int), vol.Range(min=MIN_SCAN_INTERVAL_MIN, max=720)
                    ),
                    vol.Required(
                        CONF_ANALYTICS_INTERVAL,
                        default=opts.get(
                            CONF_ANALYTICS_INTERVAL, DEFAULT_ANALYTICS_INTERVAL_HOURS
                        ),
                    ): vol.All(vol.Coerce(int), vol.Range(min=1, max=24)),
                    vol.Required(
                        CONF_LOCAL_UDP, default=opts.get(CONF_LOCAL_UDP, True)
                    ): bool,
                }
            ),
        )
