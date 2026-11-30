"""Sensor entities for BLE Rower (Concept2 PM5 / FTMS)."""
from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import PERCENTAGE, UnitOfLength, UnitOfPower, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import RowerCoordinator
from .parser import format_pace


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up rower sensor entities."""
    coordinator: RowerCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            RowerStrokeRateSensor(coordinator),
            RowerDistanceSensor(coordinator),
            RowerPaceSensor(coordinator),
            RowerAveragePaceSensor(coordinator),
            RowerPowerSensor(coordinator),
            RowerAveragePowerSensor(coordinator),
            RowerTotalEnergySensor(coordinator),
            RowerElapsedTimeSensor(coordinator),
            RowerHeartRateSensor(coordinator),
            RowerDragFactorSensor(coordinator),
            RowerBatterySensor(coordinator),
        ]
    )


class RowerBaseEntity(CoordinatorEntity[RowerCoordinator]):
    """Base entity for BLE Rower."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: RowerCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.address)},
            name=coordinator.device_name,
            manufacturer="Concept2",
            model="PM5 Rowing Machine",
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Note which Bluetooth data path is feeding the numbers."""
        source = self.coordinator.data.get("source")
        if source is None:
            return {}
        return {
            "data_source": "Concept2 PM5" if source == "pm5" else "FTMS",
        }


class RowerStrokeRateSensor(RowerBaseEntity, SensorEntity):
    """Live stroke rate in strokes per minute."""

    _attr_name = "Stroke Rate"
    _attr_native_unit_of_measurement = "spm"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:rowing"

    def __init__(self, coordinator: RowerCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.address}_stroke_rate"

    @property
    def native_value(self) -> float | None:
        return self.coordinator.data.get("stroke_rate")


class RowerDistanceSensor(RowerBaseEntity, SensorEntity):
    """Total distance rowed this workout, in meters."""

    _attr_name = "Total Distance"
    _attr_device_class = SensorDeviceClass.DISTANCE
    _attr_native_unit_of_measurement = UnitOfLength.METERS
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_icon = "mdi:ruler"

    def __init__(self, coordinator: RowerCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.address}_total_distance"

    @property
    def native_value(self) -> float | None:
        return self.coordinator.data.get("total_distance")


class RowerPaceSensor(RowerBaseEntity, SensorEntity):
    """Current pace in seconds per 500 m (lower is faster).

    The state is the raw number of seconds so it can be graphed and used
    in automations; the `pace` attribute carries the way rowers actually
    read it, e.g. "2:05.0".
    """

    _attr_name = "Pace"
    _attr_native_unit_of_measurement = "s/500m"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:timer-outline"

    def __init__(self, coordinator: RowerCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.address}_pace_500m"

    @property
    def native_value(self) -> float | None:
        value = self.coordinator.data.get("pace_500m")
        # A pace of 0 means "not moving" on both data paths, not a
        # world-record split — report it as unknown instead.
        return value if value else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        attrs = super().extra_state_attributes
        formatted = format_pace(self.native_value)
        if formatted is not None:
            attrs["pace"] = formatted
        return attrs


class RowerAveragePaceSensor(RowerBaseEntity, SensorEntity):
    """Average pace in seconds per 500 m (FTMS path only)."""

    _attr_name = "Average Pace"
    _attr_native_unit_of_measurement = "s/500m"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:timer-outline"

    def __init__(self, coordinator: RowerCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.address}_average_pace_500m"

    @property
    def native_value(self) -> float | None:
        value = self.coordinator.data.get("average_pace_500m")
        return value if value else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        attrs = super().extra_state_attributes
        formatted = format_pace(self.native_value)
        if formatted is not None:
            attrs["pace"] = formatted
        return attrs


class RowerPowerSensor(RowerBaseEntity, SensorEntity):
    """Instantaneous power in watts."""

    _attr_name = "Power"
    _attr_device_class = SensorDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:lightning-bolt"

    def __init__(self, coordinator: RowerCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.address}_power"

    @property
    def native_value(self) -> float | None:
        return self.coordinator.data.get("power")


class RowerAveragePowerSensor(RowerBaseEntity, SensorEntity):
    """Average power for the workout so far, in watts."""

    _attr_name = "Average Power"
    _attr_device_class = SensorDeviceClass.POWER
    _attr_native_unit_of_measurement = UnitOfPower.WATT
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:lightning-bolt-outline"

    def __init__(self, coordinator: RowerCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.address}_average_power"

    @property
    def native_value(self) -> float | None:
        return self.coordinator.data.get("average_power")


class RowerTotalEnergySensor(RowerBaseEntity, SensorEntity):
    """Total calories for the workout, in kcal."""

    _attr_name = "Total Energy"
    _attr_native_unit_of_measurement = "kcal"
    _attr_state_class = SensorStateClass.TOTAL_INCREASING
    _attr_icon = "mdi:fire"

    def __init__(self, coordinator: RowerCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.address}_total_energy"

    @property
    def native_value(self) -> int | None:
        return self.coordinator.data.get("total_energy")


class RowerElapsedTimeSensor(RowerBaseEntity, SensorEntity):
    """Elapsed workout time in seconds."""

    _attr_name = "Elapsed Time"
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:clock-outline"

    def __init__(self, coordinator: RowerCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.address}_elapsed_time"

    @property
    def native_value(self) -> float | None:
        return self.coordinator.data.get("elapsed_time")


class RowerHeartRateSensor(RowerBaseEntity, SensorEntity):
    """Heart rate reported by the machine itself, in bpm.

    On the PM5 this is whatever HR source the PM5 is paired with (chest
    strap or watch); it is separate from the BLE Heart Rate integration.
    Stays unknown when no HR source is connected to the machine.
    """

    _attr_name = "Heart Rate"
    _attr_native_unit_of_measurement = "bpm"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:heart-pulse"

    def __init__(self, coordinator: RowerCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.address}_heart_rate"

    @property
    def native_value(self) -> int | None:
        return self.coordinator.data.get("heart_rate")


class RowerDragFactorSensor(RowerBaseEntity, SensorEntity):
    """Drag factor reported by the PM5 (PM5 path only)."""

    _attr_name = "Drag Factor"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:fan"

    def __init__(self, coordinator: RowerCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.address}_drag_factor"

    @property
    def native_value(self) -> int | None:
        return self.coordinator.data.get("drag_factor")


class RowerBatterySensor(RowerBaseEntity, SensorEntity):
    """Battery percentage reported by the machine, if exposed."""

    _attr_name = "Battery"
    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: RowerCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.address}_battery"

    @property
    def native_value(self) -> int | None:
        return self.coordinator.data.get("battery")
