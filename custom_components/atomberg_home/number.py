"""Number: input TDS threshold that decides RO vs UF treatment."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import CONCENTRATION_PARTS_PER_MILLION, EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DEVICE_TYPE_PURIFIER, TDS_THRESHOLD_MAX, TDS_THRESHOLD_MIN
from .coordinator import AtombergConfigEntry
from .entity import AtombergEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AtombergConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        AtombergTdsThreshold(coordinator, dev_id)
        for dev_id in coordinator.of_type(DEVICE_TYPE_PURIFIER)
    )


class AtombergTdsThreshold(AtombergEntity, NumberEntity):
    _attr_native_min_value = TDS_THRESHOLD_MIN
    _attr_native_max_value = TDS_THRESHOLD_MAX
    _attr_native_step = 1
    _attr_mode = NumberMode.BOX
    _attr_native_unit_of_measurement = CONCENTRATION_PARTS_PER_MILLION
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator, device_id: str) -> None:
        super().__init__(coordinator, device_id, "tds_threshold")

    @property
    def native_value(self) -> float | None:
        return self.state_data.get("tds_threshold")

    async def async_set_native_value(self, value: float) -> None:
        await self._send({"tds_threshold": int(round(value))})
