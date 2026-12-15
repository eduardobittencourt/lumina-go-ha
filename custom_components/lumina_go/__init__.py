"""The Lumina Go projector integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import LuminaGoClient
from .const import DEFAULT_PORT
from .coordinator import LuminaGoCoordinator

PLATFORMS: list[Platform] = [
    Platform.MEDIA_PLAYER,
    Platform.REMOTE,
    Platform.NUMBER,
    Platform.SWITCH,
    Platform.BUTTON,
    Platform.TEXT,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
]

type LuminaGoConfigEntry = ConfigEntry[LuminaGoCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: LuminaGoConfigEntry) -> bool:
    """Set up Lumina Go from a config entry."""
    client = LuminaGoClient(
        async_get_clientsession(hass),
        entry.data[CONF_HOST],
        entry.data.get(CONF_PORT, DEFAULT_PORT),
    )
    coordinator = LuminaGoCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = coordinator
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def _async_update_listener(
    hass: HomeAssistant, entry: LuminaGoConfigEntry
) -> None:
    """Reload the config entry when options change."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: LuminaGoConfigEntry) -> bool:
    """Unload a Lumina Go config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await entry.runtime_data.async_shutdown()
    return unload_ok
