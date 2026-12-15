# Lumina Go for Home Assistant

Local, self-contained Home Assistant integration for smart projectors running **Lumina Go** (such as Magcubic HY300 Pro / H726 Standard).

## Features

- **100% local, zero cloud:** communicates directly with the projector's built-in Lumina Go HTTP API on port `8899`.
- **Automatic Zeroconf discovery:** detects `_luminago._tcp.local.` projectors on the LAN automatically.
- **Full local API support:**
  - `media_player` with power off (handling the 15s on-screen shutdown countdown), absolute volume (`0–100%` via `/api/v1/setting`), volume step, mute, media transport, and built-in `/api/v1/launch` sources (`HDMI / Input`, `YouTube`, `Netflix`, `Disney+`, `Prime Video`, `Spotify`, `HBO Max`, `Apple TV`, `AirPlay`, `Miracast`, `Screencast`, `USB`, `Browser`, `All Apps`).
  - `number` for display brightness (`0–100%` via `/api/v1/setting`).
  - `switch` for projector toggles (`/api/v1/toggle`: Auto Keystone, Auto Focus, HDMI-CEC, Bluetooth, Button Sound, Obstacle Avoidance, Screen Alignment).
  - `remote` with allowlisted commands, `long_press` support (`hold_secs`), and a strict blocklist preventing factory/reset commands.
  - `button` entities for focus, keystone, zoom, input source, Bluetooth speaker mode, screenshot, and settings.
  - `text` entity to type directly into focused search/login fields (`/api/v1/text`).
- **Optional self-contained ADB-over-TLS (`STLS`):**
  - Pure-Python TLS 1.3 ADB client — **no external `adb-server` container or add-on required**.
  - Adds ground-truth volume, mute, brightness, audio output, active app, playback state (`playing`/`paused`/`idle`), and launching arbitrary user-configured Android packages.
- **Pluggable power-on:** because H726/HY300 projectors cut Wi-Fi and BLE on shutdown, you can optionally link any Home Assistant `script`, `button`, `switch`, or `input_button` (e.g., an IR blaster or smart plug) in Options to enable `turn_on`.

## Installation

1. Copy `custom_components/lumina_go` into your Home Assistant `config/custom_components/` directory (or install as a custom repository in HACS).
2. Restart Home Assistant.
3. Add **Lumina Go** from **Settings → Devices & Services** (or confirm the Zeroconf discovery card).

## Development & Testing

```bash
uv venv .venv --python 3.14
uv pip install --python .venv/bin/python pytest-homeassistant-custom-component==0.13.375 ruff==0.17.5 bandit==1.9.4
.venv/bin/pytest
.venv/bin/ruff check .
.venv/bin/bandit -r custom_components/lumina_go
```

## License

MIT — see [LICENSE](LICENSE).
