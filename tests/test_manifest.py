"""Validation tests for HACS and Hassfest repository metadata."""

from __future__ import annotations

import json
import struct
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INTEGRATION_DIR = ROOT / "custom_components" / "lumina_go"


def _flatten_keys(data: dict, prefix: str = "") -> set[str]:
    keys: set[str] = set()
    for key, value in data.items():
        path = f"{prefix}.{key}" if prefix else key
        if isinstance(value, dict):
            keys |= _flatten_keys(value, path)
        else:
            keys.add(path)
    return keys


def _png_dimensions(path: Path) -> tuple[int, int]:
    header = path.read_bytes()[:33]
    assert header[:8] == b"\x89PNG\r\n\x1a\n"
    assert header[8:16] == b"\x00\x00\x00\x0dIHDR"
    return struct.unpack(">II", header[16:24])


def test_manifest_keys_sorted_and_complete() -> None:
    """Hassfest requires domain, name, then alphabetical keys; HACS needs metadata."""
    manifest = json.loads(
        (INTEGRATION_DIR / "manifest.json").read_text(encoding="utf-8")
    )
    keys = list(manifest.keys())
    expected_order = ["domain", "name"] + sorted(
        k for k in keys if k not in ("domain", "name")
    )
    assert keys == expected_order

    for required in (
        "domain",
        "name",
        "codeowners",
        "documentation",
        "iot_class",
        "issue_tracker",
        "version",
    ):
        assert manifest.get(required), f"Missing required manifest key: {required}"

    assert manifest["domain"] == INTEGRATION_DIR.name


def test_hacs_json_valid() -> None:
    """Ensure hacs.json exists and defines a non-empty name."""
    hacs = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))
    assert isinstance(hacs.get("name"), str) and hacs["name"].strip()


def test_brand_images_match_hassfest_rules() -> None:
    """Brand folder must only contain allowed PNG assets with required dimensions."""
    brand_dir = INTEGRATION_DIR / "brand"
    files = {p.name for p in brand_dir.iterdir() if p.is_file()}
    assert "icon.png" in files
    assert files <= {
        "icon.png",
        "logo.png",
        "icon@2x.png",
        "logo@2x.png",
        "dark_icon.png",
        "dark_logo.png",
        "dark_icon@2x.png",
        "dark_logo@2x.png",
    }
    assert _png_dimensions(brand_dir / "icon.png") == (256, 256)
    if "icon@2x.png" in files:
        assert _png_dimensions(brand_dir / "icon@2x.png") == (512, 512)


def test_translations_match_strings() -> None:
    """All translation files must match strings.json keys."""
    strings = json.loads((INTEGRATION_DIR / "strings.json").read_text(encoding="utf-8"))
    expected_keys = _flatten_keys(strings)
    translations_dir = INTEGRATION_DIR / "translations"
    translation_files = sorted(translations_dir.glob("*.json"))
    assert translation_files
    for path in translation_files:
        data = json.loads(path.read_text(encoding="utf-8"))
        assert _flatten_keys(data) == expected_keys, f"Key mismatch in {path.name}"
