import aiohttp
import re
import logging
import voluptuous as vol
import homeassistant.helpers.config_validation as cv

from typing import Dict, List, Tuple
from homeassistant import config_entries, exceptions
from homeassistant.core import HomeAssistant
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from dateutil.relativedelta import relativedelta
from .api import ApiClient, ApiException
from .coordinator import url_encode

from .const import (
    DOMAIN,
    CONF_STREET_NAME,
    CONF_STREET_CODE,
    CONF_HOUSE_NO,
    CONF_COUNTY_ID,
    CONF_DATE_FORMAT,
    DEFAULT_DATE_FORMAT,
    CONF_FRACTION_IDS
)

_LOGGER = logging.getLogger(__name__)


async def _async_get_available_fractions(hass: HomeAssistant,
                                         municipality_code: str,
                                         street_name: str,
                                         street_code: str,
                                         house_no: str) -> Dict[str, str]:
    """Return {fraction id: name} for the fractions that exist at the address."""
    client = ApiClient(async_get_clientsession(hass))
    fraction_list = await client.async_get_fraksjoner(municipality_code)
    calendar = await client.async_get_tommekalender(municipality_code,
                                                    url_encode(street_name),
                                                    street_code,
                                                    house_no)
    calendar_ids = {item["FraksjonId"] for item in calendar or []}

    return {
        str(fraction["Id"]): fraction["Navn"]
        for fraction in fraction_list
        if not calendar or fraction["Id"] in calendar_ids
    }


class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 2

    _address_data: dict | None = None
    _title: str = ""

    async def async_step_fractions(self, user_input=None):
        """Let the user choose which fractions to create sensors for."""
        if user_input is not None:
            return self.async_create_entry(
                title=self._title,
                data=self._address_data,
                options={
                    CONF_FRACTION_IDS: user_input[CONF_FRACTION_IDS],
                    # An empty field means "show the raw date"
                    CONF_DATE_FORMAT: user_input.get(CONF_DATE_FORMAT) or "None",
                },
            )

        try:
            fractions = await _async_get_available_fractions(
                self.hass,
                self._address_data[CONF_COUNTY_ID],
                self._address_data[CONF_STREET_NAME],
                self._address_data[CONF_STREET_CODE],
                self._address_data[CONF_HOUSE_NO],
            )
        except ApiException as err:
            _LOGGER.error("Could not fetch fractions: %s", err)
            return self.async_abort(reason="cannot_connect")

        if not fractions:
            return self.async_abort(reason="no_fractions")

        return self.async_show_form(
            step_id="fractions",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_FRACTION_IDS, default=list(fractions)): cv.multi_select(fractions),
                    vol.Optional(
                        CONF_DATE_FORMAT, description={"suggested_value": DEFAULT_DATE_FORMAT}
                    ): cv.string,
                }
            ),
        )

    async def async_step_user(self, user_input=None):
        """Handle the initial step."""
        errors = {}
        address = None

        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")

        if user_input is not None:
            try:
                address = user_input["address"]
                error, address_info, title = await self._get_address_info(address)

                if error is not None:
                    errors["base"] = error

                if address_info is not None:
                    self._address_data = address_info
                    self._title = title

            except ApiException as err:
                _LOGGER.error("Could not connect to the API: %s", err)
                errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected exception")
                errors["base"] = "unknown"

            if not errors and self._address_data is not None:
                return await self.async_step_fractions()

        # errors substitution in language file
        return self.async_show_form(
            step_id="user",

            data_schema=vol.Schema({
                vol.Required("address", default=address): str
            }),
            errors=errors
        )

    async def _get_address_info(self, address_search_string):
        error, address_info = await self._async_address_lookup(address_search_string)

        if error is not None:
            return error, None, None

        if address_info is not None:
            (
                self.street,
                self.street_code,
                self.number,
                self.municipality,
                self.municipality_code,
                self.postal_code,
                self.postal,
            ) = address_info

        if await self.municipality_is_app_customer:
            text = "self.fractions = self._get_fractions()"
        else:
            return "municipality_not_customer", None, None

        address = {
            "street_name": self.street,
            "street_code": str(self.street_code),
            "house_no": str(self.number),
            "county_id": str(self.municipality_code)
        }

        title = f"{self.street} {self.number}, {self.postal_code} {self.postal}"

        return None, address, title

    async def _async_address_lookup(self, s: str) -> Tuple:
        """
        Makes an API call to geonorge.no, the official resource for open geo data in Norway.
        This function is used to get deterministic address properties that is needed for
        further API calls with regards to Min Renovasjon, mainly municipality, municipality code,
        street name and street code.
        :param s: Search string for which address to search
        :return: Tuple of address fields
        """
        error = None
        data = None

        regex = r"(.*ve)(i|g)(.*)"
        subst = "\\1*\\3"
        search_string = re.sub(regex, subst, s, 0, re.MULTILINE)

        session = async_get_clientsession(self.hass)
        client = ApiClient(session)
        data = await client.async_address_lookup(search_string)

        if data is None:
            return "no_address_found", None

        if not data["adresser"]:
            return "no_address_found", None

        if len(data["adresser"]) > 1:
            return "multiple_addresses_found", None

        return None, (
            data["adresser"][0]["adressenavn"],
            data["adresser"][0]["adressekode"],
            data["adresser"][0]["nummer"],
            data["adresser"][0]["kommunenavn"],
            data["adresser"][0]["kommunenummer"],
            data["adresser"][0]["postnummer"],
            data["adresser"][0]["poststed"],
        )

    @property
    async def municipality_is_app_customer(self) -> bool:
        """
        Make an API call to get all customers of the NorkartRenovasjon service which
        supports the Min Renovasjon app. Then check if this municipality is actually
        a customer or not.
        :return: Boolean indicating if this municipality is a customer or not.
        """
        session = async_get_clientsession(self.hass)
        client = ApiClient(session)
        return await client.async_municipality_is_app_customer(self.municipality_code)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        """Get options flow."""
        return MinRenovasjonFlowHandler()


class MinRenovasjonFlowHandler(config_entries.OptionsFlow):
    """Options flow handler."""

    async def async_step_init(self, user_input=None):
        """Manage the options."""

        if user_input is not None:
            if "date_format" not in user_input:
                user_input["date_format"] = "None"

            return self.async_create_entry(title=DOMAIN, data=user_input)

        options = self.config_entry.options
        fraction_ids = options.get(CONF_FRACTION_IDS, [])
        date_format = options.get(CONF_DATE_FORMAT, DEFAULT_DATE_FORMAT)

        municipality_code = self.config_entry.data.get(CONF_COUNTY_ID, "")
        street_name = self.config_entry.data.get(CONF_STREET_NAME, "")
        street_code = self.config_entry.data.get(CONF_STREET_CODE, "")
        house_no = self.config_entry.data.get(CONF_HOUSE_NO, "")

        try:
            fractions = await _async_get_available_fractions(
                self.hass, municipality_code, street_name, street_code, house_no
            )
        except ApiException as err:
            _LOGGER.error("Could not fetch fractions: %s", err)
            return self.async_abort(reason="cannot_connect")

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_FRACTION_IDS, default=fraction_ids): cv.multi_select(fractions),
                    vol.Optional(CONF_DATE_FORMAT, description={"suggested_value": date_format}): cv.string
                }
            )
        )
