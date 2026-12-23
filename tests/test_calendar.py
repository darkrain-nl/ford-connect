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

from . import async_poll, async_poll_past_hold

ENTITY_ID = "calendar.ford_puma_departures"
WEEK = {"duration": timedelta(days=7)}


@pytest.fixture
def platforms() -> list[Platform]:
    """Set up only the calendar platform."""
    return [Platform.CALENDAR]


async def _async_get_events(
    hass: HomeAssistant, period: dict[str, Any]
) -> list[dict[str, Any]]:
    """Return the calendar's events in a period."""
    return (
        await hass.services.async_call(
            CALENDAR_DOMAIN,
            SERVICE_GET_EVENTS,
            {ATTR_ENTITY_ID: ENTITY_ID, **period},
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
    assert [
        (event["start"], event.get("description"))
        for event in await _async_get_events(hass, WEEK)
    ] == [
        ("2026-12-17T18:50:00+01:00", "Preconditioning: Medium"),
        ("2026-12-18T11:00:00+01:00", "Preconditioning: Medium"),
        ("2026-12-18T18:15:00+01:00", "Preconditioning: Medium"),
        ("2026-12-22T13:00:00+01:00", "Preconditioning: Medium"),
    ]


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        (
            "2026-12-10T00:00:00+01:00",
            "2026-12-19T00:00:00+01:00",
            [
                "2026-12-17T18:50:00+01:00",
                "2026-12-18T11:00:00+01:00",
                "2026-12-18T18:15:00+01:00",
            ],
        ),
        ("2026-12-10T00:00:00+01:00", "2026-12-17T00:00:00+01:00", []),
    ],
)
async def test_no_past_departures(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    init_integration: MockConfigEntry,
    start: str,
    end: str,
    expected: list[str],
) -> None:
    """Test departures before today are left out, today's are kept."""
    freezer.move_to("2026-12-17T21:00:00+01:00")

    assert [
        event["start"]
        for event in await _async_get_events(
            hass, {"start_date_time": start, "end_date_time": end}
        )
    ] == expected


@pytest.mark.parametrize("setting", ["Off", "Unexpected", None])
async def test_departures_without_preconditioning(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    telemetry: dict[str, Any],
    init_integration: MockConfigEntry,
    setting: str | None,
) -> None:
    """Test departures without a preconditioning level have no description."""
    for location in telemetry["metrics"]["configurations"][
        "xevDepartureSchedulesSetting"
    ]["value"]["departureLocations"]:
        for schedule in location["departureSchedules"]:
            if setting is None:
                del schedule["oemData"]
            else:
                schedule["oemData"]["chrg_go_t_prcond_d_stat"]["stringValue"] = setting

    await async_poll(hass, freezer)

    assert [
        event.get("description") for event in await _async_get_events(hass, WEEK)
    ] == [
        None,
        None,
        None,
        None,
    ]


async def test_no_departure_schedules(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    telemetry: dict[str, Any],
    init_integration: MockConfigEntry,
) -> None:
    """Test configurations without departure schedules have no events."""
    telemetry["metrics"]["configurations"] = {}

    await async_poll_past_hold(hass, freezer)

    assert hass.states.get(ENTITY_ID).state == STATE_OFF
    assert "message" not in hass.states.get(ENTITY_ID).attributes
    assert await _async_get_events(hass, WEEK) == []
