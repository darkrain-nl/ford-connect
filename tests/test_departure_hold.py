"""Test how the Ford Connect coordinator holds back lost departures."""

from typing import Any

from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant.common import MockConfigEntry

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from . import async_poll, async_poll_past_hold

CALENDAR = "calendar.ford_puma_departures"
NEXT_DEPARTURE = "sensor.ford_puma_next_departure"
PRECONDITIONING = "sensor.ford_puma_next_departure_preconditioning"
WEDNESDAY = 4
THURSDAY = 6
FRIDAY_MORNING = 8
FRIDAY_EVENING = 9
THURSDAY_DEPARTURE = "2026-12-17T17:50:00+00:00"
FRIDAY_DEPARTURE = "2026-12-18T10:00:00+00:00"


@pytest.fixture
def platforms() -> list[Platform]:
    """Set up only the platforms that show departures."""
    return [Platform.CALENDAR, Platform.SENSOR]


@pytest.fixture
def slots(telemetry: dict[str, Any]) -> list[dict[str, Any]]:
    """The departure slots, which a test may change between polls."""
    return telemetry["metrics"]["configurations"]["xevDepartureSchedulesSetting"][
        "value"
    ]["departureLocations"][0]["departureSchedules"]


def _switch(slots: list[dict[str, Any]], status: str, *indexes: int) -> None:
    """Switch departure slots on or off."""
    for index in indexes:
        slots[index]["scheduleStatus"] = status


async def test_brief_loss_is_hidden(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    slots: list[dict[str, Any]],
    init_integration: MockConfigEntry,
) -> None:
    """Test departures Ford drops for a few polls stay in every entity."""
    _switch(slots, "OFF", THURSDAY, FRIDAY_MORNING, FRIDAY_EVENING)
    for index in (THURSDAY, FRIDAY_MORNING, FRIDAY_EVENING):
        slots[index]["oemData"]["chrg_go_t_prcond_d_stat"]["stringValue"] = "Off"

    for _ in range(9):
        await async_poll(hass, freezer)

        assert hass.states.get(NEXT_DEPARTURE).state == THURSDAY_DEPARTURE
        assert hass.states.get(PRECONDITIONING).state == "medium"
        assert (
            hass.states.get(CALENDAR).attributes["start_time"] == "2026-12-17 18:50:00"
        )


async def test_lasting_loss_is_shown(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    slots: list[dict[str, Any]],
    init_integration: MockConfigEntry,
) -> None:
    """Test lost departures go ten minutes after they were first missing."""
    _switch(slots, "OFF", THURSDAY)
    for _ in range(10):
        await async_poll(hass, freezer)

    assert hass.states.get(NEXT_DEPARTURE).state == THURSDAY_DEPARTURE

    await async_poll(hass, freezer)

    assert hass.states.get(NEXT_DEPARTURE).state == FRIDAY_DEPARTURE


async def test_hold_restarts_after_recovery(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    slots: list[dict[str, Any]],
    init_integration: MockConfigEntry,
) -> None:
    """Test a second loss gets its own ten minutes."""
    _switch(slots, "OFF", THURSDAY)
    for _ in range(9):
        await async_poll(hass, freezer)
    _switch(slots, "ON", THURSDAY)
    await async_poll(hass, freezer)
    _switch(slots, "OFF", THURSDAY)
    for _ in range(9):
        await async_poll(hass, freezer)

    assert hass.states.get(NEXT_DEPARTURE).state == THURSDAY_DEPARTURE


async def test_hold_restarts_after_accepted_loss(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    slots: list[dict[str, Any]],
    init_integration: MockConfigEntry,
) -> None:
    """Test a loss right after an accepted one is held back too."""
    _switch(slots, "OFF", THURSDAY)
    await async_poll_past_hold(hass, freezer)
    assert hass.states.get(NEXT_DEPARTURE).state == FRIDAY_DEPARTURE

    _switch(slots, "OFF", FRIDAY_MORNING)
    await async_poll(hass, freezer)

    assert hass.states.get(NEXT_DEPARTURE).state == FRIDAY_DEPARTURE


async def test_changed_time_is_shown(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    slots: list[dict[str, Any]],
    init_integration: MockConfigEntry,
) -> None:
    """Test a changed departure time shows on the next poll."""
    slots[THURSDAY]["schedule"]["weeklySchedule"]["timeOfDay"] = "12:00"

    await async_poll(hass, freezer)

    assert hass.states.get(NEXT_DEPARTURE).state == "2026-12-17T11:00:00+00:00"


async def test_added_departure_is_shown(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    slots: list[dict[str, Any]],
    init_integration: MockConfigEntry,
) -> None:
    """Test an added departure shows on the next poll."""
    slots[WEDNESDAY]["schedule"]["weeklySchedule"] = {
        "dayOfWeek": "THURSDAY",
        "timeOfDay": "12:00",
    }
    _switch(slots, "ON", WEDNESDAY)

    await async_poll(hass, freezer)

    assert hass.states.get(NEXT_DEPARTURE).state == "2026-12-17T11:00:00+00:00"
