"""Diagnostics support for TrueNAS."""

from __future__ import annotations

from typing import Any

from homeassistant.core import HomeAssistant

from .coordinator import TrueNASConfigEntry
from .helper import redact_secrets


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, config_entry: TrueNASConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    ds = config_entry.runtime_data.ds
    return {
        "entry": {
            "data": redact_secrets(config_entry.data),
            "options": redact_secrets(config_entry.options),
        },
        # The disks go without their keys, which are identifiers with a serial number
        "data": redact_secrets({**ds, "disk": list(ds["disk"].values())}),
    }
