"""Diagnostic binary sensor for pure-Python ADB-over-TLS connectivity."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import LuminaGoConfigEntry
from .coordinator import LuminaGoCoordinator
from .entity import LuminaGoEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LuminaGoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up ADB connectivity sensor when ADB is enabled."""
    coordinator = entry.runtime_data
    if coordinator.adb_enabled:
        async_add_entities([LuminaGoAdbBinarySensor(coordinator)])


class LuminaGoAdbBinarySensor(LuminaGoEntity, BinarySensorEntity):
    """Reports whether the projector's ADB-over-TLS session is reachable."""

    _attr_translation_key = "adb_connected"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: LuminaGoCoordinator) -> None:
        super().__init__(coordinator, "adb_connected")

    @property
    def is_on(self) -> bool:
        data = self.coordinator.data
        return bool(data and data.online and data.adb_connected)
