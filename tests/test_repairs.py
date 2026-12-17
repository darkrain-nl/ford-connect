"""Test the Ford Connect consent repair."""

from datetime import timedelta
from unittest.mock import MagicMock

from freezegun.api import FrozenDateTimeFactory
import jwt
import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.components.repairs import (
    process_repair_fix_flow,
    start_repair_fix_flow,
)
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.ford_connect.const import DOMAIN
from homeassistant.components.repairs import DOMAIN as REPAIRS_DOMAIN
from homeassistant.config_entries import SOURCE_REAUTH
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.setup import async_setup_component

from . import NOW, async_poll

EXPIRING = NOW - timedelta(days=355)


def _issue_id(entry: MockConfigEntry) -> str:
    """Return the consent issue of an entry."""
    return f"consent_expiring_{entry.entry_id}"


@pytest.mark.parametrize("auth_time", [EXPIRING])
async def test_consent_expiring(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    issue_registry: ir.IssueRegistry,
    init_integration: MockConfigEntry,
) -> None:
    """Test consent close to its end raises an issue that starts reauth."""
    issue = issue_registry.async_get_issue(DOMAIN, _issue_id(init_integration))
    assert issue is not None
    assert issue.translation_placeholders == {
        "name": "Ford Puma",
        "date": "2026-12-27",
    }
    assert await async_setup_component(hass, REPAIRS_DOMAIN, {})
    client = await hass_client()

    flow = await start_repair_fix_flow(client, DOMAIN, _issue_id(init_integration))
    assert flow["step_id"] == "confirm"
    result = await process_repair_fix_flow(client, flow["flow_id"])

    assert result["type"] == "create_entry"
    assert [
        flow["context"]["source"]
        for flow in hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    ] == [SOURCE_REAUTH]


@pytest.mark.parametrize("auth_time", [EXPIRING])
async def test_consent_repair_without_entry(
    hass: HomeAssistant,
    hass_client: ClientSessionGenerator,
    init_integration: MockConfigEntry,
) -> None:
    """Test the repair of a removed entry closes without reauth."""
    assert await async_setup_component(hass, REPAIRS_DOMAIN, {})
    client = await hass_client()
    flow = await start_repair_fix_flow(client, DOMAIN, _issue_id(init_integration))
    await hass.config_entries.async_remove(init_integration.entry_id)

    result = await process_repair_fix_flow(client, flow["flow_id"])

    assert result["type"] == "create_entry"
    assert not hass.config_entries.flow.async_progress_by_handler(DOMAIN)


async def test_consent_issue_after_a_year(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    issue_registry: ir.IssueRegistry,
    init_integration: MockConfigEntry,
) -> None:
    """Test the issue appears once consent comes within two weeks of its end."""
    assert not issue_registry.async_get_issue(DOMAIN, _issue_id(init_integration))

    freezer.move_to(NOW + timedelta(days=322))
    await async_poll(hass, freezer)

    assert issue_registry.async_get_issue(DOMAIN, _issue_id(init_integration))


@pytest.mark.parametrize("auth_time", [EXPIRING])
async def test_consent_renewed(
    hass: HomeAssistant,
    issue_registry: ir.IssueRegistry,
    init_integration: MockConfigEntry,
) -> None:
    """Test renewed consent removes the issue after the reload."""
    hass.config_entries.async_update_entry(
        init_integration,
        data={
            **init_integration.data,
            "token": {
                **init_integration.data["token"],
                "id_token": jwt.encode({"auth_time": int(NOW.timestamp())}, "secret"),
            },
        },
    )

    await hass.config_entries.async_reload(init_integration.entry_id)
    await hass.async_block_till_done()

    assert not issue_registry.async_get_issue(DOMAIN, _issue_id(init_integration))


@pytest.mark.parametrize(
    "id_token",
    [None, "not-a-jwt", jwt.encode({"sub": "owner"}, "secret")],
)
async def test_consent_unknown(
    hass: HomeAssistant,
    freezer: FrozenDateTimeFactory,
    issue_registry: ir.IssueRegistry,
    mock_config_entry: MockConfigEntry,
    mock_ford_connect: MagicMock,
    id_token: str | None,
) -> None:
    """Test a token without a readable consent time raises no issue."""
    token = {**mock_config_entry.data["token"], "id_token": id_token}
    if id_token is None:
        del token["id_token"]
    mock_config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        mock_config_entry, data={**mock_config_entry.data, "token": token}
    )
    await hass.config_entries.async_setup(mock_config_entry.entry_id)
    await hass.async_block_till_done()

    freezer.move_to(NOW + timedelta(days=400))
    await async_poll(hass, freezer)

    assert mock_config_entry.runtime_data.consent_expires is None
    assert not issue_registry.async_get_issue(DOMAIN, _issue_id(mock_config_entry))
