"""Diagnostic sensors for Lumina Go projectors."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import SensorEntity, SensorEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import LuminaGoConfigEntry
from .coordinator import LuminaGoCoordinator, LuminaGoData
from .entity import LuminaGoEntity


@dataclass(frozen=True, kw_only=True)
class LuminaGoSensorDescription(SensorEntityDescription):
    """Describes a diagnostic sensor."""

    value_fn: Callable[[LuminaGoCoordinator, LuminaGoData], str | None]
    requires_adb: bool = False


SENSORS: tuple[LuminaGoSensorDescription, ...] = (
    LuminaGoSensorDescription(
        key="firmware",
        translation_key="firmware",
        icon="mdi:chip",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda _coord, data: (
            data.device.version if data.device and data.device.version else None
        ),
    ),
    LuminaGoSensorDescription(
        key="model",
        translation_key="model",
        icon="mdi:projector",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda _coord, data: (
            data.device.model_label if data.device and data.device.model_label else None
        ),
    ),
    LuminaGoSensorDescription(
        key="active_app",
        translation_key="active_app",
        icon="mdi:application",
        entity_category=EntityCategory.DIAGNOSTIC,
        requires_adb=True,
        value_fn=lambda coord, data: (
            coord.resolve_source_label(data.current_app)
            if data.online and data.current_app
            else None
        ),
    ),
    LuminaGoSensorDescription(
        key="audio_output",
        translation_key="audio_output",
        icon="mdi:audio-video",
        entity_category=EntityCategory.DIAGNOSTIC,
        requires_adb=True,
        value_fn=lambda _coord, data: data.audio_output if data.online else None,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LuminaGoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Lumina Go diagnostic sensors."""
    coordinator = entry.runtime_data
    entities = [
        LuminaGoSensor(coordinator, desc)
        for desc in SENSORS
        if not desc.requires_adb or coordinator.adb_enabled
    ]
    async_add_entities(entities)


class LuminaGoSensor(LuminaGoEntity, SensorEntity):
    """Diagnostic sensor for Lumina Go."""

    entity_description: LuminaGoSensorDescription

    def __init__(
        self,
        coordinator: LuminaGoCoordinator,
        description: LuminaGoSensorDescription,
    ) -> None:
        super().__init__(coordinator, f"sensor_{description.key}")
        self.entity_description = description

    @property
    def native_value(self) -> str | None:
        data = self.coordinator.data
        if data is None:
            return None
        return self.entity_description.value_fn(self.coordinator, data)
