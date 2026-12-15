"""Remote entity for sending Lumina Go commands."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from typing import Any

from homeassistant.components.remote import (
    ATTR_DELAY_SECS,
    ATTR_HOLD_SECS,
    ATTR_NUM_REPEATS,
    RemoteEntity,
)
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
    """Set up the Lumina Go remote entity."""
    async_add_entities([LuminaGoRemote(entry.runtime_data)])


class LuminaGoRemote(LuminaGoEntity, RemoteEntity):
    """Remote control for sending allowlisted Lumina Go commands."""

    _attr_translation_key = "remote"

    def __init__(self, coordinator: LuminaGoCoordinator) -> None:
        super().__init__(coordinator, "remote")

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.data and self.coordinator.data.online)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_power_on()

    async def async_turn_off(self, **kwargs: Any) -> None:
        if not self.is_on:
            return
        await self.coordinator.async_power_off()

    async def async_send_command(self, command: Iterable[str], **kwargs: Any) -> None:
        if not self.is_on:
            raise HomeAssistantError("Projector is powered off")

        delay = float(kwargs.get(ATTR_DELAY_SECS, 0.35))
        repeats = max(1, int(kwargs.get(ATTR_NUM_REPEATS, 1)))
        long_press = float(kwargs.get(ATTR_HOLD_SECS) or 0) > 0
        commands = list(command)

        for rep in range(repeats):
            for idx, cmd in enumerate(commands):
                await self.coordinator.async_send_command(cmd, long_press=long_press)
                is_last = rep == repeats - 1 and idx == len(commands) - 1
                if not is_last and delay > 0:
                    await asyncio.sleep(delay)
