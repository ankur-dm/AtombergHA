"""Time entities: start and end of the daily sleep window (local time)."""

from __future__ import annotations

from datetime import time

from homeassistant.components.time import TimeEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import sleep_window
from .const import DEFAULT_SLEEP_START, DEFAULT_SLEEP_STOP, DEVICE_TYPE_PURIFIER
from .coordinator import AtombergConfigEntry
from .entity import AtombergEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AtombergConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    entities: list[TimeEntity] = []
    for dev_id in coordinator.of_type(DEVICE_TYPE_PURIFIER):
        entities.append(
            AtombergSleepTime(coordinator, dev_id, "start_utc", "sleep_start")
        )
        entities.append(
            AtombergSleepTime(coordinator, dev_id, "stop_utc", "sleep_stop")
        )
    async_add_entities(entities)


class AtombergSleepTime(AtombergEntity, TimeEntity):
    """Setting either time sends sleep_mode=1 with both times (one API call)."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator, device_id: str, field: str, key: str) -> None:
        super().__init__(coordinator, device_id, key)
        self._field = field

    @property
    def available(self) -> bool:
        return super().available and "sleep_mode" in self.state_data

    @property
    def native_value(self) -> time | None:
        return sleep_window.from_api(
            self.state_data.get(self._field), dt_util.get_default_time_zone()
        )

    async def async_set_value(self, value: time) -> None:
        tz = dt_util.get_default_time_zone()
        defaults = {"start_utc": DEFAULT_SLEEP_START, "stop_utc": DEFAULT_SLEEP_STOP}
        cmd: dict[str, int] = {"sleep_mode": 1}
        for f in ("start_utc", "stop_utc"):
            if f == self._field:
                cmd[f] = sleep_window.to_api(value, tz)
            else:
                cur = self.state_data.get(f)
                cmd[f] = (
                    int(cur)
                    if isinstance(cur, (int, float))
                    else sleep_window.to_api(time.fromisoformat(defaults[f]), tz)
                )
        await self._send(cmd)
