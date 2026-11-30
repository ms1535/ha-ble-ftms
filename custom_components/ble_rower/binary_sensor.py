"""Binary sensors for rowing activity and connection state."""
from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import RowerCoordinator
from .sensor import RowerBaseEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up rower binary sensor entities."""
    coordinator: RowerCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            RowerRowingBinarySensor(coordinator),
            RowerConnectedBinarySensor(coordinator),
        ]
    )


class RowerRowingBinarySensor(RowerBaseEntity, BinarySensorEntity):
    """On while the machine is actually being rowed.

    Turns on when fresh data shows a live stroke rate, power output, or
    (on the PM5) a drive/recovery stroke state — and off again a few
    seconds after the rowing stops or the data stream stalls.
    """

    _attr_name = "Rowing"
    _attr_device_class = BinarySensorDeviceClass.RUNNING
    _attr_icon = "mdi:rowing"

    def __init__(self, coordinator: RowerCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.address}_rowing"

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.data.get("rowing"))


class RowerConnectedBinarySensor(RowerBaseEntity, BinarySensorEntity):
    """Indicates whether Home Assistant is connected to the machine."""

    _attr_name = "Connected"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_icon = "mdi:bluetooth-connect"

    def __init__(self, coordinator: RowerCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.address}_connected"

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.data.get("connected"))
