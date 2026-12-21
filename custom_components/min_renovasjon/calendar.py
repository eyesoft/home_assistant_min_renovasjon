import logging
from datetime import datetime, timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from . import MinRenovasjonConfigEntry
from .coordinator import DATE_TIME_FORMAT, MinRenovasjonCoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: MinRenovasjonConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities(
        [MinRenovasjonCalendarEntity("Min Renovasjon Calendar", config_entry, config_entry.runtime_data)]
    )


class MinRenovasjonCalendarEntity(CoordinatorEntity[MinRenovasjonCoordinator], CalendarEntity):
    """Representation of a MinRenovasjon Calendar Entity."""

    def __init__(self, calendar_name, config_entry, coordinator: MinRenovasjonCoordinator) -> None:
        """Initialize the calendar entity."""
        super().__init__(coordinator)
        self._attr_name = calendar_name
        self._attr_unique_id = f"{config_entry.entry_id}"

    def _all_events(self) -> list[CalendarEvent]:
        """Build all pickup events (all-day events), sorted by date."""
        events = []

        for fraction in (self.coordinator.data or {}).values():
            for pickup_date in fraction.all_dates:
                if not pickup_date:
                    continue
                start = datetime.strptime(pickup_date, DATE_TIME_FORMAT).date()
                events.append(CalendarEvent(
                    summary=fraction.name,
                    start=start,
                    # The end of an all-day event is exclusive
                    end=start + timedelta(days=1),
                ))

        events.sort(key=lambda event: (event.start, event.summary))
        return events

    @property
    def event(self) -> CalendarEvent | None:
        """Return the next upcoming (or ongoing) event."""
        today = dt_util.now().date()
        for event in self._all_events():
            if event.end > today:
                return event
        return None

    async def async_get_events(self, hass: HomeAssistant, start_date: datetime, end_date: datetime) -> list[CalendarEvent]:
        """Return calendar events within a datetime range."""
        events = []

        for event in self._all_events():
            event_start = dt_util.start_of_local_day(event.start)
            event_end = dt_util.start_of_local_day(event.end)
            if event_start < end_date and event_end > start_date:
                events.append(event)

        return events
