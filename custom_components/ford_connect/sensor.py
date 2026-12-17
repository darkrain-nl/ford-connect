"""Support for Ford Connect sensors."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import override

from aiofordconnect import ChargeDisplayStatus, Metric, Metrics, Telemetry

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfLength,
    UnitOfPower,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType
from homeassistant.util import dt as dt_util

from .coordinator import FordConnectConfigEntry, FordConnectDataUpdateCoordinator
from .entity import FordConnectEntity

PARALLEL_UPDATES = 0

UNREPORTED_CHARGE_STATUSES = {
    ChargeDisplayStatus.UNKNOWN,
    ChargeDisplayStatus.UNRECOGNIZED,
}


@dataclass(frozen=True, kw_only=True)
class FordConnectSensorEntityDescription(SensorEntityDescription):
    """Describe a Ford Connect sensor."""

    value_fn: Callable[[Telemetry], StateType | datetime]


def _value(metric: Metric[float] | None) -> float | None:
    """Return a metric's value, None if the vehicle did not report it."""
    return None if metric is None else metric.value


def _charge_status(metrics: Metrics) -> str | None:
    """Return the charge status as an enum option."""
    if (
        status := metrics.xev_battery_charge_display_status
    ) is None or status.value in UNREPORTED_CHARGE_STATUSES:
        return None
    return status.value.lower()


def _charging_power(metrics: Metrics) -> float | None:
    """Return the charger's output power from its voltage and current."""
    if (voltage := metrics.xev_battery_charger_voltage_output) is None or (
        current := metrics.xev_battery_charger_current_output
    ) is None:
        return None
    return voltage.value * current.value


def _next_departure(metrics: Metrics) -> datetime | None:
    """Return the next departure set in the FordPass app."""
    if (
        metrics.configurations is None
        or (schedules := metrics.configurations.xev_departure_schedules_setting) is None
    ):
        return None
    return schedules.value.next_departure(dt_util.now())


SENSORS: tuple[FordConnectSensorEntityDescription, ...] = (
    FordConnectSensorEntityDescription(
        key="state_of_charge",
        translation_key="state_of_charge",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda telemetry: _value(
            telemetry.metrics.xev_battery_state_of_charge
        ),
    ),
    FordConnectSensorEntityDescription(
        key="range",
        translation_key="range",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        suggested_display_precision=0,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda telemetry: _value(telemetry.metrics.xev_battery_range),
    ),
    FordConnectSensorEntityDescription(
        key="charge_status",
        translation_key="charge_status",
        device_class=SensorDeviceClass.ENUM,
        options=[
            status.lower()
            for status in ChargeDisplayStatus
            if status not in UNREPORTED_CHARGE_STATUSES
        ],
        value_fn=lambda telemetry: _charge_status(telemetry.metrics),
    ),
    FordConnectSensorEntityDescription(
        key="charging_power",
        translation_key="charging_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_unit_of_measurement=UnitOfPower.KILO_WATT,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda telemetry: _charging_power(telemetry.metrics),
    ),
    FordConnectSensorEntityDescription(
        key="next_departure",
        translation_key="next_departure",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda telemetry: _next_departure(telemetry.metrics),
    ),
    FordConnectSensorEntityDescription(
        key="battery_12v",
        translation_key="battery_12v",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda telemetry: _value(telemetry.metrics.battery_state_of_charge),
    ),
    FordConnectSensorEntityDescription(
        key="odometer",
        translation_key="odometer",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        suggested_display_precision=0,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda telemetry: _value(telemetry.metrics.odometer),
    ),
    FordConnectSensorEntityDescription(
        key="outside_temperature",
        translation_key="outside_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda telemetry: _value(telemetry.metrics.outside_temperature),
    ),
    FordConnectSensorEntityDescription(
        key="last_update",
        translation_key="last_update",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda telemetry: telemetry.update_time,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FordConnectConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Ford Connect sensors based on a config entry."""
    async_add_entities(
        FordConnectSensor(entry.runtime_data, description) for description in SENSORS
    )


class FordConnectSensor(FordConnectEntity, SensorEntity):
    """Defines a Ford Connect sensor."""

    entity_description: FordConnectSensorEntityDescription

    def __init__(
        self,
        coordinator: FordConnectDataUpdateCoordinator,
        description: FordConnectSensorEntityDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    @override
    def native_value(self) -> StateType | datetime:
        """Return the state of the sensor."""
        return self.entity_description.value_fn(self.coordinator.data)
