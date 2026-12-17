"""Diagnostics support for Ford Connect."""

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_TOKEN
from homeassistant.core import HomeAssistant

from .coordinator import FordConnectConfigEntry

TO_REDACT = {CONF_TOKEN, "location", "unique_id", "vin"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: FordConnectConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data
    return {
        "config_entry": async_redact_data(entry.as_dict(), TO_REDACT),
        "consent_expires": coordinator.consent_expires,
        "vehicle": async_redact_data(coordinator.vehicle.to_dict(), TO_REDACT),
        "telemetry": async_redact_data(coordinator.data.telemetry.to_dict(), TO_REDACT),
        "odometer": coordinator.data.odometer,
    }
