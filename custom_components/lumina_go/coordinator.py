"""DataUpdateCoordinator for Lumina Go projectors."""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass, field
from datetime import datetime
from typing import TYPE_CHECKING

from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .adb_tls import (
    AdbProjectorState,
    AdbTlsAuthError,
    AdbTlsClient,
    AdbTlsError,
    AdbTlsOfflineError,
)
from .api import (
    LuminaDeviceInfo,
    LuminaGoClient,
    LuminaGoError,
    LuminaGoOfflineError,
)
from .const import (
    ADB_BACKOFF_BASE_SECONDS,
    ADB_BACKOFF_MAX_SECONDS,
    BOOT_OPTIMISTIC_WINDOW,
    BOOT_POLL_INTERVAL_SECONDS,
    CONF_ADB_ENABLED,
    CONF_ADB_PORT,
    CONF_ADB_PRIVATE_KEY,
    CONF_CUSTOM_APPS,
    CONF_IR_EMITTER,
    CONF_IR_NEC_ADDRESS,
    CONF_IR_NEC_COMMAND,
    CONF_POWER_ON_ENTITY,
    DEFAULT_ADB_PORT,
    DEFAULT_IR_NEC_ADDRESS,
    DEFAULT_IR_NEC_COMMAND,
    DOMAIN,
    IR_NEC_MODULATION_HZ,
    KNOWN_PACKAGE_LABELS,
    MOTORIZED_FOCUS_MODELS,
    NATIVE_LAUNCH_SOURCES,
    SCAN_INTERVAL,
    SHUTDOWN_OPTIMISTIC_WINDOW,
)

if TYPE_CHECKING:
    from . import LuminaGoConfigEntry

_LOGGER = logging.getLogger(__name__)


def parse_custom_apps(raw: str | None) -> dict[str, str]:
    """Parse user-configured 'Label=com.package.name' entries."""
    apps: dict[str, str] = {}
    if not raw:
        return apps
    for chunk in raw.replace(",", "\n").splitlines():
        item = chunk.strip()
        if not item or "=" not in item:
            continue
        label, pkg = item.split("=", 1)
        label = label.strip()
        pkg = pkg.strip()
        if label and pkg:
            apps[label] = pkg
    return apps


@dataclass(slots=True)
class LuminaGoData:
    """Coordinator state snapshot for a Lumina Go projector."""

    online: bool
    device: LuminaDeviceInfo | None = None
    adb_connected: bool = False
    adb_state: AdbProjectorState | None = None
    adb_state_updated_at: datetime | None = None
    adb_auth_error: bool = False
    optimistic_volume: int | None = None
    optimistic_toggles: dict[str, bool] = field(default_factory=dict)
    last_source: str | None = None

    @property
    def volume_percent(self) -> int | None:
        if self.adb_state and self.adb_state.volume_percent is not None:
            return self.adb_state.volume_percent
        return self.optimistic_volume

    @property
    def muted(self) -> bool | None:
        if self.adb_state and self.adb_state.muted is not None:
            return self.adb_state.muted
        return None

    @property
    def bluetooth_enabled(self) -> bool | None:
        if self.adb_state and self.adb_state.bluetooth_enabled is not None:
            return self.adb_state.bluetooth_enabled
        return self.optimistic_toggles.get("bluetooth")

    @property
    def current_app(self) -> str | None:
        if self.adb_state:
            return self.adb_state.current_app
        return None

    @property
    def playback_state(self) -> str | None:
        if self.adb_state:
            return self.adb_state.playback_state
        return None

    @property
    def media_title(self) -> str | None:
        if self.adb_state:
            return self.adb_state.media_title
        return None

    @property
    def media_artist(self) -> str | None:
        if self.adb_state:
            return self.adb_state.media_artist
        return None

    @property
    def media_album(self) -> str | None:
        if self.adb_state:
            return self.adb_state.media_album
        return None

    @property
    def media_position(self) -> int | None:
        if self.adb_state:
            return self.adb_state.media_position
        return None

    @property
    def audio_output(self) -> str | None:
        if self.adb_state:
            return self.adb_state.audio_output
        return None


class LuminaGoCoordinator(DataUpdateCoordinator[LuminaGoData]):
    """Poll Lumina Go HTTP API and optional pure-Python ADB-over-TLS telemetry."""

    config_entry: LuminaGoConfigEntry

    def __init__(
        self,
        hass: HomeAssistant,
        entry: LuminaGoConfigEntry,
        client: LuminaGoClient,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{entry.entry_id}",
            update_interval=SCAN_INTERVAL,
            config_entry=entry,
        )
        self.client = client
        self._cached_device: LuminaDeviceInfo | None = None
        self._optimistic_online: bool | None = None
        self._optimistic_until: datetime | None = None
        self._boot_task: asyncio.Task[None] | None = None

        self._optimistic_volume: int | None = None
        self._optimistic_toggles: dict[str, bool] = {}
        self._last_source: str | None = None

        opts = entry.options
        self._adb_enabled = bool(opts.get(CONF_ADB_ENABLED, False))
        self._adb_client: AdbTlsClient | None = None
        key_pem = (opts.get(CONF_ADB_PRIVATE_KEY) or "").strip()
        if self._adb_enabled and key_pem:
            self._adb_client = AdbTlsClient(
                entry.data[CONF_HOST],
                int(opts.get(CONF_ADB_PORT, DEFAULT_ADB_PORT)),
                key_pem,
            )

        self._adb_next_retry_mono: float = 0.0
        self._adb_failures: int = 0
        self._adb_auth_error: bool = False
        self._last_adb_state: AdbProjectorState | None = None
        self._last_adb_updated_at: datetime | None = None

        self._custom_apps: dict[str, str] = parse_custom_apps(
            opts.get(CONF_CUSTOM_APPS)
        )
        self._ir_emitter: str | None = opts.get(CONF_IR_EMITTER) or None
        self._ir_nec_address: int = int(
            str(opts.get(CONF_IR_NEC_ADDRESS) or DEFAULT_IR_NEC_ADDRESS), 0
        )
        self._ir_nec_command: int = int(
            str(opts.get(CONF_IR_NEC_COMMAND) or DEFAULT_IR_NEC_COMMAND), 0
        )
        self._power_on_entity: str | None = opts.get(CONF_POWER_ON_ENTITY) or None

    @property
    def adb_enabled(self) -> bool:
        return self._adb_client is not None

    @property
    def power_on_configured(self) -> bool:
        return bool(self._ir_emitter or self._power_on_entity)

    @property
    def custom_apps(self) -> dict[str, str]:
        return self._custom_apps

    @property
    def cached_device(self) -> LuminaDeviceInfo | None:
        return self._cached_device

    @property
    def has_motorized_focus(self) -> bool:
        """Return True only for models with motorized focus hardware."""
        return bool(
            self._cached_device
            and self._cached_device.model.lower() in MOTORIZED_FOCUS_MODELS
        )

    def source_list(self) -> list[str]:
        """Return ordered list of selectable sources."""
        sources: list[str] = list(NATIVE_LAUNCH_SOURCES.keys())
        if self._adb_client is not None:
            for label in self._custom_apps:
                if label not in sources:
                    sources.append(label)
        return sources

    def resolve_source_label(self, package: str | None) -> str | None:
        """Map an active Android package name to a human-readable source label."""
        if not package:
            return self._last_source
        for label, pkg in self._custom_apps.items():
            if pkg == package:
                return label
        return KNOWN_PACKAGE_LABELS.get(package, package)

    def _set_optimistic(self, online: bool, window) -> None:
        self._optimistic_online = online
        self._optimistic_until = dt_util.utcnow() + window

    def _clear_optimistic(self) -> None:
        self._optimistic_online = None
        self._optimistic_until = None

    def _cancel_boot_task(self) -> None:
        if self._boot_task and not self._boot_task.done():
            self._boot_task.cancel()
        self._boot_task = None

    def _active_optimistic(self) -> bool | None:
        if self._optimistic_online is None or self._optimistic_until is None:
            return None
        if dt_util.utcnow() >= self._optimistic_until:
            self._clear_optimistic()
            return None
        return self._optimistic_online

    async def _async_poll_adb(self) -> tuple[bool, AdbProjectorState | None]:
        if self._adb_client is None:
            return False, None

        now = time.monotonic()
        if now < self._adb_next_retry_mono:
            return False, self._last_adb_state

        try:
            state = await self._adb_client.async_poll_state()
        except AdbTlsAuthError as err:
            if not self._adb_auth_error:
                _LOGGER.warning("ADB TLS authentication failed: %s", err)
            self._adb_auth_error = True
            self._adb_failures += 1
            delay = min(
                ADB_BACKOFF_MAX_SECONDS,
                ADB_BACKOFF_BASE_SECONDS * (2 ** min(self._adb_failures - 1, 4)),
            )
            self._adb_next_retry_mono = now + delay
            return False, None
        except (AdbTlsOfflineError, AdbTlsError) as err:
            _LOGGER.debug("ADB TLS poll failed: %s", err)
            self._adb_failures += 1
            delay = min(
                ADB_BACKOFF_MAX_SECONDS,
                ADB_BACKOFF_BASE_SECONDS * (2 ** min(self._adb_failures - 1, 4)),
            )
            self._adb_next_retry_mono = now + delay
            return False, None

        self._adb_failures = 0
        self._adb_auth_error = False
        self._adb_next_retry_mono = 0.0
        self._last_adb_state = state
        self._last_adb_updated_at = dt_util.utcnow()
        return True, state

    async def _async_update_data(self) -> LuminaGoData:
        """Fetch latest state from HTTP API and optional ADB TLS."""
        optimistic = self._active_optimistic()

        try:
            device = await self.client.async_get_device()
            self._cached_device = device
            real_online = True
        except LuminaGoOfflineError:
            real_online = False
        except LuminaGoError as err:
            _LOGGER.debug("Lumina Go HTTP poll error: %s", err)
            real_online = False

        # Reconcile optimistic window with reality:
        # - During shutdown countdown (optimistic=False): once real_online becomes
        #   False, clear optimistic immediately.
        # - During boot (optimistic=True): once real_online becomes True, clear
        #   optimistic immediately.
        if optimistic is not None and real_online == optimistic:
            self._clear_optimistic()
            effective_online = real_online
        elif optimistic is not None:
            effective_online = optimistic
        else:
            effective_online = real_online

        if not effective_online:
            self._last_adb_state = None
            self._last_source = None
            self._adb_failures = 0
            self._adb_next_retry_mono = 0.0
            return LuminaGoData(
                online=False,
                device=self._cached_device,
                adb_connected=False,
                adb_state=None,
                adb_auth_error=self._adb_auth_error,
                optimistic_volume=self._optimistic_volume,
                optimistic_toggles=dict(self._optimistic_toggles),
                last_source=None,
            )

        adb_connected = False
        adb_state: AdbProjectorState | None = None
        if real_online and self._adb_client is not None:
            adb_connected, adb_state = await self._async_poll_adb()

        return LuminaGoData(
            online=True,
            device=self._cached_device,
            adb_connected=adb_connected,
            adb_state=adb_state,
            adb_state_updated_at=self._last_adb_updated_at if adb_state else None,
            adb_auth_error=self._adb_auth_error,
            optimistic_volume=self._optimistic_volume,
            optimistic_toggles=dict(self._optimistic_toggles),
            last_source=self._last_source,
        )

    def _publish_local_state(self, online: bool | None = None) -> None:
        current = self.data
        is_online = current.online if online is None and current else bool(online)
        self.async_set_updated_data(
            LuminaGoData(
                online=is_online,
                device=self._cached_device,
                adb_connected=current.adb_connected
                if (current and is_online)
                else False,
                adb_state=(
                    self._last_adb_state
                    if is_online and self._last_adb_state is not None
                    else (current.adb_state if (current and is_online) else None)
                ),
                adb_state_updated_at=(self._last_adb_updated_at if is_online else None),
                adb_auth_error=self._adb_auth_error,
                optimistic_volume=self._optimistic_volume,
                optimistic_toggles=dict(self._optimistic_toggles),
                last_source=self._last_source if is_online else None,
            )
        )

    async def async_power_off(self) -> None:
        """Send POWER over Lumina Go HTTP and hold optimistic OFF during countdown."""
        self._cancel_boot_task()
        allowed = self._cached_device.commands if self._cached_device else None
        try:
            await self.client.async_send_command("POWER", allowed_commands=allowed)
        except LuminaGoError as err:
            raise HomeAssistantError(f"Failed to power off projector: {err}") from err
        self._last_source = None
        self._set_optimistic(False, SHUTDOWN_OPTIMISTIC_WINDOW)
        self._publish_local_state(online=False)

    async def _async_send_infrared_power(self) -> None:
        """Emit the NEC power signal through Home Assistant's infrared platform."""
        if not self._ir_emitter:
            raise HomeAssistantError("No infrared emitter configured")
        try:
            from homeassistant.components import infrared
            from infrared_protocols.commands.nec import NECCommand
        except ImportError as err:
            raise HomeAssistantError(
                "Home Assistant infrared platform is not available"
            ) from err

        command = NECCommand(
            address=self._ir_nec_address,
            command=self._ir_nec_command,
            modulation=IR_NEC_MODULATION_HZ,
        )
        await infrared.async_send_command(self.hass, self._ir_emitter, command)

    async def async_power_on(self) -> None:
        """Power on via native HA infrared emitter or configured fallback entity."""
        if not self._ir_emitter and not self._power_on_entity:
            raise HomeAssistantError(
                "No infrared emitter or power-on entity configured in options"
            )
        if self.data and self.data.online and self._optimistic_online is None:
            return
        if self._boot_task and not self._boot_task.done():
            return

        if self._ir_emitter:
            await self._async_send_infrared_power()
        else:
            entity_id = self._power_on_entity or ""
            domain = entity_id.split(".", 1)[0]
            if domain in ("button", "input_button"):
                service = "press"
            elif domain in ("script", "switch", "input_boolean"):
                service = "turn_on"
            else:
                raise HomeAssistantError(
                    f"Unsupported power-on entity domain: {domain}"
                )

            await self.hass.services.async_call(
                domain,
                service,
                {"entity_id": entity_id},
                blocking=True,
            )
        self._set_optimistic(True, BOOT_OPTIMISTIC_WINDOW)
        self._publish_local_state(online=True)
        self._boot_task = self.hass.async_create_background_task(
            self._async_wait_for_boot(),
            f"{DOMAIN}_wait_boot_{self.config_entry.entry_id}",
        )

    async def _async_wait_for_boot(self) -> None:
        """Poll HTTP API rapidly after triggering power-on until it responds."""
        deadline = dt_util.utcnow() + BOOT_OPTIMISTIC_WINDOW
        while dt_util.utcnow() < deadline:
            try:
                self._cached_device = await self.client.async_get_device()
            except LuminaGoError:
                await asyncio.sleep(BOOT_POLL_INTERVAL_SECONDS)
                continue
            self._clear_optimistic()
            await self.async_request_refresh()
            return
        self._clear_optimistic()
        await self.async_request_refresh()

    async def async_send_command(
        self, command: str, *, long_press: bool = False
    ) -> None:
        """Send an allowlisted remote command via Lumina Go HTTP."""
        normalized = command.strip().upper()
        if (
            normalized in ("AUTO_FOCUS", "FOCUS_UP", "FOCUS_DOWN")
            and not self.has_motorized_focus
        ):
            raise HomeAssistantError(
                f"Command {normalized} is blocked on models without motorized focus"
            )
        allowed = self._cached_device.commands if self._cached_device else None
        try:
            await self.client.async_send_command(
                normalized, long_press=long_press, allowed_commands=allowed
            )
        except LuminaGoError as err:
            raise HomeAssistantError(f"Command {command} failed: {err}") from err

    async def async_set_volume_percent(self, percent: int) -> None:
        """Set absolute volume percentage (0..100) via Lumina Go /api/v1/setting."""
        clamped = max(0, min(100, int(percent)))
        try:
            await self.client.async_set_setting("volume_percent", clamped)
        except LuminaGoError as err:
            raise HomeAssistantError(f"Failed to set volume: {err}") from err
        self._optimistic_volume = clamped
        if self._last_adb_state is not None:
            self._last_adb_state = AdbProjectorState(
                volume_percent=clamped,
                muted=self._last_adb_state.muted,
                audio_output=self._last_adb_state.audio_output,
                bluetooth_enabled=self._last_adb_state.bluetooth_enabled,
                current_app=self._last_adb_state.current_app,
                playback_state=self._last_adb_state.playback_state,
                media_title=self._last_adb_state.media_title,
                media_artist=self._last_adb_state.media_artist,
                media_album=self._last_adb_state.media_album,
                media_position=self._last_adb_state.media_position,
                media_package=self._last_adb_state.media_package,
                wakefulness=self._last_adb_state.wakefulness,
            )
        self._publish_local_state()

    async def async_set_toggle(self, toggle: str, enabled: bool) -> None:
        """Set a boolean projector setting via Lumina Go /api/v1/toggle."""
        try:
            await self.client.async_set_toggle(toggle, enabled)
        except LuminaGoError as err:
            raise HomeAssistantError(f"Failed to toggle {toggle}: {err}") from err
        self._optimistic_toggles[toggle] = enabled
        if toggle == "bluetooth" and self._last_adb_state is not None:
            self._last_adb_state = AdbProjectorState(
                volume_percent=self._last_adb_state.volume_percent,
                muted=self._last_adb_state.muted,
                audio_output=self._last_adb_state.audio_output,
                bluetooth_enabled=enabled,
                current_app=self._last_adb_state.current_app,
                playback_state=self._last_adb_state.playback_state,
                media_title=self._last_adb_state.media_title,
                media_artist=self._last_adb_state.media_artist,
                media_album=self._last_adb_state.media_album,
                media_position=self._last_adb_state.media_position,
                media_package=self._last_adb_state.media_package,
                wakefulness=self._last_adb_state.wakefulness,
            )
        self._publish_local_state()

    async def async_send_text(self, text: str) -> None:
        """Send text to the focused input field via Lumina Go /api/v1/text."""
        try:
            await self.client.async_send_text(text)
        except LuminaGoError as err:
            raise HomeAssistantError(f"Failed to send text: {err}") from err

    async def async_select_source(self, source: str) -> None:
        """Launch a native Lumina Go target or a configured custom ADB app."""
        if source in self._custom_apps:
            if self._adb_client is None:
                raise HomeAssistantError(
                    f"Source '{source}' requires ADB over TLS to be enabled"
                )
            try:
                await self._adb_client.async_launch_package(self._custom_apps[source])
            except AdbTlsError as err:
                raise HomeAssistantError(
                    f"Failed to launch app '{source}' over ADB: {err}"
                ) from err
        elif source in NATIVE_LAUNCH_SOURCES:
            try:
                await self.client.async_launch_target(NATIVE_LAUNCH_SOURCES[source])
            except LuminaGoError as err:
                raise HomeAssistantError(f"Failed to launch '{source}': {err}") from err
        else:
            raise HomeAssistantError(f"Unknown source: {source}")

        self._last_source = source
        self._publish_local_state()

    async def async_shutdown(self) -> None:
        """Cancel background tasks on unload."""
        self._cancel_boot_task()
        await super().async_shutdown()
