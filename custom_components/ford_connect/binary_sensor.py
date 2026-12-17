"""Support for Ford Connect binary sensors."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import override

from aiofordconnect import Feature, Metric, OpenStatus, PlugStatus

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


@dataclass(frozen=True, kw_only=True)
class FordConnectBinarySensorEntityDescription(BinarySensorEntityDescription):
    """Describe a Ford Connect binary sensor."""

    feature: Feature
    value_fn: Callable[[FordConnectData], bool | None]


def _state[T](table: Mapping[T, bool | None], metric: Metric[T] | None) -> bool | None:
    """Return the table's state for a metric, None if it is unreported."""
    return None if (value := value_of(metric)) is None else table[value]


def _unlocked(locked: bool | None) -> bool | None:
    """Return the lock sensor's state, on meaning unlocked."""
    return None if locked is None else not locked


BINARY_SENSORS: tuple[FordConnectBinarySensorEntityDescription, ...] = (
    FordConnectBinarySensorEntityDescription(
        key="lock",
        feature=Feature.DOOR_LOCK,
        device_class=BinarySensorDeviceClass.LOCK,
        value_fn=lambda data: _unlocked(data.telemetry.metrics.is_locked),
    ),
    FordConnectBinarySensorEntityDescription(
        key="doors",
        feature=Feature.DOORS,
        translation_key="doors",
        device_class=BinarySensorDeviceClass.DOOR,
        value_fn=lambda data: data.telemetry.metrics.any_door_open,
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
        value_fn=lambda data: data.telemetry.metrics.any_window_open,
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
        value_fn=lambda data: data.telemetry.metrics.tire_pressure_problem,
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
