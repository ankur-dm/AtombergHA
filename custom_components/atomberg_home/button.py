"""Buttons: guest PIN on a smart lock; refresh and "replaced" for each purifier part."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from homeassistant.components import persistent_notification
from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DEVICE_TYPE_LOCK, DEVICE_TYPE_PURIFIER, DOMAIN
from .coordinator import AtombergConfigEntry
from .entity import AtombergEntity
from .local import FILTER_LIFE, READ_COMMAND

# Azhero / SL1 needs a window; the button uses "now for 1 hour".
DEFAULT_PIN_WINDOW = timedelta(hours=1)
G1_SERIES = "G1"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AtombergConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    entities: list[ButtonEntity] = [
        AtombergGuestPinButton(coordinator, d)
        for d in coordinator.of_type(DEVICE_TYPE_LOCK)
    ]
    if coordinator.local_enabled:
        entities.extend(
            AtombergRefreshButton(coordinator, d)
            for d in coordinator.of_type(DEVICE_TYPE_PURIFIER)
        )
        entities.extend(
            AtombergFilterReplacedButton(coordinator, d, part)
            for d in coordinator.of_type(DEVICE_TYPE_PURIFIER)
            for part in FILTER_LIFE
        )
    async_add_entities(entities)


def pin_window(series: str | None) -> tuple[int | None, int | None]:
    if series == G1_SERIES:
        return None, None
    now = datetime.now(UTC)
    return int(now.timestamp()), int((now + DEFAULT_PIN_WINDOW).timestamp())


class AtombergGuestPinButton(AtombergEntity, ButtonEntity):
    _attr_icon = "mdi:form-textbox-password"

    def __init__(self, coordinator, device_id: str) -> None:
        super().__init__(coordinator, device_id, "guest_pin")

    async def async_press(self) -> None:
        info = self.coordinator.devices[self._device_id]
        start, end = pin_window(info.get("series"))
        data = await self.coordinator.async_lock_pin(self._device_id, start, end)
        otp = data.get("otp")
        until = data.get("validEndTime")
        until_txt = (
            datetime.fromtimestamp(until).astimezone().strftime("%H:%M")
            if isinstance(until, (int, float))
            else "see the Atomberg app"
        )
        # Shown only as a dismissible notification, never stored in entity state/history.
        persistent_notification.async_create(
            self.hass,
            f"Guest PIN for **{info.get('name', 'lock')}**: `{otp or data}`\n\nValid until {until_txt}.",
            title="Atomberg guest PIN",
            notification_id=f"{DOMAIN}_pin_{self._device_id}",
        )


class AtombergFilterReplacedButton(AtombergEntity, ButtonEntity):
    """Start a part's life at 100% again. Only changes Home Assistant's records."""

    _attr_icon = "mdi:filter-check-outline"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator, device_id: str, part: str) -> None:
        super().__init__(coordinator, device_id, f"replaced_{part}")
        self._part = part

    @property
    def available(self) -> bool:
        return super().available and "local_counters" in self.state_data

    async def async_press(self) -> None:
        await self.coordinator.async_filter_replaced(self._device_id, self._part)


class AtombergRefreshButton(AtombergEntity, ButtonEntity):
    """Ask the purifier for its current readings over the LAN.

    The app's own refresh sends {"force_fill": true}, which a W2 on firmware
    4.2.4 ignores locally, so this only re-reads; it doesn't re-measure TDS.
    """

    _attr_icon = "mdi:refresh"

    def __init__(self, coordinator, device_id: str) -> None:
        super().__init__(coordinator, device_id, "refresh")

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.heard_locally(self._device_id)

    async def async_press(self) -> None:
        local = self.coordinator.local
        if not local or not local.send(self._device_id, READ_COMMAND):
            raise HomeAssistantError("The purifier isn't reachable on the local network")
