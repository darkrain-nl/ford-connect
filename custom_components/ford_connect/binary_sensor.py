"""Support for Ford Connect binary sensors."""

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import override

from aiofordconnect import (
    LockStatus,
    Metrics,
    OpenStatus,
    PlugStatus,
    TirePressureSystemStatus,
    VehicleDoor,
)

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import FordConnectConfigEntry, FordConnectDataUpdateCoordinator
from .entity import FordConnectEntity

PARALLEL_UPDATES = 0

UNLOCKED = {
    LockStatus.UNLOCKED: True,
    LockStatus.LOCKED: False,
    LockStatus.DOUBLE_LOCKED: False,
}
OPEN = {OpenStatus.AJAR: True, OpenStatus.CLOSED: False}
PLUGGED_IN = {PlugStatus.CONNECTED: True, PlugStatus.DISCONNECTED: False}
TIRE_PRESSURE_PROBLEM = {
    TirePressureSystemStatus.NORMAL_OPERATION: False,
    TirePressureSystemStatus.LOW_TIRE_PRESSURE: True,
    TirePressureSystemStatus.SYSTEM_FAULT: True,
    TirePressureSystemStatus.SENSOR_FAULT: True,
}


@dataclass(frozen=True, kw_only=True)
class FordConnectBinarySensorEntityDescription(BinarySensorEntityDescription):
    """Describe a Ford Connect binary sensor."""

    value_fn: Callable[[Metrics], bool | None]


def _any(states: Iterable[bool | None]) -> bool | None:
    """Return whether any reported state is on, None if none is reported."""
    if not (reported := [state for state in states if state is not None]):
        return None
    return any(reported)


def _unlocked(metrics: Metrics) -> bool | None:
    """Return whether the vehicle is unlocked, from its all doors entry."""
    return _any(
        UNLOCKED.get(lock.value)
        for lock in metrics.door_lock_status
        if lock.vehicle_door is VehicleDoor.ALL_DOORS
    )


BINARY_SENSORS: tuple[FordConnectBinarySensorEntityDescription, ...] = (
    FordConnectBinarySensorEntityDescription(
        key="lock",
        device_class=BinarySensorDeviceClass.LOCK,
        value_fn=_unlocked,
    ),
    FordConnectBinarySensorEntityDescription(
        key="doors",
        translation_key="doors",
        device_class=BinarySensorDeviceClass.DOOR,
        value_fn=lambda metrics: _any(
            OPEN.get(door.value) for door in metrics.door_status
        ),
    ),
    FordConnectBinarySensorEntityDescription(
        key="hood",
        translation_key="hood",
        device_class=BinarySensorDeviceClass.OPENING,
        value_fn=lambda metrics: (
            None if metrics.hood_status is None else OPEN.get(metrics.hood_status.value)
        ),
    ),
    FordConnectBinarySensorEntityDescription(
        key="windows",
        translation_key="windows",
        device_class=BinarySensorDeviceClass.WINDOW,
        value_fn=lambda metrics: _any(
            window.is_open for window in metrics.window_status
        ),
    ),
    FordConnectBinarySensorEntityDescription(
        key="plug",
        device_class=BinarySensorDeviceClass.PLUG,
        value_fn=lambda metrics: (
            None
            if metrics.xev_plug_charger_status is None
            else PLUGGED_IN.get(metrics.xev_plug_charger_status.value)
        ),
    ),
    FordConnectBinarySensorEntityDescription(
        key="tire_pressure",
        translation_key="tire_pressure",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda metrics: _any(
            TIRE_PRESSURE_PROBLEM.get(status.value)
            for status in metrics.tire_pressure_system_status
        ),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FordConnectConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Ford Connect binary sensors based on a config entry."""
    async_add_entities(
        FordConnectBinarySensor(entry.runtime_data, description)
        for description in BINARY_SENSORS
    )


class FordConnectBinarySensor(FordConnectEntity, BinarySensorEntity):
    """Defines a Ford Connect binary sensor."""

    entity_description: FordConnectBinarySensorEntityDescription

    def __init__(
        self,
        coordinator: FordConnectDataUpdateCoordinator,
        description: FordConnectBinarySensorEntityDescription,
    ) -> None:
        """Initialize the binary sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    @override
    def is_on(self) -> bool | None:
        """Return the state of the binary sensor."""
        return self.entity_description.value_fn(self.coordinator.data.metrics)
