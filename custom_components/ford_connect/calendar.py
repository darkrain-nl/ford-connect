"""Support for Ford Connect calendars."""

from datetime import datetime
from typing import override

from aiofordconnect import Departure, Feature, PreconditioningLevel

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import FordConnectConfigEntry, FordConnectDataUpdateCoordinator
from .entity import FordConnectEntity

PARALLEL_UPDATES = 0

PRECONDITIONING_LEVELS = {
    PreconditioningLevel.HIGH,
    PreconditioningLevel.MEDIUM,
    PreconditioningLevel.LOW,
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: FordConnectConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Ford Connect calendars from a config entry."""
    if Feature.DEPARTURE_SCHEDULE in entry.runtime_data.features:
        async_add_entities([FordConnectDepartureCalendar(entry.runtime_data)])


class FordConnectDepartureCalendar(FordConnectEntity, CalendarEntity):
    """Defines the departure times set in the FordPass app."""

    _attr_translation_key = "departures"

    def __init__(self, coordinator: FordConnectDataUpdateCoordinator) -> None:
        """Initialize the calendar."""
        super().__init__(coordinator, "departures")

    @property
    @override
    def event(self) -> CalendarEvent | None:
        """Return the next departure."""
        if (
            schedules := self.coordinator.data.telemetry.metrics.departure_schedules
        ) is None or (departure := schedules.next_departure(dt_util.now())) is None:
            return None
        return _departure_event(departure)

    @override
    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """Return departures from today on, as earlier ones are not real."""
        if (
            schedules := self.coordinator.data.telemetry.metrics.departure_schedules
        ) is None:
            return []
        return [
            _departure_event(departure)
            for departure in schedules.departures(
                max(dt_util.as_local(start_date), dt_util.start_of_local_day()),
                end_date,
            )
        ]


def _departure_event(departure: Departure) -> CalendarEvent:
    """Return a departure as a calendar event without duration."""
    return CalendarEvent(
        start=departure.time,
        end=departure.time,
        summary="Departure",
        description=(
            f"Preconditioning: {departure.preconditioning}"
            if departure.preconditioning in PRECONDITIONING_LEVELS
            else None
        ),
        uid=departure.time.isoformat(),
    )
