"""Pure-Python asyncio ADB-over-TLS (STLS) client for Android 11+ devices.

Implements the Android Wireless Debugging STLS upgrade (TLS 1.3 with a paired
RSA client certificate) directly in Python without requiring an external
adb-server binary or container.
"""

from __future__ import annotations

import asyncio
import contextlib
import datetime
import hashlib
import os
import re
import ssl
import struct
import tempfile
from dataclasses import dataclass
from typing import Final

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPrivateKey
from cryptography.x509.oid import NameOID

from .const import ADB_TIMEOUT_SECONDS

A_CNXN: Final = 0x4E584E43
A_AUTH: Final = 0x48545541
A_OPEN: Final = 0x4E45504F
A_OKAY: Final = 0x59414B4F
A_CLSE: Final = 0x45534C43
A_WRTE: Final = 0x45545257
A_STLS: Final = 0x534C5453

A_VERSION: Final = 0x01000001
A_STLS_VERSION: Final = 0x01000000
A_MAXDATA: Final = 1024 * 1024

_PACKAGE_RE = re.compile(r"^[a-zA-Z][a-zA-Z0-9_]*(\.[a-zA-Z][a-zA-Z0-9_]*)+$")
_MAC_RE = re.compile(r"([0-9a-fA-F]{2}(?::[0-9a-fA-F]{2}){5})")
_FOCUS_RE = re.compile(r"u0\s+([a-zA-Z0-9_.]+)/")
_VOLUME_RE = re.compile(r"volume is\s+(\d+)\s+in range\s+\[(\d+)\.\.(\d+)\]")
_STREAM_VOLUME_RE = re.compile(r"streamVolume:\s*(\d+)")
_MUTED_RE = re.compile(r"Muted:\s*(true|false)", re.IGNORECASE)
_DEVICES_RE = re.compile(r"Devices:\s*([a-zA-Z0-9_]+)")
_PLAYBACK_RE = re.compile(
    r"PlaybackState\s*\{[^}]*state=([A-Z_]+)\((\d+)\)(?:[^}]*position=(-?\d+))?"
)
_METADATA_DESC_RE = re.compile(r"metadata:\s*size=\d+,\s*description=(.+)")
_WAKEFULNESS_RE = re.compile(r"mWakefulness=(\w+)")

_POLL_SHELL_COMMAND: Final = (
    "echo __VOL__; "
    "dumpsys audio | grep -A 8 '^- STREAM_MUSIC:'; "
    "echo __BT__; "
    "settings get global bluetooth_on; "
    "echo __FOCUS__; "
    "dumpsys window | grep -E 'mCurrentFocus|mFocusedApp' | head -n 4; "
    "echo __MEDIA__; "
    "dumpsys media_session "
    "| grep -E 'package=|active=|state=PlaybackState|metadata:' | head -n 40; "
    "echo __POWER__; "
    "dumpsys power | grep -m 1 'mWakefulness='"
)


class AdbTlsError(Exception):
    """Base error for ADB-over-TLS operations."""


class AdbTlsOfflineError(AdbTlsError):
    """ADB port is unreachable or timed out."""


class AdbTlsAuthError(AdbTlsError):
    """ADB peer rejected the client certificate / key (unpaired or revoked)."""


@dataclass(frozen=True, slots=True)
class AdbProjectorState:
    """State telemetry collected from the projector over ADB."""

    volume_percent: int | None = None
    muted: bool | None = None
    audio_output: str | None = None
    bluetooth_enabled: bool | None = None
    current_app: str | None = None
    playback_state: str | None = None
    media_title: str | None = None
    media_artist: str | None = None
    media_album: str | None = None
    media_position: int | None = None
    media_package: str | None = None
    wakefulness: str | None = None


def _pack_message(cmd: int, arg0: int, arg1: int, data: bytes = b"") -> bytes:
    crc = sum(data) & 0xFFFFFFFF
    return (
        struct.pack("<IIIIII", cmd, arg0, arg1, len(data), crc, cmd ^ 0xFFFFFFFF) + data
    )


async def _read_message(
    reader: asyncio.StreamReader,
) -> tuple[int, int, int, bytes]:
    header = await reader.readexactly(24)
    cmd, arg0, arg1, data_len, _crc, magic = struct.unpack("<IIIIII", header)
    if (cmd ^ 0xFFFFFFFF) != magic:
        raise AdbTlsError("Corrupted ADB frame magic")
    if data_len > A_MAXDATA:
        raise AdbTlsError(f"ADB frame too large: {data_len}")
    data = await reader.readexactly(data_len) if data_len else b""
    return cmd, arg0, arg1, data


def validate_private_key_pem(private_key_pem: str) -> None:
    """Validate that a string contains a loadable unencrypted RSA private key PEM."""
    raw = private_key_pem.strip().encode("utf-8")
    try:
        key = serialization.load_pem_private_key(raw, password=None)
    except Exception as err:
        raise AdbTlsAuthError(f"Invalid ADB private key PEM: {err}") from err
    if not isinstance(key, RSAPrivateKey):
        raise AdbTlsAuthError("ADB private key must be an RSA key")


def _build_ssl_context_sync(private_key_pem: str) -> ssl.SSLContext:
    """Create a TLS 1.3 client SSLContext with an X.509 cert signed by the ADB key."""
    raw = private_key_pem.strip().encode("utf-8")
    key = serialization.load_pem_private_key(raw, password=None)
    if not isinstance(key, RSAPrivateKey):
        raise AdbTlsAuthError("ADB private key must be an RSA key")

    subject = x509.Name(
        [
            x509.NameAttribute(NameOID.COUNTRY_NAME, "US"),
            x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Android"),
            x509.NameAttribute(NameOID.COMMON_NAME, "00"),
        ]
    )
    now = datetime.datetime.now(datetime.UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - datetime.timedelta(days=1))
        .not_valid_after(now + datetime.timedelta(days=3650))
        .sign(key, hashes.SHA256())
    )

    cert_pem = cert.public_bytes(serialization.Encoding.PEM)
    key_pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )

    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE

    cert_path: str | None = None
    key_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", delete=False, prefix="lumina_adb_c_"
        ) as cert_file:
            os.chmod(cert_file.name, 0o600)
            cert_file.write(cert_pem)
            cert_path = cert_file.name
        with tempfile.NamedTemporaryFile(
            mode="wb", delete=False, prefix="lumina_adb_k_"
        ) as key_file:
            os.chmod(key_file.name, 0o600)
            key_file.write(key_pem)
            key_path = key_file.name
        ctx.load_cert_chain(certfile=cert_path, keyfile=key_path)
    finally:
        for path in (cert_path, key_path):
            if path:
                with contextlib.suppress(OSError):
                    os.unlink(path)
    return ctx


def parse_adb_poll_output(raw: str) -> AdbProjectorState:
    """Parse the batched shell telemetry output into an AdbProjectorState."""
    sections: dict[str, str] = {}
    current_key: str | None = None
    buf: list[str] = []
    for line in raw.splitlines():
        stripped = line.strip()
        if stripped in ("__VOL__", "__BT__", "__FOCUS__", "__MEDIA__", "__POWER__"):
            if current_key is not None:
                sections[current_key] = "\n".join(buf)
            current_key = stripped
            buf = []
        elif current_key is not None:
            buf.append(line)
    if current_key is not None:
        sections[current_key] = "\n".join(buf)

    volume_percent: int | None = None
    muted: bool | None = None
    audio_output: str | None = None
    vol_sec = sections.get("__VOL__", "")
    if m_vol := _STREAM_VOLUME_RE.search(vol_sec):
        volume_percent = max(0, min(100, int(m_vol.group(1))))
    elif m_alt := _VOLUME_RE.search(vol_sec):
        val, lo, hi = int(m_alt.group(1)), int(m_alt.group(2)), int(m_alt.group(3))
        if hi > lo:
            volume_percent = round((val - lo) * 100 / (hi - lo))
    if m_mute := _MUTED_RE.search(vol_sec):
        muted = m_mute.group(1).lower() == "true"
    if m_dev := _DEVICES_RE.search(vol_sec):
        audio_output = m_dev.group(1).lower()

    bluetooth_enabled: bool | None = None
    bt_sec = sections.get("__BT__", "").strip()
    if bt_sec in ("0", "1"):
        bluetooth_enabled = bt_sec == "1"

    current_app: str | None = None
    focus_sec = sections.get("__FOCUS__", "")
    for line in focus_sec.splitlines():
        if ("mCurrentFocus" in line or "mFocusedApp" in line) and (
            m_focus := _FOCUS_RE.search(line)
        ):
            candidate = m_focus.group(1)
            if candidate != "null":
                current_app = candidate
                break

    playback_state: str | None = None
    media_title: str | None = None
    media_artist: str | None = None
    media_album: str | None = None
    media_position: int | None = None
    media_package: str | None = None

    media_sec = sections.get("__MEDIA__", "")
    sessions: list[dict[str, object]] = []
    cur_session: dict[str, object] | None = None
    for line in media_sec.splitlines():
        s = line.strip()
        if s.startswith("package="):
            if cur_session is not None:
                sessions.append(cur_session)
            cur_session = {"package": s.split("=", 1)[1].strip(), "active": False}
            continue
        if cur_session is None:
            cur_session = {"package": None, "active": False}
        if s == "active=true":
            cur_session["active"] = True
        elif s == "active=false":
            cur_session["active"] = False
        elif m_play := _PLAYBACK_RE.search(s):
            state_name = m_play.group(1).upper()
            if state_name in ("PLAYING", "BUFFERING", "FAST_FORWARDING", "REWINDING"):
                cur_session["state"] = "playing"
            elif state_name == "PAUSED":
                cur_session["state"] = "paused"
            elif state_name in ("STOPPED", "NONE"):
                cur_session["state"] = "stopped"
            pos_str = m_play.group(3)
            if pos_str is not None:
                pos_ms = int(pos_str)
                if pos_ms >= 0:
                    cur_session["position"] = pos_ms // 1000
        elif m_meta := _METADATA_DESC_RE.search(s):
            desc = m_meta.group(1).strip()
            parts = desc.rsplit(", ", 2)
            if len(parts) == 3:
                title, artist, album = (
                    None if p.strip().lower() == "null" or not p.strip() else p.strip()
                    for p in parts
                )
                cur_session["title"] = title
                cur_session["artist"] = artist
                cur_session["album"] = album
            elif desc and desc.lower() != "null":
                cur_session["title"] = desc
    if cur_session is not None:
        sessions.append(cur_session)

    # Prefer active session with playback state, falling back to any session with state.
    chosen: dict[str, object] | None = None
    for rank_active in (True, False):
        for preferred_state in ("playing", "paused", "stopped"):
            for sess in sessions:
                if (
                    bool(sess.get("active")) is rank_active
                    and sess.get("state") == preferred_state
                ):
                    chosen = sess
                    break
            if chosen is not None:
                break
        if chosen is not None:
            break

    if chosen is not None:
        playback_state = chosen.get("state")  # type: ignore[assignment]
        media_title = chosen.get("title")  # type: ignore[assignment]
        media_artist = chosen.get("artist")  # type: ignore[assignment]
        media_album = chosen.get("album")  # type: ignore[assignment]
        media_position = chosen.get("position")  # type: ignore[assignment]
        media_package = chosen.get("package")  # type: ignore[assignment]

    wakefulness: str | None = None
    power_sec = sections.get("__POWER__", "")
    if m_wake := _WAKEFULNESS_RE.search(power_sec):
        wakefulness = m_wake.group(1)

    return AdbProjectorState(
        volume_percent=volume_percent,
        muted=muted,
        audio_output=audio_output,
        bluetooth_enabled=bluetooth_enabled,
        current_app=current_app,
        playback_state=playback_state,
        media_title=media_title,
        media_artist=media_artist,
        media_album=media_album,
        media_position=media_position,
        media_package=media_package,
        wakefulness=wakefulness,
    )


class AdbTlsClient:
    """Self-contained pure-Python ADB-over-TLS client."""

    def __init__(
        self,
        host: str,
        port: int,
        private_key_pem: str,
        timeout: float = ADB_TIMEOUT_SECONDS,
    ) -> None:
        self._host = host
        self._port = port
        self._private_key_pem = private_key_pem
        self._timeout = timeout
        self._key_digest = hashlib.sha256(
            private_key_pem.strip().encode("utf-8")
        ).hexdigest()
        self._ssl_ctx: ssl.SSLContext | None = None
        self._lock = asyncio.Lock()

    async def _get_ssl_context(self) -> ssl.SSLContext:
        if self._ssl_ctx is None:
            self._ssl_ctx = await asyncio.to_thread(
                _build_ssl_context_sync, self._private_key_pem
            )
        return self._ssl_ctx

    async def _run_shell(self, command: str) -> str:
        """Open a short-lived ADB TLS connection and execute one shell command."""
        async with self._lock:
            ctx = await self._get_ssl_context()
            writer: asyncio.StreamWriter | None = None
            try:
                async with asyncio.timeout(self._timeout):
                    reader, writer = await asyncio.open_connection(
                        self._host, self._port
                    )
                    # 1. Send CNXN banner
                    writer.write(
                        _pack_message(
                            A_CNXN,
                            A_VERSION,
                            A_MAXDATA,
                            b"host::features=shell_v2,cmd,stat_v2\x00",
                        )
                    )
                    await writer.drain()

                    cmd, _a0, _a1, _data = await _read_message(reader)
                    if cmd == A_STLS:
                        writer.write(_pack_message(A_STLS, A_STLS_VERSION, 0))
                        await writer.drain()
                        await writer.start_tls(ctx)
                        cmd, _a0, _a1, _data = await _read_message(reader)

                    if cmd == A_AUTH:
                        raise AdbTlsAuthError(
                            "Device requested legacy AUTH; TLS pairing required"
                        )
                    if cmd != A_CNXN:
                        raise AdbTlsError(f"Unexpected ADB handshake cmd: {cmd:#x}")

                    # 2. Open shell stream
                    local_id = 1
                    service = f"shell:{command}\x00".encode()
                    writer.write(_pack_message(A_OPEN, local_id, 0, service))
                    await writer.drain()

                    output = bytearray()
                    while True:
                        cmd, a0, _a1, data = await _read_message(reader)
                        if cmd == A_OKAY:
                            continue
                        if cmd == A_WRTE:
                            output.extend(data)
                            writer.write(_pack_message(A_OKAY, local_id, a0))
                            await writer.drain()
                        elif cmd == A_CLSE:
                            writer.write(_pack_message(A_CLSE, local_id, a0))
                            await writer.drain()
                            break
                        else:
                            raise AdbTlsError(f"Unexpected ADB stream cmd: {cmd:#x}")

                    return output.decode("utf-8", errors="replace")
            except (TimeoutError, ConnectionRefusedError, OSError) as err:
                if isinstance(err, ssl.SSLError):
                    raise AdbTlsAuthError(
                        f"ADB TLS handshake failed (key unpaired or revoked): {err}"
                    ) from err
                raise AdbTlsOfflineError(
                    f"Cannot connect to ADB TLS at {self._host}:{self._port}: {err}"
                ) from err
            except asyncio.IncompleteReadError as err:
                raise AdbTlsAuthError(
                    "ADB peer closed connection during handshake (key not trusted?)"
                ) from err
            finally:
                if writer is not None:
                    writer.close()
                    with contextlib.suppress(OSError):
                        await writer.wait_closed()

    async def async_poll_state(self) -> AdbProjectorState:
        """Read volume, mute, brightness, active app, playback, and wakefulness."""
        raw = await self._run_shell(_POLL_SHELL_COMMAND)
        return parse_adb_poll_output(raw)

    async def async_launch_package(self, package: str) -> None:
        """Launch an installed Android app by strictly validated package name."""
        pkg = package.strip()
        if not _PACKAGE_RE.match(pkg):
            raise AdbTlsError(f"Invalid Android package name: {package!r}")
        await self._run_shell(
            f"monkey -p {pkg} -c android.intent.category.LAUNCHER 1 >/dev/null 2>&1"
        )

    async def async_set_volume(self, percent: int) -> None:
        """Set STREAM_MUSIC volume percentage (0..100)."""
        level = max(0, min(100, int(percent)))
        await self._run_shell(f"cmd media_session volume --stream 3 --set {level}")

    async def async_get_mac_address(self) -> str | None:
        """Read wlan0 MAC address for stable device identification."""
        raw = await self._run_shell(
            "cat /sys/class/net/wlan0/address 2>/dev/null || ip link show wlan0"
        )
        match = _MAC_RE.search(raw)
        return match.group(1).lower() if match else None
