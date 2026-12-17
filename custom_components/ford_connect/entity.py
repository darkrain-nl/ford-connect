"""Base entity for Ford Connect vehicles."""

from aiofordconnect import Metric

from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import FordConnectDataUpdateCoordinator


class FordConnectEntity(CoordinatorEntity[FordConnectDataUpdateCoordinator]):
    """Defines a base Ford Connect entity."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: FordConnectDataUpdateCoordinator, key: str) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.vin}_{key}"
        self._attr_device_info = coordinator.device_info


def value_of[T](metric: Metric[T] | None) -> T | None:
    """Return a metric's value, None if the vehicle did not report it."""
    return None if metric is None else metric.value
