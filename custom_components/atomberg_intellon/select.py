"""Selects: purification mode and fallback mode."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import FALLBACK_MODES, MODES
from .coordinator import AtombergConfigEntry
from .entity import AtombergEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AtombergConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    entities: list[SelectEntity] = []
    for dev_id in coordinator.devices:
        entities.append(AtombergModeSelect(coordinator, dev_id, "mode", MODES))
        entities.append(AtombergModeSelect(coordinator, dev_id, "fallback_mode", FALLBACK_MODES))
    async_add_entities(entities)


class AtombergModeSelect(AtombergEntity, SelectEntity):
    def __init__(self, coordinator, device_id: str, key: str, modes: dict[int, str]) -> None:
        super().__init__(coordinator, device_id, key)
        self._key = key
        self._modes = modes
        self._by_name = {v: k for k, v in modes.items()}
        self._attr_options = list(modes.values())

    @property
    def current_option(self) -> str | None:
        return self._modes.get(self.state_data.get(self._key))

    async def async_select_option(self, option: str) -> None:
        await self._send({self._key: self._by_name[option]})
