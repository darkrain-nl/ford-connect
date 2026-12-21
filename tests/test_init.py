"""Test the Ford Connect integration setup."""

from collections.abc import Callable
from datetime import timedelta
from typing import Any
from unittest.mock import MagicMock

from aiofordconnect import (
    FordConnectAuthenticationError,
    FordConnectConnectionError,
    FordConnectError,
    FordConnectRateLimitError,
    FordConnectServerError,
)
from freezegun.api import FrozenDateTimeFactory
import pytest
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.ford_connect.const import DOMAIN
from custom_components.ford_connect.coordinator import RATE_LIMIT_RETRY_AFTER
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import (
    device_registry as dr,
    entity_registry as er,
    issue_registry as ir,
)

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
    mock_ford_connect.async_get_telemetry_json.side_effect = error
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
    mock_ford_connect.async_get_telemetry_json.side_effect = (
        FordConnectAuthenticationError("401")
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
    mock_ford_connect.async_get_telemetry_json.side_effect = FordConnectConnectionError(
        "down"
    )

    await async_poll(hass, freezer)

    assert hass.states.get(ODOMETER).state == STATE_UNAVAILABLE

    mock_ford_connect.async_get_telemetry_json.side_effect = None
    await async_poll(hass, freezer)

    assert hass.states.get(ODOMETER).state == "779.0"


@pytest.mark.parametrize(
    ("error", "logged"),
    [
        (
            FordConnectRateLimitError("Please wait 30 seconds"),
            "Keeping the last data after "
            "FordConnectRateLimitError('Please wait 30 seconds')",
        ),
        (
            FordConnectServerError("500: Internal Server Error"),
            "Keeping the last data after "
            "FordConnectServerError('500: Internal Server Error')",
        ),
    ],
)
async def test_single_transient_error_keeps_data(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
    mock_ford_connect: MagicMock,
    telemetry: dict[str, Any],
    init_integration: MockConfigEntry,
    error: FordConnectError,
    logged: str,
) -> None:
    """Test one failed poll keeps the last data without an error."""
    mock_ford_connect.async_get_telemetry_json.side_effect = error
    await async_poll(hass, freezer)

    assert hass.states.get(ODOMETER).state == "779.0"
    assert logged in caplog.text
    assert not [record for record in caplog.records if record.levelname == "ERROR"]

    mock_ford_connect.async_get_telemetry_json.side_effect = None
    telemetry["metrics"]["odometer"]["value"] = 801.0
    await async_poll(hass, freezer)

    assert hass.states.get(ODOMETER).state == "801.0"


async def test_repeated_rate_limit_retries_sooner(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_ford_connect: MagicMock,
    init_integration: MockConfigEntry,
) -> None:
    """Test a second refused poll in a row fails and retries sooner."""
    mock_ford_connect.async_get_telemetry_json.side_effect = FordConnectRateLimitError(
        "Please wait 30 seconds"
    )
    await async_poll(hass, freezer)
    await async_poll(hass, freezer)

    assert hass.states.get(ODOMETER).state == STATE_UNAVAILABLE
    calls = mock_ford_connect.async_get_telemetry_json.call_count

    freezer.tick(timedelta(seconds=RATE_LIMIT_RETRY_AFTER))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)

    assert mock_ford_connect.async_get_telemetry_json.call_count == calls + 1


async def test_transient_errors_in_a_row_fail(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    mock_ford_connect: MagicMock,
    init_integration: MockConfigEntry,
) -> None:
    """Test a server error right after a rate limit makes it unavailable."""
    mock_ford_connect.async_get_telemetry_json.side_effect = FordConnectRateLimitError(
        "Please wait 30 seconds"
    )
    await async_poll(hass, freezer)
    mock_ford_connect.async_get_telemetry_json.side_effect = FordConnectServerError(
        "500: Internal Server Error"
    )
    await async_poll(hass, freezer)

    assert hass.states.get(ODOMETER).state == STATE_UNAVAILABLE


@pytest.mark.parametrize(
    ("odometer", "state", "logged"),
    [
        (
            {"updateTime": "2026-12-17T08:00:00Z", "value": 0.0},
            "779.0",
            ["Ignoring odometer reading 0.0, keeping 779.0"],
        ),
        (
            {"updateTime": "2026-12-17T08:00:00Z", "value": 700.0},
            "779.0",
            ["Ignoring odometer reading 700.0, keeping 779.0"],
        ),
        (None, "779.0", []),
        ({"updateTime": "2026-12-17T08:00:00Z", "value": 779.0}, "779.0", []),
        ({"updateTime": "2026-12-17T08:00:00Z", "value": 801.0}, "801.0", []),
    ],
)
async def test_odometer_never_drops(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
    telemetry: dict[str, Any],
    init_integration: MockConfigEntry,
    odometer: dict[str, Any] | None,
    state: str,
    logged: list[str],
) -> None:
    """Test a zero, a dip or a missing odometer keeps the highest reading."""
    if odometer is None:
        del telemetry["metrics"]["odometer"]
    else:
        telemetry["metrics"]["odometer"] = odometer

    await async_poll(hass, freezer)

    assert hass.states.get(ODOMETER).state == state
    assert [
        record.getMessage()
        for record in caplog.records
        if record.getMessage().startswith("Ignoring odometer")
    ] == logged


def _switch_off_slot_three(telemetry: dict[str, Any]) -> None:
    """Switch off the third departure slot."""
    telemetry["metrics"]["configurations"]["xevDepartureSchedulesSetting"]["value"][
        "departureLocations"
    ][0]["departureSchedules"][2]["scheduleStatus"] = "OFF"


def _drop_configurations(telemetry: dict[str, Any]) -> None:
    """Remove the departure schedules from the telemetry."""
    telemetry["metrics"]["configurations"] = {}


def _touch_update_time(telemetry: dict[str, Any]) -> None:
    """Resend the same departure schedules with a new update time."""
    telemetry["metrics"]["configurations"]["xevDepartureSchedulesSetting"][
        "updateTime"
    ] = "2026-12-17T08:00:00Z"


@pytest.mark.parametrize(
    ("change", "logged"),
    [
        (_switch_off_slot_three, 1),
        (_drop_configurations, 1),
        (_touch_update_time, 0),
    ],
)
async def test_departure_schedules_logged_on_change(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    caplog: pytest.LogCaptureFixture,
    telemetry: dict[str, Any],
    init_integration: MockConfigEntry,
    change: Callable[[dict[str, Any]], None],
    logged: int,
) -> None:
    """Test the departure schedules are logged only when they change."""
    change(telemetry)

    await async_poll(hass, freezer)

    assert (
        len(
            [
                record
                for record in caplog.records
                if record.getMessage().startswith("Departure schedules changed: ")
            ]
        )
        == logged
    )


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


async def test_setup_logs_decisions(
    hass: HomeAssistant,
    caplog: pytest.LogCaptureFixture,
    mock_config_entry: MockConfigEntry,
    mock_ford_connect: MagicMock,
) -> None:
    """Test setup logs the consent expiry and what the vehicle supports."""
    mock_config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert "Consent expires 2027-11-17 08:00:00+00:00" in caplog.text
    assert (
        "Powertrain electric, features cabin_temperature, "
        "charge_station_communication, charge_station_power_type, charging, "
        "departure_preconditioning, departure_schedule, door_lock, doors, "
        "ev_battery, ev_battery_actual_state_of_charge, "
        "ev_battery_energy_remaining, ev_battery_maximum_range, "
        "ev_battery_power, ev_battery_temperature, gear_lever, hood, ignition, "
        "low_voltage_battery, odometer, outside_temperature, position, "
        "tire_pressure, trip_distance, trip_range_regenerated, "
        "vehicle_conditioning, windows, "
        "wheels FRONT_LEFT, FRONT_RIGHT, REAR_LEFT, REAR_RIGHT"
    ) in caplog.text
    assert "Reading the vehicle from the garage" not in caplog.text


SHARED_ENTITIES = [
    "binary_sensor.ford_puma_doors",
    "binary_sensor.ford_puma_hood",
    "binary_sensor.ford_puma_lock",
    "binary_sensor.ford_puma_tire_pressure",
    "binary_sensor.ford_puma_windows",
    "device_tracker.ford_puma",
    "sensor.ford_puma_12_v_battery",
    "sensor.ford_puma_12_v_battery_voltage",
    "sensor.ford_puma_gear_lever",
    "sensor.ford_puma_ignition",
    "sensor.ford_puma_last_update",
    "sensor.ford_puma_odometer",
    "sensor.ford_puma_outside_temperature",
    "sensor.ford_puma_tire_pressure_front_left",
    "sensor.ford_puma_tire_pressure_front_right",
    "sensor.ford_puma_tire_pressure_rear_left",
    "sensor.ford_puma_tire_pressure_rear_right",
]


def _entity_ids(
    entity_registry: er.EntityRegistry, entry: MockConfigEntry
) -> list[str]:
    """Return the entry's entity IDs, sorted."""
    return sorted(
        entity.entity_id
        for entity in er.async_entries_for_config_entry(entity_registry, entry.entry_id)
    )


async def test_supported_entities(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    issue_registry: ir.IssueRegistry,
    init_integration: MockConfigEntry,
) -> None:
    """Test an electric vehicle gets every entity and no repair issue."""
    assert len(_entity_ids(entity_registry, init_integration)) == 36
    assert not issue_registry.issues


async def test_unknown_engine_type(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    issue_registry: ir.IssueRegistry,
    mock_ford_connect: MagicMock,
    mock_config_entry: MockConfigEntry,
    vehicle: dict[str, Any],
) -> None:
    """Test an unknown engine type gets the shared entities and an issue."""
    vehicle["engine_type"] = "PHEV"
    mock_config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert _entity_ids(entity_registry, mock_config_entry) == SHARED_ENTITIES
    issue = issue_registry.async_get_issue(
        DOMAIN, f"unsupported_engine_type_{mock_config_entry.entry_id}"
    )
    assert issue is not None
    assert issue.translation_placeholders == {
        "name": MOCK_TITLE,
        "engine_type": "PHEV",
        "issues_url": "https://github.com/darkrain-nl/ford-connect/issues",
    }


async def test_unreported_metrics(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    mock_ford_connect: MagicMock,
    mock_config_entry: MockConfigEntry,
    telemetry: dict[str, Any],
) -> None:
    """Test metrics missing at setup leave their entities out."""
    del telemetry["metrics"]["ambientTemp"]
    del telemetry["metrics"]["hoodStatus"]
    del telemetry["metrics"]["ignitionStatus"]
    del telemetry["metrics"]["odometer"]
    del telemetry["metrics"]["position"]
    del telemetry["metrics"]["tirePressure"][3]
    mock_config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    entity_ids = _entity_ids(entity_registry, mock_config_entry)
    assert len(entity_ids) == 30
    assert "sensor.ford_puma_cabin_temperature" not in entity_ids
    assert "binary_sensor.ford_puma_hood" not in entity_ids
    assert "sensor.ford_puma_ignition" not in entity_ids
    assert ODOMETER not in entity_ids
    assert "device_tracker.ford_puma" not in entity_ids
    assert "sensor.ford_puma_tire_pressure_rear_left" in entity_ids
    assert "sensor.ford_puma_tire_pressure_rear_right" not in entity_ids


async def test_vehicle_read_once_for_older_entry(
    hass: HomeAssistant,
    caplog: pytest.LogCaptureFixture,
    mock_ford_connect: MagicMock,
    mock_config_entry: MockConfigEntry,
    vehicle: dict[str, Any],
) -> None:
    """Test an entry without the vehicle reads the garage once and keeps it."""
    mock_config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        mock_config_entry,
        data={
            "auth_implementation": mock_config_entry.data["auth_implementation"],
            "token": mock_config_entry.data["token"],
            "make": "Ford",
            "model": "Puma",
        },
    )

    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    await hass.config_entries.async_reload(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.LOADED
    assert mock_ford_connect.async_get_vehicle.call_count == 1
    assert mock_config_entry.data["vehicle"] == vehicle
    assert "make" not in mock_config_entry.data
    assert "model" not in mock_config_entry.data
    assert caplog.text.count("Reading the vehicle from the garage") == 1


async def test_vehicle_read_rate_limited(
    hass: HomeAssistant,
    mock_ford_connect: MagicMock,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test a refused garage read for an older entry retries setup."""
    mock_config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        mock_config_entry,
        data={
            "auth_implementation": mock_config_entry.data["auth_implementation"],
            "token": mock_config_entry.data["token"],
        },
    )
    mock_ford_connect.async_get_vehicle.side_effect = FordConnectRateLimitError(
        "slow down"
    )

    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY
    assert "vehicle" not in mock_config_entry.data


async def test_unreadable_telemetry(
    hass: HomeAssistant,
    telemetry: dict[str, Any],
    mock_config_entry: MockConfigEntry,
    mock_ford_connect: MagicMock,
) -> None:
    """Test telemetry the library cannot read retries setup."""
    del telemetry["updateTime"]
    mock_config_entry.add_to_hass(hass)

    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY
