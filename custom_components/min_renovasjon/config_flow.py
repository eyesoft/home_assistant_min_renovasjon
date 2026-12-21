import re
import logging
import voluptuous as vol
import homeassistant.helpers.config_validation as cv

from typing import Dict
from homeassistant import config_entries
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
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
    CONF_FRACTION_IDS,
    address_unique_id,
)

_LOGGER = logging.getLogger(__name__)

CONF_ADDRESS = "address"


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


def _address_label(address_info: tuple) -> str:
    street, _, number, _, _, postal_code, postal = address_info
    return f"{street} {number}, {postal_code} {postal}"


class ConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    VERSION = 2
    MINOR_VERSION = 2

    def __init__(self) -> None:
        self._candidates: dict[str, tuple] = {}
        self._address_data: dict | None = None
        self._title: str = ""

    # --- Address search -------------------------------------------------

    async def async_step_user(self, user_input=None):
        """Handle the initial step."""
        return await self._async_step_address("user", user_input)

    async def async_step_reconfigure(self, user_input=None):
        """Let the user change the address of an existing entry."""
        return await self._async_step_address("reconfigure", user_input)

    async def _async_step_address(self, step_id: str, user_input):
        errors = {}
        search = None

        if user_input is not None:
            search = user_input[CONF_ADDRESS]
            try:
                error, candidates = await self._async_address_lookup(search)
            except ApiException as err:
                _LOGGER.error("Could not connect to the API: %s", err)
                error, candidates = "cannot_connect", None
            except Exception:
                _LOGGER.exception("Unexpected exception")
                error, candidates = "unknown", None

            if error is not None:
                errors["base"] = error
            elif len(candidates) == 1:
                return await self._async_address_selected(step_id, candidates[0])
            else:
                self._candidates = {str(index): item for index, item in enumerate(candidates)}
                return await self.async_step_select_address()

        return self._show_address_form(step_id, errors, search)

    def _show_address_form(self, step_id: str, errors: dict, search: str | None = None):
        return self.async_show_form(
            step_id=step_id,
            data_schema=vol.Schema({
                vol.Required(CONF_ADDRESS, description={"suggested_value": search}): str
            }),
            errors=errors,
        )

    async def async_step_select_address(self, user_input=None):
        """More than one address matched: let the user pick one."""
        step_id = "reconfigure" if self.source == config_entries.SOURCE_RECONFIGURE else "user"

        if user_input is not None:
            return await self._async_address_selected(step_id, self._candidates[user_input[CONF_ADDRESS]])

        return self.async_show_form(
            step_id="select_address",
            data_schema=vol.Schema({
                vol.Required(CONF_ADDRESS): vol.In(
                    {key: _address_label(item) for key, item in self._candidates.items()}
                )
            }),
        )

    async def _async_address_selected(self, step_id: str, address_info: tuple):
        """An address has been chosen: validate it and continue."""
        street, street_code, number, _, municipality_code, _, _ = address_info

        try:
            is_customer = await self._async_municipality_is_customer(str(municipality_code))
        except ApiException as err:
            _LOGGER.error("Could not connect to the API: %s", err)
            return self.async_abort(reason="cannot_connect")

        if not is_customer:
            return self._show_address_form(step_id, {"base": "municipality_not_customer"})

        data = {
            CONF_STREET_NAME: street,
            CONF_STREET_CODE: str(street_code),
            CONF_HOUSE_NO: str(number),
            CONF_COUNTY_ID: str(municipality_code),
        }
        title = _address_label(address_info)
        unique_id = address_unique_id(data[CONF_COUNTY_ID], data[CONF_STREET_CODE], data[CONF_HOUSE_NO])

        if self.source == config_entries.SOURCE_RECONFIGURE:
            entry = self._get_reconfigure_entry()
            for other in self._async_current_entries():
                if other.entry_id != entry.entry_id and other.unique_id == unique_id:
                    return self.async_abort(reason="already_configured")
            return self.async_update_reload_and_abort(
                entry, unique_id=unique_id, title=title, data=data
            )

        await self.async_set_unique_id(unique_id)
        self._abort_if_unique_id_configured()

        self._address_data = data
        self._title = title
        return await self.async_step_fractions()

    async def _async_address_lookup(self, s: str) -> tuple:
        """
        Makes an API call to geonorge.no, the official resource for open geo data in Norway.
        This function is used to get deterministic address properties that is needed for
        further API calls with regards to Min Renovasjon, mainly municipality, municipality code,
        street name and street code.
        :param s: Search string for which address to search
        :return: (error, list of address tuples)
        """
        regex = r"(.*ve)(i|g)(.*)"
        subst = "\\1*\\3"
        search_string = re.sub(regex, subst, s, 0, re.MULTILINE)

        client = ApiClient(async_get_clientsession(self.hass))
        data = await client.async_address_lookup(search_string)

        if not data or not data.get("adresser"):
            return "no_address_found", None

        # The search ignores letters (1A, 1B), so identical hits are merged
        candidates = list(dict.fromkeys(
            (
                item["adressenavn"],
                item["adressekode"],
                item["nummer"],
                item["kommunenavn"],
                item["kommunenummer"],
                item["postnummer"],
                item["poststed"],
            )
            for item in data["adresser"]
        ))

        return None, candidates

    async def _async_municipality_is_customer(self, municipality_code: str) -> bool:
        """
        Make an API call to get all customers of the NorkartRenovasjon service which
        supports the Min Renovasjon app. Then check if this municipality is actually
        a customer or not.
        :return: Boolean indicating if this municipality is a customer or not.
        """
        client = ApiClient(async_get_clientsession(self.hass))
        return await client.async_municipality_is_app_customer(municipality_code)

    # --- Fractions ------------------------------------------------------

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
            if CONF_DATE_FORMAT not in user_input:
                user_input[CONF_DATE_FORMAT] = "None"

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
