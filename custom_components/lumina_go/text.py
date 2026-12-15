"""Text input entity for typing into focused fields on the projector."""

from __future__ import annotations

from homeassistant.components.text import TextEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import LuminaGoConfigEntry
from .coordinator import LuminaGoCoordinator
from .entity import LuminaGoEntity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LuminaGoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the Lumina Go text input entity."""
    async_add_entities([LuminaGoTextInput(entry.runtime_data)])


class LuminaGoTextInput(LuminaGoEntity, TextEntity):
    """Sends text directly to the projector via POST /api/v1/text."""

    _attr_translation_key = "text_input"
    _attr_icon = "mdi:keyboard-outline"
    _attr_native_max = 255

    def __init__(self, coordinator: LuminaGoCoordinator) -> None:
        super().__init__(coordinator, "text_input")
        self._attr_native_value = ""

    @property
    def available(self) -> bool:
        return bool(
            super().available and self.coordinator.data and self.coordinator.data.online
        )

    async def async_set_value(self, value: str) -> None:
        if not self.coordinator.data or not self.coordinator.data.online:
            raise HomeAssistantError("Projector is powered off")
        if not value:
            self._attr_native_value = ""
            self.async_write_ha_state()
            return
        await self.coordinator.async_send_text(value)
        self._attr_native_value = ""
        self.async_write_ha_state()
