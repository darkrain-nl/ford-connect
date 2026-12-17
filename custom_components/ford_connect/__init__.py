"""The Ford Connect integration."""

from aiofordconnect import FordConnect, Powertrain, supported_features

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.config_entry_oauth2_flow import (
    OAuth2Session,
    async_get_config_entry_implementation,
)

from .api import AsyncConfigEntryAuth
from .const import DOMAIN, ISSUES_URL
from .coordinator import FordConnectConfigEntry, FordConnectDataUpdateCoordinator

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.CALENDAR,
    Platform.DEVICE_TRACKER,
    Platform.SENSOR,
]


async def async_setup_entry(hass: HomeAssistant, entry: FordConnectConfigEntry) -> None:
    """Set up Ford Connect from a config entry."""
    coordinator = FordConnectDataUpdateCoordinator(
        hass,
        entry,
        FordConnect(
            AsyncConfigEntryAuth(
                async_get_clientsession(hass),
                OAuth2Session(
                    hass,
                    entry,
                    await async_get_config_entry_implementation(hass, entry),
                ),
            )
        ),
    )
    await coordinator.async_config_entry_first_refresh()
    coordinator.features = supported_features(
        coordinator.vehicle, coordinator.data.telemetry
    )
    _async_check_powertrain(hass, entry, coordinator)
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)


async def async_unload_entry(
    hass: HomeAssistant, entry: FordConnectConfigEntry
) -> None:
    """Unload a config entry."""
    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)


def _async_check_powertrain(
    hass: HomeAssistant,
    entry: FordConnectConfigEntry,
    coordinator: FordConnectDataUpdateCoordinator,
) -> None:
    """Ask the owner to report an engine type the library does not know."""
    issue_id = f"unsupported_engine_type_{entry.entry_id}"
    if coordinator.vehicle.powertrain is not Powertrain.UNKNOWN:
        ir.async_delete_issue(hass, DOMAIN, issue_id)
        return
    ir.async_create_issue(
        hass,
        DOMAIN,
        issue_id,
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="unsupported_engine_type",
        translation_placeholders={
            "name": entry.title,
            "engine_type": coordinator.vehicle.engine_type,
            "issues_url": ISSUES_URL,
        },
    )
