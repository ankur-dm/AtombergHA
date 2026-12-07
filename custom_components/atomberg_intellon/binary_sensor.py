"""Binary sensors: online, filter choke, valve fault, system fault, no water, tank full."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import AtombergConfigEntry, PurifierData
from .entity import AtombergEntity

# Not faults: excluded from the "system problem" summary.
_INFO_CODES = {"TANK_FULL"}


def _codes(p: PurifierData, key: str) -> list[str]:
    obj = p.state.get(key)
    return list(obj.get("codes") or []) if isinstance(obj, dict) else []


def _flag(p: PurifierData, key: str, flag: str) -> bool | None:
    obj = p.state.get(key)
    return bool(obj.get(flag)) if isinstance(obj, dict) else None


def _system_problem(p: PurifierData) -> bool | None:
    if not isinstance(p.state.get("system_faults"), dict):
        return None
    return any(c not in _INFO_CODES for c in _codes(p, "system_faults"))


@dataclass(frozen=True, kw_only=True)
class AtombergBinaryDescription(BinarySensorEntityDescription):
    value_fn: Callable[[PurifierData], bool | None]


BINARY_SENSORS: tuple[AtombergBinaryDescription, ...] = (
    AtombergBinaryDescription(
        key="online",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda p: p.state.get("is_online"),
    ),
    AtombergBinaryDescription(
        key="filter_choke",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda p: _flag(p, "choking_faults", "filter_choke"),
    ),
    AtombergBinaryDescription(
        key="valve_fault",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda p: _flag(p, "choking_faults", "sv_fault"),
    ),
    AtombergBinaryDescription(
        key="system_problem",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=_system_problem,
    ),
    AtombergBinaryDescription(
        key="no_water",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda p: (
            "NO_WATER" in _codes(p, "system_faults")
            if isinstance(p.state.get("system_faults"), dict)
            else None
        ),
    ),
    AtombergBinaryDescription(
        key="tank_full",
        value_fn=lambda p: (
            "TANK_FULL" in _codes(p, "system_faults")
            if isinstance(p.state.get("system_faults"), dict)
            else None
        ),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AtombergConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        AtombergBinarySensor(coordinator, dev_id, desc)
        for dev_id in coordinator.devices
        for desc in BINARY_SENSORS
    )


class AtombergBinarySensor(AtombergEntity, BinarySensorEntity):
    entity_description: AtombergBinaryDescription

    def __init__(self, coordinator, device_id: str, description: AtombergBinaryDescription) -> None:
        super().__init__(coordinator, device_id, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        p = self.purifier
        return self.entity_description.value_fn(p) if p else None
