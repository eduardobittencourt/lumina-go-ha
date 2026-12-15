"""Unit tests for LuminaGoClient HTTP API."""

from __future__ import annotations

import pytest
from aiohttp import web

from custom_components.lumina_go.api import (
    LuminaGoClient,
    LuminaGoCommandError,
    LuminaGoOfflineError,
)
from tests.conftest import SAMPLE_DEVICE_PAYLOAD


async def test_client_all_endpoints(socket_enabled, aiohttp_client) -> None:
    """Verify GET /device and all POST endpoints (/command, /setting, etc.)."""
    received: list[tuple[str, dict]] = []

    async def handle_device(_request: web.Request) -> web.Response:
        return web.json_response(SAMPLE_DEVICE_PAYLOAD)

    async def handle_post(request: web.Request) -> web.Response:
        body = await request.json()
        received.append((request.path, body))
        return web.json_response({"status": "ok"})

    app = web.Application()
    app.router.add_get("/api/v1/device", handle_device)
    for ep in ("command", "setting", "toggle", "launch", "text", "mouse"):
        app.router.add_post(f"/api/v1/{ep}", handle_post)

    test_client = await aiohttp_client(app)
    host = test_client.host
    port = test_client.port

    api = LuminaGoClient(test_client.session, host, port)
    dev = await api.async_get_device()
    assert dev.model == "h726-1"
    assert dev.version == "v3.0.0"
    assert "POWER" in dev.commands

    await api.async_send_command(
        "nav_ok", long_press=True, allowed_commands=dev.commands
    )
    await api.async_set_setting("volume_percent", 35)
    await api.async_set_setting("brightness_percent", 60)
    await api.async_set_toggle("hdmi_cec", True)
    await api.async_launch_target("youtube")
    await api.async_send_text("hello world")
    await api.async_send_mouse("move", dx=10, dy=-5)

    assert received == [
        ("/api/v1/command", {"command": "NAV_OK", "long_press": True}),
        ("/api/v1/setting", {"setting": "volume_percent", "value": 35}),
        ("/api/v1/setting", {"setting": "brightness_percent", "value": 60}),
        ("/api/v1/toggle", {"toggle": "hdmi_cec", "enabled": True}),
        ("/api/v1/launch", {"target": "youtube"}),
        ("/api/v1/text", {"text": "hello world"}),
        ("/api/v1/mouse", {"action": "move", "dx": 10, "dy": -5}),
    ]


async def test_client_safety_guards(socket_enabled, aiohttp_client) -> None:
    """Verify destructive commands, wifi toggle, and invalid bounds are blocked."""
    app = web.Application()
    test_client = await aiohttp_client(app)
    api = LuminaGoClient(test_client.session, test_client.host, test_client.port)

    with pytest.raises(LuminaGoCommandError, match="blocked"):
        await api.async_send_command("FACTORY_RESET")

    with pytest.raises(LuminaGoCommandError, match="blocked"):
        await api.async_send_command("CLR_DATA")

    with pytest.raises(LuminaGoCommandError, match="not advertised"):
        await api.async_send_command("NAV_UP", allowed_commands=frozenset({"POWER"}))

    with pytest.raises(LuminaGoCommandError, match="Unsupported or blocked toggle"):
        await api.async_set_toggle("wifi", False)

    with pytest.raises(LuminaGoCommandError, match="out of bounds"):
        await api.async_set_setting("volume_percent", 101)

    with pytest.raises(LuminaGoCommandError, match="out of bounds"):
        await api.async_set_setting("brightness_percent", -1)

    with pytest.raises(LuminaGoCommandError, match="integer"):
        await api.async_set_setting("volume_percent", True)  # type: ignore[arg-type]

    with pytest.raises(LuminaGoCommandError, match="Unsupported launch target"):
        await api.async_launch_target("arbitrary_pkg")

    with pytest.raises(LuminaGoCommandError, match="empty"):
        await api.async_send_text("")


async def test_client_offline_error(socket_enabled, aiohttp_client) -> None:
    """Verify unreachable port raises LuminaGoOfflineError."""
    import aiohttp

    app = web.Application()
    test_client = await aiohttp_client(app)
    dead_port = test_client.port
    await test_client.close()

    async with aiohttp.ClientSession() as session:
        api = LuminaGoClient(session, "127.0.0.1", dead_port)
        with pytest.raises(LuminaGoOfflineError):
            await api.async_get_device()
