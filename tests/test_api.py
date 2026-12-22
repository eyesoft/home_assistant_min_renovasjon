"""Tests for the API client."""
import re
import urllib.parse

import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from custom_components.min_renovasjon.api import ApiClient, ApiException

NEW_PROXY = re.compile(r"https://minrenovasjonweb\.api\.nkprod\.no/.*")
OLD_PROXY = re.compile(r"https://norkartrenovasjon\.azurewebsites\.net/.*")
ENTRIES = [{"FraksjonId": 1, "Tommedatoer": ["2099-01-06T00:00:00"]}]


def _client(hass: HomeAssistant) -> ApiClient:
    return ApiClient(async_get_clientsession(hass))


async def test_calendar_v1_list(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(NEW_PROXY, json=ENTRIES)
    assert await _client(hass).async_get_tommekalender("1508", "Kongens gate", "6400", "1") == ENTRIES


async def test_calendar_v2_object_is_unwrapped(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(NEW_PROXY, json={"Tommedatoer": ENTRIES, "UkjentAdresse": False})
    assert await _client(hass).async_get_tommekalender("1508", "Kongens gate", "6400", "1") == ENTRIES


async def test_unknown_address_gives_an_empty_calendar(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(NEW_PROXY, json={"Tommedatoer": None, "UkjentAdresse": True})
    assert await _client(hass).async_get_tommekalender("1508", "Kongens gate", "6400", "1") == []


async def test_special_characters_are_encoded_once(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(NEW_PROXY, json=ENTRIES)
    await _client(hass).async_get_tommekalender("1508", "Æ&ø=å gate", "6400", "1")

    _, url, _, headers = aioclient_mock.mock_calls[0]
    assert headers["Kommunenr"] == "1508"
    target = urllib.parse.urlparse(url.query["server"])
    assert target.path.endswith("/api/tommekalender/")
    query = urllib.parse.parse_qs(target.query)
    assert query["gatenavn"] == ["Æ&ø=å gate"]
    assert query["gatekode"] == ["6400"] and query["husnr"] == ["1"]
    assert query["api-version"] == ["2"]


async def test_falls_back_to_the_old_proxy(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(NEW_PROXY, status=404)
    aioclient_mock.get(OLD_PROXY, json=[{"Id": 1, "Navn": "Rest"}])
    assert await _client(hass).async_get_fraksjoner("1508") == [{"Id": 1, "Navn": "Rest"}]


@pytest.mark.parametrize("status", [401, 404, 500])
async def test_http_errors_raise(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, status: int) -> None:
    aioclient_mock.get(NEW_PROXY, status=status)
    aioclient_mock.get(OLD_PROXY, status=status)
    with pytest.raises(ApiException, match=str(status)):
        await _client(hass).async_get_fraksjoner("1508")


async def test_invalid_json_raises(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(NEW_PROXY, text="<html>not json</html>")
    aioclient_mock.get(OLD_PROXY, text="")
    with pytest.raises(ApiException, match="Parse error"):
        await _client(hass).async_get_fraksjoner("1508")


async def test_byte_order_mark_is_accepted(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(NEW_PROXY, content="\ufeff[1]".encode("utf-8"))
    assert await _client(hass).async_get_fraksjoner("1508") == [1]


async def test_app_customers(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.get(re.compile(r"https://www\.webatlas\.no/.*"), json=[{"Number": "1508"}])
    client = _client(hass)
    assert await client.async_municipality_is_app_customer("1508") is True
    assert await client.async_municipality_is_app_customer("0301") is False
