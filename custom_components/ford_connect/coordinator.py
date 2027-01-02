"""Data update coordinator for Ford Connect vehicles."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
import logging
from typing import TYPE_CHECKING, Any, override

from aiofordconnect import (
    DepartureSchedules,
    Feature,
    FordConnect,
    FordConnectAuthenticationError,
    FordConnectError,
    FordConnectRateLimitError,
    FordConnectServerError,
    Telemetry,
    Vehicle,
    VehicleWheel,
    consent_expires,
    parse_telemetry,
    supported_features,
    supported_wheels,
)
from propcache.api import cached_property

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_TOKEN
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .const import CONF_VEHICLE, DOMAIN

_LOGGER = logging.getLogger(__name__)

SCAN_INTERVAL = timedelta(seconds=60)
RATE_LIMIT_RETRY_AFTER = 30
CONSENT_LIFETIME = timedelta(days=365)
CONSENT_WARNING = timedelta(days=14)
DEPARTURE_HOLD = timedelta(minutes=10)
LEGACY_KEYS = {"make", "model"}
TRANSIENT_ERRORS = (FordConnectRateLimitError, FordConnectServerError)

type FordConnectConfigEntry = ConfigEntry[FordConnectDataUpdateCoordinator]


@dataclass(frozen=True)
class FordConnectData:
    """Class to hold the vehicle's telemetry and guarded values."""

    telemetry: Telemetry
    odometer: float | None
    departure_schedules: DepartureSchedules | None
    raw_telemetry: dict[str, Any]


class FordConnectDataUpdateCoordinator(DataUpdateCoordinator[FordConnectData]):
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
        self.features: set[Feature] = set()
        self.wheels: set[VehicleWheel] = set()
        self._odometer: float | None = None
        self._departure_schedules: DepartureSchedules | None = None
        self._departures_dropped_at: datetime | None = None
        self._last_poll_failed = False
        self.consent_expires = _consent_expires(entry.data[CONF_TOKEN])
        _LOGGER.debug("Consent expires %s", self.consent_expires)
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
        """Load the vehicle, reading the garage once for older entries."""
        if CONF_VEHICLE in self.config_entry.data:
            self.vehicle = Vehicle(**self.config_entry.data[CONF_VEHICLE])
            return
        _LOGGER.debug("Reading the vehicle from the garage for an older entry")
        self.vehicle = await self._async_call(self.client.async_get_vehicle)
        self.hass.config_entries.async_update_entry(
            self.config_entry,
            data={
                **{
                    key: value
                    for key, value in self.config_entry.data.items()
                    if key not in LEGACY_KEYS
                },
                CONF_VEHICLE: self.vehicle.to_dict(),
            },
        )

    @override
    async def async_config_entry_first_refresh(self) -> None:
        """Refresh once, then fix what the vehicle supports."""
        await super().async_config_entry_first_refresh()
        self.features = supported_features(self.vehicle, self.data.telemetry)
        self.wheels = supported_wheels(self.data.telemetry)
        _LOGGER.debug(
            "Powertrain %s, features %s, wheels %s",
            self.vehicle.powertrain,
            ", ".join(sorted(self.features)),
            ", ".join(sorted(self.wheels)),
        )

    @override
    async def _async_update_data(self) -> FordConnectData:
        """Fetch telemetry, raising a repair if consent runs out soon."""
        self._async_check_consent()
        return await self._async_call(self._async_read_telemetry)

    async def _async_read_telemetry(self) -> FordConnectData:
        """Read telemetry, keeping the last data on one transient error."""
        try:
            raw_telemetry = await self.client.async_get_telemetry_json()
        except TRANSIENT_ERRORS as err:
            if self.data is None or self._last_poll_failed:
                raise
            self._last_poll_failed = True
            _LOGGER.debug("Keeping the last data after %r", err)
            return self.data
        self._last_poll_failed = False
        telemetry = parse_telemetry(raw_telemetry)
        if (
            schedules := telemetry.metrics.departure_schedules
        ) != self._departure_schedules:
            _LOGGER.debug("Departure schedules changed: %r", schedules)
            self._departure_schedules = schedules
        if (reading := telemetry.metrics.odometer) is not None:
            self._odometer = self._highest_odometer(reading.value)
        return FordConnectData(
            telemetry,
            self._odometer,
            self._settled_departure_schedules(schedules),
            raw_telemetry,
        )

    def _settled_departure_schedules(
        self, schedules: DepartureSchedules | None
    ) -> DepartureSchedules | None:
        """Hold back lost departures, as Ford briefly drops some."""
        if self.data is None or _weekly_departures(schedules) >= _weekly_departures(
            self.data.departure_schedules
        ):
            self._departures_dropped_at = None
            return schedules
        if self._departures_dropped_at is None:
            self._departures_dropped_at = dt_util.utcnow()
            _LOGGER.debug("Fewer departures, keeping the last for %s", DEPARTURE_HOLD)
        elif dt_util.utcnow() - self._departures_dropped_at >= DEPARTURE_HOLD:
            self._departures_dropped_at = None
            _LOGGER.debug("Still fewer departures after %s", DEPARTURE_HOLD)
            return schedules
        return self.data.departure_schedules

    def _highest_odometer(self, value: float) -> float | None:
        """Return the highest reading, as Ford sometimes reports less."""
        if value > (self._odometer or 0):
            return value
        if value != self._odometer:
            _LOGGER.debug(
                "Ignoring odometer reading %s, keeping %s", value, self._odometer
            )
        return self._odometer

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


def _weekly_departures(schedules: DepartureSchedules | None) -> int:
    """Return how many departures a week has, to notice lost ones."""
    if schedules is None:
        return 0
    now = dt_util.now()
    return len(schedules.departures(now, now + timedelta(days=7)))


def _consent_expires(token: dict[str, Any]) -> datetime | None:
    """Return when the owner's consent runs out, None if unknown."""
    if (id_token := token.get("id_token")) is None:
        return None
    try:
        return consent_expires(id_token)
    except FordConnectError as err:
        _LOGGER.warning("Cannot read the consent time from the id_token: %s", err)
        return None
