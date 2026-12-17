"""Test the Ford Connect calendar platform."""

from datetime import timedelta
from typing import Any

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant.common import MockConfigEntry, snapshot_platform
from syrupy.assertion import SnapshotAssertion

from homeassistant.components.calendar import (
    DOMAIN as CALENDAR_DOMAIN,
    SERVICE_GET_EVENTS,
)
from homeassistant.const import ATTR_ENTITY_ID, STATE_OFF, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from . import async_poll

ENTITY_ID = "calendar.ford_puma_departures"


@pytest.fixture
def platforms() -> list[Platform]:
    """Set up only the calendar platform."""
    return [Platform.CALENDAR]


async def _async_get_events(hass: HomeAssistant) -> list[dict[str, Any]]:
    """Return the calendar's events for the coming week."""
    return (
        await hass.services.async_call(
            CALENDAR_DOMAIN,
            SERVICE_GET_EVENTS,
            {ATTR_ENTITY_ID: ENTITY_ID, "duration": timedelta(days=7)},
            blocking=True,
            return_response=True,
        )
    )[ENTITY_ID]["events"]


async def test_calendar(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    snapshot: SnapshotAssertion,
    init_integration: MockConfigEntry,
) -> None:
    """Test the next departure is the calendar's event."""
    await snapshot_platform(hass, entity_registry, snapshot, init_integration.entry_id)


async def test_departures(
    hass: HomeAssistant,
    init_integration: MockConfigEntry,
) -> None:
    """Test each departure switched on is an event at its time."""
    assert [event["start"] for event in await _async_get_events(hass)] == [
        "2026-12-17T18:50:00+01:00",
        "2026-12-18T11:00:00+01:00",
        "2026-12-18T18:15:00+01:00",
        "2026-12-22T13:00:00+01:00",
    ]


async def test_no_departure_schedules(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    telemetry: dict[str, Any],
    init_integration: MockConfigEntry,
) -> None:
    """Test configurations without departure schedules have no events."""
    telemetry["metrics"]["configurations"] = {}

    await async_poll(hass, freezer)

    assert hass.states.get(ENTITY_ID).state == STATE_OFF
    assert "message" not in hass.states.get(ENTITY_ID).attributes
    assert await _async_get_events(hass) == []
