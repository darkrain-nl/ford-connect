"""API for Ford Connect bound to Home Assistant OAuth."""

from typing import cast, override

from aiofordconnect import AbstractAuth
from aiohttp import ClientSession

from homeassistant.const import CONF_ACCESS_TOKEN
from homeassistant.helpers.config_entry_oauth2_flow import OAuth2Session


class AsyncConfigEntryAuth(AbstractAuth):
    """Provide Ford Connect authentication tied to an OAuth2 config entry."""

    def __init__(self, websession: ClientSession, oauth_session: OAuth2Session) -> None:
        """Initialize the auth."""
        super().__init__(websession)
        self._oauth_session = oauth_session

    @override
    async def async_get_access_token(self) -> str:
        """Return a valid access token."""
        await self._oauth_session.async_ensure_token_valid()
        return cast(str, self._oauth_session.token[CONF_ACCESS_TOKEN])


class AsyncConfigFlowAuth(AbstractAuth):
    """Provide Ford Connect authentication with the token a flow obtained."""

    def __init__(self, websession: ClientSession, token: str) -> None:
        """Initialize the auth."""
        super().__init__(websession)
        self._token = token

    @override
    async def async_get_access_token(self) -> str:
        """Return the access token."""
        return self._token
