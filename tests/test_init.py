"""Tests for setup, unload, entities and migration."""
from datetime import timedelta

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.min_renovasjon.api import ApiException
from custom_components.min_renovasjon.const import (
    CONF_DATE_FORMAT,
    DOMAIN,
    address_unique_id,
)
from custom_components.min_renovasjon.coordinator import MAX_DATA_AGE

from .conftest import ADDRESS


def _sensor_id(hass: HomeAssistant, entry: MockConfigEntry, fraction_id: int) -> str:
    entity_id = er.async_get(hass).async_get_entity_id("sensor", DOMAIN, f"{entry.entry_id}_{fraction_id}")
    assert entity_id is not None
    return entity_id


async def test_setup_and_unload(hass: HomeAssistant, mock_api, config_entry) -> None:
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.LOADED

    state = hass.states.get(_sensor_id(hass, config_entry, 1))
    assert state.name.endswith("Restavfall")
    # The earliest date is the first one, whatever order the API returned them in
    assert state.state == "06/01/2099"
    assert state.attributes["fraction_id"] == 1
    assert state.attributes["pickup_days"] == ["2099-01-06T00:00:00", "2099-01-20T00:00:00"]
    assert state.attributes["days_to_pickup"] > 0
    assert "device_class" not in state.attributes

    # A fraction without pickup dates exists, but has no state
    assert hass.states.get(_sensor_id(hass, config_entry, 2)).state == STATE_UNKNOWN

    assert await hass.config_entries.async_unload(config_entry.entry_id)
    await hass.async_block_till_done()
    assert config_entry.state is ConfigEntryState.NOT_LOADED


async def test_raw_date_sensor(hass: HomeAssistant, mock_api, config_entry) -> None:
    config_entry.add_to_hass(hass)
    hass.config_entries.async_update_entry(
        config_entry, options={**config_entry.options, CONF_DATE_FORMAT: "None"}
    )
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    state = hass.states.get(_sensor_id(hass, config_entry, 1))
    assert state.state == "2099-01-06"
    assert state.attributes["device_class"] == "date"


async def test_setup_retries_when_api_is_down(hass: HomeAssistant, mock_api, config_entry) -> None:
    mock_api["calendar"].side_effect = ApiException("down")
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_options_change_reloads_entry(hass: HomeAssistant, mock_api, config_entry) -> None:
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(_sensor_id(hass, config_entry, 1)).state == "06/01/2099"

    hass.config_entries.async_update_entry(
        config_entry, options={**config_entry.options, CONF_DATE_FORMAT: "%Y"}
    )
    await hass.async_block_till_done()
    assert hass.states.get(_sensor_id(hass, config_entry, 1)).state == "2099"


async def test_cached_data_is_used_when_refresh_fails(hass: HomeAssistant, mock_api, config_entry) -> None:
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    coordinator = config_entry.runtime_data

    # Data is old enough to be fetched again, but the API is down
    coordinator._last_fetch = dt_util.now() - MAX_DATA_AGE - timedelta(minutes=1)
    mock_api["calendar"].side_effect = ApiException("down")
    await coordinator.async_refresh()

    assert coordinator.last_update_success is True
    assert hass.states.get(_sensor_id(hass, config_entry, 1)).state == "06/01/2099"


async def test_expired_data_makes_entities_unavailable(hass: HomeAssistant, mock_api, config_entry) -> None:
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    coordinator = config_entry.runtime_data

    # A pickup date has passed and the API is down
    old = coordinator.data[1]._replace(first_date=dt_util.now().replace(tzinfo=None) - timedelta(days=2))
    coordinator.data = {**coordinator.data, 1: old}
    mock_api["calendar"].side_effect = ApiException("down")
    await coordinator.async_refresh()

    assert coordinator.last_update_success is False
    assert hass.states.get(_sensor_id(hass, config_entry, 1)).state == "unavailable"


async def test_expired_data_is_fetched_again(hass: HomeAssistant, mock_api, config_entry) -> None:
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    coordinator = config_entry.runtime_data
    calls = mock_api["calendar"].call_count

    await coordinator.async_refresh()
    assert mock_api["calendar"].call_count == calls  # nothing expired, no new request

    old = coordinator.data[1]._replace(first_date=dt_util.now().replace(tzinfo=None) - timedelta(days=2))
    coordinator.data = {**coordinator.data, 1: old}
    await coordinator.async_refresh()
    assert mock_api["calendar"].call_count == calls + 1


async def test_calendar_events(hass: HomeAssistant, mock_api, config_entry) -> None:
    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    entity_id = er.async_get(hass).async_get_entity_id("calendar", DOMAIN, config_entry.entry_id)
    assert entity_id is not None

    response = await hass.services.async_call(
        "calendar",
        "get_events",
        {
            "entity_id": entity_id,
            "start_date_time": "2099-01-01T00:00:00+00:00",
            "end_date_time": "2099-01-31T00:00:00+00:00",
        },
        blocking=True,
        return_response=True,
    )
    events = response[entity_id]["events"]
    assert [event["summary"] for event in events] == ["Restavfall", "Restavfall"]
    # All-day events: the end is the day after
    assert events[0]["start"] == "2099-01-06"
    assert events[0]["end"] == "2099-01-07"

    # The end of the range is exclusive
    response = await hass.services.async_call(
        "calendar",
        "get_events",
        {
            "entity_id": entity_id,
            "start_date_time": "2099-01-01T00:00:00+00:00",
            "end_date_time": "2099-01-06T00:00:00+00:00",
        },
        blocking=True,
        return_response=True,
    )
    assert response[entity_id]["events"] == []


async def test_migration_from_version_1(hass: HomeAssistant, mock_api) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Kongens gate 1, 6003 ÅLESUND",
        data=ADDRESS,
        options={"fraction_ids": ["1"], CONF_DATE_FORMAT: "%d/%m/%Y"},
        version=1,
    )
    entry.add_to_hass(hass)
    registry = er.async_get(hass)
    old = registry.async_get_or_create(
        "sensor", DOMAIN, "min_renovasjon_1", config_entry=entry, suggested_object_id="restavfall"
    )

    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    assert (entry.version, entry.minor_version) == (2, 2)
    assert entry.unique_id == address_unique_id("1508", "6400", "1")
    # Same entity, with a unique ID that belongs to the entry
    migrated = registry.async_get(old.entity_id)
    assert migrated.unique_id == f"{entry.entry_id}_1"
    assert hass.states.get(old.entity_id).state == "06/01/2099"


async def test_entry_from_a_newer_version_is_not_loaded(hass: HomeAssistant, mock_api) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data=ADDRESS, version=99)
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.MIGRATION_ERROR


async def test_diagnostics_redacts_the_address(hass: HomeAssistant, mock_api, config_entry) -> None:
    from custom_components.min_renovasjon.diagnostics import async_get_config_entry_diagnostics

    config_entry.add_to_hass(hass)
    await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()

    result = await async_get_config_entry_diagnostics(hass, config_entry)
    assert result["entry"]["data"]["street_name"] == "**REDACTED**"
    assert result["entry"]["data"]["house_no"] == "**REDACTED**"
    assert result["entry"]["data"]["county_id"] == "1508"
    assert result["entry"]["title"] == "**REDACTED**"
    assert "Kongens" not in str(result)
    assert result["fractions"][0]["name"] == "Restavfall"
