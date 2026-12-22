"""Shared fixtures."""
from unittest.mock import AsyncMock, patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.min_renovasjon.api import ApiClient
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

# Far in the future so the cached data never counts as expired
FRACTIONS = [
    {"Id": 1, "Navn": "Restavfall", "NorkartStandardFraksjonIkon": "https://x/rest.png", "Ikon": None},
    {"Id": 2, "Navn": "Papir", "NorkartStandardFraksjonIkon": None, "Ikon": "http://x/papir.png"},
    {"Id": 3, "Navn": "Glass", "NorkartStandardFraksjonIkon": None, "Ikon": None},
]
CALENDAR = [
    {"FraksjonId": 1, "Tommedatoer": ["2099-01-20T00:00:00", "2099-01-06T00:00:00"]},
    {"FraksjonId": 2, "Tommedatoer": []},
]
ADDRESS = {
    CONF_STREET_NAME: "Kongens gate",
    CONF_STREET_CODE: "6400",
    CONF_HOUSE_NO: "1",
    CONF_COUNTY_ID: "1508",
}
ADDRESS_ROW = ("Kongens gate", 6400, 1, "Ålesund", "1508", "6003", "ÅLESUND")


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Allow Home Assistant to load the custom integration."""
    yield


@pytest.fixture
def mock_api():
    """Mock the Min Renovasjon API."""
    with (
        patch.object(ApiClient, "async_get_fraksjoner", AsyncMock(return_value=FRACTIONS)) as fractions,
        patch.object(ApiClient, "async_get_tommekalender", AsyncMock(return_value=CALENDAR)) as calendar,
        patch.object(ApiClient, "async_municipality_is_app_customer", AsyncMock(return_value=True)) as customer,
        patch.object(
            ApiClient,
            "async_address_lookup",
            AsyncMock(return_value={"adresser": [dict(zip(
                ["adressenavn", "adressekode", "nummer", "kommunenavn", "kommunenummer", "postnummer", "poststed"],
                ADDRESS_ROW,
            ))]}),
        ) as lookup,
    ):
        yield {"fractions": fractions, "calendar": calendar, "customer": customer, "lookup": lookup}


@pytest.fixture
def config_entry() -> MockConfigEntry:
    return MockConfigEntry(
        domain=DOMAIN,
        title="Kongens gate 1, 6003 ÅLESUND",
        data=ADDRESS,
        options={CONF_FRACTION_IDS: ["1", "2"], CONF_DATE_FORMAT: "%d/%m/%Y"},
        version=2,
        minor_version=2,
        unique_id=address_unique_id("1508", "6400", "1"),
    )
