"""Base entity for Min Renovasjon."""
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, NAME
from .coordinator import MinRenovasjonCoordinator


class MinRenovasjonEntity(CoordinatorEntity[MinRenovasjonCoordinator]):
    """Base class that groups all entities of an entry under one device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: MinRenovasjonCoordinator) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.entry_id)},
            name=NAME,
            model=entry.title,
            entry_type=DeviceEntryType.SERVICE,
        )
