"""Test the Ford Connect diagnostics."""

import json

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
    diagnostics = json.dumps(
        await get_diagnostics_for_config_entry(hass, hass_client, init_integration)
    )

    token = init_integration.data["token"]
    for secret in (
        token["access_token"],
        token["refresh_token"],
        token["id_token"],
        MOCK_VIN,
        "52.3731",
        "4.8922",
    ):
        assert secret not in diagnostics
