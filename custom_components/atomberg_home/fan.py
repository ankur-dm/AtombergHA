"""Fan entity for Atomberg smart fans."""

from __future__ import annotations

import math
from typing import Any

from homeassistant.components.fan import (
    DIRECTION_FORWARD,
    DIRECTION_REVERSE,
    FanEntity,
    FanEntityFeature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util.percentage import (
    percentage_to_ranged_value,
    ranged_value_to_percentage,
)

from .const import DEVICE_TYPE_FAN, FAN_SPEED_COUNT
from .coordinator import AtombergConfigEntry
from .entity import AtombergEntity

SPEED_RANGE = (1, FAN_SPEED_COUNT)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AtombergConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        AtombergFan(coordinator, d) for d in coordinator.of_type(DEVICE_TYPE_FAN)
    )


class AtombergFan(AtombergEntity, FanEntity):
    _attr_name = None  # use the device name
    _attr_speed_count = FAN_SPEED_COUNT
    _attr_preset_modes = ["sleep"]

    def __init__(self, coordinator, device_id: str) -> None:
        super().__init__(coordinator, device_id, "fan")
        features = (
            FanEntityFeature.TURN_ON
            | FanEntityFeature.TURN_OFF
            | FanEntityFeature.SET_SPEED
            | FanEntityFeature.PRESET_MODE
        )
        commands = {
            c.get("command")
            for c in coordinator.devices[device_id].get("supported_commands") or []
        }
        if "rev_mode" in commands:
            features |= FanEntityFeature.DIRECTION
        self._attr_supported_features = features

    @property
    def is_on(self) -> bool | None:
        v = self.state_data.get("power")
        return None if v is None else bool(v)

    @property
    def percentage(self) -> int | None:
        if not self.is_on:
            return 0
        speed = self.state_data.get("last_recorded_speed")
        return ranged_value_to_percentage(SPEED_RANGE, speed) if speed else None

    @property
    def preset_mode(self) -> str | None:
        return "sleep" if self.state_data.get("sleep_mode") else None

    @property
    def current_direction(self) -> str | None:
        if "rev_mode" not in self.state_data:
            return None
        return (
            DIRECTION_REVERSE if self.state_data.get("rev_mode") else DIRECTION_FORWARD
        )

    async def async_turn_on(
        self,
        percentage: int | None = None,
        preset_mode: str | None = None,
        **kwargs: Any,
    ) -> None:
        cmd: dict[str, Any] = {"power": True}
        if percentage:
            cmd["speed"] = math.ceil(
                percentage_to_ranged_value(SPEED_RANGE, percentage)
            )
        if preset_mode == "sleep":
            cmd["sleep"] = True
        await self._send(cmd)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._send({"power": False})

    async def async_set_percentage(self, percentage: int) -> None:
        if percentage == 0:
            await self.async_turn_off()
            return
        speed = math.ceil(percentage_to_ranged_value(SPEED_RANGE, percentage))
        cmd: dict[str, Any] = {"speed": speed}
        if not self.is_on:
            cmd["power"] = True
        await self._send(cmd)

    async def async_set_preset_mode(self, preset_mode: str) -> None:
        await self._send({"sleep": preset_mode == "sleep"})

    async def async_set_direction(self, direction: str) -> None:
        await self._send({"rev_mode": direction == DIRECTION_REVERSE})
