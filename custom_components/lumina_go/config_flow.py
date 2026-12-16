"""Config and options flow for the Lumina Go integration."""

from __future__ import annotations

import logging
import re
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PORT
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .adb_tls import AdbTlsAuthError, validate_private_key_pem
from .api import (
    LuminaDeviceInfo,
    LuminaGoClient,
    LuminaGoError,
    LuminaGoOfflineError,
    async_probe_upnp_udn,
)
from .const import (
    CONF_ADB_ENABLED,
    CONF_ADB_PORT,
    CONF_ADB_PRIVATE_KEY,
    CONF_CUSTOM_APPS,
    CONF_IR_EMITTER,
    CONF_IR_NEC_ADDRESS,
    CONF_IR_NEC_COMMAND,
    CONF_POWER_ON_ENTITY,
    CONF_UPNP_UDN,
    DEFAULT_ADB_PORT,
    DEFAULT_IR_NEC_ADDRESS,
    DEFAULT_IR_NEC_COMMAND,
    DEFAULT_NAME,
    DEFAULT_PORT,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)
_PACKAGE_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9_]*(\.[a-zA-Z][a-zA-Z0-9_]*)+$")


def _parse_hex_int(raw: str, max_val: int) -> int | None:
    """Parse a decimal or 0x-prefixed hex integer within [0, max_val]."""
    try:
        val = int(raw.strip(), 0)
    except ValueError:
        return None
    return val if 0 <= val <= max_val else None


def _validate_custom_apps_input(raw: str) -> bool:
    """Validate optional 'Label=com.package.name' lines."""
    if not raw.strip():
        return True
    for chunk in raw.replace(",", "\n").splitlines():
        item = chunk.strip()
        if not item:
            continue
        if "=" not in item:
            return False
        label, pkg = item.split("=", 1)
        if not label.strip() or not _PACKAGE_RE.match(pkg.strip()):
            return False
    return True


def _build_unique_id(
    *,
    mac: str | None,
    udn: str | None,
    device: LuminaDeviceInfo,
    host: str,
) -> str:
    """Choose the most stable identifier available without relying on device.name."""
    if mac:
        return format_mac(mac)
    if udn:
        return udn
    model = (device.model or "lumina").lower()
    return f"{model}_{host}"


class LuminaGoConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Lumina Go."""

    VERSION = 1

    def __init__(self) -> None:
        self._discovered_host: str | None = None
        self._discovered_port: int = DEFAULT_PORT
        self._discovered_device: LuminaDeviceInfo | None = None
        self._discovered_udn: str | None = None

    async def _async_validate_host(
        self, host: str, port: int
    ) -> tuple[LuminaDeviceInfo, str | None]:
        client = LuminaGoClient(async_get_clientsession(self.hass), host, port)
        device = await client.async_get_device()
        udn = await async_probe_upnp_udn(host)
        return device, udn

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle manual setup via IP/port."""
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = int(user_input.get(CONF_PORT, DEFAULT_PORT))
            try:
                device, udn = await self._async_validate_host(host, port)
            except LuminaGoOfflineError:
                errors["base"] = "cannot_connect"
            except LuminaGoError:
                errors["base"] = "unknown"
            else:
                unique_id = _build_unique_id(
                    mac=None, udn=udn, device=device, host=host
                )
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured(
                    updates={CONF_HOST: host, CONF_PORT: port}
                )
                data: dict[str, Any] = {CONF_HOST: host, CONF_PORT: port}
                if udn:
                    data[CONF_UPNP_UDN] = udn
                return self.async_create_entry(
                    title=user_input.get(CONF_NAME, "").strip() or DEFAULT_NAME,
                    data=data,
                )

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST): str,
                vol.Optional(CONF_PORT, default=DEFAULT_PORT): vol.All(
                    int, vol.Range(min=1, max=65535)
                ),
                vol.Optional(CONF_NAME, default=DEFAULT_NAME): str,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_zeroconf(
        self, discovery_info: ZeroconfServiceInfo
    ) -> ConfigFlowResult:
        """Handle Zeroconf discovery of _luminago._tcp.local."""
        host = discovery_info.host
        port = discovery_info.port or DEFAULT_PORT

        try:
            device, udn = await self._async_validate_host(host, port)
        except LuminaGoError:
            return self.async_abort(reason="cannot_connect")

        unique_id = _build_unique_id(mac=None, udn=udn, device=device, host=host)
        await self.async_set_unique_id(unique_id)
        self._abort_if_unique_id_configured(updates={CONF_HOST: host, CONF_PORT: port})

        # Also update an existing entry if its host already matches.
        for entry in self._async_current_entries():
            if entry.data.get(CONF_HOST) == host:
                return self.async_abort(reason="already_configured")

        self._discovered_host = host
        self._discovered_port = port
        self._discovered_device = device
        self._discovered_udn = udn

        self.context["title_placeholders"] = {
            "name": device.model_label or DEFAULT_NAME,
            "host": host,
        }
        return await self.async_step_zeroconf_confirm()

    async def async_step_zeroconf_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm adding a discovered Lumina Go projector."""
        if self._discovered_host is None:
            return self.async_abort(reason="cannot_connect")
        default_name = (
            self._discovered_device.model_label
            if self._discovered_device and self._discovered_device.model_label
            else DEFAULT_NAME
        )
        if user_input is not None:
            data: dict[str, Any] = {
                CONF_HOST: self._discovered_host,
                CONF_PORT: self._discovered_port,
            }
            if self._discovered_udn:
                data[CONF_UPNP_UDN] = self._discovered_udn
            return self.async_create_entry(
                title=user_input.get(CONF_NAME, "").strip() or default_name,
                data=data,
            )

        schema = vol.Schema({vol.Optional(CONF_NAME, default=default_name): str})
        return self.async_show_form(
            step_id="zeroconf_confirm",
            data_schema=schema,
            description_placeholders={
                "host": self._discovered_host,
                "model": default_name,
            },
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Allow updating the projector's IP address or HTTP port."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = int(user_input.get(CONF_PORT, DEFAULT_PORT))
            try:
                await self._async_validate_host(host, port)
            except LuminaGoOfflineError:
                errors["base"] = "cannot_connect"
            except LuminaGoError:
                errors["base"] = "unknown"
            else:
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates={CONF_HOST: host, CONF_PORT: port},
                )

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=entry.data.get(CONF_HOST, "")): str,
                vol.Optional(
                    CONF_PORT, default=entry.data.get(CONF_PORT, DEFAULT_PORT)
                ): vol.All(int, vol.Range(min=1, max=65535)),
            }
        )
        return self.async_show_form(
            step_id="reconfigure", data_schema=schema, errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return LuminaGoOptionsFlow()


class LuminaGoOptionsFlow(OptionsFlow):
    """Configure optional ADB-over-TLS telemetry, custom apps, and power-on entity."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        opts = self.config_entry.options

        if user_input is not None:
            adb_enabled = bool(user_input.get(CONF_ADB_ENABLED, False))
            key_pem = (user_input.get(CONF_ADB_PRIVATE_KEY) or "").strip()
            custom_apps = user_input.get(CONF_CUSTOM_APPS) or ""
            ir_addr = (
                user_input.get(CONF_IR_NEC_ADDRESS) or DEFAULT_IR_NEC_ADDRESS
            ).strip()
            ir_cmd = (
                user_input.get(CONF_IR_NEC_COMMAND) or DEFAULT_IR_NEC_COMMAND
            ).strip()

            if adb_enabled:
                if not key_pem:
                    errors[CONF_ADB_PRIVATE_KEY] = "adb_key_required"
                else:
                    try:
                        validate_private_key_pem(key_pem)
                    except AdbTlsAuthError:
                        errors[CONF_ADB_PRIVATE_KEY] = "invalid_adb_key"

            if not _validate_custom_apps_input(custom_apps):
                errors[CONF_CUSTOM_APPS] = "invalid_custom_apps"

            if _parse_hex_int(ir_addr, 0xFFFF) is None:
                errors[CONF_IR_NEC_ADDRESS] = "invalid_ir_code"
            if _parse_hex_int(ir_cmd, 0xFF) is None:
                errors[CONF_IR_NEC_COMMAND] = "invalid_ir_code"

            if not errors:
                cleaned = {
                    CONF_ADB_ENABLED: adb_enabled,
                    CONF_ADB_PORT: int(user_input.get(CONF_ADB_PORT, DEFAULT_ADB_PORT)),
                    CONF_ADB_PRIVATE_KEY: key_pem,
                    CONF_CUSTOM_APPS: custom_apps.strip(),
                    CONF_IR_EMITTER: user_input.get(CONF_IR_EMITTER) or "",
                    CONF_IR_NEC_ADDRESS: ir_addr,
                    CONF_IR_NEC_COMMAND: ir_cmd,
                    CONF_POWER_ON_ENTITY: user_input.get(CONF_POWER_ON_ENTITY) or "",
                }
                return self.async_create_entry(data=cleaned)

        current = user_input if user_input is not None else opts
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_ADB_ENABLED,
                    default=bool(current.get(CONF_ADB_ENABLED, False)),
                ): bool,
                vol.Optional(
                    CONF_ADB_PORT,
                    default=int(current.get(CONF_ADB_PORT, DEFAULT_ADB_PORT)),
                ): vol.All(int, vol.Range(min=1, max=65535)),
                vol.Optional(
                    CONF_ADB_PRIVATE_KEY,
                    description={
                        "suggested_value": current.get(CONF_ADB_PRIVATE_KEY, "")
                    },
                ): selector.TextSelector(selector.TextSelectorConfig(multiline=True)),
                vol.Optional(
                    CONF_CUSTOM_APPS,
                    description={"suggested_value": current.get(CONF_CUSTOM_APPS, "")},
                ): selector.TextSelector(selector.TextSelectorConfig(multiline=True)),
                vol.Optional(
                    CONF_IR_EMITTER,
                    description={
                        "suggested_value": current.get(CONF_IR_EMITTER) or None
                    },
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(
                        domain="infrared", device_class="emitter"
                    )
                ),
                vol.Optional(
                    CONF_IR_NEC_ADDRESS,
                    default=current.get(CONF_IR_NEC_ADDRESS, DEFAULT_IR_NEC_ADDRESS),
                ): str,
                vol.Optional(
                    CONF_IR_NEC_COMMAND,
                    default=current.get(CONF_IR_NEC_COMMAND, DEFAULT_IR_NEC_COMMAND),
                ): str,
                vol.Optional(
                    CONF_POWER_ON_ENTITY,
                    description={
                        "suggested_value": current.get(CONF_POWER_ON_ENTITY) or None
                    },
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(
                        domain=["script", "button", "switch", "input_button"]
                    )
                ),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)
