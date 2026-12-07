"""Sensors for purifiers (TDS, mode, faults, usage), fans (energy, runtime, timer) and locks."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfEnergy,
    UnitOfTime,
    UnitOfVolume,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DEVICE_TYPE_FAN, DEVICE_TYPE_LOCK, DEVICE_TYPE_PURIFIER, MODES, PPM
from .coordinator import AtombergConfigEntry, PurifierData
from .entity import AtombergEntity


def _fault_state(obj: Any) -> str | None:
    if not isinstance(obj, dict):
        return None
    if obj.get("healthy"):
        return "ok"
    codes = obj.get("codes") or []
    return ", ".join(codes) if codes else "unknown"


def _fault_attrs(obj: Any) -> dict[str, Any]:
    if not isinstance(obj, dict):
        return {}
    return {
        "codes": obj.get("codes") or [],
        "descriptions": obj.get("descriptions") or [],
        "raw": obj.get("raw"),
        "unknown_bits": obj.get("unknown_bits"),
    }


def _first(*values: Any) -> Any:
    return next((v for v in values if v is not None), None)


def _ts(p: PurifierData) -> datetime | None:
    ts = p.state.get("ts_epoch_seconds")
    return datetime.fromtimestamp(ts, UTC) if isinstance(ts, (int, float)) else None


@dataclass(frozen=True, kw_only=True)
class AtombergSensorDescription(SensorEntityDescription):
    value_fn: Callable[[PurifierData], Any]
    attrs_fn: Callable[[PurifierData], dict[str, Any]] | None = None
    # Only create the entity when the device reports this state/analytics key.
    requires: str | None = None
    # Only create the entity when local UDP is enabled.
    local: bool = False
    # Only create the entity with an Atomberg account (not in a local-only setup).
    cloud: bool = False


# Part in state["local_filter_health"] -> icon
HEALTH_PARTS = {
    "pre_filter": "mdi:filter-outline",
    "sediment_filter": "mdi:filter-outline",
    "pre_carbon_filter": "mdi:filter-outline",
    "ro_membrane": "mdi:filter-variant",
    "uf_membrane": "mdi:filter-variant",
    "uv_lamp": "mdi:lightbulb-fluorescent-tube-outline",
    "pump": "mdi:pump",
    "alkaliser": "mdi:bottle-tonic-outline",
}


def _health_sensor(part: str, icon: str) -> AtombergSensorDescription:
    return AtombergSensorDescription(
        key=f"health_{part}",
        icon=icon,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        local=True,
        value_fn=lambda p: (p.state.get("local_filter_health") or {}).get(part),
    )


PURIFIER_SENSORS: tuple[AtombergSensorDescription, ...] = (
    AtombergSensorDescription(
        key="input_tds",
        native_unit_of_measurement=PPM,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda p: p.state.get("input_tds"),
    ),
    AtombergSensorDescription(
        key="tank_tds",
        native_unit_of_measurement=PPM,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda p: p.state.get("tank_tds"),
    ),
    AtombergSensorDescription(
        key="current_mode",
        device_class=SensorDeviceClass.ENUM,
        options=list(MODES.values()),
        value_fn=lambda p: MODES.get(p.state.get("mode")),
    ),
    AtombergSensorDescription(
        key="choking_faults",
        cloud=True,
        icon="mdi:filter-remove",
        value_fn=lambda p: _fault_state(p.state.get("choking_faults")),
        attrs_fn=lambda p: _fault_attrs(p.state.get("choking_faults")),
    ),
    AtombergSensorDescription(
        key="system_faults",
        cloud=True,
        icon="mdi:alert-circle-outline",
        value_fn=lambda p: _fault_state(p.state.get("system_faults")),
        attrs_fn=lambda p: _fault_attrs(p.state.get("system_faults")),
    ),
    AtombergSensorDescription(
        key="water_saved",
        device_class=SensorDeviceClass.WATER,
        native_unit_of_measurement=UnitOfVolume.LITERS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda p: _first(
            p.state.get("local_water_saved_liters"),
            p.analytics.get("water_saved_liters"),
        ),
    ),
    AtombergSensorDescription(
        key="uv_runtime",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.HOURS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        icon="mdi:lightbulb-fluorescent-tube-outline",
        value_fn=lambda p: _first(
            p.state.get("local_uv_runtime_hours"), p.analytics.get("uv_runtime_hours")
        ),
    ),
    AtombergSensorDescription(
        key="lifetime_consumption",
        device_class=SensorDeviceClass.WATER,
        native_unit_of_measurement=UnitOfVolume.LITERS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        suggested_display_precision=1,
        local=True,
        value_fn=lambda p: p.state.get("local_lifetime_liters"),
    ),
    AtombergSensorDescription(
        key="tank_level",
        device_class=SensorDeviceClass.VOLUME_STORAGE,
        native_unit_of_measurement=UnitOfVolume.LITERS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        local=True,
        value_fn=lambda p: p.state.get("local_tank_level_liters"),
    ),
    *(_health_sensor(part, icon) for part, icon in HEALTH_PARTS.items()),
)

COMMON_SENSORS: tuple[AtombergSensorDescription, ...] = (
    AtombergSensorDescription(
        key="last_report",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=_ts,
    ),
)


def _timer_left(p: PurifierData) -> int | None:
    hours = p.state.get("timer_hours")
    if not isinstance(hours, (int, float)):
        return None
    if not hours:
        return 0
    return max(0, int(hours * 60 - (p.state.get("timer_time_elapsed_mins") or 0)))


def _ts_key(key: str):
    def fn(p: PurifierData) -> datetime | None:
        v = p.state.get(key)
        return (
            datetime.fromtimestamp(v, UTC)
            if isinstance(v, (int, float)) and v
            else None
        )

    return fn


FAN_SENSORS: tuple[AtombergSensorDescription, ...] = (
    AtombergSensorDescription(
        key="fan_energy",
        cloud=True,
        device_class=SensorDeviceClass.ENERGY,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda p: p.analytics.get("power_consumption"),
    ),
    AtombergSensorDescription(
        key="fan_runtime",
        cloud=True,
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.HOURS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda p: p.analytics.get("runtime"),
    ),
    AtombergSensorDescription(
        key="timer_remaining",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        icon="mdi:timer-outline",
        value_fn=_timer_left,
    ),
)

LOCK_SENSORS: tuple[AtombergSensorDescription, ...] = (
    AtombergSensorDescription(
        key="battery",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda p: p.state.get("battery"),
    ),
    AtombergSensorDescription(
        key="battery_reported",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=_ts_key("last_battery_time"),
    ),
    AtombergSensorDescription(
        key="unlocks",
        icon="mdi:lock-open-variant-outline",
        state_class=SensorStateClass.TOTAL_INCREASING,
        requires="n_unlocks",
        value_fn=lambda p: p.state.get("n_unlocks"),
    ),
    AtombergSensorDescription(
        key="wifi_firmware",
        entity_category=EntityCategory.DIAGNOSTIC,
        requires="esp_fw_version",
        value_fn=lambda p: p.state.get("esp_fw_version"),
    ),
    AtombergSensorDescription(
        key="auto_lock_delay",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.SECONDS,
        entity_category=EntityCategory.DIAGNOSTIC,
        requires="settings",
        value_fn=lambda p: (p.state.get("settings") or {}).get("door_auto_lock_timer"),
    ),
    AtombergSensorDescription(
        key="volume",
        icon="mdi:volume-high",
        entity_category=EntityCategory.DIAGNOSTIC,
        requires="settings",
        value_fn=lambda p: (p.state.get("settings") or {}).get("volume"),
    ),
)

BY_TYPE = {
    DEVICE_TYPE_PURIFIER: PURIFIER_SENSORS,
    DEVICE_TYPE_FAN: FAN_SENSORS,
    DEVICE_TYPE_LOCK: LOCK_SENSORS,
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AtombergConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    entities = []
    for dev_id, info in coordinator.devices.items():
        data = (coordinator.data or {}).get(dev_id)
        state = data.state if data else {}
        for desc in (*BY_TYPE.get(info.get("device_type"), ()), *COMMON_SENSORS):
            if desc.requires and desc.requires not in state:
                continue
            if desc.local and not coordinator.local_enabled:
                continue
            if desc.cloud and not coordinator.cloud:
                continue
            entities.append(AtombergSensor(coordinator, dev_id, desc))
    async_add_entities(entities)


class AtombergSensor(AtombergEntity, SensorEntity):
    entity_description: AtombergSensorDescription

    def __init__(
        self, coordinator, device_id: str, description: AtombergSensorDescription
    ) -> None:
        super().__init__(coordinator, device_id, description.key)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        p = self.purifier
        return self.entity_description.value_fn(p) if p else None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        p = self.purifier
        if p and self.entity_description.attrs_fn:
            return self.entity_description.attrs_fn(p)
        key = self.entity_description.key
        if key.startswith("health_"):
            replaced = self.coordinator.filter_replaced_at(
                self._device_id, key.removeprefix("health_")
            )
            return {"replaced_at": replaced.isoformat() if replaced else None}
        return None
