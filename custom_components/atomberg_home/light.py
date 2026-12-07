"""Fan light (LED), with brightness and colour where the series supports them."""

from __future__ import annotations

from typing import Any

from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_TEMP_KELVIN,
    ColorMode,
    LightEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DEVICE_TYPE_FAN, FAN_COLORS_K
from .coordinator import AtombergConfigEntry
from .entity import AtombergEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AtombergConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        AtombergFanLight(coordinator, d) for d in coordinator.of_type(DEVICE_TYPE_FAN)
    )


def _nearest_color(kelvin: int) -> str:
    return min(FAN_COLORS_K, key=lambda name: abs(FAN_COLORS_K[name] - kelvin))


class AtombergFanLight(AtombergEntity, LightEntity):
    _attr_min_color_temp_kelvin = min(FAN_COLORS_K.values())
    _attr_max_color_temp_kelvin = max(FAN_COLORS_K.values())

    def __init__(self, coordinator, device_id: str) -> None:
        super().__init__(coordinator, device_id, "fan_light")
        commands = {
            c.get("command")
            for c in coordinator.devices[device_id].get("supported_commands") or []
        }
        self._has_brightness = "brightness" in commands
        self._has_color = "light_mode" in commands
        if self._has_color:
            mode = ColorMode.COLOR_TEMP
        elif self._has_brightness:
            mode = ColorMode.BRIGHTNESS
        else:
            mode = ColorMode.ONOFF
        self._attr_color_mode = mode
        self._attr_supported_color_modes = {mode}

    @property
    def is_on(self) -> bool | None:
        v = self.state_data.get("led")
        return None if v is None else bool(v)

    @property
    def brightness(self) -> int | None:
        if not (self._has_brightness or self._has_color):
            return None
        pct = self.state_data.get("last_recorded_brightness")
        return round(pct * 255 / 100) if isinstance(pct, (int, float)) else None

    @property
    def color_temp_kelvin(self) -> int | None:
        if not self._has_color:
            return None
        return FAN_COLORS_K.get(self.state_data.get("last_recorded_color"))

    async def async_turn_on(self, **kwargs: Any) -> None:
        cmd: dict[str, Any] = {}
        if not self.is_on:
            cmd["led"] = True
        if ATTR_BRIGHTNESS in kwargs and (self._has_brightness or self._has_color):
            cmd["brightness"] = max(
                10, min(100, round(kwargs[ATTR_BRIGHTNESS] * 100 / 255))
            )
        if ATTR_COLOR_TEMP_KELVIN in kwargs and self._has_color:
            cmd["light_mode"] = _nearest_color(kwargs[ATTR_COLOR_TEMP_KELVIN])
        await self._send(cmd or {"led": True})

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._send({"led": False})
