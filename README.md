<p align="center">
  <img src="custom_components/lumina_go/brand/icon.png" alt="Lumina Go" width="128" height="128" />
</p>

<h1 align="center">Lumina Go for Home Assistant</h1>

<p align="center">Local, self-contained Home Assistant integration for smart projectors running <strong>Lumina Go</strong> (such as Magcubic HY300 Pro / H726 Standard).</p>

[![CI](https://github.com/eduardobittencourt/lumina-go-ha/actions/workflows/ci.yml/badge.svg)](https://github.com/eduardobittencourt/lumina-go-ha/actions/workflows/ci.yml)
[![HACS validation](https://github.com/eduardobittencourt/lumina-go-ha/actions/workflows/validate.yml/badge.svg)](https://github.com/eduardobittencourt/lumina-go-ha/actions/workflows/validate.yml)
[![License MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)

## Features

- **100% local, zero cloud:** communicates directly with the projector's built-in Lumina Go HTTP API on port `8899`.
- **Automatic Zeroconf discovery:** detects `_luminago._tcp.local.` projectors on the LAN automatically.
- **Full local API support:**
  - `media_player` with power off (handling the 15s on-screen shutdown countdown), absolute volume (`0–100%` via `/api/v1/setting`), volume step, mute, media transport, and built-in `/api/v1/launch` sources (`HDMI / Input`, `YouTube`, `Netflix`, `Disney+`, `Prime Video`, `Spotify`, `HBO Max`, `Apple TV`, `AirPlay`, `Miracast`, `Screencast`, `USB`, `Browser`, `All Apps`).
  - `switch` for Bluetooth (`/api/v1/toggle`, reflecting real `bluetooth_on` state when ADB-over-TLS is enabled).
  - `remote` with allowlisted commands, `long_press` support (`hold_secs`), and a strict blocklist preventing factory/reset commands (and blocking motorized-focus commands on manual-focus models like `h726-1`).
  - `button` entities for input source, Bluetooth speaker mode, screenshot, and settings (plus focus controls automatically exposed only on motorized-focus models `h726-2` / `s950-2`).
  - `text` entity to type directly into focused search/login fields (`/api/v1/text`).
- **Optional self-contained ADB-over-TLS (`STLS`):**
  - Pure-Python TLS 1.3 ADB client — **no external `adb-server` container or add-on required**.
  - Adds ground-truth volume, mute, Bluetooth state, audio output, active app, playback state (`playing`/`paused`/`idle`), and launching arbitrary user-configured Android packages.
- **Native Home Assistant `infrared` Power On:** because H726/HY300 projectors cut Wi-Fi and BLE on shutdown, simply pick any Home Assistant `infrared` emitter entity in Options — the integration encodes and sends the projector's NEC Power signal (`0x00` / `0x14`, customizable) via `infrared.async_send_command` with zero manual scripts. Also supports an optional fallback `script`, `button`, `switch`, or `input_button`.

## Installation

[![Open in HACS](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=eduardobittencourt&repository=lumina-go-ha&category=integration)

1. Open **HACS** using the button above (or add this repository manually in HACS as an Integration) and download the latest release.
2. Restart Home Assistant.
3. Add **Lumina Go** from **Settings → Devices & Services** (or confirm the Zeroconf discovery card).

For manual installation, copy `custom_components/lumina_go` into your Home Assistant `config/custom_components/` directory and restart.

## Development & Testing

```bash
uv venv .venv --python 3.14
uv pip install --python .venv/bin/python pytest-homeassistant-custom-component==0.13.375 infrared-protocols==10.1.0 ruff==0.17.5 bandit==1.9.4
.venv/bin/pytest
.venv/bin/ruff check .
.venv/bin/bandit -r custom_components/lumina_go
```

## License and attribution

Original code is MIT licensed — see [LICENSE](LICENSE).

Lumina Go and Hotack names and artwork belong to Chengdu Hotack Technology Co.,
Ltd. and their respective owners; see
[brand assets](custom_components/lumina_go/BRAND_ASSETS.md) and
[NOTICE](NOTICE). This independent community project is not affiliated with or
endorsed by Lumina Go, Chengdu Hotack Technology Co., Ltd., Magcubic, or Home
Assistant.
