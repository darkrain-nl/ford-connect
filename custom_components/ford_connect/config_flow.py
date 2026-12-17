"""Config flow for Ford Connect."""

from collections.abc import Mapping
import logging
from typing import Any, override

from aiofordconnect import FordConnect, FordConnectError

from homeassistant.config_entries import (
    SOURCE_REAUTH,
    SOURCE_RECONFIGURE,
    ConfigFlowResult,
)
from homeassistant.const import CONF_ACCESS_TOKEN, CONF_MODEL, CONF_TOKEN
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.config_entry_oauth2_flow import AbstractOAuth2FlowHandler

from .api import AsyncConfigFlowAuth
from .const import CONF_MAKE, DOMAIN

_LOGGER = logging.getLogger(__name__)


class OAuth2FlowHandler(AbstractOAuth2FlowHandler, domain=DOMAIN):
    """Config flow to handle Ford Connect OAuth2 authentication."""

    DOMAIN = DOMAIN

    @property
    @override
    def logger(self) -> logging.Logger:
        """Return logger."""
        return _LOGGER

    @override
    async def async_oauth_create_entry(self, data: dict[str, Any]) -> ConfigFlowResult:
        """Create an entry for the vehicle the owner consented to."""
        try:
            vehicle = await FordConnect(
                AsyncConfigFlowAuth(
                    async_get_clientsession(self.hass),
                    data[CONF_TOKEN][CONF_ACCESS_TOKEN],
                )
            ).async_get_vehicle()
        except FordConnectError:
            _LOGGER.exception("Cannot read the vehicle from the garage")
            return self.async_abort(reason="cannot_connect")
        entry_data = {**data, CONF_MAKE: vehicle.make, CONF_MODEL: vehicle.model_name}
        await self.async_set_unique_id(vehicle.vin)
        if self.source == SOURCE_REAUTH:
            self._abort_if_unique_id_mismatch(reason="wrong_vehicle")
            return self.async_update_reload_and_abort(
                self._get_reauth_entry(), data=entry_data
            )
        if self.source == SOURCE_RECONFIGURE:
            self._abort_if_unique_id_mismatch(reason="wrong_vehicle")
            return self.async_update_reload_and_abort(
                self._get_reconfigure_entry(), data=entry_data
            )
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=vehicle.nick_name or f"{vehicle.make} {vehicle.model_name}",
            data=entry_data,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Sign in again, possibly with other application credentials."""
        return await self.async_step_user()

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Perform reauth when Ford rejects the token or consent runs out."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm reauth dialog."""
        if user_input is None:
            return self.async_show_form(step_id="reauth_confirm")
        return await self.async_step_user()
