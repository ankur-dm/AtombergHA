"""Atomberg Home integration: fans, water purifiers and smart locks (official public API v2)."""

from __future__ import annotations

from datetime import datetime
import logging
from pathlib import Path

import voluptuous as vol
from homeassistant.components.http import StaticPathConfig
from homeassistant.const import Platform
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import AtombergApi
from .const import (
    CONF_API_KEY,
    CONF_CONNECTION,
    CONF_REFRESH_TOKEN,
    CONNECTION_LOCAL,
    DEVICE_TYPE_LOCK,
    DEVICE_TYPE_PURIFIER,
    DOMAIN,
)
from .coordinator import AtombergConfigEntry, AtombergCoordinator, token_from_entry
from .local import FILTER_LIFE

_LOGGER = logging.getLogger(__name__)

CARDS_FILE = Path(__file__).parent / "frontend" / "atomberg-cards.js"
CARDS_URL = f"/{DOMAIN}/atomberg-cards.js"

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.FAN,
    Platform.LIGHT,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.TIME,
]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

SERVICE_GUEST_PIN = "create_guest_pin"
PIN_SCHEMA = vol.Schema(
    {
        vol.Required("device_id"): cv.string,
        vol.Optional("start"): cv.datetime,
        vol.Optional("end"): cv.datetime,
    }
)

SERVICE_RESET_FILTER = "reset_filter"
RESET_FILTER_SCHEMA = vol.Schema(
    {
        vol.Required("device_id"): cv.string,
        vol.Required("part"): vol.In(list(FILTER_LIFE)),
        vol.Optional("undo", default=False): cv.boolean,
    }
)


def _find_device(
    hass: HomeAssistant, ha_device_id: str
) -> tuple[AtombergCoordinator, str]:
    """Home Assistant device id -> (coordinator, Atomberg device id)."""
    device = dr.async_get(hass).async_get(ha_device_id)
    atomberg_id = next(
        (i[1] for i in (device.identifiers if device else ()) if i[0] == DOMAIN), ""
    )
    for entry in hass.config_entries.async_loaded_entries(DOMAIN):
        if atomberg_id in entry.runtime_data.devices:
            return entry.runtime_data, atomberg_id
    raise ServiceValidationError("Unknown Atomberg device")


async def _async_register_cards(hass: HomeAssistant) -> None:
    """Serve the bundled dashboard cards and load them in every dashboard."""
    if hass.http is None or "frontend" not in hass.config.components:
        return
    from homeassistant.components.frontend import add_extra_js_url  # noqa: PLC0415
    from homeassistant.loader import async_get_integration  # noqa: PLC0415

    version = (await async_get_integration(hass, DOMAIN)).version

    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARDS_URL, str(CARDS_FILE), cache_headers=False)]
    )
    # The version in the URL makes browsers fetch the new file after an update.
    add_extra_js_url(hass, f"{CARDS_URL}?v={version}")


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    try:
        await _async_register_cards(hass)
    except Exception:  # noqa: BLE001 - the cards are optional
        _LOGGER.warning("Could not register the Atomberg dashboard cards", exc_info=True)

    async def create_guest_pin(call: ServiceCall) -> ServiceResponse:
        coordinator, atomberg_id = _find_device(hass, call.data["device_id"])
        info = coordinator.devices[atomberg_id]
        if info.get("device_type") != DEVICE_TYPE_LOCK:
            raise ServiceValidationError("That device is not an Atomberg smart lock")
        start: datetime | None = call.data.get("start")
        end: datetime | None = call.data.get("end")
        if info.get("series") != "G1" and not (start and end):
            raise ServiceValidationError(
                "This lock needs a start and end time for the guest PIN"
            )
        data = await coordinator.async_lock_pin(
            atomberg_id,
            int(start.timestamp()) if start else None,
            int(end.timestamp()) if end else None,
        )
        return {
            "pin": data.get("otp"),
            "valid_from": data.get("validStartTime"),
            "valid_until": data.get("validEndTime"),
            "raw": data,
        }

    hass.services.async_register(
        DOMAIN,
        SERVICE_GUEST_PIN,
        create_guest_pin,
        schema=PIN_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )

    async def reset_filter(call: ServiceCall) -> None:
        coordinator, device_id = _find_device(hass, call.data["device_id"])
        if coordinator.devices[device_id].get("device_type") != DEVICE_TYPE_PURIFIER:
            raise ServiceValidationError("That device is not an Atomberg purifier")
        if call.data["undo"]:
            await coordinator.async_undo_filter_replaced(device_id, call.data["part"])
        else:
            await coordinator.async_filter_replaced(device_id, call.data["part"])

    hass.services.async_register(
        DOMAIN, SERVICE_RESET_FILTER, reset_filter, schema=RESET_FILTER_SCHEMA
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: AtombergConfigEntry) -> bool:
    api = (
        None
        if entry.data.get(CONF_CONNECTION) == CONNECTION_LOCAL
        else AtombergApi(
            async_get_clientsession(hass),
            entry.data[CONF_API_KEY],
            entry.data[CONF_REFRESH_TOKEN],
            token=token_from_entry(entry.data),
        )
    )
    coordinator = AtombergCoordinator(hass, entry, api)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    _remove_unselected_devices(hass, entry, coordinator)
    options = dict(entry.options)

    async def _async_options_changed(
        hass: HomeAssistant, entry: AtombergConfigEntry
    ) -> None:
        # The coordinator also writes the cached access token into entry.data;
        # only reload when the user actually changed options.
        if dict(entry.options) != options:
            await hass.config_entries.async_reload(entry.entry_id)

    entry.async_on_unload(entry.add_update_listener(_async_options_changed))
    return True


def _remove_unselected_devices(
    hass: HomeAssistant, entry: AtombergConfigEntry, coordinator: AtombergCoordinator
) -> None:
    """Drop devices (and their entities) the user deselected in the options."""
    registry = dr.async_get(hass)
    for device in dr.async_entries_for_config_entry(registry, entry.entry_id):
        ids = {i[1] for i in device.identifiers if i[0] == DOMAIN}
        if ids and not ids & coordinator.devices.keys():
            registry.async_update_device(
                device.id, remove_config_entry_id=entry.entry_id
            )


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: AtombergConfigEntry, device: dr.DeviceEntry
) -> bool:
    """Allow deleting a device from the UI once it's no longer loaded."""
    ids = {i[1] for i in device.identifiers if i[0] == DOMAIN}
    return not ids & entry.runtime_data.devices.keys()


async def async_unload_entry(hass: HomeAssistant, entry: AtombergConfigEntry) -> bool:
    ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if ok and entry.runtime_data.local:
        entry.runtime_data.local.stop()
    return ok
