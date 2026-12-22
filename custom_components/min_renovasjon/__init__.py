import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er

from .const import (
    DOMAIN,
    CONF_COUNTY_ID,
    CONF_HOUSE_NO,
    CONF_STREET_CODE,
    address_unique_id,
)
from .coordinator import MinRenovasjonCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS = [Platform.SENSOR, Platform.CALENDAR]

type MinRenovasjonConfigEntry = ConfigEntry[MinRenovasjonCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: MinRenovasjonConfigEntry) -> bool:
    """Set up Min Renovasjon from a config entry."""
    coordinator = MinRenovasjonCoordinator(hass, entry)

    # Raises ConfigEntryNotReady if the API is unavailable, so HA retries later
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    # Reload the entry when the options (fractions, date format) change
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: MinRenovasjonConfigEntry) -> bool:
    """Unload a config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_migrate_entry(hass: HomeAssistant, entry: MinRenovasjonConfigEntry) -> bool:
    """Migrate an old config entry."""
    if entry.version > 2:
        # Created by a newer version of the integration
        return False

    if entry.version == 1:
        # Sensor unique IDs were "min_renovasjon_<fraction id>". Make them
        # specific to the entry, keeping the entity IDs and history.
        prefix = f"{DOMAIN}_"

        @callback
        def _update_unique_id(entity_entry: er.RegistryEntry) -> dict[str, str] | None:
            fraction_id = entity_entry.unique_id.removeprefix(prefix)
            if entity_entry.unique_id.startswith(prefix) and fraction_id.isdigit():
                return {"new_unique_id": f"{entry.entry_id}_{fraction_id}"}
            return None

        await er.async_migrate_entries(hass, entry.entry_id, _update_unique_id)
        hass.config_entries.async_update_entry(entry, version=2)
        _LOGGER.debug("Migrated config entry to version 2")

    if entry.minor_version < 2:
        # Entries are identified by address, so the same address can't be
        # added twice and other addresses can be added alongside this one
        data = entry.data
        hass.config_entries.async_update_entry(
            entry,
            unique_id=address_unique_id(
                data.get(CONF_COUNTY_ID, ""), data.get(CONF_STREET_CODE, ""), data.get(CONF_HOUSE_NO, "")
            ),
            minor_version=2,
        )
        _LOGGER.debug("Migrated config entry to minor version 2")

    return True


async def _async_update_listener(hass: HomeAssistant, entry: MinRenovasjonConfigEntry) -> None:
    """Reload the integration when options are changed."""
    await hass.config_entries.async_reload(entry.entry_id)
