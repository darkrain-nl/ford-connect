"""Test the Ford Connect authentication."""

from aiohttp import ClientSession
import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.ford_connect.api import AsyncConfigEntryAuth, AsyncConfigFlowAuth
from custom_components.ford_connect.application_credentials import (
    async_get_description_placeholders,
)
from custom_components.ford_connect.const import OAUTH2_TOKEN
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.config_entry_oauth2_flow import (
    OAuth2Session,
    async_get_config_entry_implementation,
)

from . import NOW


@pytest.mark.parametrize(
    ("expires_at", "access_token", "refreshed"),
    [
        (NOW.timestamp() + 3600, "mock-access-token", False),
        (NOW.timestamp() - 60, "refreshed-access-token", True),
    ],
)
async def test_config_entry_auth(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    caplog: pytest.LogCaptureFixture,
    mock_config_entry: MockConfigEntry,
    expires_at: float,
    access_token: str,
    refreshed: bool,
) -> None:
    """Test the entry's token is refreshed before it is handed out."""
    mock_config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        mock_config_entry,
        data={
            **mock_config_entry.data,
            "token": {**mock_config_entry.data["token"], "expires_at": expires_at},
        },
    )
    aioclient_mock.post(
        OAUTH2_TOKEN,
        json={"access_token": "refreshed-access-token", "expires_in": 3600},
    )
    auth = AsyncConfigEntryAuth(
        async_get_clientsession(hass),
        OAuth2Session(
            hass,
            mock_config_entry,
            await async_get_config_entry_implementation(hass, mock_config_entry),
        ),
    )

    assert await auth.async_get_access_token() == access_token
    assert (
        "Refreshed the access token, valid until 2026-12-17 09:00:00+00:00"
        in caplog.text
    ) is refreshed


async def test_config_flow_auth() -> None:
    """Test the flow hands out the token it obtained."""
    async with ClientSession() as websession:
        assert (
            await AsyncConfigFlowAuth(websession, "token").async_get_access_token()
            == "token"
        )


async def test_description_placeholders(hass: HomeAssistant) -> None:
    """Test the credentials dialog names the callback path."""
    assert (await async_get_description_placeholders(hass))["callback_path"] == (
        "/auth/ford_connect/callback"
    )
