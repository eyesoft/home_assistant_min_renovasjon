"""DataUpdateCoordinator for Min Renovasjon."""
from __future__ import annotations

import asyncio
import logging
import urllib.parse
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, NamedTuple

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import ApiClient, ApiException
from .const import (
    DOMAIN,
    CONF_STREET_NAME,
    CONF_STREET_CODE,
    CONF_HOUSE_NO,
    CONF_COUNTY_ID,
    CONF_DATE_FORMAT,
    DEFAULT_DATE_FORMAT,
)

if TYPE_CHECKING:
    from . import MinRenovasjonConfigEntry

_LOGGER = logging.getLogger(__name__)

# How often the coordinator ticks. Entities are refreshed on every tick (so that
# "days_to_pickup" follows the clock), but the API is only called when needed.
UPDATE_INTERVAL = timedelta(hours=1)
# Maximum age of the data before it is fetched again from the API.
MAX_DATA_AGE = timedelta(hours=12)

DATE_TIME_FORMAT = "%Y-%m-%dT%H:%M:%S"


class Fraction(NamedTuple):
    """A waste fraction with its pickup dates."""

    fraction_id: int
    name: str
    icon: str | None
    first_date: datetime | None
    next_date: datetime | None
    all_dates: list[str]


class MinRenovasjonCoordinator(DataUpdateCoordinator[dict[int, Fraction]]):
    """Fetches the pickup calendar once and shares it with all entities."""

    config_entry: MinRenovasjonConfigEntry

    def __init__(self, hass: HomeAssistant, config_entry: MinRenovasjonConfigEntry) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            config_entry=config_entry,
            update_interval=UPDATE_INTERVAL,
        )
        data = config_entry.data
        self._street_name = self._url_encode(data.get(CONF_STREET_NAME, ""))
        self._street_code = data.get(CONF_STREET_CODE, "")
        self._house_no = data.get(CONF_HOUSE_NO, "")
        self._municipality_code = data.get(CONF_COUNTY_ID, "")
        self.date_format: str = config_entry.options.get(CONF_DATE_FORMAT, DEFAULT_DATE_FORMAT)
        self._last_fetch: datetime | None = None

    def format_date(self, date: datetime):
        """Format a date according to the configured date format."""
        if not self.date_format or self.date_format == "None":
            return date
        return date.strftime(self.date_format)

    async def _async_update_data(self) -> dict[int, Fraction]:
        now = dt_util.now()

        if self.data is not None and not self._needs_refresh(self.data, now):
            return self.data

        try:
            client = ApiClient(async_get_clientsession(self.hass))
            calendar, fractions = await asyncio.gather(
                client.async_get_tommekalender(
                    self._municipality_code,
                    self._street_name,
                    self._street_code,
                    self._house_no,
                ),
                client.async_get_fraksjoner(self._municipality_code),
            )
            data = self._parse_calendar(calendar, fractions)
        except (ApiException, KeyError, TypeError, ValueError) as err:
            # Keep serving the last known data as long as it is still valid
            if self.data is not None and not self._is_expired(self.data, now):
                _LOGGER.warning("Could not refresh the calendar, using cached data: %s", err)
                return self.data
            raise UpdateFailed(f"Could not fetch the calendar: {err}") from err

        self._last_fetch = now
        return data

    def _needs_refresh(self, data: dict[int, Fraction], now: datetime) -> bool:
        if self._last_fetch is None or now - self._last_fetch >= MAX_DATA_AGE:
            return True
        return self._is_expired(data, now)

    @staticmethod
    def _is_expired(data: dict[int, Fraction], now: datetime) -> bool:
        """True if any cached pickup date has passed."""
        today = now.date()
        for fraction in data.values():
            for pickup in (fraction.first_date, fraction.next_date):
                if pickup is not None and pickup.date() < today:
                    return True
        return False

    @staticmethod
    def _parse_calendar(calendar: list, fractions: list) -> dict[int, Fraction]:
        """Combine "tommekalender" and "fraksjoner" into one lookup."""
        fractions_by_id = {int(fraction["Id"]): fraction for fraction in fractions}
        result: dict[int, Fraction] = {}

        for entry in calendar:
            fraction_id = int(entry["FraksjonId"])
            fraction = fractions_by_id.get(fraction_id)
            if fraction is None:
                continue

            icon = fraction.get("NorkartStandardFraksjonIkon")
            if icon is None and fraction.get("Ikon"):
                icon = fraction["Ikon"].replace("http:", "https:")

            # A fraction may have no pickup dates in the period
            pickup_dates = sorted(entry.get("Tommedatoer") or [])
            parsed = [datetime.strptime(value, DATE_TIME_FORMAT) for value in pickup_dates]

            result[fraction_id] = Fraction(
                fraction_id=fraction_id,
                name=fraction["Navn"],
                icon=icon,
                first_date=parsed[0] if len(parsed) > 0 else None,
                next_date=parsed[1] if len(parsed) > 1 else None,
                all_dates=pickup_dates,
            )

        return result

    @staticmethod
    def _url_encode(string: str) -> str:
        """Encode once, even if the value is already encoded."""
        return urllib.parse.quote(urllib.parse.unquote(string))
