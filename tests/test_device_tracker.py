"""Test the Ford Connect device tracker platform."""

from typing import Any

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant.common import MockConfigEntry, snapshot_platform
from syrupy.assertion import SnapshotAssertion

from homeassistant.const import STATE_UNKNOWN, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from . import async_poll


@pytest.fixture
def platforms() -> list[Platform]:
    """Set up only the device tracker platform."""
    return [Platform.DEVICE_TRACKER]


async def test_device_tracker(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
    init_integration: MockConfigEntry,
) -> None:
    """Test the vehicle's location."""
    await snapshot_platform(hass, entity_registry, snapshot, init_integration.entry_id)


@pytest.mark.parametrize(
    "position",
    [None, {"updateTime": "2026-12-17T08:00:00Z", "value": {}}],
)
async def test_no_location(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    telemetry: dict[str, Any],
    init_integration: MockConfigEntry,
    position: dict[str, Any] | None,
) -> None:
    """Test a vehicle without a GPS fix has an unknown location."""
    if position is None:
        del telemetry["metrics"]["position"]
    else:
        telemetry["metrics"]["position"] = position

    await async_poll(hass, freezer)

    assert hass.states.get("device_tracker.ford_puma").state == STATE_UNKNOWN
