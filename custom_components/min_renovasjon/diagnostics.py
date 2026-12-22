"""Diagnostics support for Min Renovasjon."""
from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from . import MinRenovasjonConfigEntry
from .const import CONF_HOUSE_NO, CONF_STREET_CODE, CONF_STREET_NAME

# The address identifies a household, so it is never included
TO_REDACT = {CONF_STREET_NAME, CONF_STREET_CODE, CONF_HOUSE_NO, "title", "unique_id"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: MinRenovasjonConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data

    return {
        "entry": async_redact_data(
            {
                "title": entry.title,
                "unique_id": entry.unique_id,
                "data": dict(entry.data),
                "options": dict(entry.options),
            },
            TO_REDACT,
        ),
        "last_update_success": coordinator.last_update_success,
        "fractions": [
            {
                "id": fraction.fraction_id,
                "name": fraction.name,
                "first_date": fraction.first_date.isoformat() if fraction.first_date else None,
                "next_date": fraction.next_date.isoformat() if fraction.next_date else None,
                "number_of_dates": len(fraction.all_dates),
            }
            for fraction in (coordinator.data or {}).values()
        ],
    }
