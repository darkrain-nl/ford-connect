"""Support for Ford Connect binary sensors."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import override

from aiofordconnect import (
    Feature,
    LockStatus,
    Metric,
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

from .coordinator import (
    FordConnectConfigEntry,
    FordConnectData,
    FordConnectDataUpdateCoordinator,
)
from .entity import FordConnectEntity, value_of

PARALLEL_UPDATES = 0

UNLOCKED: dict[LockStatus, bool | None] = {
    LockStatus.UNKNOWN: None,
    LockStatus.LOCKED: False,
    LockStatus.UNLOCKED: True,
    LockStatus.DOUBLE_LOCKED: False,
    LockStatus.NO_LOCKABLE_DEVICE: None,
    LockStatus.UNRECOGNIZED: None,
}
OPEN: dict[OpenStatus, bool | None] = {
    OpenStatus.UNKNOWN: None,
    OpenStatus.CLOSED: False,
    OpenStatus.AJAR: True,
    OpenStatus.UNRECOGNIZED: None,
}
PLUGGED_IN: dict[PlugStatus, bool | None] = {
    PlugStatus.UNKNOWN: None,
    PlugStatus.DISCONNECTED: False,
    PlugStatus.CONNECTED: True,
    PlugStatus.UNRECOGNIZED: None,
}
TIRE_PRESSURE_PROBLEM: dict[TirePressureSystemStatus, bool | None] = {
    TirePressureSystemStatus.UNKNOWN: None,
    TirePressureSystemStatus.UNSUPPORTED: None,
    TirePressureSystemStatus.NORMAL_OPERATION: False,
    TirePressureSystemStatus.NOT_TRAINED: None,
    TirePressureSystemStatus.SYSTEM_FAULT: True,
    TirePressureSystemStatus.SENSOR_FAULT: True,
    TirePressureSystemStatus.LOW_TIRE_PRESSURE: True,
    TirePressureSystemStatus.UNRECOGNIZED: None,
}


@dataclass(frozen=True, kw_only=True)
class FordConnectBinarySensorEntityDescription(BinarySensorEntityDescription):
    """Describe a Ford Connect binary sensor."""

    feature: Feature
    value_fn: Callable[[FordConnectData], bool | None]


def _any(states: Iterable[bool | None]) -> bool | None:
    """Return whether any reported state is on, None if none is reported."""
    if not (reported := [state for state in states if state is not None]):
        return None
    return any(reported)


def _state[T](table: Mapping[T, bool | None], metric: Metric[T] | None) -> bool | None:
    """Return the table's state for a metric, None if it is unreported."""
    return None if (value := value_of(metric)) is None else table[value]


def _unlocked(metrics: Metrics) -> bool | None:
    """Return whether the vehicle is unlocked, from its all doors entry."""
    return _state(
        UNLOCKED,
        next(
            (
                lock
                for lock in metrics.door_lock_status
                if lock.vehicle_door is VehicleDoor.ALL_DOORS
            ),
            None,
        ),
    )


BINARY_SENSORS: tuple[FordConnectBinarySensorEntityDescription, ...] = (
    FordConnectBinarySensorEntityDescription(
        key="lock",
        feature=Feature.DOOR_LOCK,
        device_class=BinarySensorDeviceClass.LOCK,
        value_fn=lambda data: _unlocked(data.telemetry.metrics),
    ),
    FordConnectBinarySensorEntityDescription(
        key="doors",
        feature=Feature.DOORS,
        translation_key="doors",
        device_class=BinarySensorDeviceClass.DOOR,
        value_fn=lambda data: _any(
            OPEN[door.value] for door in data.telemetry.metrics.door_status
        ),
    ),
    FordConnectBinarySensorEntityDescription(
        key="hood",
        feature=Feature.HOOD,
        translation_key="hood",
        device_class=BinarySensorDeviceClass.OPENING,
        value_fn=lambda data: _state(OPEN, data.telemetry.metrics.hood_status),
    ),
    FordConnectBinarySensorEntityDescription(
        key="windows",
        feature=Feature.WINDOWS,
        translation_key="windows",
        device_class=BinarySensorDeviceClass.WINDOW,
        value_fn=lambda data: _any(
            window.is_open for window in data.telemetry.metrics.window_status
        ),
    ),
    FordConnectBinarySensorEntityDescription(
        key="plug",
        feature=Feature.CHARGING,
        device_class=BinarySensorDeviceClass.PLUG,
        value_fn=lambda data: _state(
            PLUGGED_IN, data.telemetry.metrics.xev_plug_charger_status
        ),
    ),
    FordConnectBinarySensorEntityDescription(
        key="tire_pressure",
        feature=Feature.TIRE_PRESSURE,
        translation_key="tire_pressure",
        device_class=BinarySensorDeviceClass.PROBLEM,
        value_fn=lambda data: _any(
            TIRE_PRESSURE_PROBLEM[status.value]
            for status in data.telemetry.metrics.tire_pressure_system_status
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
        if description.feature in entry.runtime_data.features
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
        return self.entity_description.value_fn(self.coordinator.data)
