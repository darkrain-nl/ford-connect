"""Diagnostics support for Ford Connect."""

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_TOKEN
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .coordinator import FordConnectConfigEntry

TO_REDACT = {CONF_TOKEN, "location", "unique_id", "vin"}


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
            "refresh_token": "refresh_token" in token,
            "id_token": "id_token" in token,
        },
        "coordinator": {
            "last_update_success": coordinator.last_update_success,
            "last_exception": repr(coordinator.last_exception),
        },
        "consent_expires": coordinator.consent_expires,
        "powertrain": coordinator.vehicle.powertrain,
        "features": sorted(coordinator.features),
        "wheels": sorted(coordinator.wheels),
        "telemetry": async_redact_data(coordinator.data.telemetry.to_dict(), TO_REDACT),
        "odometer": coordinator.data.odometer,
    }
