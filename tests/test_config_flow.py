"""Test the Ford Connect config flow."""

from unittest.mock import MagicMock

from aiofordconnect import FordConnectConnectionError
import pytest
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker
from pytest_homeassistant.typing import ClientSessionGenerator
from yarl import URL

from custom_components.ford_connect.const import DOMAIN, OAUTH2_AUTHORIZE, OAUTH2_TOKEN
from homeassistant.components.application_credentials import (
    ClientCredential,
    async_import_client_credential,
)
from homeassistant.config_entries import SOURCE_USER, ConfigFlowResult
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from . import CLIENT_ID, MOCK_TITLE, MOCK_VIN

REDIRECT_URI = "https://example.com/auth/ford_connect/callback"

pytestmark = pytest.mark.usefixtures("mock_setup_entry", "mock_ford_connect")


async def _authorize(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    result: ConfigFlowResult,
    client_id: str = CLIENT_ID,
) -> ConfigFlowResult:
    """Sign in at Ford and return the flow's next result."""
    assert result["type"] is FlowResultType.EXTERNAL_STEP
    authorize_url = URL(result["url"])
    assert str(authorize_url.with_query(None)) == OAUTH2_AUTHORIZE
    assert authorize_url.query["response_type"] == "code"
    assert authorize_url.query["client_id"] == client_id
    assert authorize_url.query["redirect_uri"] == REDIRECT_URI
    assert len(authorize_url.query["state"]) == 16

    client = await hass_client_no_auth()
    response = await client.get(
        URL("/auth/ford_connect/callback").with_query(
            code="abcd", state=authorize_url.query["state"]
        )
    )
    assert response.status == 200
    assert response.headers["content-type"] == "text/html; charset=utf-8"

    aioclient_mock.post(
        OAUTH2_TOKEN,
        json={
            "access_token": "mock-access-token",
            "refresh_token": "mock-refresh-token",
            "id_token": "mock-id-token",
            "token_type": "Bearer",
            "expires_in": 3600,
        },
    )
    return await hass.config_entries.flow.async_configure(result["flow_id"])


@pytest.mark.usefixtures("current_request_with_host")
async def test_full_flow(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """Test the flow creates an entry for the consented vehicle."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )

    result = await _authorize(hass, hass_client_no_auth, aioclient_mock, result)

    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == MOCK_TITLE
    assert result["result"].unique_id == MOCK_VIN
    assert result["data"]["auth_implementation"] == DOMAIN
    assert result["data"]["token"]["refresh_token"] == "mock-refresh-token"
    assert result["data"]["vehicle"] == {
        "vin": MOCK_VIN,
        "make": "Ford",
        "model_name": "Puma",
        "model_year": "2027",
        "engine_type": "BEV",
        "color": "ELECTRIC YELLOW 3C",
        "nick_name": None,
    }
    assert aioclient_mock.mock_calls[-1][2] == {
        "grant_type": "authorization_code",
        "code": "abcd",
        "redirect_uri": REDIRECT_URI,
        "client_id": CLIENT_ID,
        "client_secret": "client-secret",
    }


@pytest.mark.usefixtures("current_request_with_host")
async def test_abandoned_flow(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """Test a flow completes after an earlier one was left at Ford."""
    await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )

    result = await _authorize(hass, hass_client_no_auth, aioclient_mock, result)

    assert result["type"] is FlowResultType.CREATE_ENTRY


@pytest.mark.usefixtures("current_request_with_host")
async def test_nickname_as_title(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    mock_ford_connect: MagicMock,
) -> None:
    """Test a vehicle with a nickname is named after it."""
    mock_ford_connect.async_get_vehicle.return_value.nick_name = "Puma"
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )

    result = await _authorize(hass, hass_client_no_auth, aioclient_mock, result)

    assert result["title"] == "Puma"


@pytest.mark.usefixtures("current_request_with_host")
async def test_already_configured(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test a vehicle can only be added once."""
    mock_config_entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )

    result = await _authorize(hass, hass_client_no_auth, aioclient_mock, result)

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


@pytest.mark.usefixtures("current_request_with_host")
async def test_garage_fails(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    mock_ford_connect: MagicMock,
) -> None:
    """Test the flow aborts when the vehicle cannot be read."""
    mock_ford_connect.async_get_vehicle.side_effect = FordConnectConnectionError
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )

    result = await _authorize(hass, hass_client_no_auth, aioclient_mock, result)

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "cannot_connect"


@pytest.mark.usefixtures("current_request_with_host")
async def test_authorize_rejected(
    hass: HomeAssistant, hass_client_no_auth: ClientSessionGenerator
) -> None:
    """Test the flow aborts when the owner declines at Ford."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    client = await hass_client_no_auth()

    response = await client.get(
        URL("/auth/ford_connect/callback").with_query(
            error="access_denied", state=URL(result["url"]).query["state"]
        )
    )

    assert response.status == 200
    result = await hass.config_entries.flow.async_configure(result["flow_id"])
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "user_rejected_authorize"


@pytest.mark.usefixtures("current_request_with_host")
@pytest.mark.parametrize(
    ("query", "text"),
    [
        ({"code": "abcd", "state": "0123456789abcdef"}, "Invalid state"),
        ({"code": "abcd"}, "Invalid state"),
        (None, "Missing code or error parameter"),
    ],
)
async def test_callback_refused(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    query: dict[str, str] | None,
    text: str,
) -> None:
    """Test the callback refuses an unknown state or one without a code."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    client = await hass_client_no_auth()

    response = await client.get(
        URL("/auth/ford_connect/callback").with_query(
            query or {"state": URL(result["url"]).query["state"]}
        )
    )

    assert response.status == 400
    assert await response.text() == text


@pytest.mark.usefixtures("current_request")
async def test_no_frontend_base(hass: HomeAssistant) -> None:
    """Test the flow needs the frontend's base URL for the redirect."""
    with pytest.raises(RuntimeError, match="No request with a frontend base"):
        await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )


@pytest.mark.usefixtures("current_request_with_host")
@pytest.mark.parametrize(
    ("vin", "reason"),
    [(MOCK_VIN, "reauth_successful"), ("WF0FXXOTHERVIN001", "wrong_vehicle")],
)
async def test_reauth(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    mock_ford_connect: MagicMock,
    mock_config_entry: MockConfigEntry,
    vin: str,
    reason: str,
) -> None:
    """Test reauth only accepts the same vehicle."""
    mock_ford_connect.async_get_vehicle.return_value.vin = vin
    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reauth_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "reauth_confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})

    result = await _authorize(hass, hass_client_no_auth, aioclient_mock, result)

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == reason
    assert mock_config_entry.unique_id == MOCK_VIN


@pytest.mark.usefixtures("current_request_with_host")
@pytest.mark.parametrize(
    ("vin", "reason", "model"),
    [
        (MOCK_VIN, "reconfigure_successful", "Puma Gen-E"),
        ("WF0FXXOTHERVIN001", "wrong_vehicle", "Puma"),
    ],
)
async def test_reconfigure(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    mock_ford_connect: MagicMock,
    mock_config_entry: MockConfigEntry,
    vin: str,
    reason: str,
    model: str,
) -> None:
    """Test reconfigure reads the same vehicle's identity again."""
    mock_ford_connect.async_get_vehicle.return_value.vin = vin
    mock_ford_connect.async_get_vehicle.return_value.model_name = "Puma Gen-E"
    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reconfigure_flow(hass)

    result = await _authorize(hass, hass_client_no_auth, aioclient_mock, result)

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == reason
    assert mock_config_entry.data["vehicle"]["model_name"] == model
    assert mock_config_entry.title == MOCK_TITLE


@pytest.mark.usefixtures("current_request_with_host")
async def test_reconfigure_new_credentials(
    hass: HomeAssistant,
    hass_client_no_auth: ClientSessionGenerator,
    aioclient_mock: AiohttpClientMocker,
    mock_config_entry: MockConfigEntry,
) -> None:
    """Test reconfigure moves the entry to another Ford application."""
    await async_import_client_credential(
        hass, DOMAIN, ClientCredential("new-client-id", "new-secret"), "new_app"
    )
    mock_config_entry.add_to_hass(hass)
    result = await mock_config_entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "pick_implementation"

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"implementation": "new_app"}
    )
    result = await _authorize(
        hass, hass_client_no_auth, aioclient_mock, result, "new-client-id"
    )

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert mock_config_entry.data["auth_implementation"] == "new_app"
