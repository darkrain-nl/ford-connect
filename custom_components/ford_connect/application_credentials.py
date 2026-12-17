"""Application credentials platform for Ford Connect."""

import secrets
from typing import Any, override

from aiohttp import web

from homeassistant.components.application_credentials import (
    AuthImplementation,
    AuthorizationServer,
    ClientCredential,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import http, oauth2
from homeassistant.helpers.config_entry_oauth2_flow import HEADER_FRONTEND_BASE
from homeassistant.util.hass_dict import HassKey

from .const import DOMAIN, OAUTH2_AUTHORIZE, OAUTH2_CALLBACK_PATH, OAUTH2_TOKEN

PENDING_AUTHORIZATIONS: HassKey[dict[str, dict[str, str]]] = HassKey(
    f"{DOMAIN}_pending_authorizations"
)


async def async_get_auth_implementation(
    hass: HomeAssistant, auth_domain: str, credential: ClientCredential
) -> FordConnectImplementation:
    """Return the Ford Connect auth implementation."""
    return FordConnectImplementation(
        hass,
        auth_domain,
        credential,
        AuthorizationServer(authorize_url=OAUTH2_AUTHORIZE, token_url=OAUTH2_TOKEN),
    )


async def async_get_description_placeholders(hass: HomeAssistant) -> dict[str, str]:
    """Return description placeholders for the credentials dialog."""
    return {
        "more_info_url": "https://developer.ford.com/apis/fordconnect-query",
        "callback_path": OAUTH2_CALLBACK_PATH,
    }


@callback
def async_register_callback_view(hass: HomeAssistant) -> dict[str, dict[str, str]]:
    """Register the callback view once; return the pending authorizations."""
    if (pending := hass.data.get(PENDING_AUTHORIZATIONS)) is None:
        hass.http.register_view(FordConnectCallbackView())
        pending = hass.data[PENDING_AUTHORIZATIONS] = {}
    return pending


class FordConnectImplementation(AuthImplementation):
    """Ford OAuth2 implementation that fits Ford's 16 character state."""

    @property
    @override
    def redirect_uri(self) -> str:
        """Return the redirect uri of the callback view."""
        if (request := http.current_request.get()) is None or (
            base := request.headers.get(HEADER_FRONTEND_BASE)
        ) is None:
            raise RuntimeError("No request with a frontend base in context")
        return f"{base}{OAUTH2_CALLBACK_PATH}"

    @override
    async def async_generate_authorize_url(self, flow_id: str) -> str:
        """Generate a url for the user to authorize."""
        redirect_uri = self.redirect_uri
        state = secrets.token_hex(8)
        async_register_callback_view(self.hass)[state] = {
            "flow_id": flow_id,
            "redirect_uri": redirect_uri,
        }
        return oauth2.build_authorize_url(
            self.authorize_url,
            client_id=self.client_id,
            redirect_uri=redirect_uri,
            state=state,
        )


class FordConnectCallbackView(http.HomeAssistantView):
    """Receive Ford's authorization code and resume the flow."""

    requires_auth = False
    url = OAUTH2_CALLBACK_PATH
    name = f"auth:{DOMAIN}:callback"

    async def get(self, request: web.Request) -> web.Response:
        """Receive authorization code."""
        hass = request.app[http.KEY_HASS]
        if (
            state := hass.data[PENDING_AUTHORIZATIONS].pop(
                request.query.get("state", ""), None
            )
        ) is None:
            return web.Response(text="Invalid state", status=400)
        user_input: dict[str, Any] = {"state": state}
        if "code" in request.query:
            user_input["code"] = request.query["code"]
        elif "error" in request.query:
            user_input["error"] = request.query["error"]
        else:
            return web.Response(text="Missing code or error parameter", status=400)
        await hass.config_entries.flow.async_configure(
            flow_id=state["flow_id"], user_input=user_input
        )
        return web.Response(
            headers={"content-type": "text/html"},
            text="<script>window.close()</script>",
        )
