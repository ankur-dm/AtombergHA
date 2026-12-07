"""Sensors: TDS, mode, faults, usage."""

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
    CONCENTRATION_PARTS_PER_MILLION,
    EntityCategory,
    UnitOfTime,
    UnitOfVolume,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import MODES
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


def _ts(p: PurifierData) -> datetime | None:
    ts = p.state.get("ts_epoch_seconds")
    return datetime.fromtimestamp(ts, UTC) if isinstance(ts, (int, float)) else None


@dataclass(frozen=True, kw_only=True)
class AtombergSensorDescription(SensorEntityDescription):
    value_fn: Callable[[PurifierData], Any]
    attrs_fn: Callable[[PurifierData], dict[str, Any]] | None = None


SENSORS: tuple[AtombergSensorDescription, ...] = (
    AtombergSensorDescription(
        key="input_tds",
        native_unit_of_measurement=CONCENTRATION_PARTS_PER_MILLION,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        value_fn=lambda p: p.state.get("input_tds"),
    ),
    AtombergSensorDescription(
        key="tank_tds",
        native_unit_of_measurement=CONCENTRATION_PARTS_PER_MILLION,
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
        icon="mdi:filter-remove",
        value_fn=lambda p: _fault_state(p.state.get("choking_faults")),
        attrs_fn=lambda p: _fault_attrs(p.state.get("choking_faults")),
    ),
    AtombergSensorDescription(
        key="system_faults",
        icon="mdi:alert-circle-outline",
        value_fn=lambda p: _fault_state(p.state.get("system_faults")),
        attrs_fn=lambda p: _fault_attrs(p.state.get("system_faults")),
    ),
    AtombergSensorDescription(
        key="water_saved",
        device_class=SensorDeviceClass.WATER,
        native_unit_of_measurement=UnitOfVolume.LITERS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda p: p.analytics.get("water_saved_liters"),
    ),
    AtombergSensorDescription(
        key="uv_runtime",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.HOURS,
        state_class=SensorStateClass.TOTAL_INCREASING,
        icon="mdi:lightbulb-fluorescent-tube-outline",
        value_fn=lambda p: p.analytics.get("uv_runtime_hours"),
    ),
    AtombergSensorDescription(
        key="last_report",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=_ts,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AtombergConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        AtombergSensor(coordinator, dev_id, desc)
        for dev_id in coordinator.devices
        for desc in SENSORS
    )


class AtombergSensor(AtombergEntity, SensorEntity):
    entity_description: AtombergSensorDescription

    def __init__(self, coordinator, device_id: str, description: AtombergSensorDescription) -> None:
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
        return None
