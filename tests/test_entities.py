"""End-to-end entity, coordinator, and diagnostics tests for Lumina Go."""

from __future__ import annotations

from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.components.button import DOMAIN as BUTTON_DOMAIN
from homeassistant.components.button import SERVICE_PRESS
from homeassistant.components.media_player import (
    ATTR_INPUT_SOURCE,
    ATTR_MEDIA_VOLUME_LEVEL,
    ATTR_MEDIA_VOLUME_MUTED,
    SERVICE_SELECT_SOURCE,
    SERVICE_TURN_OFF,
    SERVICE_TURN_ON,
    SERVICE_VOLUME_MUTE,
    SERVICE_VOLUME_SET,
    MediaPlayerState,
)
from homeassistant.components.media_player import (
    DOMAIN as MEDIA_PLAYER_DOMAIN,
)
from homeassistant.components.remote import (
    ATTR_COMMAND,
    ATTR_HOLD_SECS,
    SERVICE_SEND_COMMAND,
)
from homeassistant.components.remote import (
    DOMAIN as REMOTE_DOMAIN,
)
from homeassistant.components.switch import (
    DOMAIN as SWITCH_DOMAIN,
)
from homeassistant.components.switch import (
    SERVICE_TURN_ON as SWITCH_TURN_ON,
)
from homeassistant.components.text import (
    ATTR_VALUE as TEXT_ATTR_VALUE,
)
from homeassistant.components.text import (
    DOMAIN as TEXT_DOMAIN,
)
from homeassistant.components.text import (
    SERVICE_SET_VALUE as TEXT_SET_VALUE,
)
from homeassistant.const import (
    ATTR_ENTITY_ID,
    CONF_HOST,
    CONF_PORT,
    STATE_OFF,
    STATE_ON,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.lumina_go.adb_tls import AdbProjectorState
from custom_components.lumina_go.api import LuminaDeviceInfo
from custom_components.lumina_go.const import (
    CONF_ADB_ENABLED,
    CONF_ADB_PORT,
    CONF_ADB_PRIVATE_KEY,
    CONF_CUSTOM_APPS,
    CONF_MAC,
    CONF_POWER_ON_ENTITY,
    DEFAULT_PORT,
    DOMAIN,
)
from custom_components.lumina_go.diagnostics import async_get_config_entry_diagnostics


async def test_full_integration_entities_and_diagnostics(
    hass: HomeAssistant,
    sample_device: LuminaDeviceInfo,
    generated_rsa_key_pem: str,
) -> None:
    """Exercise all entity platforms, optimistic countdown, ADB, and diagnostics."""
    power_on_calls: list[dict] = []

    async def fake_script(call) -> None:
        power_on_calls.append(dict(call.data))

    hass.services.async_register("script", "turn_on", fake_script)

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Magcubic HY300",
        data={
            CONF_HOST: "192.0.2.73",
            CONF_PORT: DEFAULT_PORT,
            CONF_MAC: "c0:20:2c:4d:46:7d",
        },
        options={
            CONF_ADB_ENABLED: True,
            CONF_ADB_PORT: 5555,
            CONF_ADB_PRIVATE_KEY: generated_rsa_key_pem,
            CONF_CUSTOM_APPS: "Stremio=com.stremio.one",
            CONF_POWER_ON_ENTITY: "script.projector_ir_power",
        },
        unique_id="uuid:test-projector-1",
    )
    entry.add_to_hass(hass)

    adb_state = AdbProjectorState(
        volume_percent=25,
        muted=False,
        audio_output="speaker",
        bluetooth_enabled=True,
        current_app="com.google.android.youtube.tv",
        playback_state="playing",
        media_title="I Became My Own ISP",
        media_artist="Linus Tech Tips",
        media_album=None,
        media_position=52,
        media_package="com.google.android.youtube.tv",
        wakefulness="Awake",
    )

    mock_send_cmd = AsyncMock()
    mock_set_setting = AsyncMock()
    mock_set_toggle = AsyncMock()
    mock_launch_target = AsyncMock()
    mock_send_text = AsyncMock()
    mock_adb_launch = AsyncMock()

    with (
        patch(
            "custom_components.lumina_go.api.LuminaGoClient.async_get_device",
            new=AsyncMock(return_value=sample_device),
        ),
        patch(
            "custom_components.lumina_go.api.LuminaGoClient.async_send_command",
            new=mock_send_cmd,
        ),
        patch(
            "custom_components.lumina_go.api.LuminaGoClient.async_set_setting",
            new=mock_set_setting,
        ),
        patch(
            "custom_components.lumina_go.api.LuminaGoClient.async_set_toggle",
            new=mock_set_toggle,
        ),
        patch(
            "custom_components.lumina_go.api.LuminaGoClient.async_launch_target",
            new=mock_launch_target,
        ),
        patch(
            "custom_components.lumina_go.api.LuminaGoClient.async_send_text",
            new=mock_send_text,
        ),
        patch(
            "custom_components.lumina_go.adb_tls.AdbTlsClient.async_poll_state",
            new=AsyncMock(return_value=adb_state),
        ),
        patch(
            "custom_components.lumina_go.adb_tls.AdbTlsClient.async_launch_package",
            new=mock_adb_launch,
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        # Media player reflects ADB ground truth
        mp = hass.states.get("media_player.magcubic_hy300")
        assert mp is not None
        assert mp.state == MediaPlayerState.PLAYING
        assert mp.attributes["volume_level"] == 0.25
        assert mp.attributes["is_volume_muted"] is False
        assert mp.attributes["source"] == "YouTube"
        assert mp.attributes["app_name"] == "YouTube"
        assert mp.attributes["media_title"] == "I Became My Own ISP"
        assert mp.attributes["media_artist"] == "Linus Tech Tips"
        assert mp.attributes["media_position"] == 52
        assert "Stremio" in mp.attributes["source_list"]

        # Sensors & binary sensor
        assert hass.states.get("sensor.magcubic_hy300_firmware").state == "v3.0.0"
        assert hass.states.get("sensor.magcubic_hy300_model").state == "H726 Standard"
        assert hass.states.get("sensor.magcubic_hy300_active_app").state == "YouTube"
        assert hass.states.get("sensor.magcubic_hy300_audio_output").state == "speaker"
        assert (
            hass.states.get("binary_sensor.magcubic_hy300_adb_connected").state
            == STATE_ON
        )

        # Volume set via HTTP /api/v1/setting
        await hass.services.async_call(
            MEDIA_PLAYER_DOMAIN,
            SERVICE_VOLUME_SET,
            {
                ATTR_ENTITY_ID: "media_player.magcubic_hy300",
                ATTR_MEDIA_VOLUME_LEVEL: 0.5,
            },
            blocking=True,
        )
        mock_set_setting.assert_any_await("volume_percent", 50)

        # Mute volume
        await hass.services.async_call(
            MEDIA_PLAYER_DOMAIN,
            SERVICE_VOLUME_MUTE,
            {
                ATTR_ENTITY_ID: "media_player.magcubic_hy300",
                ATTR_MEDIA_VOLUME_MUTED: True,
            },
            blocking=True,
        )
        mock_send_cmd.assert_any_await(
            "VOL_MUTE", long_press=False, allowed_commands=sample_device.commands
        )

        # Select native source -> /api/v1/launch
        await hass.services.async_call(
            MEDIA_PLAYER_DOMAIN,
            SERVICE_SELECT_SOURCE,
            {
                ATTR_ENTITY_ID: "media_player.magcubic_hy300",
                ATTR_INPUT_SOURCE: "Netflix",
            },
            blocking=True,
        )
        mock_launch_target.assert_awaited_once_with("netflix")

        # Select custom ADB app -> ADB launch
        await hass.services.async_call(
            MEDIA_PLAYER_DOMAIN,
            SERVICE_SELECT_SOURCE,
            {
                ATTR_ENTITY_ID: "media_player.magcubic_hy300",
                ATTR_INPUT_SOURCE: "Stremio",
            },
            blocking=True,
        )
        mock_adb_launch.assert_awaited_once_with("com.stremio.one")

        # Manual-focus model (h726-1) must NOT expose focus/keystone/zoom/brightness
        assert hass.states.get("number.magcubic_hy300_brightness") is None
        assert hass.states.get("button.magcubic_hy300_auto_focus") is None
        assert hass.states.get("button.magcubic_hy300_focus_up") is None
        assert hass.states.get("button.magcubic_hy300_keystone") is None
        assert hass.states.get("button.magcubic_hy300_zoom_in") is None
        assert hass.states.get("switch.magcubic_hy300_hdmi_cec") is None

        # Bluetooth switch reflects real ADB state (not assumed_state)
        bt = hass.states.get("switch.magcubic_hy300_bluetooth")
        assert bt is not None
        assert bt.state == STATE_ON
        assert bt.attributes.get("assumed_state") is not True
        await hass.services.async_call(
            SWITCH_DOMAIN,
            SWITCH_TURN_ON,
            {ATTR_ENTITY_ID: "switch.magcubic_hy300_bluetooth"},
            blocking=True,
        )
        mock_set_toggle.assert_awaited_once_with("bluetooth", True)

        # Button press (verified working button)
        await hass.services.async_call(
            BUTTON_DOMAIN,
            SERVICE_PRESS,
            {ATTR_ENTITY_ID: "button.magcubic_hy300_input_source"},
            blocking=True,
        )
        mock_send_cmd.assert_any_await(
            "INPUT_SOURCE", long_press=False, allowed_commands=sample_device.commands
        )

        # AUTO_FOCUS must be rejected on manual-focus h726-1 to protect keystone
        with pytest.raises(HomeAssistantError, match="motorized focus"):
            await hass.services.async_call(
                REMOTE_DOMAIN,
                SERVICE_SEND_COMMAND,
                {
                    ATTR_ENTITY_ID: "remote.magcubic_hy300_remote",
                    ATTR_COMMAND: ["AUTO_FOCUS"],
                },
                blocking=True,
            )

        # Remote command with long press
        await hass.services.async_call(
            REMOTE_DOMAIN,
            SERVICE_SEND_COMMAND,
            {
                ATTR_ENTITY_ID: "remote.magcubic_hy300_remote",
                ATTR_COMMAND: ["NAV_OK"],
                ATTR_HOLD_SECS: 1.0,
            },
            blocking=True,
        )
        mock_send_cmd.assert_any_await(
            "NAV_OK", long_press=True, allowed_commands=sample_device.commands
        )

        # Text input sends text and clears field
        await hass.services.async_call(
            TEXT_DOMAIN,
            TEXT_SET_VALUE,
            {ATTR_ENTITY_ID: "text.magcubic_hy300_send_text", TEXT_ATTR_VALUE: "dune"},
            blocking=True,
        )
        mock_send_text.assert_awaited_once_with("dune")
        assert hass.states.get("text.magcubic_hy300_send_text").state == ""

        # Diagnostics redacts secrets and addresses
        diag = await async_get_config_entry_diagnostics(hass, entry)
        assert diag["entry_options"][CONF_ADB_PRIVATE_KEY] == "**REDACTED**"
        assert diag["entry_data"][CONF_HOST] == "**REDACTED**"
        assert diag["entry_data"][CONF_MAC] == "**REDACTED**"

        # Power off enters optimistic OFF (covering 15s hardware countdown)
        await hass.services.async_call(
            MEDIA_PLAYER_DOMAIN,
            SERVICE_TURN_OFF,
            {ATTR_ENTITY_ID: "media_player.magcubic_hy300"},
            blocking=True,
        )
        assert hass.states.get("media_player.magcubic_hy300").state == STATE_OFF

        # Power on calls configured script entity
        await hass.services.async_call(
            MEDIA_PLAYER_DOMAIN,
            SERVICE_TURN_ON,
            {ATTR_ENTITY_ID: "media_player.magcubic_hy300"},
            blocking=True,
        )
        await hass.async_block_till_done()
        assert power_on_calls == [{"entity_id": "script.projector_ir_power"}]

        # Unload cleanly
        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_blocked_command_rejected_through_remote_service(
    hass: HomeAssistant, sample_device: LuminaDeviceInfo
) -> None:
    """Destructive commands must fail even if invoked through remote.send_command."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Magcubic HY300",
        data={CONF_HOST: "192.0.2.73", CONF_PORT: DEFAULT_PORT},
        unique_id="uuid:test-projector-2",
    )
    entry.add_to_hass(hass)

    with patch(
        "custom_components.lumina_go.api.LuminaGoClient.async_get_device",
        new=AsyncMock(return_value=sample_device),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        with pytest.raises(HomeAssistantError, match="blocked"):
            await hass.services.async_call(
                REMOTE_DOMAIN,
                SERVICE_SEND_COMMAND,
                {
                    ATTR_ENTITY_ID: "remote.magcubic_hy300_remote",
                    ATTR_COMMAND: ["FACTORY_RESET"],
                },
                blocking=True,
            )

        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_motorized_focus_model_exposes_focus_buttons(
    hass: HomeAssistant,
) -> None:
    """Models with motorized focus (e.g. h726-2) expose focus buttons."""
    from tests.conftest import SAMPLE_DEVICE_PAYLOAD

    h726_2 = LuminaDeviceInfo.from_payload(
        {**SAMPLE_DEVICE_PAYLOAD, "model": "h726-2", "model_label": "H726 Focus"}
    )
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="HY300 Focus",
        data={CONF_HOST: "192.0.2.74", CONF_PORT: DEFAULT_PORT},
        unique_id="uuid:test-projector-focus",
    )
    entry.add_to_hass(hass)

    mock_send = AsyncMock()
    with (
        patch(
            "custom_components.lumina_go.api.LuminaGoClient.async_get_device",
            new=AsyncMock(return_value=h726_2),
        ),
        patch(
            "custom_components.lumina_go.api.LuminaGoClient.async_send_command",
            new=mock_send,
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        assert hass.states.get("button.hy300_focus_auto_focus") is not None
        assert hass.states.get("button.hy300_focus_focus") is not None
        await hass.services.async_call(
            BUTTON_DOMAIN,
            SERVICE_PRESS,
            {ATTR_ENTITY_ID: "button.hy300_focus_auto_focus"},
            blocking=True,
        )
        mock_send.assert_awaited_once_with(
            "AUTO_FOCUS", long_press=False, allowed_commands=h726_2.commands
        )
        assert await hass.config_entries.async_unload(entry.entry_id)


async def test_native_infrared_power_on_emits_nec_command(
    hass: HomeAssistant, sample_device: LuminaDeviceInfo
) -> None:
    """Power-on with an HA infrared emitter sends the NEC 0x00/0x14 command."""
    from infrared_protocols.commands.nec import NECCommand

    from custom_components.lumina_go.api import LuminaGoOfflineError
    from custom_components.lumina_go.const import (
        CONF_IR_EMITTER,
        CONF_IR_NEC_ADDRESS,
        CONF_IR_NEC_COMMAND,
    )

    entry = MockConfigEntry(
        domain=DOMAIN,
        title="HY300 IR",
        data={CONF_HOST: "192.0.2.75", CONF_PORT: DEFAULT_PORT},
        options={
            CONF_IR_EMITTER: "infrared.office_ir_emitter",
            CONF_IR_NEC_ADDRESS: "0x00",
            CONF_IR_NEC_COMMAND: "0x14",
        },
        unique_id="uuid:test-projector-ir",
    )
    entry.add_to_hass(hass)

    sent: list[tuple[str, object]] = []

    async def fake_send(_hass, entity_id: str, command: object) -> None:
        sent.append((entity_id, command))

    with (
        patch(
            "custom_components.lumina_go.api.LuminaGoClient.async_get_device",
            new=AsyncMock(side_effect=[LuminaGoOfflineError("off"), sample_device]),
        ),
        patch(
            "homeassistant.components.infrared.async_send_command",
            new=fake_send,
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

        assert hass.states.get("media_player.hy300_ir").state == STATE_OFF

        await hass.services.async_call(
            MEDIA_PLAYER_DOMAIN,
            SERVICE_TURN_ON,
            {ATTR_ENTITY_ID: "media_player.hy300_ir"},
            blocking=True,
        )
        await hass.async_block_till_done()

        assert len(sent) == 1
        emitter_id, cmd = sent[0]
        assert emitter_id == "infrared.office_ir_emitter"
        assert isinstance(cmd, NECCommand)
        assert cmd.address == 0x00
        assert cmd.command == 0x14
        assert cmd.modulation == 38000

        assert await hass.config_entries.async_unload(entry.entry_id)
