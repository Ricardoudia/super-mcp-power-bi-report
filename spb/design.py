"""Design system: tokens, palettes, theme generation and visual styling.

This is the layer the other Power BI MCP servers do not have. A report is only
"professional" if a handful of decisions are made once and applied everywhere:
one palette, one type scale, one spacing grid, one container treatment. Those
decisions live here as *tokens*, and every build/format operation reads them.
"""

from __future__ import annotations

import copy
from typing import Any

from .util import (
    SPBError,
    contrast_ratio,
    darken,
    hsl_to_hex,
    is_light,
    lighten,
    mix,
    norm_hex,
    readable_on,
    rgb_to_hsl,
)

THEME_SCHEMA_VERSION = "1.0"

# ---------------------------------------------------------------- tokens

def base_tokens() -> dict[str, Any]:
    return {
        "name": "Custom",
        "mode": "light",
        "palette": {
            "primary": "#0F6CBD",
            "accent": "#E8A33D",
            "data": [],
            "bg": "#FFFFFF",
            "surface": "#F7F9FC",
            "text": "#111827",
            "muted": "#5B6B7C",
            "grid": "#DCE3EB",
            "good": "#1E8E5A",
            "warn": "#B7791F",
            "bad": "#C0392B",
        },
        "type": {
            "family": "Segoe UI",
            "title": 14,
            "subtitle": 11,
            "body": 10,
            "caption": 9,
            "kpi": 22,
            "weightTitle": 600,
        },
        "space": {
            "margin": 24,
            "gutter": 16,
            "radius": 8,
            "headerH": 60,
            "kpiH": 104,
            "chartH": 228,
            "tableH": 200,
            "insightH": 62,
        },
        "canvas": {"width": 1280, "height": 720, "preset": "16:9"},
    }


def _derive_data_colors(primary: str, accent: str, mode: str) -> list[str]:
    """A 6-colour categorical ramp that stays distinguishable on the canvas.

    Slot 0 is the brand colour itself: a report whose charts do not use the
    brand colour is not on-brand, no matter how pretty the ramp is.
    """
    hue, sat, light = rgb_to_hsl(primary)
    dark = mode == "dark"
    base_sat = 0.68 if dark else 0.72
    base_light = 0.62 if dark else 0.40
    offsets = [80, 140, 200, 260, 320]
    ramp: list[str] = [norm_hex(primary)]
    for index, offset in enumerate(offsets):
        h = (hue + offset) % 360
        l = base_light + (0.07 if index % 2 else -0.02)
        ramp.append(hsl_to_hex(h, base_sat, max(0.28, min(0.62, l))))
    # The brand accent earns slot 1 — it is the colour people expect to see twice.
    ramp[1] = norm_hex(accent)
    return ramp


def build_tokens(
    primary: str,
    accent: str | None = None,
    mode: str = "light",
    name: str = "Custom",
    family: str = "Segoe UI",
) -> dict[str, Any]:
    tokens = base_tokens()
    primary = norm_hex(primary)
    accent = norm_hex(accent) if accent else hsl_to_hex((rgb_to_hsl(primary)[0] + 150) % 360, 0.62, 0.55)
    dark = mode == "dark"

    bg = "#0E1116" if dark else "#E4E9F2"
    # White cards on a grey canvas: the surface contrast is what makes a
    # dashboard read as designed instead of "everything is one pale box".
    surface = "#171D24" if dark else "#FFFFFF"
    text = "#E6EDF3" if dark else "#0B1220"
    muted = "#9AA7B4" if dark else "#48566B"
    if contrast_ratio(muted, bg) < 4.5:
        muted = readable_on(bg, "#AEB9C5", "#41506A")
    grid = mix(bg, text, 0.20 if dark else 0.18)

    tokens.update(
        {
            "name": name,
            "mode": mode,
            "palette": {
                "primary": primary if not dark else lighten(primary, 0.18),
                "accent": accent,
                "data": _derive_data_colors(primary, accent, mode),
                "bg": bg,
                "surface": surface,
                "text": text,
                "muted": muted,
                "grid": grid,
                "good": "#34D399" if dark else "#1E8E5A",
                "warn": "#FBBF24" if dark else "#B7791F",
                "bad": "#F87171" if dark else "#C0392B",
            },
            "type": {**tokens["type"], "family": family},
            "canvas": {**tokens["canvas"], "background": bg},
        }
    )
    return tokens


# ---------------------------------------------------------------- presets

_PRESETS: dict[str, dict[str, Any]] = {
    "corporate_light": {
        "label": "Corporate Light",
        "why": "White canvas, blue brand, generous whitespace. The safe default for a business audience.",
        "primary": "#0F6CBD",
        "accent": "#E8A33D",
        "mode": "light",
    },
    "corporate_dark": {
        "label": "Corporate Dark",
        "why": "Dark canvas for NOC / trading-floor screens; lifted data colours keep contrast legal.",
        "primary": "#4DA3FF",
        "accent": "#F2B24B",
        "mode": "dark",
    },
    "executive": {
        "label": "Executive",
        "why": "Navy + muted gold, no decoration, big numbers. Board pack energy.",
        "primary": "#16324F",
        "accent": "#C8A45C",
        "mode": "light",
    },
    "editorial": {
        "label": "Editorial",
        "why": "Warm paper background and a serif face — reads like a printed report.",
        "primary": "#1F3A5F",
        "accent": "#C4622D",
        "mode": "light",
        "family": "Georgia",
    },
    "warm_pastel": {
        "label": "Warm Pastel",
        "why": "Cream canvas, big rounded white cards, soft shadow and a pastel data ramp — the friendly product look.",
        "primary": "#2F7F6F",
        "accent": "#E79A6C",
        "mode": "light",
        "override": {
            "palette": {
                "bg": "#F4F1EC",
                "surface": "#FFFFFF",
                "text": "#1E1B16",
                "muted": "#6B6259",
                "grid": "#E7E0D5",
                "data": ["#2F7F6F", "#E79A6C", "#B57BA6", "#D9A94E", "#6E93C8", "#8E7BB8"],
            },
            "space": {"radius": 18, "margin": 28, "gutter": 18, "headerH": 76},
            "type": {"title": 14, "kpi": 24},
            "shadow": True,
            "border": False,
            "kpis_tinted": True,
        },
    },
    "minimal": {
        "label": "Minimal",
        "why": "Near-monochrome, one accent. Lets the data be the only colour on the page.",
        "primary": "#111827",
        "accent": "#2563EB",
        "mode": "light",
    },
}

PRESET_NAMES = sorted(_PRESETS)


def preset_tokens(name: str) -> dict[str, Any]:
    key = str(name or "").strip().lower()
    if key not in _PRESETS:
        raise SPBError(f"Unknown design system {name!r}. Available: {', '.join(PRESET_NAMES)}")
    spec = _PRESETS[key]
    tokens = build_tokens(
        primary=spec["primary"],
        accent=spec["accent"],
        mode=spec["mode"],
        name=spec["label"],
        family=spec.get("family", "Segoe UI"),
    )
    if spec.get("override"):
        tokens = merge_tokens(tokens, spec["override"])
    tokens["id"] = key
    tokens["why"] = spec["why"]
    return tokens


def list_presets() -> list[dict[str, Any]]:
    out = []
    for key in PRESET_NAMES:
        tokens = preset_tokens(key)
        out.append(
            {
                "id": key,
                "name": tokens["name"],
                "mode": tokens["mode"],
                "why": tokens["why"],
                "primary": tokens["palette"]["primary"],
                "accent": tokens["palette"]["accent"],
                "background": tokens["palette"]["bg"],
            }
        )
    return out


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = copy.deepcopy(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(result.get(key), dict):
            result[key] = _deep_merge(result[key], value)
        else:
            result[key] = copy.deepcopy(value)
    return result


def merge_tokens(base: dict[str, Any], override: dict[str, Any] | None) -> dict[str, Any]:
    """Deep-merge a partial token override onto a complete token set."""
    result = _deep_merge(base, override or {})
    for section in ("palette", "type", "space", "canvas"):
        result.setdefault(section, {})
    palette = result["palette"]
    for color_key in ("primary", "accent", "bg", "surface", "text", "muted", "grid", "good", "warn", "bad"):
        if color_key in palette and palette[color_key]:
            palette[color_key] = norm_hex(palette[color_key])
    palette["data"] = [norm_hex(c) for c in palette.get("data") or []] or _derive_data_colors(
        palette["primary"], palette["accent"], result.get("mode", "light")
    )
    # Keep body text readable no matter what override arrived.
    if contrast_ratio(palette["text"], palette["bg"]) < 4.5:
        palette["text"] = readable_on(palette["bg"])
    return result


def default_tokens(name: str = "corporate_light") -> dict[str, Any]:
    return preset_tokens(name)


# ---------------------------------------------------------------- theme

def _solid(color: str) -> dict[str, Any]:
    return {"solid": {"color": norm_hex(color)}}


def theme_from_tokens(tokens: dict[str, Any]) -> dict[str, Any]:
    palette = tokens["palette"]
    typo = tokens["type"]
    family = typo["family"]
    return {
        "$schema": "https://raw.githubusercontent.com/microsoft/powerbi-desktop-samples/main/Report%20Theme%20JSON%20Schema/reportThemeSchema-2.114.json",
        "name": f"SPB {tokens.get('name', 'Custom')}",
        "dataColors": palette["data"],
        "background": palette["bg"],
        "foreground": palette["text"],
        "tableAccent": palette["primary"],
        "good": palette["good"],
        "neutral": palette["warn"],
        "bad": palette["bad"],
        "textClasses": {
            "callout": {"fontFace": family, "fontSize": typo["kpi"], "color": palette["text"]},
            "title": {"fontFace": family, "fontSize": typo["title"], "color": palette["text"]},
            "header": {"fontFace": family, "fontSize": typo["subtitle"], "color": palette["muted"]},
            "label": {"fontFace": family, "fontSize": typo["body"], "color": palette["text"]},
        },
        "visualStyles": {
            "*": {
                "*": {
                    "background": [{"show": True, "color": _solid(palette["surface"]), "transparency": 0}],
                    "border": [{"show": True, "color": _solid(palette["grid"]), "radius": tokens["space"]["radius"]}],
                    "dropShadow": [{"show": False}],
                    "visualHeader": [{"show": False}],
                    "title": [
                        {
                            "show": True,
                            "fontColor": _solid(palette["text"]),
                            "fontSize": typo["title"],
                            "fontFamily": family,
                            "alignment": "left",
                            "background": _solid(palette["surface"]),
                        }
                    ],
                }
            },
            "page": {
                "*": {
                    "background": [{"color": _solid(palette["bg"]), "transparency": 0}],
                    "outspace": [{"color": _solid(mix(palette["bg"], "#000000", 0.06)), "transparency": 0}],
                }
            },
        },
    }


# ---------------------------------------------------------------- visual styling

def _literal(value: Any) -> dict[str, Any]:
    return {"expr": {"Literal": {"Value": value}}}


def _bool(value: bool) -> dict[str, Any]:
    return _literal("true" if value else "false")


def _string(value: str) -> dict[str, Any]:
    return _literal("'" + str(value).replace("'", "''") + "'")


def _number(value: float) -> dict[str, Any]:
    return _literal(f"{float(value):g}D")


def _color(value: str) -> dict[str, Any]:
    """Colors inside visual objects are expression string literals ('#RRGGBB')."""
    return {"expr": {"Literal": {"Value": "'" + norm_hex(value) + "'"}}}


def style_visual(visual: dict[str, Any], tokens: dict[str, Any], title: str | None = None) -> dict[str, Any]:
    """Apply the container treatment (title, surface, border, no header)."""
    palette, typo, space = tokens["palette"], tokens["type"], tokens["space"]
    container = visual.setdefault("visual", {}).setdefault("visualContainerObjects", {})

    title_text = title if title is not None else _current_title(visual)
    title_block: dict[str, Any] = {
        "show": _bool(bool(title_text)),
        "fontColor": {"solid": {"color": _color(palette["text"])}},
        "fontSize": _number(typo["title"]),
        "alignment": _literal("left"),
        "background": {"solid": {"color": _color(palette["surface"])}},
    }
    if title_text:
        title_block["text"] = _string(title_text)

    container["title"] = [{"properties": title_block}]
    container["background"] = [
        {"properties": {"show": _bool(True), "color": {"solid": {"color": _color(palette["surface"])}}, "transparency": _number(0)}}
    ]
    container["border"] = [
        {
            "properties": {
                "show": _bool(bool(tokens.get("border", True))),
                "color": {"solid": {"color": _color(palette["grid"])}},
                "radius": _number(space["radius"]),
            }
        }
    ]
    if tokens.get("shadow"):
        container["dropShadow"] = [
            {
                "properties": {
                    "show": _bool(True),
                    "color": {"solid": {"color": _color("#1E1B16")}},
                    "transparency": _number(0.88),
                    "shadowBlur": _number(18),
                    "shadowDistance": _number(4),
                    "angle": _number(90),
                }
            }
        ]
    else:
        container["dropShadow"] = [{"properties": {"show": _bool(False)}}]
    container.setdefault("visualHeader", [{"properties": {"show": _bool(False)}}])
    # Power BI appends an automatic "measure by category" subtitle to custom
    # titles; the schema's object is `subTitle` (VisualContainerFormattingObjects).
    container["subTitle"] = [{"properties": {"show": _bool(False)}}]
    return visual


def _current_title(visual: dict[str, Any]) -> str:
    try:
        block = visual["visual"]["visualContainerObjects"]["title"][0]["properties"]["text"]["expr"]["Literal"]["Value"]
        return str(block).strip("'")
    except (KeyError, IndexError, TypeError):
        return ""


def style_page_background(page: dict[str, Any], tokens: dict[str, Any]) -> None:
    palette = tokens["palette"]
    page.setdefault("objects", {})["background"] = [
        {
            "properties": {
                "color": {"solid": {"color": _color(palette["bg"])}},
                "transparency": _number(0),
            }
        }
    ]
    page["objects"]["outspace"] = [
        {
            "properties": {
                "color": {"solid": {"color": _color(mix(palette["bg"], "#000000", 0.06))}},
                "transparency": _number(0),
            }
        }
    ]


def text_run(value: str, tokens: dict[str, Any], size: int, bold: bool = False, color: str | None = None) -> dict[str, Any]:
    palette = tokens["palette"]
    style: dict[str, Any] = {
        "fontSize": f"{size}pt",
        "fontFamily": tokens["type"]["family"],
        "color": color or palette["text"],
    }
    if bold:
        style["fontWeight"] = "bold"
    return {"value": value, "textStyle": style}


def text_visual(
    paragraphs: list[Any],
    alignment: str = "left",
) -> dict[str, Any]:
    """The inner `visual` block of a textbox.

    Accepts paragraphs already shaped as {"textRuns": [...]} dicts, or a bare
    list of text runs which gets wrapped.
    """
    normalized: list[dict[str, Any]] = []
    for paragraph in paragraphs:
        if isinstance(paragraph, dict):
            block = dict(paragraph)
            block.setdefault("horizontalTextAlignment", alignment)
            normalized.append(block)
        else:
            normalized.append({"textRuns": paragraph, "horizontalTextAlignment": alignment})
    return {
        "visualType": "textbox",
        "objects": {"general": [{"properties": {"paragraphs": normalized}}]},
    }


def is_dark(tokens: dict[str, Any]) -> bool:
    return not is_light(tokens["palette"]["bg"])


__all__ = [
    "PRESET_NAMES",
    "base_tokens",
    "build_tokens",
    "default_tokens",
    "is_dark",
    "list_presets",
    "merge_tokens",
    "preset_tokens",
    "style_page_background",
    "style_visual",
    "text_run",
    "text_visual",
    "theme_from_tokens",
]
