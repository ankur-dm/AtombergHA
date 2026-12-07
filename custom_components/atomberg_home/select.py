"""Selects: purifier mode and fallback mode; fan timer."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import (
    DEVICE_TYPE_FAN,
    DEVICE_TYPE_PURIFIER,
    FALLBACK_MODES,
    FAN_TIMER_HOURS,
    FAN_TIMER_OPTIONS,
    MODES,
)
from .coordinator import AtombergConfigEntry
from .entity import AtombergEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AtombergConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    entities: list[SelectEntity] = []
    for dev_id in coordinator.of_type(DEVICE_TYPE_PURIFIER):
        entities.append(AtombergModeSelect(coordinator, dev_id, "mode", MODES))
        entities.append(
            AtombergModeSelect(coordinator, dev_id, "fallback_mode", FALLBACK_MODES)
        )
    for dev_id in coordinator.of_type(DEVICE_TYPE_FAN):
        entities.append(AtombergFanTimer(coordinator, dev_id))
    async_add_entities(entities)


class AtombergFanTimer(AtombergEntity, SelectEntity):
    """Fan sleep timer: off, 1h, 2h, 3h, 6h."""

    _attr_options = list(FAN_TIMER_OPTIONS.values())
    _attr_icon = "mdi:timer-outline"

    def __init__(self, coordinator, device_id: str) -> None:
        super().__init__(coordinator, device_id, "fan_timer")

    @property
    def current_option(self) -> str | None:
        hours = self.state_data.get("timer_hours")
        if hours is None:
            return None
        for idx, h in FAN_TIMER_HOURS.items():
            if h == hours:
                return FAN_TIMER_OPTIONS[idx]
        return None

    async def async_select_option(self, option: str) -> None:
        idx = next(k for k, v in FAN_TIMER_OPTIONS.items() if v == option)
        await self._send({"timer": idx})


class AtombergModeSelect(AtombergEntity, SelectEntity):
    def __init__(
        self, coordinator, device_id: str, key: str, modes: dict[int, str]
    ) -> None:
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
