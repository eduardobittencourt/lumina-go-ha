"""Switch entities for Lumina Go /api/v1/toggle settings."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import LuminaGoConfigEntry
from .coordinator import LuminaGoCoordinator
from .entity import LuminaGoEntity


@dataclass(frozen=True, kw_only=True)
class LuminaGoSwitchDescription(SwitchEntityDescription):
    """Describes a toggle backed by POST /api/v1/toggle."""

    toggle: str


SWITCHES: tuple[LuminaGoSwitchDescription, ...] = (
    LuminaGoSwitchDescription(
        key="auto_keystone",
        translation_key="auto_keystone",
        icon="mdi:trapezoid",
        entity_category=EntityCategory.CONFIG,
        toggle="auto_keystone",
    ),
    LuminaGoSwitchDescription(
        key="auto_focus",
        translation_key="auto_focus",
        icon="mdi:image-filter-center-focus",
        entity_category=EntityCategory.CONFIG,
        toggle="auto_focus",
    ),
    LuminaGoSwitchDescription(
        key="hdmi_cec",
        translation_key="hdmi_cec",
        icon="mdi:video-input-hdmi",
        entity_category=EntityCategory.CONFIG,
        toggle="hdmi_cec",
    ),
    LuminaGoSwitchDescription(
        key="bluetooth",
        translation_key="bluetooth",
        icon="mdi:bluetooth",
        entity_category=EntityCategory.CONFIG,
        toggle="bluetooth",
    ),
    LuminaGoSwitchDescription(
        key="button_sound",
        translation_key="button_sound",
        icon="mdi:volume-medium",
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
        toggle="button_sound",
    ),
    LuminaGoSwitchDescription(
        key="intelligent_obstacle",
        translation_key="intelligent_obstacle",
        icon="mdi:crop-free",
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
        toggle="intelligent_obstacle",
    ),
    LuminaGoSwitchDescription(
        key="screen_recognition",
        translation_key="screen_recognition",
        icon="mdi:fit-to-screen",
        entity_category=EntityCategory.CONFIG,
        entity_registry_enabled_default=False,
        toggle="screen_recognition",
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LuminaGoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Lumina Go toggle switches."""
    coordinator = entry.runtime_data
    async_add_entities(LuminaGoToggleSwitch(coordinator, desc) for desc in SWITCHES)


class LuminaGoToggleSwitch(LuminaGoEntity, SwitchEntity):
    """Assumed-state switch backed by POST /api/v1/toggle."""

    entity_description: LuminaGoSwitchDescription
    _attr_assumed_state = True

    def __init__(
        self,
        coordinator: LuminaGoCoordinator,
        description: LuminaGoSwitchDescription,
    ) -> None:
        super().__init__(coordinator, f"switch_{description.key}")
        self.entity_description = description

    @property
    def available(self) -> bool:
        return bool(
            super().available and self.coordinator.data and self.coordinator.data.online
        )

    @property
    def is_on(self) -> bool | None:
        data = self.coordinator.data
        if not data or not data.online:
            return None
        return data.optimistic_toggles.get(self.entity_description.toggle)

    async def async_turn_on(self, **kwargs: Any) -> None:
        if not self.coordinator.data or not self.coordinator.data.online:
            raise HomeAssistantError("Projector is powered off")
        await self.coordinator.async_set_toggle(self.entity_description.toggle, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        if not self.coordinator.data or not self.coordinator.data.online:
            raise HomeAssistantError("Projector is powered off")
        await self.coordinator.async_set_toggle(self.entity_description.toggle, False)
