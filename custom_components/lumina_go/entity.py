"""Base entity for Lumina Go projectors."""

from __future__ import annotations

from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.helpers.device_registry import (
    CONNECTION_NETWORK_MAC,
    DeviceInfo,
    format_mac,
)
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_MAC, DEFAULT_PORT, DOMAIN
from .coordinator import LuminaGoCoordinator


class LuminaGoEntity(CoordinatorEntity[LuminaGoCoordinator]):
    """Common base class for all Lumina Go entities."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: LuminaGoCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        unique_base = entry.unique_id or entry.entry_id
        self._attr_unique_id = f"{unique_base}_{key}"

    @property
    def device_info(self) -> DeviceInfo:
        """Return device metadata linked to the projector."""
        entry = self.coordinator.config_entry
        device = self.coordinator.cached_device
        host = entry.data[CONF_HOST]
        port = entry.data.get(CONF_PORT, DEFAULT_PORT)
        unique_base = entry.unique_id or entry.entry_id

        connections: set[tuple[str, str]] = set()
        if mac := entry.data.get(CONF_MAC):
            connections.add((CONNECTION_NETWORK_MAC, format_mac(mac)))

        return DeviceInfo(
            identifiers={(DOMAIN, unique_base)},
            connections=connections,
            name=entry.title,
            manufacturer="Lumina Go",
            model=(
                device.model_label if device and device.model_label else "Projector"
            ),
            sw_version=device.version if device and device.version else None,
            configuration_url=f"http://{host}:{port}/",
        )
