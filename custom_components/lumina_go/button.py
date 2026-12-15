"""Button entities for common Lumina Go projector actions."""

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


BUTTONS: tuple[LuminaGoButtonDescription, ...] = (
    LuminaGoButtonDescription(
        key="auto_focus",
        translation_key="auto_focus",
        icon="mdi:image-filter-center-focus",
        command="AUTO_FOCUS",
    ),
    LuminaGoButtonDescription(
        key="focus_up",
        translation_key="focus_up",
        icon="mdi:image-filter-center-focus-strong",
        command="FOCUS_UP",
    ),
    LuminaGoButtonDescription(
        key="focus_down",
        translation_key="focus_down",
        icon="mdi:image-filter-center-focus-weak",
        command="FOCUS_DOWN",
    ),
    LuminaGoButtonDescription(
        key="keystone",
        translation_key="keystone",
        icon="mdi:trapezoid",
        command="KEYSTONE",
    ),
    LuminaGoButtonDescription(
        key="zoom_in",
        translation_key="zoom_in",
        icon="mdi:magnify-plus",
        command="ZOOM_IN",
    ),
    LuminaGoButtonDescription(
        key="zoom_out",
        translation_key="zoom_out",
        icon="mdi:magnify-minus",
        command="ZOOM_OUT",
    ),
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
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LuminaGoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up Lumina Go action buttons."""
    coordinator = entry.runtime_data
    async_add_entities(LuminaGoButton(coordinator, desc) for desc in BUTTONS)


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
