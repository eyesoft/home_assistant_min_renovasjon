import logging

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from homeassistant.util import dt as dt_util

from . import MinRenovasjonConfigEntry
from .const import (
    DOMAIN,
    CONF_FRACTION_IDS,
)
from .coordinator import Fraction, MinRenovasjonCoordinator

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    config_entry: MinRenovasjonConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = config_entry.runtime_data
    fraction_ids = config_entry.options.get(CONF_FRACTION_IDS, [])

    async_add_entities(
        MinRenovasjonSensor(coordinator, fraction_id) for fraction_id in fraction_ids
    )


class MinRenovasjonSensor(CoordinatorEntity[MinRenovasjonCoordinator], SensorEntity):

    def __init__(self, coordinator: MinRenovasjonCoordinator, fraction_id) -> None:
        super().__init__(coordinator)
        self._fraction_id = int(fraction_id)
        self._attr_unique_id = "{0}_{1}".format(DOMAIN, self._fraction_id)

    @property
    def _fraction(self) -> Fraction | None:
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.get(self._fraction_id)

    @property
    def _uses_raw_date(self) -> bool:
        return not self.coordinator.date_format or self.coordinator.date_format == "None"

    @property
    def available(self) -> bool:
        return super().available and self._fraction is not None

    @property
    def name(self):
        """Return the name."""
        fraction = self._fraction
        return fraction.name if fraction is not None else None

    @property
    def device_class(self):
        # A "date" sensor must have a date as state. When the user has chosen
        # a date format the state is a formatted string, so no device class.
        return SensorDeviceClass.DATE if self._uses_raw_date else None

    @property
    def entity_picture(self):
        fraction = self._fraction
        return fraction.icon if fraction is not None else None

    @property
    def native_value(self):
        """Return the date of the next pickup."""
        fraction = self._fraction
        if fraction is None or fraction.first_date is None:
            return None
        if self._uses_raw_date:
            return fraction.first_date.date()
        return self.coordinator.format_date(fraction.first_date)

    @property
    def extra_state_attributes(self):
        fraction = self._fraction
        if fraction is None:
            return {}

        attributes = {
            "fraction_id": self._fraction_id,
            "fraction_name": fraction.name,
            "fraction_icon": fraction.icon,
            "pickup_days": fraction.all_dates,
        }

        if fraction.first_date is not None:
            diff = fraction.first_date.date() - dt_util.now().date()
            attributes["days_to_pickup"] = diff.days
            attributes["formatted_date"] = self.coordinator.format_date(fraction.first_date)
            attributes["raw_date"] = fraction.first_date
            attributes["date_next_pickup"] = fraction.next_date

        return attributes
