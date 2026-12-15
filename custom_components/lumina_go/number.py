"""Number entities for Lumina Go numeric settings."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import PERCENTAGE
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
    """Set up Lumina Go number entities."""
    async_add_entities([LuminaGoBrightnessNumber(entry.runtime_data)])


class LuminaGoBrightnessNumber(LuminaGoEntity, NumberEntity):
    """Display brightness slider (0-100%) backed by /api/v1/setting."""

    _attr_translation_key = "brightness"
    _attr_icon = "mdi:brightness-6"
    _attr_native_min_value = 0.0
    _attr_native_max_value = 100.0
    _attr_native_step = 1.0
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_mode = NumberMode.SLIDER

    def __init__(self, coordinator: LuminaGoCoordinator) -> None:
        super().__init__(coordinator, "brightness")

    @property
    def available(self) -> bool:
        return bool(
            super().available and self.coordinator.data and self.coordinator.data.online
        )

    @property
    def native_value(self) -> float | None:
        data = self.coordinator.data
        if not data or not data.online or data.brightness_percent is None:
            return None
        return float(data.brightness_percent)

    async def async_set_native_value(self, value: float) -> None:
        if not self.coordinator.data or not self.coordinator.data.online:
            raise HomeAssistantError("Projector is powered off")
        await self.coordinator.async_set_brightness_percent(round(value))
