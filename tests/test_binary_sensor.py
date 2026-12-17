"""Test the Ford Connect binary sensor platform."""

from enum import StrEnum
from typing import Any

from aiofordconnect import LockStatus, OpenStatus, PlugStatus, TirePressureSystemStatus
from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant.common import MockConfigEntry, snapshot_platform
from syrupy.assertion import SnapshotAssertion

from custom_components.ford_connect.binary_sensor import (
    OPEN,
    PLUGGED_IN,
    TIRE_PRESSURE_PROBLEM,
    UNLOCKED,
)
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNKNOWN, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from . import async_poll


@pytest.fixture
def platforms() -> list[Platform]:
    """Set up only the binary sensor platform."""
    return [Platform.BINARY_SENSOR]


async def test_binary_sensors(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
    init_integration: MockConfigEntry,
) -> None:
    """Test the binary sensors of an unlocked, closed and plugged in Puma."""
    await snapshot_platform(hass, entity_registry, snapshot, init_integration.entry_id)


async def test_locked_and_open(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    telemetry: dict[str, Any],
    init_integration: MockConfigEntry,
) -> None:
    """Test a locked car with a door, hood and window open."""
    metrics = telemetry["metrics"]
    metrics["doorLockStatus"][0]["value"] = "DOUBLE_LOCKED"
    metrics["doorStatus"][4]["value"] = "AJAR"
    metrics["hoodStatus"]["value"] = "AJAR"
    metrics["windowStatus"][1]["value"]["doubleRange"]["upperBound"] = 20.0
    metrics["xevPlugChargerStatus"]["value"] = "DISCONNECTED"
    metrics["tirePressureSystemStatus"][0]["value"] = "LOW_TIRE_PRESSURE"

    await async_poll(hass, freezer)

    assert {
        state.entity_id: state.state for state in hass.states.async_all("binary_sensor")
    } == {
        "binary_sensor.ford_puma_lock": STATE_OFF,
        "binary_sensor.ford_puma_doors": STATE_ON,
        "binary_sensor.ford_puma_hood": STATE_ON,
        "binary_sensor.ford_puma_windows": STATE_ON,
        "binary_sensor.ford_puma_plug": STATE_OFF,
        "binary_sensor.ford_puma_tire_pressure": STATE_ON,
    }


async def test_nothing_reported(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    telemetry: dict[str, Any],
    init_integration: MockConfigEntry,
) -> None:
    """Test every binary sensor is unknown without metrics."""
    telemetry["metrics"] = {"doorLockStatus": telemetry["metrics"]["doorLockStatus"]}
    telemetry["metrics"]["doorLockStatus"][0]["vehicleDoor"] = "UNSPECIFIED_FRONT"

    await async_poll(hass, freezer)

    assert {state.state for state in hass.states.async_all("binary_sensor")} == {
        STATE_UNKNOWN
    }


@pytest.mark.parametrize(
    ("table", "statuses"),
    [
        (UNLOCKED, LockStatus),
        (OPEN, OpenStatus),
        (PLUGGED_IN, PlugStatus),
        (TIRE_PRESSURE_PROBLEM, TirePressureSystemStatus),
    ],
)
def test_state_tables_cover_every_status(
    table: dict[StrEnum, bool | None], statuses: type[StrEnum]
) -> None:
    """Test every status Ford can report has an explicit state."""
    assert table.keys() == set(statuses)
