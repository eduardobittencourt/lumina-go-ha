"""Button entities for verified Lumina Go projector actions."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import LuminaGoConfigEntry
from .coordinator import LuminaGoCoordinator
from .entity import LuminaGoEntity


@dataclass(frozen=True, kw_only=True)
class LuminaGoButtonDescription(ButtonEntityDescription):
    """Describes a button that sends one Lumina Go command."""

    command: str
    requires_motorized_focus: bool = False


BUTTONS: tuple[LuminaGoButtonDescription, ...] = (
    LuminaGoButtonDescription(
        key="input_source",
        translation_key="input_source",
        icon="mdi:video-input-hdmi",
        command="INPUT_SOURCE",
    ),
    LuminaGoButtonDescription(
        key="bt_speaker",
        translation_key="bt_speaker",
        icon="mdi:speaker-bluetooth",
        command="BT_SPEAKER",
    ),
    LuminaGoButtonDescription(
        key="screenshot",
        translation_key="screenshot",
        icon="mdi:monitor-screenshot",
        command="TAKE_SCREENSHOT",
    ),
    LuminaGoButtonDescription(
        key="settings",
        translation_key="settings",
        icon="mdi:cog",
        command="SETTINGS",
    ),
    LuminaGoButtonDescription(
        key="auto_focus",
        translation_key="auto_focus",
        icon="mdi:image-filter-center-focus",
        command="AUTO_FOCUS",
        requires_motorized_focus=True,
    ),
    LuminaGoButtonDescription(
        key="focus_up",
        translation_key="focus_up",
        icon="mdi:image-filter-center-focus-strong",
        command="FOCUS_UP",
        requires_motorized_focus=True,
    ),
    LuminaGoButtonDescription(
        key="focus_down",
        translation_key="focus_down",
        icon="mdi:image-filter-center-focus-weak",
        command="FOCUS_DOWN",
        requires_motorized_focus=True,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LuminaGoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Lumina Go action buttons supported by this hardware model."""
    coordinator = entry.runtime_data
    entities = [
        LuminaGoButton(coordinator, desc)
        for desc in BUTTONS
        if not desc.requires_motorized_focus or coordinator.has_motorized_focus
    ]
    async_add_entities(entities)


class LuminaGoButton(LuminaGoEntity, ButtonEntity):
    """Action button available while the projector is online."""

    entity_description: LuminaGoButtonDescription

    def __init__(
        self,
        coordinator: LuminaGoCoordinator,
        description: LuminaGoButtonDescription,
    ) -> None:
        super().__init__(coordinator, f"button_{description.key}")
        self.entity_description = description

    @property
    def available(self) -> bool:
        return bool(
            super().available and self.coordinator.data and self.coordinator.data.online
        )

    async def async_press(self) -> None:
        if not self.coordinator.data or not self.coordinator.data.online:
            raise HomeAssistantError("Projector is powered off")
        await self.coordinator.async_send_command(self.entity_description.command)
