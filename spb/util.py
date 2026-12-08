"""Small, dependency-free helpers shared by the SPB modules."""

from __future__ import annotations

import json
import os
import re
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


class SPBError(Exception):
    """User-facing error; the server returns its message verbatim."""


# ---------------------------------------------------------------- ids / text

def new_id(length: int = 20) -> str:
    """Report object id: hex, no separators (matches what Desktop writes)."""
    return uuid.uuid4().hex[:length]


def as_name(value: str, what: str = "name") -> str:
    """Internal PBIR object name: letters, digits and underscore only."""
    cleaned = re.sub(r"[^0-9A-Za-z_]", "_", str(value or "").strip())
    cleaned = re.sub(r"_+", "_", cleaned).strip("_")
    if not cleaned:
        raise SPBError(f"Invalid {what}: {value!r}. Use letters, digits or underscore.")
    return cleaned


def escape_md(value: str) -> str:
    return str(value).replace("|", "\\|")


# ---------------------------------------------------------------- filesystem

def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def read_json(path: Path) -> Any:
    try:
        with path.open("r", encoding="utf-8-sig") as handle:
            return json.load(handle)
    except FileNotFoundError:
        raise SPBError(f"File not found: {path}")
    except json.JSONDecodeError as exc:
        raise SPBError(f"Invalid JSON in {path}: {exc}")


def write_json(path: Path, data: Any) -> None:
    """Atomic write: Power BI Desktop must never see a half-written file."""
    ensure_dir(path.parent)
    payload = json.dumps(data, indent=2, ensure_ascii=False)
    handle, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(payload + "\n")
        os.replace(tmp, path)
    except BaseException:
        with contextlib_suppress():
            os.unlink(tmp)
        raise


class contextlib_suppress:
    def __enter__(self) -> None:
        return None

    def __exit__(self, *exc: Any) -> bool:
        return True


def write_text(path: Path, text: str) -> None:
    ensure_dir(path.parent)
    handle, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name, suffix=".tmp")
    with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
        stream.write(text)
    os.replace(tmp, path)


def stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")[:-3]


# ---------------------------------------------------------------- numbers

def clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def num(value: Any, default: float = 0.0) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


def round2(value: float) -> float:
    return round(float(value), 2)


# ---------------------------------------------------------------- colors

HEX_RE = re.compile(r"^#?([0-9a-fA-F]{6}|[0-9a-fA-F]{3})$")


def norm_hex(value: str) -> str:
    """'#0f6cbd' / '0F6CBD' / '#fff' -> '#RRGGBB'."""
    match = HEX_RE.match(str(value or "").strip())
    if not match:
        raise SPBError(f"Invalid color {value!r}. Use hex like #0F6CBD or #FFF.")
    digits = match.group(1)
    if len(digits) == 3:
        digits = "".join(ch * 2 for ch in digits)
    return "#" + digits.upper()


def hex_to_rgb(value: str) -> tuple[int, int, int]:
    h = norm_hex(value).lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def rgb_to_hex(rgb: Iterable[float]) -> str:
    r, g, b = (int(clamp(round(float(c)), 0, 255)) for c in rgb)
    return f"#{r:02X}{g:02X}{b:02X}"


def mix(a: str, b: str, weight: float = 0.5) -> str:
    """Linear mix in sRGB. weight 0 -> a, 1 -> b."""
    ra, ga, ba = hex_to_rgb(a)
    rb, gb, bb = hex_to_rgb(b)
    w = clamp(weight, 0.0, 1.0)
    return rgb_to_hex((ra + (rb - ra) * w, ga + (gb - ga) * w, ba + (bb - ba) * w))


def lighten(color: str, amount: float = 0.1) -> str:
    return mix(color, "#FFFFFF", amount)


def darken(color: str, amount: float = 0.1) -> str:
    return mix(color, "#000000", amount)


def relative_luminance(color: str) -> float:
    def channel(value: int) -> float:
        c = value / 255.0
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = hex_to_rgb(color)
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast_ratio(fg: str, bg: str) -> float:
    l1, l2 = relative_luminance(fg), relative_luminance(bg)
    lighter, darker = max(l1, l2), min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)


def readable_on(bg: str, light: str = "#FFFFFF", dark: str = "#111827") -> str:
    """Pick the text color with the best contrast against bg."""
    return light if contrast_ratio(light, bg) >= contrast_ratio(dark, bg) else dark


def is_light(color: str) -> bool:
    return relative_luminance(color) > 0.5


def hsl_to_hex(h: float, s: float, light: float) -> str:
    h = h % 360

    def channel(p: float, q: float, t: float) -> float:
        if t < 0:
            t += 1
        if t > 1:
            t -= 1
        if t < 1 / 6:
            return p + (q - p) * 6 * t
        if t < 1 / 2:
            return q
        if t < 2 / 3:
            return p + (q - p) * (2 / 3 - t) * 6
        return p

    if s == 0:
        r = g = b = light
    else:
        q = light * (1 + s) if light < 0.5 else light + s - light * s
        p = 2 * light - q
        r = channel(p, q, h / 360 + 1 / 3)
        g = channel(p, q, h / 360)
        b = channel(p, q, h / 360 - 1 / 3)
    return rgb_to_hex((r * 255, g * 255, b * 255))


def rgb_to_hsl(color: str) -> tuple[float, float, float]:
    r, g, b = (c / 255 for c in hex_to_rgb(color))
    high, low = max(r, g, b), min(r, g, b)
    light = (high + low) / 2
    if high == low:
        return 0.0, 0.0, light
    delta = high - low
    sat = delta / (2 - high - low) if light > 0.5 else delta / (high + low)
    if high == r:
        hue = ((g - b) / delta) % 6
    elif high == g:
        hue = (b - r) / delta + 2
    else:
        hue = (r - g) / delta + 4
    return hue * 60, sat, light
