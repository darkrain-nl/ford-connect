"""Support for Ford Connect sensors."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import override

from aiofordconnect import (
    ChargeDisplayStatus,
    ChargeStationCommunicationStatus,
    ChargeStationPowerType,
    Departure,
    Feature,
    FordEnum,
    GearLeverPosition,
    IgnitionStatus,
    Metrics,
    PreconditioningLevel,
    VehicleConditioningType,
    VehicleWheel,
)

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfLength,
    UnitOfPower,
    UnitOfPressure,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.typing import StateType
from homeassistant.util import dt as dt_util

from .coordinator import (
    FordConnectConfigEntry,
    FordConnectData,
    FordConnectDataUpdateCoordinator,
)
from .entity import FordConnectEntity, value_of

PARALLEL_UPDATES = 0

UNREPORTED_OPTIONS = {"UNKNOWN", "UNRECOGNIZED"}


@dataclass(frozen=True, kw_only=True)
class FordConnectSensorEntityDescription(SensorEntityDescription):
    """Describe a Ford Connect sensor."""

    feature: Feature | None
    value_fn: Callable[[FordConnectData], StateType | datetime]


def _option(value: FordEnum | None) -> str | None:
    """Return an enum value as an option, None if Ford does not know it."""
    if value is None or value in UNREPORTED_OPTIONS:
        return None
    return value.lower()


def _options(enum: type[FordEnum]) -> list[str]:
    """Return the options of an enum sensor."""
    return [value.lower() for value in enum if value not in UNREPORTED_OPTIONS]


def _tire_pressure(
    wheel: VehicleWheel,
) -> Callable[[FordConnectData], StateType | datetime]:
    """Return a reader for one wheel's tire pressure."""
    return lambda data: value_of(data.telemetry.metrics.tire_pressures.get(wheel))


def _next_departure(metrics: Metrics) -> Departure | None:
    """Return the next departure set in the FordPass app."""
    if (schedules := metrics.departure_schedules) is None:
        return None
    return schedules.next_departure(dt_util.now())


SENSORS: tuple[FordConnectSensorEntityDescription, ...] = (
    FordConnectSensorEntityDescription(
        key="state_of_charge",
        feature=Feature.EV_BATTERY,
        translation_key="state_of_charge",
        device_class=SensorDeviceClass.BATTERY,
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: value_of(
            data.telemetry.metrics.xev_battery_state_of_charge
        ),
    ),
    FordConnectSensorEntityDescription(
        key="range",
        feature=Feature.EV_BATTERY,
        translation_key="range",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        suggested_display_precision=0,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: value_of(data.telemetry.metrics.xev_battery_range),
    ),
    FordConnectSensorEntityDescription(
        key="actual_state_of_charge",
        feature=Feature.EV_BATTERY_ACTUAL_STATE_OF_CHARGE,
        translation_key="actual_state_of_charge",
        native_unit_of_measurement=PERCENTAGE,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: value_of(
            data.telemetry.metrics.xev_battery_actual_state_of_charge
        ),
    ),
    FordConnectSensorEntityDescription(
        key="maximum_range",
        feature=Feature.EV_BATTERY_MAXIMUM_RANGE,
        translation_key="maximum_range",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        suggested_display_precision=0,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: value_of(
            data.telemetry.metrics.xev_battery_maximum_range
        ),
    ),
    FordConnectSensorEntityDescription(
        key="battery_temperature",
        feature=Feature.EV_BATTERY_TEMPERATURE,
        translation_key="battery_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: value_of(data.telemetry.metrics.xev_battery_temperature),
    ),
    FordConnectSensorEntityDescription(
        key="energy_remaining",
        feature=Feature.EV_BATTERY_ENERGY_REMAINING,
        translation_key="energy_remaining",
        device_class=SensorDeviceClass.ENERGY_STORAGE,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: value_of(
            data.telemetry.metrics.xev_battery_energy_remaining
        ),
    ),
    FordConnectSensorEntityDescription(
        key="battery_power",
        feature=Feature.EV_BATTERY_POWER,
        translation_key="battery_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_unit_of_measurement=UnitOfPower.KILO_WATT,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.telemetry.metrics.battery_power,
    ),
    FordConnectSensorEntityDescription(
        key="charge_status",
        feature=Feature.CHARGING,
        translation_key="charge_status",
        device_class=SensorDeviceClass.ENUM,
        options=_options(ChargeDisplayStatus),
        value_fn=lambda data: _option(
            value_of(data.telemetry.metrics.xev_battery_charge_display_status)
        ),
    ),
    FordConnectSensorEntityDescription(
        key="charging_power",
        feature=Feature.CHARGING,
        translation_key="charging_power",
        device_class=SensorDeviceClass.POWER,
        native_unit_of_measurement=UnitOfPower.WATT,
        suggested_unit_of_measurement=UnitOfPower.KILO_WATT,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.telemetry.metrics.charging_power,
    ),
    FordConnectSensorEntityDescription(
        key="time_to_full_charge",
        feature=Feature.CHARGING,
        translation_key="time_to_full_charge",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda data: data.telemetry.metrics.charge_end_time,
    ),
    FordConnectSensorEntityDescription(
        key="charge_station_power_type",
        feature=Feature.CHARGE_STATION_POWER_TYPE,
        translation_key="charge_station_power_type",
        device_class=SensorDeviceClass.ENUM,
        options=_options(ChargeStationPowerType),
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: _option(
            value_of(data.telemetry.metrics.xev_charge_station_power_type)
        ),
    ),
    FordConnectSensorEntityDescription(
        key="charge_station_communication",
        feature=Feature.CHARGE_STATION_COMMUNICATION,
        translation_key="charge_station_communication",
        device_class=SensorDeviceClass.ENUM,
        options=_options(ChargeStationCommunicationStatus),
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: _option(
            value_of(data.telemetry.metrics.xev_charge_station_communication_status)
        ),
    ),
    FordConnectSensorEntityDescription(
        key="next_departure",
        feature=Feature.DEPARTURE_SCHEDULE,
        translation_key="next_departure",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda data: (
            None
            if (departure := _next_departure(data.telemetry.metrics)) is None
            else departure.time
        ),
    ),
    FordConnectSensorEntityDescription(
        key="next_departure_preconditioning",
        feature=Feature.DEPARTURE_PRECONDITIONING,
        translation_key="next_departure_preconditioning",
        device_class=SensorDeviceClass.ENUM,
        options=_options(PreconditioningLevel),
        value_fn=lambda data: _option(
            None
            if (departure := _next_departure(data.telemetry.metrics)) is None
            else departure.preconditioning
        ),
    ),
    FordConnectSensorEntityDescription(
        key="preconditioning",
        feature=Feature.VEHICLE_CONDITIONING,
        translation_key="preconditioning",
        device_class=SensorDeviceClass.ENUM,
        options=_options(VehicleConditioningType),
        value_fn=lambda data: _option(data.telemetry.metrics.vehicle_conditioning),
    ),
    FordConnectSensorEntityDescription(
        key="cabin_temperature",
        feature=Feature.CABIN_TEMPERATURE,
        translation_key="cabin_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.telemetry.metrics.cabin_temperature,
    ),
    FordConnectSensorEntityDescription(
        key="battery_12v",
        feature=Feature.LOW_VOLTAGE_BATTERY,
        translation_key="battery_12v",
        native_unit_of_measurement=PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: value_of(data.telemetry.metrics.battery_state_of_charge),
    ),
    FordConnectSensorEntityDescription(
        key="battery_12v_voltage",
        feature=Feature.LOW_VOLTAGE_BATTERY,
        translation_key="battery_12v_voltage",
        device_class=SensorDeviceClass.VOLTAGE,
        native_unit_of_measurement=UnitOfElectricPotential.VOLT,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: value_of(data.telemetry.metrics.battery_voltage),
    ),
    FordConnectSensorEntityDescription(
        key="odometer",
        feature=Feature.ODOMETER,
        translation_key="odometer",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        suggested_display_precision=0,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda data: data.odometer,
    ),
    FordConnectSensorEntityDescription(
        key="outside_temperature",
        feature=Feature.OUTSIDE_TEMPERATURE,
        translation_key="outside_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: value_of(data.telemetry.metrics.outside_temperature),
    ),
    FordConnectSensorEntityDescription(
        key="ignition",
        feature=Feature.IGNITION,
        translation_key="ignition",
        device_class=SensorDeviceClass.ENUM,
        options=_options(IgnitionStatus),
        value_fn=lambda data: _option(value_of(data.telemetry.metrics.ignition_status)),
    ),
    FordConnectSensorEntityDescription(
        key="gear_lever",
        feature=Feature.GEAR_LEVER,
        translation_key="gear_lever",
        device_class=SensorDeviceClass.ENUM,
        options=_options(GearLeverPosition),
        value_fn=lambda data: _option(
            value_of(data.telemetry.metrics.gear_lever_position)
        ),
    ),
    FordConnectSensorEntityDescription(
        key="trip_range_regenerated",
        feature=Feature.TRIP_RANGE_REGENERATED,
        translation_key="trip_range_regenerated",
        device_class=SensorDeviceClass.DISTANCE,
        native_unit_of_measurement=UnitOfLength.KILOMETERS,
        suggested_display_precision=1,
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda data: value_of(
            data.telemetry.metrics.trip_xev_battery_range_regenerated
        ),
    ),
    FordConnectSensorEntityDescription(
        key="last_update",
        feature=None,
        translation_key="last_update",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda data: data.telemetry.update_time,
    ),
)


TIRE_SENSORS: dict[VehicleWheel, FordConnectSensorEntityDescription] = {
    VehicleWheel.FRONT_LEFT: FordConnectSensorEntityDescription(
        key="tire_pressure_front_left",
        feature=None,
        translation_key="tire_pressure_front_left",
        device_class=SensorDeviceClass.PRESSURE,
        native_unit_of_measurement=UnitOfPressure.KPA,
        suggested_unit_of_measurement=UnitOfPressure.BAR,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=_tire_pressure(VehicleWheel.FRONT_LEFT),
    ),
    VehicleWheel.FRONT_RIGHT: FordConnectSensorEntityDescription(
        key="tire_pressure_front_right",
        feature=None,
        translation_key="tire_pressure_front_right",
        device_class=SensorDeviceClass.PRESSURE,
        native_unit_of_measurement=UnitOfPressure.KPA,
        suggested_unit_of_measurement=UnitOfPressure.BAR,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=_tire_pressure(VehicleWheel.FRONT_RIGHT),
    ),
    VehicleWheel.REAR_LEFT: FordConnectSensorEntityDescription(
        key="tire_pressure_rear_left",
        feature=None,
        translation_key="tire_pressure_rear_left",
        device_class=SensorDeviceClass.PRESSURE,
        native_unit_of_measurement=UnitOfPressure.KPA,
        suggested_unit_of_measurement=UnitOfPressure.BAR,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=_tire_pressure(VehicleWheel.REAR_LEFT),
    ),
    VehicleWheel.REAR_RIGHT: FordConnectSensorEntityDescription(
        key="tire_pressure_rear_right",
        feature=None,
        translation_key="tire_pressure_rear_right",
        device_class=SensorDeviceClass.PRESSURE,
        native_unit_of_measurement=UnitOfPressure.KPA,
        suggested_unit_of_measurement=UnitOfPressure.BAR,
        suggested_display_precision=1,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=_tire_pressure(VehicleWheel.REAR_RIGHT),
    ),
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FordConnectConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Ford Connect sensors based on a config entry."""
    async_add_entities(
        FordConnectSensor(entry.runtime_data, description)
        for description in SENSORS
        if description.feature is None
        or description.feature in entry.runtime_data.features
    )
    async_add_entities(
        FordConnectSensor(entry.runtime_data, description)
        for wheel, description in TIRE_SENSORS.items()
        if wheel in entry.runtime_data.wheels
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
