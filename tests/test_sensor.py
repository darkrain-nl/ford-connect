"""Test the Ford Connect sensor platform."""

from typing import Any

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant.common import MockConfigEntry, snapshot_platform
from syrupy.assertion import SnapshotAssertion

from homeassistant.const import STATE_UNKNOWN, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from . import async_poll, async_poll_past_hold


@pytest.fixture
def platforms() -> list[Platform]:
    """Set up only the sensor platform."""
    return [Platform.SENSOR]


async def test_sensors(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
    init_integration: MockConfigEntry,
) -> None:
    """Test the sensors of a parked Puma with charging paused."""
    await snapshot_platform(hass, entity_registry, snapshot, init_integration.entry_id)


async def test_charging(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    telemetry: dict[str, Any],
    init_integration: MockConfigEntry,
) -> None:
    """Test the charging power and when charging ends."""
    metrics = telemetry["metrics"]
    metrics["xevBatteryChargeDisplayStatus"]["value"] = "IN_PROGRESS"
    metrics["xevBatteryChargerVoltageOutput"]["value"] = 230.0
    metrics["xevBatteryChargerCurrentOutput"]["value"] = 16.0
    metrics["xevBatteryVoltage"]["value"] = 350.0
    metrics["xevBatteryIoCurrent"]["value"] = -10.0

    await async_poll(hass, freezer)

    assert hass.states.get("sensor.ford_puma_charge_status").state == "in_progress"
    assert hass.states.get("sensor.ford_puma_charging_power").state == "3.68"
    assert hass.states.get("sensor.ford_puma_battery_power").state == "3.5"
    assert (
        hass.states.get("sensor.ford_puma_time_to_full_charge").state
        == "2026-12-16T20:20:19+00:00"
    )


async def test_cabin_preconditioning(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    telemetry: dict[str, Any],
    init_integration: MockConfigEntry,
) -> None:
    """Test the cabin temperature shows while the cabin preconditions."""
    metrics = telemetry["metrics"]
    metrics["xevBatteryChargeDisplayStatus"]["xevVehicleConditioningType"] = (
        "CABIN_CONDITIONING"
    )
    metrics["ambientTemp"]["value"] = 21.5

    await async_poll(hass, freezer)

    assert (
        hass.states.get("sensor.ford_puma_preconditioning").state
        == "cabin_conditioning"
    )
    assert hass.states.get("sensor.ford_puma_cabin_temperature").state == "21.5"


async def test_unknown_charge_status(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    telemetry: dict[str, Any],
    init_integration: MockConfigEntry,
) -> None:
    """Test a charge status the vehicle does not know reads as unknown."""
    telemetry["metrics"]["xevBatteryChargeDisplayStatus"]["value"] = "UNKNOWN"

    await async_poll(hass, freezer)

    assert hass.states.get("sensor.ford_puma_charge_status").state == STATE_UNKNOWN


async def test_no_departure_schedules(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    telemetry: dict[str, Any],
    init_integration: MockConfigEntry,
) -> None:
    """Test configurations without departure schedules have no departure."""
    telemetry["metrics"]["configurations"] = {}

    await async_poll_past_hold(hass, freezer)

    assert hass.states.get("sensor.ford_puma_next_departure").state == STATE_UNKNOWN
    assert (
        hass.states.get("sensor.ford_puma_next_departure_preconditioning").state
        == STATE_UNKNOWN
    )


async def test_nothing_reported(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    telemetry: dict[str, Any],
    init_integration: MockConfigEntry,
) -> None:
    """Test only the odometer and update time are known without metrics."""
    telemetry["metrics"] = {}

    await async_poll_past_hold(hass, freezer)

    assert {
        state.entity_id
        for state in hass.states.async_all("sensor")
        if state.state != STATE_UNKNOWN
    } == {"sensor.ford_puma_last_update", "sensor.ford_puma_odometer"}
