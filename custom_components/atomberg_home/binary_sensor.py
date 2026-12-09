"""Binary sensors: purifier faults, online status, lock settings."""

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

from .const import DEVICE_TYPE_LOCK, DEVICE_TYPE_PURIFIER
from .coordinator import AtombergConfigEntry, PurifierData
from .entity import AtombergEntity

# Not faults: excluded from the "system problem" summary.
_INFO_CODES = {"TANK_FULL", "DIAGNOSTIC_SKIPPED"}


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
    requires: str | None = None
    # Needs an Atomberg account: the local status has no fault flags.
    cloud: bool = False


COMMON: tuple[AtombergBinaryDescription, ...] = (
    AtombergBinaryDescription(
        key="online",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda p: p.state.get("is_online"),
    ),
)


def _setting(key: str):
    def fn(p: PurifierData) -> bool | None:
        v = (p.state.get("settings") or {}).get(key)
        return None if v is None else bool(v)

    return fn


LOCK: tuple[AtombergBinaryDescription, ...] = (
    AtombergBinaryDescription(
        key="auto_lock",
        icon="mdi:lock-clock",
        requires="settings",
        value_fn=_setting("door_auto_lock"),
    ),
    AtombergBinaryDescription(
        key="passage_mode",
        icon="mdi:door-open",
        requires="settings",
        value_fn=_setting("passage_mode"),
    ),
    AtombergBinaryDescription(
        key="child_lock",
        icon="mdi:human-child",
        requires="settings",
        value_fn=_setting("child_lock"),
    ),
)

PURIFIER: tuple[AtombergBinaryDescription, ...] = (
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
        key="filling",
        device_class=BinarySensorDeviceClass.RUNNING,
        icon="mdi:water-plus",
        value_fn=lambda p: p.state.get("filling"),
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
    by_type = {DEVICE_TYPE_PURIFIER: PURIFIER, DEVICE_TYPE_LOCK: LOCK}
    entities = []
    for dev_id, info in coordinator.devices.items():
        data = (coordinator.data or {}).get(dev_id)
        state = data.state if data else {}
        for desc in (*by_type.get(info.get("device_type"), ()), *COMMON):
            if desc.requires and desc.requires not in state:
                continue
            if desc.cloud and not coordinator.cloud:
                continue
            entities.append(AtombergBinarySensor(coordinator, dev_id, desc))
    async_add_entities(entities)


class AtombergBinarySensor(AtombergEntity, BinarySensorEntity):
    entity_description: AtombergBinaryDescription

    def __init__(
        self, coordinator, device_id: str, description: AtombergBinaryDescription
    ) -> None:
        super().__init__(coordinator, device_id, description.key)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        p = self.purifier
        return self.entity_description.value_fn(p) if p else None
