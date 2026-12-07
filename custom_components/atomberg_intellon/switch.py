"""Switches: display idle sleep and the daily sleep window."""

from __future__ import annotations

from datetime import time
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import sleep_window
from .const import DEFAULT_SLEEP_START, DEFAULT_SLEEP_STOP
from .coordinator import AtombergConfigEntry
from .entity import AtombergEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AtombergConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    entities: list[SwitchEntity] = []
    for dev_id in coordinator.devices:
        entities.append(AtombergIdleSleep(coordinator, dev_id))
        entities.append(AtombergSleepWindow(coordinator, dev_id))
    async_add_entities(entities)


class AtombergIdleSleep(AtombergEntity, SwitchEntity):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator, device_id: str) -> None:
        super().__init__(coordinator, device_id, "idle_sleep")

    @property
    def is_on(self) -> bool | None:
        v = self.state_data.get("idle_sleep")
        return None if v is None else bool(v)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._send({"idle_sleep": 1})

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._send({"idle_sleep": 0})


class AtombergSleepWindow(AtombergEntity, SwitchEntity):
    """Turning on re-sends the stored window (or 23:00-06:00 local if none)."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator, device_id: str) -> None:
        super().__init__(coordinator, device_id, "sleep_mode")

    @property
    def available(self) -> bool:
        # Firmware-dependent field: missing on older units.
        return super().available and "sleep_mode" in self.state_data

    @property
    def is_on(self) -> bool | None:
        v = self.state_data.get("sleep_mode")
        return None if v is None else bool(v)

    async def async_turn_on(self, **kwargs: Any) -> None:
        tz = dt_util.get_default_time_zone()
        start = self.state_data.get("start_utc")
        stop = self.state_data.get("stop_utc")
        if not isinstance(start, (int, float)):
            start = sleep_window.to_api(time.fromisoformat(DEFAULT_SLEEP_START), tz)
        if not isinstance(stop, (int, float)):
            stop = sleep_window.to_api(time.fromisoformat(DEFAULT_SLEEP_STOP), tz)
        await self._send({"sleep_mode": 1, "start_utc": int(start), "stop_utc": int(stop)})

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._send({"sleep_mode": 0})
