"""Diagnostics support for Lumina Go."""

from __future__ import annotations

from dataclasses import asdict
from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant

from . import LuminaGoConfigEntry
from .const import CONF_ADB_PRIVATE_KEY, CONF_MAC, CONF_UPNP_UDN

TO_REDACT = {
    CONF_HOST,
    CONF_ADB_PRIVATE_KEY,
    CONF_MAC,
    CONF_UPNP_UDN,
    "ip",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: LuminaGoConfigEntry
) -> dict[str, Any]:
    """Return redacted diagnostics for a Lumina Go config entry."""
    coordinator = entry.runtime_data
    data = coordinator.data
    device_dict = asdict(data.device) if data and data.device else None
    if device_dict and "commands" in device_dict:
        device_dict["commands"] = sorted(device_dict["commands"])
    adb_dict = asdict(data.adb_state) if data and data.adb_state else None

    return async_redact_data(
        {
            "entry_data": dict(entry.data),
            "entry_options": dict(entry.options),
            "online": data.online if data else False,
            "adb_enabled": coordinator.adb_enabled,
            "adb_connected": data.adb_connected if data else False,
            "adb_auth_error": data.adb_auth_error if data else False,
            "device": device_dict,
            "adb_state": adb_dict,
            "sources": coordinator.source_list(),
        },
        TO_REDACT,
    )
