"""Tests for the Ford Connect integration."""

from datetime import UTC, datetime

from freezegun.api import FrozenDateTimeFactory
from pytest_homeassistant.common import async_fire_time_changed

from custom_components.ford_connect.coordinator import DEPARTURE_HOLD, SCAN_INTERVAL
from homeassistant.core import HomeAssistant

MOCK_VIN = "WF0FXXTESTVIN0001"
MOCK_TITLE = "Ford Puma"
CLIENT_ID = "client-id"
CLIENT_SECRET = "client-secret"
NOW = datetime(2026, 12, 17, 8, tzinfo=UTC)


async def async_poll(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """Let the coordinator poll once more."""
    freezer.tick(SCAN_INTERVAL)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


async def async_poll_past_hold(
    hass: HomeAssistant, freezer: FrozenDateTimeFactory
) -> None:
    """Poll lost departures until the coordinator accepts them."""
    await async_poll(hass, freezer)
    freezer.tick(DEPARTURE_HOLD)
    await async_poll(hass, freezer)
