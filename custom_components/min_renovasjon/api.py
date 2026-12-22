import aiohttp
import asyncio
import json
import logging
import socket
import urllib.parse

from datetime import timedelta
from homeassistant.util import dt as dt_util
from yarl import URL
from .const import (
    CONST_KOMMUNE_NUMMER,
    CONST_APP_KEY,
    CONST_APP_KEY_VALUE,
    CALENDAR_DAYS_AHEAD,
    APP_CUSTOMERS_URL,
    ADDRESS_LOOKUP_URL,
    KOMTEK_PROXY_URLS,
    KOMTEK_API_URL,
    KOMTEK_CALENDAR_API_VERSION,
)

_LOGGER = logging.getLogger(__name__)

REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=30)


class ApiClient:

    def __init__(self, session: aiohttp.ClientSession) -> None:
        self._session = session

    async def async_get_tommekalender(self,
                                      kommune_nummer: str,
                                      gatenavn: str,
                                      gatekode: str,
                                      husnummer: str
                                      ) -> list:
        """Return the pickup dates, as a list of {"FraksjonId", "Tommedatoer"}."""
        today = dt_util.now().date()
        query = {
            "gatenavn": gatenavn,
            "gatekode": gatekode,
            "husnr": husnummer,
            "fraDato": today.strftime("%Y-%m-%d"),
            "dato": (today + timedelta(days=CALENDAR_DAYS_AHEAD)).strftime("%Y-%m-%d"),
            "api-version": KOMTEK_CALENDAR_API_VERSION,
        }

        data = await self._komtek_get_json("tommekalender/", "calendar", kommune_nummer, query)

        # Version 1 returns the list directly. Version 2 wraps it in an object.
        if isinstance(data, dict):
            if data.get("UkjentAdresse"):
                _LOGGER.warning("Min Renovasjon does not recognize the configured address")
            data = data.get("Tommedatoer")

        return data or []

    async def async_get_fraksjoner(self, kommune_nummer: str) -> list:
        return await self._komtek_get_json("fraksjoner", "fractions", kommune_nummer)

    async def async_municipality_is_app_customer(self, kommune_nummer) -> bool:
        params = {"Appid": "MobilOS-NorkartRenovasjon"}

        customers = await self._client_session_get_json(APP_CUSTOMERS_URL, "app customers", params=params)

        return any(
            customer["Number"] == kommune_nummer for customer in customers
        )

    async def async_address_lookup(self, search_string):
        params = {
            "sok": search_string,
            # Only get the relevant address fields
            "filtrer": "adresser.kommunenummer,"
                       "adresser.adressenavn,"
                       "adresser.adressekode,"
                       "adresser.nummer,"
                       "adresser.kommunenavn,"
                       "adresser.postnummer,"
                       "adresser.poststed",
        }

        return await self._client_session_get_json(ADDRESS_LOOKUP_URL, "address lookup", params=params)

    # Calls the Komtek API through Norkart's proxy. The target URL is passed as
    # one properly encoded "server" parameter, so values like street names
    # can't break the query. Falls back to the next proxy if one fails.
    async def _komtek_get_json(self,
                               path: str,
                               what: str,
                               kommune_nummer: str,
                               query: dict | None = None):
        headers = {CONST_KOMMUNE_NUMMER: kommune_nummer, CONST_APP_KEY: CONST_APP_KEY_VALUE}

        target = f"{KOMTEK_API_URL}/{path}"
        if query:
            target += "?" + urllib.parse.urlencode(query, quote_via=urllib.parse.quote)
        server = urllib.parse.quote(target, safe="")

        last_error = None
        for proxy_url in KOMTEK_PROXY_URLS:
            try:
                return await self._client_session_get_json(
                    URL(f"{proxy_url}?server={server}", encoded=True), what, headers
                )
            except ApiException as exception:
                _LOGGER.debug("Fetching %s failed using %s: %s", what, proxy_url, exception)
                last_error = exception

        raise last_error

    # Sends request to "url" and returns the response parsed as JSON.
    # Raises ApiException on any failure. "what" is used in messages instead
    # of the URL, which contains the user's address.
    async def _client_session_get_json(self,
                                       url: str | URL,
                                       what: str,
                                       headers: dict | None = None,
                                       params: dict | None = None
                                       ):
        try:
            _LOGGER.debug("Fetching %s from server", what)

            async with self._session.get(url,
                                         params=params,
                                         headers=headers,
                                         timeout=REQUEST_TIMEOUT) as resp:
                if resp.status >= 400:
                    raise ApiException(f"Unexpected response for {what}: HTTP {resp.status}")

                data = await resp.read()

            # "utf-8-sig" also accepts a byte order mark
            return json.loads(data.decode("utf-8-sig"))

        except ApiException:
            raise

        except asyncio.TimeoutError as exception:
            raise ApiException(f"Request timeout ({what})") from exception

        except (aiohttp.ClientError, socket.gaierror) as exception:
            raise ApiException(f"Request error ({what}): {exception}") from exception

        except (UnicodeDecodeError, ValueError) as exception:
            raise ApiException(f"Parse error ({what}): {exception}") from exception


class ApiException(Exception):
    """Exception"""
