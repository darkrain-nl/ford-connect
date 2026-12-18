"""Test the Ford Connect diagnostics."""

import json
import re
from unittest.mock import MagicMock

from aiofordconnect import FordConnectRateLimitError
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.components.diagnostics import get_diagnostics_for_config_entry
from pytest_homeassistant.typing import ClientSessionGenerator
from syrupy.assertion import SnapshotAssertion
from syrupy.filters import props

from homeassistant.core import HomeAssistant

from . import MOCK_VIN


async def test_diagnostics(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    snapshot: SnapshotAssertion,
    init_integration: MockConfigEntry,
) -> None:
    """Test the diagnostics leave out the VIN, tokens and location."""
    assert await get_diagnostics_for_config_entry(
        hass, hass_client, init_integration
    ) == snapshot(exclude=props("created_at", "entry_id", "modified_at"))


async def test_diagnostics_leak_nothing(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    init_integration: MockConfigEntry,
) -> None:
    """Test no token, VIN or coordinate appears anywhere in diagnostics."""
    token = init_integration.data["token"]

    assert (
        re.search(
            "|".join(
                re.escape(secret)
                for secret in (
                    token["access_token"],
                    token["refresh_token"],
                    token["id_token"],
                    MOCK_VIN,
                    "52.3731",
                    "4.8922",
                    "00000000-0000-4000-8000-000000000001",
                )
            ),
            json.dumps(
                await get_diagnostics_for_config_entry(
                    hass, hass_client, init_integration
                )
            ),
        )
        is None
    )


async def test_diagnostics_api_error(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    mock_ford_connect: MagicMock,
    init_integration: MockConfigEntry,
) -> None:
    """Test a refused raw request shows its error instead of failing."""
    mock_ford_connect.async_get_garage_json.side_effect = FordConnectRateLimitError(
        "slow down"
    )

    assert (
        await get_diagnostics_for_config_entry(hass, hass_client, init_integration)
    )["api"]["garage"] == {"error": "FordConnectRateLimitError('slow down')"}


async def test_diagnostics_reuse_polled_telemetry(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    mock_ford_connect: MagicMock,
    init_integration: MockConfigEntry,
) -> None:
    """Test diagnostics show the last poll instead of asking Ford again."""
    mock_ford_connect.async_get_telemetry_json.reset_mock()

    await get_diagnostics_for_config_entry(hass, hass_client, init_integration)

    mock_ford_connect.async_get_telemetry_json.assert_not_called()
