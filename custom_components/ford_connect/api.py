"""API for Ford Connect bound to Home Assistant OAuth."""

import logging
from typing import cast, override

from aiofordconnect import AbstractAuth
from aiohttp import ClientSession

from homeassistant.const import CONF_ACCESS_TOKEN
from homeassistant.helpers.config_entry_oauth2_flow import OAuth2Session
from homeassistant.util import dt as dt_util

_LOGGER = logging.getLogger(__name__)


class AsyncConfigEntryAuth(AbstractAuth):
    """Provide Ford Connect authentication tied to an OAuth2 config entry."""

    def __init__(self, websession: ClientSession, oauth_session: OAuth2Session) -> None:
        """Initialize the auth."""
        super().__init__(websession)
        self._oauth_session = oauth_session

    @override
    async def async_get_access_token(self) -> str:
        """Return a valid access token."""
        expires_at = self._oauth_session.token["expires_at"]
        await self._oauth_session.async_ensure_token_valid()
        if self._oauth_session.token["expires_at"] != expires_at:
            _LOGGER.debug(
                "Refreshed the access token, valid until %s",
                dt_util.utc_from_timestamp(self._oauth_session.token["expires_at"]),
            )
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
