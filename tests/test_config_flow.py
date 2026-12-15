"""Tests for Lumina Go config and options flows."""

from __future__ import annotations

from ipaddress import ip_address
from unittest.mock import AsyncMock, patch

from homeassistant.config_entries import SOURCE_USER, SOURCE_ZEROCONF
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.lumina_go.api import LuminaDeviceInfo, LuminaGoOfflineError
from custom_components.lumina_go.const import (
    CONF_ADB_ENABLED,
    CONF_ADB_PORT,
    CONF_ADB_PRIVATE_KEY,
    CONF_CUSTOM_APPS,
    CONF_POWER_ON_ENTITY,
    CONF_UPNP_UDN,
    DEFAULT_PORT,
    DOMAIN,
)


async def test_user_flow_success_uses_udn_unique_id(
    hass: HomeAssistant, sample_device: LuminaDeviceInfo
) -> None:
    """Manual setup anchors unique_id on UPnP UDN instead of device.name."""
    with (
        patch(
            "custom_components.lumina_go.config_flow.LuminaGoClient.async_get_device",
            new=AsyncMock(return_value=sample_device),
        ),
        patch(
            "custom_components.lumina_go.config_flow.async_probe_upnp_udn",
            new=AsyncMock(return_value="uuid:00000000-1111-2222-3333-444444444444"),
        ),
        patch(
            "custom_components.lumina_go.async_setup_entry",
            new=AsyncMock(return_value=True),
        ),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        assert result["type"] is FlowResultType.FORM

        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {
                CONF_HOST: "192.0.2.73",
                CONF_PORT: DEFAULT_PORT,
                CONF_NAME: "Magcubic HY300",
            },
        )
        assert result2["type"] is FlowResultType.CREATE_ENTRY
        assert result2["title"] == "Magcubic HY300"
        assert result2["data"][CONF_HOST] == "192.0.2.73"
        assert (
            result2["data"][CONF_UPNP_UDN]
            == "uuid:00000000-1111-2222-3333-444444444444"
        )
        assert (
            result2["result"].unique_id == "uuid:00000000-1111-2222-3333-444444444444"
        )


async def test_user_flow_cannot_connect(hass: HomeAssistant) -> None:
    """Show cannot_connect error when projector is unreachable."""
    with patch(
        "custom_components.lumina_go.config_flow.LuminaGoClient.async_get_device",
        new=AsyncMock(side_effect=LuminaGoOfflineError("offline")),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_USER}
        )
        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"],
            {CONF_HOST: "192.0.2.73", CONF_PORT: DEFAULT_PORT},
        )
        assert result2["type"] is FlowResultType.FORM
        assert result2["errors"] == {"base": "cannot_connect"}


async def test_zeroconf_discovery_and_confirm(
    hass: HomeAssistant, sample_device: LuminaDeviceInfo
) -> None:
    """Zeroconf discovers _luminago._tcp.local. and creates an entry on confirmation."""
    discovery = ZeroconfServiceInfo(
        ip_address=ip_address("192.0.2.73"),
        ip_addresses=[ip_address("192.0.2.73")],
        hostname="Android_random.local.",
        name="LuminaGo-Projector._luminago._tcp.local.",
        port=8899,
        properties={},
        type="_luminago._tcp.local.",
    )
    with (
        patch(
            "custom_components.lumina_go.config_flow.LuminaGoClient.async_get_device",
            new=AsyncMock(return_value=sample_device),
        ),
        patch(
            "custom_components.lumina_go.config_flow.async_probe_upnp_udn",
            new=AsyncMock(return_value="uuid:test-udn-1"),
        ),
        patch(
            "custom_components.lumina_go.async_setup_entry",
            new=AsyncMock(return_value=True),
        ),
    ):
        result = await hass.config_entries.flow.async_init(
            DOMAIN, context={"source": SOURCE_ZEROCONF}, data=discovery
        )
        assert result["type"] is FlowResultType.FORM
        assert result["step_id"] == "zeroconf_confirm"

        result2 = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_NAME: "Bedroom Projector"}
        )
        assert result2["type"] is FlowResultType.CREATE_ENTRY
        assert result2["title"] == "Bedroom Projector"
        assert result2["data"][CONF_HOST] == "192.0.2.73"


async def test_options_flow_validates_adb_key_and_custom_apps(
    hass: HomeAssistant, generated_rsa_key_pem: str
) -> None:
    """Options flow validates RSA PEM key and custom app package names."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Magcubic HY300",
        data={CONF_HOST: "192.0.2.73", CONF_PORT: DEFAULT_PORT},
        unique_id="uuid:test-udn-2",
    )
    entry.add_to_hass(hass)

    with patch(
        "custom_components.lumina_go.async_setup_entry",
        new=AsyncMock(return_value=True),
    ):
        result = await hass.config_entries.options.async_init(entry.entry_id)
        assert result["type"] is FlowResultType.FORM

        # Missing key when ADB enabled
        bad1 = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {
                CONF_ADB_ENABLED: True,
                CONF_ADB_PORT: 5555,
                CONF_ADB_PRIVATE_KEY: "",
                CONF_CUSTOM_APPS: "BadLine",
            },
        )
        assert bad1["type"] is FlowResultType.FORM
        assert bad1["errors"][CONF_ADB_PRIVATE_KEY] == "adb_key_required"
        assert bad1["errors"][CONF_CUSTOM_APPS] == "invalid_custom_apps"

        # Valid ADB PEM + valid custom apps + power-on script
        ok = await hass.config_entries.options.async_configure(
            result["flow_id"],
            {
                CONF_ADB_ENABLED: True,
                CONF_ADB_PORT: 5555,
                CONF_ADB_PRIVATE_KEY: generated_rsa_key_pem,
                CONF_CUSTOM_APPS: (
                    "SmartTube=org.smarttube.stable\nStremio=com.stremio.one"
                ),
                CONF_POWER_ON_ENTITY: "script.projector_ir_power",
            },
        )
        assert ok["type"] is FlowResultType.CREATE_ENTRY
        assert ok["data"][CONF_ADB_ENABLED] is True
        assert ok["data"][CONF_POWER_ON_ENTITY] == "script.projector_ir_power"
