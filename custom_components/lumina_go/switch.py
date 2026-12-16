"""Switch entity for Lumina Go Bluetooth toggle."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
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
    """Set up the verified Lumina Go Bluetooth switch."""
    async_add_entities([LuminaGoBluetoothSwitch(entry.runtime_data)])


class LuminaGoBluetoothSwitch(LuminaGoEntity, SwitchEntity):
    """Bluetooth switch backed by /api/v1/toggle and real ADB state when available."""

    _attr_translation_key = "bluetooth"
    _attr_icon = "mdi:bluetooth"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: LuminaGoCoordinator) -> None:
        super().__init__(coordinator, "switch_bluetooth")

    @property
    def available(self) -> bool:
        return bool(
            super().available and self.coordinator.data and self.coordinator.data.online
        )

    @property
    def assumed_state(self) -> bool:
        data = self.coordinator.data
        return not (
            data
            and data.online
            and data.adb_state
            and data.adb_state.bluetooth_enabled is not None
        )

    @property
    def is_on(self) -> bool | None:
        data = self.coordinator.data
        if not data or not data.online:
            return None
        return data.bluetooth_enabled

    async def async_turn_on(self, **kwargs: Any) -> None:
        if not self.coordinator.data or not self.coordinator.data.online:
            raise HomeAssistantError("Projector is powered off")
        await self.coordinator.async_set_toggle("bluetooth", True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        if not self.coordinator.data or not self.coordinator.data.online:
            raise HomeAssistantError("Projector is powered off")
        await self.coordinator.async_set_toggle("bluetooth", False)
