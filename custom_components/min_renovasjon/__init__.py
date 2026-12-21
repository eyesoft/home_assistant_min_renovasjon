import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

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


async def _async_update_listener(hass: HomeAssistant, entry: MinRenovasjonConfigEntry) -> None:
    """Reload the integration when options are changed."""
    await hass.config_entries.async_reload(entry.entry_id)
