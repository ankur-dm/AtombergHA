"""Base entity for Atomberg Home devices."""

from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import AtombergCoordinator, DeviceData


class AtombergEntity(CoordinatorEntity[AtombergCoordinator]):
    """An entity tied to one Atomberg device."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: AtombergCoordinator, device_id: str, key: str
    ) -> None:
        super().__init__(coordinator)
        self._device_id = device_id
        self._attr_unique_id = f"{device_id}_{key}"
        self._attr_translation_key = key
        info = coordinator.devices[device_id]
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device_id)},
            manufacturer=MANUFACTURER,
            model=info.get("model") or info.get("series"),
            model_id=info.get("series"),
            name=info.get("name") or f"Atomberg {info.get('device_type', 'device')}",
            suggested_area=info.get("room"),
        )

    @property
    def device(self) -> DeviceData | None:
        return (self.coordinator.data or {}).get(self._device_id)

    # Purifier platforms use this name.
    purifier = device

    @property
    def state_data(self) -> dict[str, Any]:
        d = self.device
        return d.state if d else {}

    @property
    def available(self) -> bool:
        return super().available and self.device is not None

    async def _send(self, command: dict[str, Any]) -> None:
        await self.coordinator.async_send(self._device_id, command)
