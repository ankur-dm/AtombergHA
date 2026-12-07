"""Button: create a guest PIN on a smart lock and show it as a notification."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from homeassistant.components import persistent_notification
from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DEVICE_TYPE_LOCK, DOMAIN
from .coordinator import AtombergConfigEntry
from .entity import AtombergEntity

# Azhero / SL1 needs a window; the button uses "now for 1 hour".
DEFAULT_PIN_WINDOW = timedelta(hours=1)
G1_SERIES = "G1"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: AtombergConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    async_add_entities(
        AtombergGuestPinButton(coordinator, d)
        for d in coordinator.of_type(DEVICE_TYPE_LOCK)
    )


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
