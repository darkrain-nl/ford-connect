"""Data update coordinator for Ford Connect vehicles."""

from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta
import logging
from typing import TYPE_CHECKING, Any, override

from aiofordconnect import (
    FordConnect,
    FordConnectAuthenticationError,
    FordConnectError,
    FordConnectRateLimitError,
    Metric,
    Telemetry,
    Vehicle,
)
import jwt
from propcache.api import cached_property

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

SCAN_INTERVAL = timedelta(seconds=60)
RATE_LIMIT_RETRY_AFTER = 30
CONSENT_LIFETIME = timedelta(days=365)
CONSENT_WARNING = timedelta(days=14)

type FordConnectConfigEntry = ConfigEntry[FordConnectDataUpdateCoordinator]


class FordConnectDataUpdateCoordinator(DataUpdateCoordinator[Telemetry]):
    """Class to manage fetching Ford Connect data."""

    config_entry: FordConnectConfigEntry
    vehicle: Vehicle

    def __init__(
        self, hass: HomeAssistant, entry: FordConnectConfigEntry, client: FordConnect
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=entry.title,
            update_interval=SCAN_INTERVAL,
        )
        self.client = client
        self._odometer: Metric[float] | None = None
        self.consent_expires = consent_expires(entry.data["token"])
        if TYPE_CHECKING:
            assert entry.unique_id is not None
        self.vin = entry.unique_id

    @cached_property
    def device_info(self) -> DeviceInfo:
        """Return device information."""
        return DeviceInfo(
            identifiers={(DOMAIN, self.vin)},
            manufacturer=self.vehicle.make,
            model=self.vehicle.model_name,
            name=self.config_entry.title,
            serial_number=self.vin,
        )

    @override
    async def _async_setup(self) -> None:
        """Read the vehicle's identity once, to spare the rate limit."""
        self.vehicle = await self._async_call(self.client.async_get_vehicle)

    @override
    async def _async_update_data(self) -> Telemetry:
        telemetry = await self._async_call(self.client.async_get_telemetry)
        odometer = telemetry.metrics.odometer
        if (
            odometer is None
            or odometer.value <= 0
            or (self._odometer is not None and odometer.value < self._odometer.value)
        ):
            telemetry.metrics.odometer = self._odometer
        else:
            self._odometer = odometer
        self._async_check_consent()
        return telemetry

    async def _async_call[T](self, request: Callable[[], Awaitable[T]]) -> T:
        """Make a request, mapping library errors to coordinator ones."""
        try:
            return await request()
        except FordConnectAuthenticationError as err:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="authentication_failed"
            ) from err
        except FordConnectRateLimitError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="rate_limited",
                retry_after=RATE_LIMIT_RETRY_AFTER,
            ) from err
        except FordConnectError as err:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": str(err)},
            ) from err

    def _async_check_consent(self) -> None:
        """Raise a repair issue shortly before the owner's consent runs out."""
        issue_id = f"consent_expiring_{self.config_entry.entry_id}"
        if (
            self.consent_expires is None
            or dt_util.utcnow() < self.consent_expires - CONSENT_WARNING
        ):
            ir.async_delete_issue(self.hass, DOMAIN, issue_id)
            return
        ir.async_create_issue(
            self.hass,
            DOMAIN,
            issue_id,
            data={"entry_id": self.config_entry.entry_id},
            is_fixable=True,
            severity=ir.IssueSeverity.WARNING,
            translation_key="consent_expiring",
            translation_placeholders={
                "name": self.config_entry.title,
                "date": dt_util.as_local(self.consent_expires).date().isoformat(),
            },
        )


def consent_expires(token: dict[str, Any]) -> datetime | None:
    """Return when the consent in the token's id_token runs out."""
    if (id_token := token.get("id_token")) is None:
        return None
    try:
        auth_time = jwt.decode(id_token, options={"verify_signature": False}).get(
            "auth_time"
        )
    except jwt.InvalidTokenError as err:
        _LOGGER.warning("Cannot read the consent time from the id_token: %s", err)
        return None
    if auth_time is None:
        return None
    return dt_util.utc_from_timestamp(auth_time) + CONSENT_LIFETIME
