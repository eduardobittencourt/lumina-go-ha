"""Media player entity for Lumina Go projectors."""

from __future__ import annotations

from datetime import datetime

from homeassistant.components.media_player import (
    MediaPlayerDeviceClass,
    MediaPlayerEntity,
    MediaPlayerEntityFeature,
    MediaPlayerState,
    MediaType,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import LuminaGoConfigEntry
from .coordinator import LuminaGoCoordinator
from .entity import LuminaGoEntity

BASE_FEATURES = (
    MediaPlayerEntityFeature.TURN_OFF
    | MediaPlayerEntityFeature.VOLUME_SET
    | MediaPlayerEntityFeature.VOLUME_STEP
    | MediaPlayerEntityFeature.VOLUME_MUTE
    | MediaPlayerEntityFeature.PLAY
    | MediaPlayerEntityFeature.PAUSE
    | MediaPlayerEntityFeature.STOP
    | MediaPlayerEntityFeature.NEXT_TRACK
    | MediaPlayerEntityFeature.PREVIOUS_TRACK
    | MediaPlayerEntityFeature.SELECT_SOURCE
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LuminaGoConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the Lumina Go media player."""
    async_add_entities([LuminaGoMediaPlayer(entry.runtime_data)])


class LuminaGoMediaPlayer(LuminaGoEntity, MediaPlayerEntity):
    """Represents a Lumina Go smart projector."""

    _attr_name = None
    _attr_device_class = MediaPlayerDeviceClass.TV

    def __init__(self, coordinator: LuminaGoCoordinator) -> None:
        super().__init__(coordinator, "media_player")

    @property
    def supported_features(self) -> MediaPlayerEntityFeature:
        features = BASE_FEATURES
        if self.coordinator.power_on_configured:
            features |= MediaPlayerEntityFeature.TURN_ON
        return features

    @property
    def state(self) -> MediaPlayerState:
        data = self.coordinator.data
        if not data or not data.online:
            return MediaPlayerState.OFF
        playback = data.playback_state
        if playback == "playing":
            return MediaPlayerState.PLAYING
        if playback == "paused":
            return MediaPlayerState.PAUSED
        if playback == "stopped":
            return MediaPlayerState.IDLE
        return MediaPlayerState.ON

    @property
    def volume_level(self) -> float | None:
        data = self.coordinator.data
        if not data or not data.online or data.volume_percent is None:
            return None
        return round(data.volume_percent / 100.0, 2)

    @property
    def is_volume_muted(self) -> bool | None:
        data = self.coordinator.data
        if not data or not data.online:
            return None
        return data.muted

    @property
    def source_list(self) -> list[str]:
        return self.coordinator.source_list()

    @property
    def source(self) -> str | None:
        data = self.coordinator.data
        if not data or not data.online:
            return None
        return self.coordinator.resolve_source_label(data.current_app)

    @property
    def app_id(self) -> str | None:
        data = self.coordinator.data
        if not data or not data.online:
            return None
        return data.current_app

    @property
    def app_name(self) -> str | None:
        data = self.coordinator.data
        if not data or not data.online or not data.current_app:
            return None
        return self.coordinator.resolve_source_label(data.current_app)

    @property
    def media_content_type(self) -> MediaType | None:
        data = self.coordinator.data
        if not data or not data.online or not data.media_title:
            return None
        if data.current_app and "spotify" in data.current_app.lower():
            return MediaType.MUSIC
        return MediaType.VIDEO

    @property
    def media_title(self) -> str | None:
        data = self.coordinator.data
        if not data or not data.online:
            return None
        return data.media_title

    @property
    def media_artist(self) -> str | None:
        data = self.coordinator.data
        if not data or not data.online:
            return None
        return data.media_artist

    @property
    def media_album_name(self) -> str | None:
        data = self.coordinator.data
        if not data or not data.online:
            return None
        return data.media_album

    @property
    def media_position(self) -> int | None:
        data = self.coordinator.data
        if not data or not data.online:
            return None
        return data.media_position

    @property
    def media_position_updated_at(self) -> datetime | None:
        data = self.coordinator.data
        if not data or not data.online or data.media_position is None:
            return None
        return data.adb_state_updated_at

    def _require_online(self) -> None:
        if not self.coordinator.data or not self.coordinator.data.online:
            raise HomeAssistantError("Projector is powered off")

    async def async_turn_on(self) -> None:
        await self.coordinator.async_power_on()

    async def async_turn_off(self) -> None:
        if not self.coordinator.data or not self.coordinator.data.online:
            return
        await self.coordinator.async_power_off()

    async def async_set_volume_level(self, volume: float) -> None:
        self._require_online()
        await self.coordinator.async_set_volume_percent(round(volume * 100))

    async def async_volume_up(self) -> None:
        self._require_online()
        await self.coordinator.async_send_command("VOL_UP")

    async def async_volume_down(self) -> None:
        self._require_online()
        await self.coordinator.async_send_command("VOL_DOWN")

    async def async_mute_volume(self, mute: bool) -> None:
        self._require_online()
        current_muted = self.coordinator.data.muted
        if current_muted is not None and current_muted == mute:
            return
        await self.coordinator.async_send_command("VOL_MUTE")

    async def async_media_play(self) -> None:
        self._require_online()
        await self.coordinator.async_send_command("MEDIA_PLAY")

    async def async_media_pause(self) -> None:
        self._require_online()
        await self.coordinator.async_send_command("MEDIA_PAUSE")

    async def async_media_stop(self) -> None:
        self._require_online()
        await self.coordinator.async_send_command("MEDIA_STOP")

    async def async_media_next_track(self) -> None:
        self._require_online()
        await self.coordinator.async_send_command("MEDIA_NEXT")

    async def async_media_previous_track(self) -> None:
        self._require_online()
        await self.coordinator.async_send_command("MEDIA_PREV")

    async def async_select_source(self, source: str) -> None:
        self._require_online()
        await self.coordinator.async_select_source(source)
