"""Diagnostics support for Ford Connect."""

from typing import Any

from aiofordconnect import FordConnect, FordConnectError

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_TOKEN
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .coordinator import FordConnectConfigEntry

TO_REDACT = {CONF_TOKEN, "location", "unique_id", "vehicleId", "vin"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: FordConnectConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data
    token = entry.data[CONF_TOKEN]
    return {
        "config_entry": async_redact_data(entry.as_dict(), TO_REDACT),
        "token": {
            "token_type": token.get("token_type"),
            "scope": token.get("scope"),
            "expires_at": dt_util.utc_from_timestamp(token["expires_at"]),
            "has_refresh_token": "refresh_token" in token,
            "has_id_token": "id_token" in token,
        },
        "coordinator": {
            "last_update_success": coordinator.last_update_success,
            "last_exception": (
                repr(coordinator.last_exception) if coordinator.last_exception else None
            ),
        },
        "consent_expires": coordinator.consent_expires,
        "powertrain": coordinator.vehicle.powertrain,
        "features": sorted(coordinator.features),
        "wheels": sorted(coordinator.wheels),
        "odometer": coordinator.data.odometer,
        "api": {
            "garage": await _async_get_garage(coordinator.client),
            "telemetry": async_redact_data(coordinator.data.raw_telemetry, TO_REDACT),
        },
    }


async def _async_get_garage(client: FordConnect) -> dict[str, Any]:
    """Return the redacted garage response, or why Ford refused it."""
    try:
        return async_redact_data(await client.async_get_garage_json(), TO_REDACT)
    except FordConnectError as err:
        return {"error": repr(err)}
