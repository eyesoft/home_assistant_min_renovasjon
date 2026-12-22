"""Tests for the config, reconfigure and options flows."""
from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.min_renovasjon.api import ApiException
from custom_components.min_renovasjon.const import (
    CONF_COUNTY_ID,
    CONF_DATE_FORMAT,
    CONF_FRACTION_IDS,
    CONF_HOUSE_NO,
    CONF_STREET_CODE,
    CONF_STREET_NAME,
    DOMAIN,
    address_unique_id,
)

from .conftest import ADDRESS

ROW_KEYS = ["adressenavn", "adressekode", "nummer", "kommunenavn", "kommunenummer", "postnummer", "poststed"]


def _row(street="Kongens gate", code=6400, number=1, municipality="1508", postal="6003"):
    return dict(zip(ROW_KEYS, [street, code, number, "Ålesund", municipality, postal, "ÅLESUND"]))


async def _start(hass: HomeAssistant, address="Kongens gate 1, 6003"):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "user"
    return await hass.config_entries.flow.async_configure(result["flow_id"], {"address": address})


async def test_full_flow(hass: HomeAssistant, mock_api) -> None:
    result = await _start(hass)
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "fractions"
    # Only the fractions that exist at the address are offered
    assert list(result["data_schema"].schema[CONF_FRACTION_IDS].options) == ["1", "2"]

    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_FRACTION_IDS: ["1"], CONF_DATE_FORMAT: "%d.%m.%Y"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Kongens gate 1, 6003 ÅLESUND"
    assert result["data"] == ADDRESS
    assert result["options"] == {CONF_FRACTION_IDS: ["1"], CONF_DATE_FORMAT: "%d.%m.%Y"}
    assert result["result"].unique_id == address_unique_id("1508", "6400", "1")


async def test_empty_date_format_means_raw_date(hass: HomeAssistant, mock_api) -> None:
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_FRACTION_IDS: ["1"]})
    assert result["options"][CONF_DATE_FORMAT] == "None"


async def test_search_without_hits(hass: HomeAssistant, mock_api) -> None:
    mock_api["lookup"].return_value = {"adresser": []}
    result = await _start(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "no_address_found"}


async def test_cannot_connect(hass: HomeAssistant, mock_api) -> None:
    mock_api["lookup"].side_effect = ApiException("down")
    result = await _start(hass)
    assert result["errors"] == {"base": "cannot_connect"}


async def test_municipality_is_not_a_customer(hass: HomeAssistant, mock_api) -> None:
    mock_api["customer"].return_value = False
    result = await _start(hass)
    assert result["step_id"] == "user"
    assert result["errors"] == {"base": "municipality_not_customer"}


async def test_multiple_addresses_can_be_selected(hass: HomeAssistant, mock_api) -> None:
    mock_api["lookup"].return_value = {
        "adresser": [_row(number=1), _row(number=1), _row(number=3)]  # duplicates are merged
    }
    result = await _start(hass, "Kongens gate")
    assert result["step_id"] == "select_address"
    choices = result["data_schema"].schema["address"].container
    assert list(choices.values()) == ["Kongens gate 1, 6003 ÅLESUND", "Kongens gate 3, 6003 ÅLESUND"]

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"address": "1"})
    assert result["step_id"] == "fractions"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_FRACTION_IDS: ["1"]})
    assert result["data"][CONF_HOUSE_NO] == "3"


async def test_same_address_cannot_be_added_twice(hass: HomeAssistant, mock_api, config_entry) -> None:
    config_entry.add_to_hass(hass)
    result = await _start(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_another_address_can_be_added(hass: HomeAssistant, mock_api, config_entry) -> None:
    config_entry.add_to_hass(hass)
    mock_api["lookup"].return_value = {"adresser": [_row(number=5)]}
    result = await _start(hass)
    assert result["step_id"] == "fractions"


async def test_no_fractions_at_address(hass: HomeAssistant, mock_api) -> None:
    mock_api["fractions"].return_value = []
    result = await _start(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "no_fractions"


async def test_reconfigure_changes_the_address(hass: HomeAssistant, mock_api, config_entry) -> None:
    config_entry.add_to_hass(hass)
    mock_api["lookup"].return_value = {"adresser": [_row(street="Storgata", code=1234, number=7)]}

    result = await config_entry.start_reconfigure_flow(hass)
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "reconfigure"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"address": "Storgata 7"})
    await hass.async_block_till_done()

    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reconfigure_successful"
    assert config_entry.data[CONF_STREET_NAME] == "Storgata"
    assert config_entry.data[CONF_STREET_CODE] == "1234"
    assert config_entry.data[CONF_HOUSE_NO] == "7"
    assert config_entry.data[CONF_COUNTY_ID] == "1508"
    assert config_entry.unique_id == address_unique_id("1508", "1234", "7")
    # Chosen fractions are kept
    assert config_entry.options[CONF_FRACTION_IDS] == ["1", "2"]


async def test_reconfigure_to_an_address_that_exists_is_rejected(hass: HomeAssistant, mock_api, config_entry) -> None:
    from pytest_homeassistant_custom_component.common import MockConfigEntry

    config_entry.add_to_hass(hass)
    MockConfigEntry(
        domain=DOMAIN, data={**ADDRESS, CONF_HOUSE_NO: "9"}, unique_id=address_unique_id("1508", "6400", "9"),
        version=2, minor_version=2,
    ).add_to_hass(hass)
    mock_api["lookup"].return_value = {"adresser": [_row(number=9)]}

    result = await config_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"address": "Kongens gate 9"})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_options_flow(hass: HomeAssistant, mock_api, config_entry) -> None:
    config_entry.add_to_hass(hass)
    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "init"

    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_FRACTION_IDS: ["2"], CONF_DATE_FORMAT: "%d.%m"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert config_entry.options == {CONF_FRACTION_IDS: ["2"], CONF_DATE_FORMAT: "%d.%m"}


async def test_options_flow_aborts_when_api_is_down(hass: HomeAssistant, mock_api, config_entry) -> None:
    config_entry.add_to_hass(hass)
    mock_api["fractions"].side_effect = ApiException("down")
    result = await hass.config_entries.options.async_init(config_entry.entry_id)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "cannot_connect"
