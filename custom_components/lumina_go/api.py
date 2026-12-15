"""Async HTTP client for the Lumina Go local REST API (port 8899)."""

from __future__ import annotations

import asyncio
import re
import socket
from dataclasses import dataclass, field
from typing import Any

import aiohttp

from .const import (
    ALLOWED_LAUNCH_TARGETS,
    ALLOWED_MOUSE_ACTIONS,
    ALLOWED_TOGGLES,
    BLOCKED_COMMANDS,
    HTTP_TIMEOUT_SECONDS,
    SETTING_BOUNDS,
)

_COMMAND_RE = re.compile(r"^[A-Z0-9_]{1,64}$")
_SSDP_USN_RE = re.compile(r"(?i)USN:\s*(uuid:[A-Za-z0-9\-]+)")
_HTTP_TIMEOUT = aiohttp.ClientTimeout(total=HTTP_TIMEOUT_SECONDS)


class LuminaGoError(Exception):
    """Base error for Lumina Go API operations."""


class LuminaGoOfflineError(LuminaGoError):
    """Projector is unreachable (powered off or Wi-Fi down)."""


class LuminaGoCommandError(LuminaGoError):
    """Rejected, blocked, or invalid command/parameter."""


@dataclass(frozen=True, slots=True)
class LuminaDeviceInfo:
    """Device metadata returned by GET /api/v1/device."""

    name: str
    model: str
    model_label: str
    version: str
    ip: str
    ble_connections: int = 0
    capabilities: tuple[str, ...] = field(default_factory=tuple)
    commands: frozenset[str] = field(default_factory=frozenset)

    @classmethod
    def from_payload(cls, data: dict[str, Any]) -> LuminaDeviceInfo:
        """Build a typed device info snapshot from a /device JSON payload."""
        raw_caps = data.get("capabilities")
        raw_cmds = data.get("commands")
        return cls(
            name=str(data.get("name") or ""),
            model=str(data.get("model") or ""),
            model_label=str(data.get("model_label") or data.get("model") or ""),
            version=str(data.get("version") or ""),
            ip=str(data.get("ip") or ""),
            ble_connections=int(data.get("ble_connections") or 0),
            capabilities=tuple(str(c) for c in raw_caps)
            if isinstance(raw_caps, list)
            else (),
            commands=frozenset(str(c) for c in raw_cmds)
            if isinstance(raw_cmds, list)
            else frozenset(),
        )


class LuminaGoClient:
    """Async client for a Lumina Go projector on the local network."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        host: str,
        port: int = 8899,
    ) -> None:
        self._session = session
        self._host = host
        self._port = port
        self._base = f"http://{host}:{port}/api/v1"

    @property
    def host(self) -> str:
        return self._host

    @property
    def port(self) -> int:
        return self._port

    async def _request(
        self,
        method: str,
        endpoint: str,
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        url = f"{self._base}{endpoint}"
        try:
            async with self._session.request(
                method,
                url,
                json=payload,
                timeout=_HTTP_TIMEOUT,
            ) as resp:
                text = await resp.text()
                if resp.status == 400:
                    raise LuminaGoCommandError(f"HTTP 400 on {endpoint}: {text[:200]}")
                if resp.status != 200:
                    raise LuminaGoError(
                        f"HTTP {resp.status} on {endpoint}: {text[:200]}"
                    )
                try:
                    data = await resp.json(content_type=None)
                except ValueError as err:
                    raise LuminaGoError(
                        f"Invalid JSON response from {endpoint}"
                    ) from err
        except (aiohttp.ClientConnectionError, TimeoutError) as err:
            raise LuminaGoOfflineError(
                f"Cannot reach Lumina Go projector at {self._host}:{self._port}"
            ) from err
        except aiohttp.ClientError as err:
            raise LuminaGoError(f"HTTP client error on {endpoint}: {err}") from err

        if not isinstance(data, dict):
            raise LuminaGoError(f"Unexpected non-object payload from {endpoint}")
        return data

    async def async_get_device(self) -> LuminaDeviceInfo:
        """Fetch device metadata and supported command list."""
        payload = await self._request("GET", "/device")
        return LuminaDeviceInfo.from_payload(payload)

    async def async_send_command(
        self,
        command: str,
        *,
        long_press: bool = False,
        allowed_commands: frozenset[str] | None = None,
    ) -> None:
        """Send a remote key/command via POST /api/v1/command."""
        normalized = command.strip().upper()
        if not _COMMAND_RE.match(normalized):
            raise LuminaGoCommandError(f"Invalid command format: {command!r}")
        if normalized in BLOCKED_COMMANDS:
            raise LuminaGoCommandError(f"Command {normalized} is blocked for safety")
        if allowed_commands and normalized not in allowed_commands:
            raise LuminaGoCommandError(
                f"Command {normalized} is not advertised by this projector"
            )

        body: dict[str, Any] = {"command": normalized}
        if long_press:
            body["long_press"] = True
        await self._request("POST", "/command", body)

    async def async_set_setting(self, setting: str, value: int) -> None:
        """Set a numeric projector setting via POST /api/v1/setting."""
        normalized = setting.strip().lower()
        bounds = SETTING_BOUNDS.get(normalized)
        if bounds is None:
            raise LuminaGoCommandError(f"Unsupported setting: {setting!r}")
        if isinstance(value, bool) or not isinstance(value, int):
            raise LuminaGoCommandError(
                f"Setting {normalized} requires an integer value"
            )
        low, high = bounds
        if not (low <= value <= high):
            raise LuminaGoCommandError(
                f"Setting {normalized} value {value} out of bounds [{low}, {high}]"
            )
        await self._request("POST", "/setting", {"setting": normalized, "value": value})

    async def async_set_toggle(self, toggle: str, enabled: bool) -> None:
        """Toggle a boolean projector setting via POST /api/v1/toggle."""
        normalized = toggle.strip().lower()
        if normalized not in ALLOWED_TOGGLES:
            raise LuminaGoCommandError(f"Unsupported or blocked toggle: {toggle!r}")
        await self._request(
            "POST", "/toggle", {"toggle": normalized, "enabled": bool(enabled)}
        )

    async def async_launch_target(self, target: str) -> None:
        """Launch a built-in app or screen via POST /api/v1/launch."""
        normalized = target.strip().lower()
        if normalized not in ALLOWED_LAUNCH_TARGETS:
            raise LuminaGoCommandError(f"Unsupported launch target: {target!r}")
        await self._request("POST", "/launch", {"target": normalized})

    async def async_send_text(self, text: str) -> None:
        """Type text into the currently focused field via POST /api/v1/text."""
        if not text:
            raise LuminaGoCommandError("Text cannot be empty")
        await self._request("POST", "/text", {"text": text})

    async def async_send_mouse(
        self,
        action: str,
        *,
        dx: int | None = None,
        dy: int | None = None,
        amount: int | None = None,
    ) -> None:
        """Send a mouse action via POST /api/v1/mouse."""
        normalized = action.strip().lower()
        if normalized not in ALLOWED_MOUSE_ACTIONS:
            raise LuminaGoCommandError(f"Unsupported mouse action: {action!r}")
        body: dict[str, Any] = {"action": normalized}
        if dx is not None:
            body["dx"] = int(dx)
        if dy is not None:
            body["dy"] = int(dy)
        if amount is not None:
            body["amount"] = int(amount)
        await self._request("POST", "/mouse", body)


def _probe_upnp_udn_sync(host: str, timeout: float) -> str | None:
    """Send a unicast SSDP M-SEARCH to read the projector's persistent UPnP UDN."""
    msg = (
        "M-SEARCH * HTTP/1.1\r\n"
        f"HOST: {host}:1900\r\n"
        'MAN: "ssdp:discover"\r\n'
        "MX: 1\r\n"
        "ST: upnp:rootdevice\r\n\r\n"
    ).encode()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    try:
        sock.settimeout(timeout)
        sock.sendto(msg, (host, 1900))
        data, addr = sock.recvfrom(4096)
        if addr[0] != host:
            return None
        match = _SSDP_USN_RE.search(data.decode(errors="replace"))
        return match.group(1).lower() if match else None
    except OSError:
        return None
    finally:
        sock.close()


async def async_probe_upnp_udn(host: str) -> str | None:
    """Best-effort async probe for the projector's stable UPnP UDN."""
    return await asyncio.to_thread(_probe_upnp_udn_sync, host, 1.2)
