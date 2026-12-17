"""The Ford Connect integration."""

from aiofordconnect import FordConnect

from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.config_entry_oauth2_flow import (
    OAuth2Session,
    async_get_config_entry_implementation,
)

from .api import AsyncConfigEntryAuth
from .coordinator import FordConnectConfigEntry, FordConnectDataUpdateCoordinator

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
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
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)


async def async_unload_entry(
    hass: HomeAssistant, entry: FordConnectConfigEntry
) -> None:
    """Unload a config entry."""
    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)
