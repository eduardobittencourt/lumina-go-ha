"""Test fixtures for Lumina Go integration."""

from __future__ import annotations

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from custom_components.lumina_go.api import LuminaDeviceInfo

SAMPLE_DEVICE_PAYLOAD = {
    "name": "rk3566_rgo",
    "model": "h726-1",
    "model_label": "H726 Standard",
    "version": "v3.0.0",
    "ip": "192.0.2.10",
    "ble_connections": 0,
    "capabilities": ["volume", "power", "mute", "input_source", "settings"],
    "commands": [
        "NAV_UP",
        "NAV_DOWN",
        "NAV_LEFT",
        "NAV_RIGHT",
        "NAV_OK",
        "NAV_BACK",
        "NAV_HOME",
        "NAV_MENU",
        "SETTINGS",
        "VOL_UP",
        "VOL_DOWN",
        "VOL_MUTE",
        "POWER",
        "AUTO_FOCUS",
        "FOCUS_UP",
        "FOCUS_DOWN",
        "KEYSTONE",
        "ZOOM_IN",
        "ZOOM_OUT",
        "INPUT_SOURCE",
        "BT_SPEAKER",
        "TAKE_SCREENSHOT",
        "MEDIA_PLAY",
        "MEDIA_PAUSE",
        "MEDIA_STOP",
        "MEDIA_NEXT",
        "MEDIA_PREV",
        "FACTORY_RESET",
        "CLR_DATA",
    ],
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Enable loading custom_components/lumina_go in every test."""
    return


@pytest.fixture
def sample_device() -> LuminaDeviceInfo:
    """Return a typed LuminaDeviceInfo fixture."""
    return LuminaDeviceInfo.from_payload(SAMPLE_DEVICE_PAYLOAD)


@pytest.fixture(scope="session")
def generated_rsa_key_pem() -> str:
    """Generate a throwaway RSA-2048 private key PEM for tests."""
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode("utf-8")
