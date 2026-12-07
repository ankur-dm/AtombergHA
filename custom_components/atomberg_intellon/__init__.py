"""Atomberg Intellon water purifier integration (official Atomberg Home public API)."""

from __future__ import annotations

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import AtombergApi
from .const import CONF_API_KEY, CONF_REFRESH_TOKEN
from .coordinator import AtombergConfigEntry, AtombergCoordinator, token_from_entry

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.SWITCH,
    Platform.TIME,
]


async def async_setup_entry(hass: HomeAssistant, entry: AtombergConfigEntry) -> bool:
    api = AtombergApi(
        async_get_clientsession(hass),
        entry.data[CONF_API_KEY],
        entry.data[CONF_REFRESH_TOKEN],
        token=token_from_entry(entry.data),
    )
    coordinator = AtombergCoordinator(hass, entry, api)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    options = dict(entry.options)

    async def _async_options_changed(hass: HomeAssistant, entry: AtombergConfigEntry) -> None:
        # The coordinator also writes the cached access token into entry.data;
        # only reload when the user actually changed options.
        if dict(entry.options) != options:
            await hass.config_entries.async_reload(entry.entry_id)

    entry.async_on_unload(entry.add_update_listener(_async_options_changed))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: AtombergConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
