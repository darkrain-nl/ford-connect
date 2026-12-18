"""Common fixtures for the Ford Connect tests."""

from collections.abc import Generator
from datetime import datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

from aiofordconnect import Telemetry, Vehicle
from freezegun.api import FrozenDateTimeFactory
import jwt
import pytest
from pytest_homeassistant.common import MockConfigEntry, load_json_object_fixture

from custom_components.ford_connect import PLATFORMS
from custom_components.ford_connect.const import DOMAIN
from homeassistant.components.application_credentials import (
    DOMAIN as APPLICATION_CREDENTIALS_DOMAIN,
    ClientCredential,
    async_import_client_credential,
)
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component

from . import CLIENT_ID, CLIENT_SECRET, MOCK_TITLE, MOCK_VIN, NOW


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Load the integration from custom_components."""


@pytest.fixture(autouse=True)
async def frozen_time(hass: HomeAssistant, freezer: FrozenDateTimeFactory) -> None:
    """Freeze time on a Thursday morning in the vehicle's time zone."""
    freezer.move_to(NOW)
    await hass.config.async_set_time_zone("Europe/Amsterdam")


@pytest.fixture(autouse=True)
async def setup_credentials(hass: HomeAssistant) -> None:
    """Import the client credentials of a Ford application."""
    assert await async_setup_component(hass, APPLICATION_CREDENTIALS_DOMAIN, {})
    await async_import_client_credential(
        hass, DOMAIN, ClientCredential(CLIENT_ID, CLIENT_SECRET)
    )


@pytest.fixture
def platforms() -> list[Platform]:
    """The platforms to set up; every one by default."""
    return PLATFORMS


@pytest.fixture(autouse=True)
def mock_platforms(platforms: list[Platform]) -> Generator[None]:
    """Set up only the platforms under test."""
    with patch("custom_components.ford_connect.PLATFORMS", platforms):
        yield


@pytest.fixture
def mock_setup_entry() -> Generator[AsyncMock]:
    """Override async_setup_entry."""
    with patch(
        "custom_components.ford_connect.async_setup_entry",
        new_callable=AsyncMock,
        return_value=None,
    ) as mock_setup_entry:
        yield mock_setup_entry


@pytest.fixture
def telemetry() -> dict[str, Any]:
    """The telemetry Ford returns, which a test may change between polls."""
    return load_json_object_fixture("telemetry.json", DOMAIN)


@pytest.fixture
def mock_ford_connect(telemetry: dict[str, Any]) -> Generator[MagicMock]:
    """Mock the client, in setup and in the config flow."""
    with (
        patch(
            "custom_components.ford_connect.FordConnect", autospec=True
        ) as mock_ford_connect,
        patch(
            "custom_components.ford_connect.config_flow.FordConnect",
            new=mock_ford_connect,
        ),
    ):
        client = mock_ford_connect.return_value
        client.async_get_vehicle.return_value = Vehicle.from_dict(
            load_json_object_fixture("garage.json", DOMAIN)
        )
        client.async_get_telemetry.side_effect = lambda: Telemetry.from_dict(telemetry)
        client.async_get_garage_json.return_value = load_json_object_fixture(
            "garage.json", DOMAIN
        )
        client.async_get_telemetry_json.return_value = telemetry
        yield client


@pytest.fixture
def auth_time() -> datetime:
    """When the owner gave consent."""
    return NOW - timedelta(days=30)


@pytest.fixture
def vehicle() -> dict[str, Any]:
    """The vehicle as the config flow stores it."""
    return Vehicle.from_dict(load_json_object_fixture("garage.json", DOMAIN)).to_dict()


@pytest.fixture
def mock_config_entry(auth_time: datetime, vehicle: dict[str, Any]) -> MockConfigEntry:
    """Mock a Ford Connect config entry."""
    return MockConfigEntry(
        domain=DOMAIN,
        title=MOCK_TITLE,
        unique_id=MOCK_VIN,
        data={
            "auth_implementation": DOMAIN,
            "token": {
                "access_token": "mock-access-token",
                "refresh_token": "mock-refresh-token",
                "id_token": jwt.encode(
                    {"auth_time": int(auth_time.timestamp())}, "secret"
                ),
                "expires_in": 3600,
                "expires_at": (NOW + timedelta(hours=1)).timestamp(),
            },
            "vehicle": vehicle,
        },
    )


@pytest.fixture
async def init_integration(
    hass: HomeAssistant,
    mock_config_entry: MockConfigEntry,
    mock_ford_connect: MagicMock,
) -> MockConfigEntry:
    """Set up the Ford Connect integration for testing."""
    mock_config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    return mock_config_entry
