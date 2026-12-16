"""Constants for the Lumina Go integration."""

from __future__ import annotations

from datetime import timedelta
from typing import Final

DOMAIN: Final = "lumina_go"
DEFAULT_NAME: Final = "Lumina Go Projector"
DEFAULT_PORT: Final = 8899
DEFAULT_ADB_PORT: Final = 5555

SCAN_INTERVAL: Final = timedelta(seconds=10)
HTTP_TIMEOUT_SECONDS: Final = 5
ADB_TIMEOUT_SECONDS: Final = 5.0
ADB_BACKOFF_BASE_SECONDS: Final = 15.0
ADB_BACKOFF_MAX_SECONDS: Final = 120.0

# Observed timing on H726 / Lumina Go v3.0.0 hardware:
# - POWER displays a 15s on-screen countdown before dropping Wi-Fi/API.
# - Cold boot takes ~36-45s until :8899 answers.
SHUTDOWN_OPTIMISTIC_WINDOW: Final = timedelta(seconds=25)
BOOT_OPTIMISTIC_WINDOW: Final = timedelta(seconds=75)
BOOT_POLL_INTERVAL_SECONDS: Final = 4.0

# Config / options keys
CONF_ADB_ENABLED: Final = "adb_enabled"
CONF_ADB_PORT: Final = "adb_port"
CONF_ADB_PRIVATE_KEY: Final = "adb_private_key"
CONF_CUSTOM_APPS: Final = "custom_apps"
CONF_IR_EMITTER: Final = "ir_emitter"
CONF_IR_NEC_ADDRESS: Final = "ir_nec_address"
CONF_IR_NEC_COMMAND: Final = "ir_nec_command"
CONF_POWER_ON_ENTITY: Final = "power_on_entity"
CONF_MAC: Final = "mac"
CONF_UPNP_UDN: Final = "upnp_udn"

# Verified standard NEC (38 kHz) IR power code for Magcubic HY300 Pro (H726):
# 0x00FF14EB -> address 0x00, command 0x14.
DEFAULT_IR_NEC_ADDRESS: Final = "0x00"
DEFAULT_IR_NEC_COMMAND: Final = "0x14"
IR_NEC_MODULATION_HZ: Final = 38000

# Models with motorized focus hardware (matches Lumina Go web remote profile).
# On manual-focus models (e.g. h726-1), FOCUS_UP/FOCUS_DOWN trigger mirroring
# screens and AUTO_FOCUS enters optical calibration, wiping keystone alignment.
MOTORIZED_FOCUS_MODELS: Final[frozenset[str]] = frozenset({"h726-2", "s950-2"})

# Destructive / factory commands that must never be sent from Home Assistant.
BLOCKED_COMMANDS: Final[frozenset[str]] = frozenset(
    {
        "FACTORY_RESET",
        "FACTORY_TEST",
        "CLR_DATA",
        "STRESS_TEST",
        "PIC_TEST",
        "PIC_WHITE",
        "PIC_BLACK",
        "PIC_CLEAR",
        "PIC_LIGHT",
        "CALIBRATION",
        "BRC_PAIR",
    }
)

# Settings supported by POST /api/v1/setting -> {"setting": name, "value": int}
# Maps setting name -> (min_value, max_value).
SETTING_BOUNDS: Final[dict[str, tuple[int, int]]] = {
    "volume_percent": (0, 100),
    "brightness_percent": (0, 100),
    "digital_zoom": (0, 100),
    "sleep_timer": (0, 240),
    "brightness_mode": (0, 10),
    "color_temp_mode": (0, 10),
    "screen_ratio": (0, 10),
    "project_mode": (0, 10),
    "screen_saver": (0, 10),
}

# Toggles supported by POST /api/v1/toggle -> {"toggle": name, "enabled": bool}
# Intentionally excludes "wifi" to prevent locking out LAN control.
ALLOWED_TOGGLES: Final[frozenset[str]] = frozenset(
    {
        "bluetooth",
        "button_sound",
        "auto_keystone",
        "auto_focus",
        "auto_four_corner",
        "screen_recognition",
        "intelligent_obstacle",
        "auto_timezone",
        "hdmi_cec",
    }
)

# Targets supported by POST /api/v1/launch -> {"target": name}
ALLOWED_LAUNCH_TARGETS: Final[frozenset[str]] = frozenset(
    {
        "netflix",
        "youtube",
        "disney",
        "prime_video",
        "spotify",
        "hulu",
        "hbo_max",
        "apple_tv",
        "music",
        "video",
        "browser",
        "file_manager",
        "gallery",
        "camera",
        "settings",
        "wifi_settings",
        "bluetooth_settings",
        "display_settings",
        "zoom_in",
        "zoom_out",
        "sound_settings",
        "app_store",
        "app_manager",
        "eshare",
        "all_apps",
        "airplay",
        "miracast",
        "screencast",
        "usb",
        "input_source",
    }
)

ALLOWED_MOUSE_ACTIONS: Final[frozenset[str]] = frozenset(
    {"move", "click", "right_click", "scroll", "hscroll", "down", "up"}
)

# Default media_player sources backed by Lumina Go /api/v1/launch targets.
# Label -> launch target.
NATIVE_LAUNCH_SOURCES: Final[dict[str, str]] = {
    "HDMI / Input": "input_source",
    "YouTube": "youtube",
    "Netflix": "netflix",
    "Disney+": "disney",
    "Prime Video": "prime_video",
    "Spotify": "spotify",
    "HBO Max": "hbo_max",
    "Apple TV": "apple_tv",
    "AirPlay": "airplay",
    "Miracast": "miracast",
    "Screencast": "screencast",
    "USB": "usb",
    "Browser": "browser",
    "All Apps": "all_apps",
}

# Known Android package names for mapping ADB active app -> friendly source name.
KNOWN_PACKAGE_LABELS: Final[dict[str, str]] = {
    "com.google.android.youtube.tv": "YouTube",
    "com.google.android.youtube": "YouTube",
    "com.netflix.ninja": "Netflix",
    "com.netflix.mediaclient": "Netflix",
    "com.disney.disneyplus": "Disney+",
    "com.amazon.amazonvideo.livingroom": "Prime Video",
    "com.amazon.avod.thirdpartyclient": "Prime Video",
    "com.spotify.tv.android": "Spotify",
    "com.wbd.stream": "HBO Max",
    "com.hbo.hbonow": "HBO Max",
    "com.apple.atve.androidtv.appletv": "Apple TV",
    "com.android.chrome": "Browser",
    "com.mphotool.airplay": "AirPlay",
    "com.softwinner.miracastReceiver": "Miracast",
    "com.htc.magcubicos": "Home",
    "com.spocky.projengmenu": "Projectivy Launcher",
    "com.android.tv.settings": "Android Settings",
}
