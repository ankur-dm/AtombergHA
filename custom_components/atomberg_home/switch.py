"""Switches: purifier idle sleep, sleep window and skip flow check (local); fan buzzer."""

from __future__ import annotations

from datetime import time
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import sleep_window
from .const import (
    DEFAULT_SLEEP_START,
    DEFAULT_SLEEP_STOP,
    DEVICE_TYPE_FAN,
    DEVICE_TYPE_PURIFIER,
)
from .coordinator import AtombergConfigEntry
from .entity import AtombergEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AtombergConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    entities: list[SwitchEntity] = []
    for dev_id in coordinator.of_type(DEVICE_TYPE_PURIFIER):
        entities.append(AtombergIdleSleep(coordinator, dev_id))
        entities.append(AtombergSleepWindow(coordinator, dev_id))
        if coordinator.local_enabled:
            entities.append(AtombergSkipFlowCheck(coordinator, dev_id))
    for dev_id in coordinator.of_type(DEVICE_TYPE_FAN):
        commands = {
            c.get("command")
            for c in coordinator.devices[dev_id].get("supported_commands") or []
        }
        if "buzzer_status" in commands:
            entities.append(AtombergFanBuzzer(coordinator, dev_id))
    async_add_entities(entities)


class AtombergFanBuzzer(AtombergEntity, SwitchEntity):
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator, device_id: str) -> None:
        super().__init__(coordinator, device_id, "buzzer")

    @property
    def is_on(self) -> bool | None:
        v = self.state_data.get("buzzer_status")
        return None if v is None else bool(v)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._send({"buzzer_status": True})

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._send({"buzzer_status": False})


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
        await self._send(
            {"sleep_mode": 1, "start_utc": int(start), "stop_utc": int(stop)}
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._send({"sleep_mode": 0})


class AtombergSkipFlowCheck(AtombergEntity, SwitchEntity):
    """The app's "skip flow check" (bypass_water_check). Local UDP only.

    Not in Atomberg's public API (it answers 400 for series W2), so this is
    unavailable until the purifier has been heard on the LAN.
    """

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator, device_id: str) -> None:
        super().__init__(coordinator, device_id, "skip_flow_check")

    @property
    def available(self) -> bool:
        return (
            super().available
            and self.coordinator.heard_locally(self._device_id)
            and "bypass_water_check" in self.state_data
        )

    @property
    def is_on(self) -> bool | None:
        v = self.state_data.get("bypass_water_check")
        return None if v is None else bool(v)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._send({"bypass_water_check": True})

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._send({"bypass_water_check": False})
