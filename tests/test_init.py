"""Test the Ford Connect integration setup."""

from datetime import timedelta
from typing import Any
from unittest.mock import MagicMock

from aiofordconnect import (
    FordConnectAuthenticationError,
    FordConnectConnectionError,
    FordConnectError,
    FordConnectRateLimitError,
    Telemetry,
)
from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.ford_connect.const import DOMAIN
from custom_components.ford_connect.coordinator import RATE_LIMIT_RETRY_AFTER
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from . import MOCK_TITLE, MOCK_VIN, async_poll

ODOMETER = "sensor.ford_puma_odometer"


async def test_setup_and_unload_entry(
    hass: HomeAssistant, init_integration: MockConfigEntry
) -> None:
    """Test a config entry sets up and unloads."""
    assert init_integration.state is ConfigEntryState.LOADED

    assert await hass.config_entries.async_unload(init_integration.entry_id)
    await hass.async_block_till_done()

    assert init_integration.state is ConfigEntryState.NOT_LOADED


async def test_device_info(
    hass: HomeAssistant,
    device_registry: dr.DeviceRegistry,
    mock_ford_connect: MagicMock,
    init_integration: MockConfigEntry,
) -> None:
    """Test the vehicle is registered from the entry, without the garage."""
    device = device_registry.async_get_device_by_identifier(
        (DOMAIN, MOCK_VIN), init_integration.entry_id
    )

    assert device is not None
    assert device.name == MOCK_TITLE
    assert device.manufacturer == "Ford"
    assert device.model == "Puma"
    assert device.serial_number == MOCK_VIN
    mock_ford_connect.async_get_vehicle.assert_not_called()


@pytest.mark.parametrize(
    ("error", "state"),
    [
        (FordConnectConnectionError("down"), ConfigEntryState.SETUP_RETRY),
        (FordConnectRateLimitError("slow down"), ConfigEntryState.SETUP_RETRY),
        (FordConnectError("odd response"), ConfigEntryState.SETUP_RETRY),
        (FordConnectAuthenticationError("401"), ConfigEntryState.SETUP_ERROR),
    ],
)
async def test_setup_fails(
    hass: HomeAssistant,
    mock_ford_connect: MagicMock,
    mock_config_entry: MockConfigEntry,
    error: FordConnectError,
    state: ConfigEntryState,
) -> None:
    """Test telemetry failing at setup retries, or starts reauth."""
    mock_ford_connect.async_get_telemetry.side_effect = error
    mock_config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is state


async def test_auth_failure_starts_reauth(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_ford_connect: MagicMock,
    init_integration: MockConfigEntry,
) -> None:
    """Test Ford rejecting the token while polling starts reauth."""
    mock_ford_connect.async_get_telemetry.side_effect = FordConnectAuthenticationError(
        "401"
    )

    await async_poll(hass, freezer)

    assert [
        flow["context"]["source"]
        for flow in hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    ] == [SOURCE_REAUTH]


async def test_update_failure_and_recovery(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_ford_connect: MagicMock,
    telemetry: dict[str, Any],
    init_integration: MockConfigEntry,
) -> None:
    """Test a failed poll makes entities unavailable until the next one."""
    mock_ford_connect.async_get_telemetry.side_effect = FordConnectConnectionError(
        "down"
    )

    await async_poll(hass, freezer)

    assert hass.states.get(ODOMETER).state == STATE_UNAVAILABLE

    mock_ford_connect.async_get_telemetry.side_effect = lambda: Telemetry.from_dict(
        telemetry
    )
    await async_poll(hass, freezer)

    assert hass.states.get(ODOMETER).state == "779.0"


async def test_rate_limit_retries_sooner(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_ford_connect: MagicMock,
    init_integration: MockConfigEntry,
) -> None:
    """Test a rate limited poll is retried after Ford's wait time."""
    mock_ford_connect.async_get_telemetry.side_effect = FordConnectRateLimitError(
        "Please wait 30 seconds"
    )
    await async_poll(hass, freezer)
    calls = mock_ford_connect.async_get_telemetry.call_count

    freezer.tick(timedelta(seconds=RATE_LIMIT_RETRY_AFTER))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)

    assert mock_ford_connect.async_get_telemetry.call_count == calls + 1


@pytest.mark.parametrize(
    ("odometer", "state"),
    [
        ({"updateTime": "2026-12-17T08:00:00Z", "value": 0.0}, "779.0"),
        ({"updateTime": "2026-12-17T08:00:00Z", "value": 700.0}, "779.0"),
        (None, "779.0"),
        ({"updateTime": "2026-12-17T08:00:00Z", "value": 801.0}, "801.0"),
    ],
)
async def test_odometer_never_drops(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    telemetry: dict[str, Any],
    init_integration: MockConfigEntry,
    odometer: dict[str, Any] | None,
    state: str,
) -> None:
    """Test a zero, a dip or a missing odometer keeps the highest reading."""
    if odometer is None:
        del telemetry["metrics"]["odometer"]
    else:
        telemetry["metrics"]["odometer"] = odometer

    await async_poll(hass, freezer)

    assert hass.states.get(ODOMETER).state == state


async def test_odometer_zero_at_setup(
    hass: HomeAssistant,
    telemetry: dict[str, Any],
    mock_config_entry: MockConfigEntry,
    mock_ford_connect: MagicMock,
) -> None:
    """Test a zero odometer on the first poll reads as unknown."""
    telemetry["metrics"]["odometer"]["value"] = 0.0
    mock_config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert hass.states.get(ODOMETER).state == "unknown"
