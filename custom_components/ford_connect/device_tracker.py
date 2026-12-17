"""Support for Ford Connect device trackers."""

from typing import override

from aiofordconnect import Feature, Location

from homeassistant.components.device_tracker import TrackerEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import FordConnectConfigEntry, FordConnectDataUpdateCoordinator
from .entity import FordConnectEntity, value_of

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FordConnectConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the Ford Connect device tracker based on a config entry."""
    if Feature.POSITION in entry.runtime_data.features:
        async_add_entities([FordConnectTracker(entry.runtime_data)])


class FordConnectTracker(FordConnectEntity, TrackerEntity):
    """Defines a Ford Connect device tracker."""

    _attr_name = None

    def __init__(self, coordinator: FordConnectDataUpdateCoordinator) -> None:
        """Initialize the tracker."""
        super().__init__(coordinator, "location")

    @property
    def _location(self) -> Location | None:
        """Return the vehicle's last GPS fix."""
        if (
            position := value_of(self.coordinator.data.telemetry.metrics.position)
        ) is None:
            return None
        return position.location

    @property
    @override
    def latitude(self) -> float | None:
        """Return the latitude of the vehicle."""
        return None if (location := self._location) is None else location.lat

    @property
    @override
    def longitude(self) -> float | None:
        """Return the longitude of the vehicle."""
        return None if (location := self._location) is None else location.lon
