"""Unit tests for pure-Python ADB-over-TLS client and telemetry parser."""

from __future__ import annotations

import asyncio
import datetime
import os
import ssl
import tempfile

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from custom_components.lumina_go.adb_tls import (
    A_CLSE,
    A_CNXN,
    A_OKAY,
    A_OPEN,
    A_STLS,
    A_STLS_VERSION,
    A_VERSION,
    A_WRTE,
    AdbTlsAuthError,
    AdbTlsClient,
    AdbTlsError,
    _pack_message,
    _read_message,
    parse_adb_poll_output,
    validate_private_key_pem,
)

SAMPLE_POLL_OUTPUT = """\
__VOL__
- STREAM_MUSIC:
   Muted: false
   Muted Internally: false
   Min: 0
   Max: 100
   streamVolume:35
   Current: 2 (speaker): 35, 400 (hdmi): 60
   Devices: speaker(2)
__BT__
1
__FOCUS__
  mCurrentFocus=Window{cc4172c u0 com.google.android.youtube.tv/.ShellActivity}
__MEDIA__
      package=com.google.android.youtube.tv
      active=true
      state=PlaybackState {state=PLAYING(3), position=52343, speed=1.0}
      metadata: size=5, description=Wait, What?!, Linus Tech Tips, null
      package=com.android.bluetooth
      active=false
      state=PlaybackState {state=ERROR(7), position=0}
      metadata: null
__POWER__
  mWakefulness=Awake
"""


def test_parse_adb_poll_output() -> None:
    """Verify parsing of audio, brightness, foreground app, playback, and power."""
    state = parse_adb_poll_output(SAMPLE_POLL_OUTPUT)
    assert state.volume_percent == 35
    assert state.muted is False
    assert state.audio_output == "speaker"
    assert state.bluetooth_enabled is True
    assert state.current_app == "com.google.android.youtube.tv"
    assert state.playback_state == "playing"
    assert state.media_title == "Wait, What?!"
    assert state.media_artist == "Linus Tech Tips"
    assert state.media_album is None
    assert state.media_position == 52
    assert state.wakefulness == "Awake"


def test_parse_adb_poll_output_paused_and_muted() -> None:
    """Verify paused playback and muted audio parsing."""
    raw = """\
__VOL__
- STREAM_MUSIC:
   Muted: true
   streamVolume:0
   Devices: hdmi(400)
__BT__
0
__FOCUS__
  mCurrentFocus=Window{1 u0 com.stremio.one/.MainActivity}
__MEDIA__
      state=PlaybackState {state=PAUSED(2), position=100}
__POWER__
  mWakefulness=Awake
"""
    state = parse_adb_poll_output(raw)
    assert state.volume_percent == 0
    assert state.muted is True
    assert state.audio_output == "hdmi"
    assert state.bluetooth_enabled is False
    assert state.current_app == "com.stremio.one"
    assert state.playback_state == "paused"


def test_validate_private_key_pem(generated_rsa_key_pem: str) -> None:
    """Verify valid and invalid PEM private keys."""
    validate_private_key_pem(generated_rsa_key_pem)
    with pytest.raises(AdbTlsAuthError):
        validate_private_key_pem("not a valid key")


async def test_launch_package_rejects_shell_injection(
    generated_rsa_key_pem: str,
) -> None:
    """Ensure package names with shell metacharacters are rejected before connecting."""
    client = AdbTlsClient("127.0.0.1", 5555, generated_rsa_key_pem)
    for bad in (
        "com.example; rm -rf /",
        "notapackage",
        "com.example$(id)",
        "",
    ):
        with pytest.raises(AdbTlsError, match="Invalid Android package"):
            await client.async_launch_package(bad)


def _make_server_ssl_context() -> tuple[ssl.SSLContext, list[str]]:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subj = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "fake-adbd")])
    now = datetime.datetime.now(datetime.UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subj)
        .issuer_name(subj)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=1))
        .sign(key, hashes.SHA256())
    )
    paths: list[str] = []
    with tempfile.NamedTemporaryFile(mode="wb", delete=False) as cf:
        cf.write(cert.public_bytes(serialization.Encoding.PEM))
        paths.append(cf.name)
    with tempfile.NamedTemporaryFile(mode="wb", delete=False) as kf:
        kf.write(
            key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            )
        )
        paths.append(kf.name)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.load_cert_chain(certfile=paths[0], keyfile=paths[1])
    return ctx, paths


async def test_adb_tls_stls_roundtrip(
    socket_enabled, generated_rsa_key_pem: str
) -> None:
    """Test full STLS -> TLS 1.3 -> CNXN -> shell roundtrip against a synthetic peer."""
    server_ctx, tmp_paths = _make_server_ssl_context()
    seen_commands: list[str] = []

    async def handle_peer(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        try:
            cmd, _a0, _a1, _data = await _read_message(reader)
            assert cmd == A_CNXN
            writer.write(_pack_message(A_STLS, A_STLS_VERSION, 0))
            await writer.drain()

            cmd, _a0, _a1, _data = await _read_message(reader)
            assert cmd == A_STLS
            await writer.start_tls(server_ctx)

            writer.write(_pack_message(A_CNXN, A_VERSION, 1024 * 1024, b"device::\x00"))
            await writer.drain()

            cmd, local_id, _a1, data = await _read_message(reader)
            assert cmd == A_OPEN
            service = data.rstrip(b"\x00").decode()
            seen_commands.append(service)
            remote_id = 42
            writer.write(_pack_message(A_OKAY, remote_id, local_id))
            writer.write(
                _pack_message(A_WRTE, remote_id, local_id, SAMPLE_POLL_OUTPUT.encode())
            )
            await writer.drain()
            # Read client OKAY for WRTE
            ack_cmd, _a0, _a1, _d = await _read_message(reader)
            assert ack_cmd == A_OKAY
            writer.write(_pack_message(A_CLSE, remote_id, local_id))
            await writer.drain()
        finally:
            writer.close()

    server = await asyncio.start_server(handle_peer, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    try:
        client = AdbTlsClient("127.0.0.1", port, generated_rsa_key_pem, timeout=5.0)
        state = await client.async_poll_state()
        assert state.volume_percent == 35
        assert state.bluetooth_enabled is True
        assert state.current_app == "com.google.android.youtube.tv"
        assert state.playback_state == "playing"
        assert len(seen_commands) == 1
        assert seen_commands[0].startswith("shell:")
    finally:
        server.close()
        await server.wait_closed()
        for p in tmp_paths:
            os.unlink(p)
