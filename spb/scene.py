"""Scene renderer: a declarative page background becomes HTML/CSS.

A scene is data, not code:

    {
      "base": "#F4F5F3" | {"angle": 135, "stops": [{"at": 0, "color": "token:bg"}, ...]},
      "layers": [
        {"type": "linear", "angle": 90, "stops": [...]},
        {"type": "mesh", "blobs": [{"x": 10, "y": 20, "r": 40, "color": "token:primary"}]},
        {"type": "rect", "rect": {...}, "radius": 16, "fill": "token:surface", "shadow": True},
        {"type": "blob", "rect": {...}, "radius": "50% 50% 45% 55% / 60% 55% 45% 40%", "fill": "#FDE9D9"},
        {"type": "glow", "x": 80, "y": 10, "r": 30, "color": "token:primary", "opacity": .25},
        {"type": "grain", "opacity": .06},
        {"type": "text", "x": 24, "y": 18, "text": "Analytics", "size": 22, "weight": 700},
        {"type": "line", "x1": 24, "y1": 60, "x2": 600, "y2": 60, "color": "token:grid"}
      ],
      "slots": {"kpi1": {"x": 24, "y": 90, "width": 200, "height": 90,
                          "frame": {"fill": "token:surface", "radius": 12, "padding": 12}}}
    }

`render_scene()` turns that into full-bleed markup (100vw/100vh) that the chrome
layer measure carries. Colors accept `token:<name>` (palette keys or `data.<n>`).
No external assets: gradients, radii, data-URI noise only.
"""

from __future__ import annotations

import html as html_lib
from typing import Any

from .util import SPBError, mix, num

TOKEN_PREFIX = "token:"

_GRAIN = (
    # fully percent-encoded: no quotes or angle brackets leak into the style attr
    "url(\"data:image/svg+xml,%3Csvg%20xmlns=%27http://www.w3.org/2000/svg%27%20width=%27120%27%20height=%27120%27%3E"
    "%3Cfilter%20id=%27n%27%3E%3CfeTurbulence%20type=%27fractalNoise%27%20baseFrequency=%27.9%27%20numOctaves=%272%27/%3E"
    "%3C/filter%3E%3Crect%20width=%27120%27%20height=%27120%27%20filter=%27url(%23n)%27%20opacity=%27.55%27/%3E%3C/svg%3E\")"
)


def resolve_color(value: Any, tokens: dict[str, Any]) -> str:
    """`token:primary`, `token:data.1`, `token:surface`, plain colors."""
    if not isinstance(value, str):
        return str(value)
    if not value.startswith(TOKEN_PREFIX):
        return value
    key = value[len(TOKEN_PREFIX) :]
    palette = tokens.get("palette") or {}
    if key.startswith("data."):
        index = int(key[5:])
        colors = palette.get("data") or []
        if index >= len(colors):
            raise SPBError(f"token:data.{index} does not exist (palette has {len(colors)} data colors).")
        return str(colors[index])
    if key in palette:
        return str(palette[key])
    space = tokens.get("space") or {}
    if key in space:
        return str(space[key])
    raise SPBError(f"Unknown token '{key}'. Use palette keys (primary, text, muted, surface, bg, grid, good, warn, bad) or data.<n>.")


def _pct(value: Any) -> float:
    return float(num(value))


def _rect(rect: dict[str, Any]) -> str:
    return (
        f"left:{num(rect.get('x')):.1f}px;top:{num(rect.get('y')):.1f}px;"
        f"width:{num(rect.get('width')):.1f}px;height:{num(rect.get('height')):.1f}px;"
    )


def _radius(value: Any) -> str:
    if value is None:
        return "0"
    if isinstance(value, (int, float)):
        return f"{value:.0f}px"
    text = str(value).strip()
    if text.endswith(("px", "%")):
        return text
    if "/" in text or " " in text:
        return text
    return f"{text}px"


def _shadow(enabled: Any) -> str:
    if not enabled:
        return ""
    if isinstance(enabled, str):
        return f"box-shadow:{enabled};"
    return "box-shadow:0 8px 24px rgba(20,40,35,.10);"


def _layer(layer: dict[str, Any], tokens: dict[str, Any], width: float, height: float) -> str:
    kind = str(layer.get("type", "")).lower()
    if kind == "linear":
        stops = layer.get("stops") or []
        if not stops:
            raise SPBError("A 'linear' layer needs `stops` (at, color).")
        gradient = ", ".join(
            f"{resolve_color(stop.get('color'), tokens)} {_pct(stop.get('at', 0)):.0f}%" for stop in stops
        )
        css = f"linear-gradient({num(layer.get('angle', 180)):.0f}deg,{gradient})"
        rect = layer.get("rect")
        geometry = _rect(rect) if rect else "left:0;top:0;width:100%;height:100%;"
        return f"<div style='position:absolute;{geometry}background:{css};'></div>"

    if kind == "mesh":
        blobs = layer.get("blobs") or []
        gradients = []
        for blob in blobs:
            color = resolve_color(blob.get("color"), tokens)
            gradients.append(
                f"radial-gradient(circle at {num(blob.get('x')):.1f}% {num(blob.get('y')):.1f}%,"
                f"{color} 0%, transparent {num(blob.get('r', 40)):.1f}%)"
            )
        return (
            "<div style='position:absolute;left:0;top:0;width:100%;height:100%;"
            f"background:{','.join(gradients) if gradients else 'transparent'};'></div>"
        )

    if kind == "rect":
        rect = layer.get("rect") or {}
        fill = resolve_color(layer.get("fill"), tokens) if layer.get("fill") else "transparent"
        stroke = layer.get("stroke")
        border = f"1px solid {resolve_color(stroke, tokens)};" if stroke else ""
        return (
            f"<div style='position:absolute;{_rect(rect)}background:{fill};"
            f"border:{border or 'none'};border-radius:{_radius(layer.get('radius'))};"
            f"{_shadow(layer.get('shadow'))}opacity:{float(num(layer.get('opacity', 1))):.2f};'></div>"
        )

    if kind == "blob":
        rect = layer.get("rect") or {}
        fill = resolve_color(layer.get("fill"), tokens) if layer.get("fill") else "transparent"
        return (
            f"<div style='position:absolute;{_rect(rect)}background:{fill};"
            f"border-radius:{_radius(layer.get('radius'))};"
            f"opacity:{float(num(layer.get('opacity', 1))):.2f};'></div>"
        )

    if kind == "glow":
        color = resolve_color(layer.get("color"), tokens)
        radius = num(layer.get("r", 30))
        return (
            f"<div style='position:absolute;left:{num(layer.get('x')):.1f}%;top:{num(layer.get('y')):.1f}%;"
            f"width:{radius * 2:.1f}%;height:{radius * 2:.1f}%;transform:translate(-50%,-50%);"
            f"background:radial-gradient(circle,{color} 0%, transparent 70%);"
            f"opacity:{float(num(layer.get('opacity', 0.35))):.2f};'></div>"
        )

    if kind == "grain":
        return (
            "<div style='position:absolute;left:0;top:0;width:100%;height:100%;"
            f"background-image:{_GRAIN};background-size:120px 120px;"
            f"opacity:{float(num(layer.get('opacity', 0.05))):.2f};mix-blend-mode:multiply;'></div>"
        )

    if kind == "text":
        align = str(layer.get("align", "left"))
        spacing = f"letter-spacing:{num(layer.get('letterSpacing')):.2f}px;" if layer.get("letterSpacing") else ""
        color = resolve_color(layer.get("color", "token:text"), tokens)
        return (
            f"<div style='position:absolute;left:{num(layer.get('x')):.1f}px;top:{num(layer.get('y')):.1f}px;"
            f"width:{num(layer.get('width'), width - num(layer.get('x')) - 24):.1f}px;"
            f"font-size:{num(layer.get('size', 12)):.1f}px;font-weight:{num(layer.get('weight', 400))};"
            f"color:{color};text-align:{align};line-height:1.25;{spacing}"
            "white-space:nowrap;overflow:hidden;text-overflow:ellipsis;'>"
            f"{html_lib.escape(str(layer.get('text', '')))}</div>"
        )

    if kind == "line":
        color = resolve_color(layer.get("color", "token:grid"), tokens)
        dashes = str(layer.get("dash", "") or "")
        dash = f"stroke-dasharray:{dashes};" if dashes else ""
        return (
            f"<svg style='position:absolute;left:0;top:0;' width='{width:.0f}' height='{height:.0f}'>"
            f"<line x1='{num(layer.get('x1')):.1f}' y1='{num(layer.get('y1')):.1f}' "
            f"x2='{num(layer.get('x2')):.1f}' y2='{num(layer.get('y2')):.1f}' "
            f"stroke='{color}' stroke-width='{num(layer.get('width', 1)):.1f}' {dash}/></svg>"
        )

    raise SPBError(
        f"Unknown layer type {kind!r}. Use linear, mesh, rect, blob, glow, grain, text or line."
    )


def render_scene(background: dict[str, Any], tokens: dict[str, Any], width: float, height: float) -> str:
    """Scene -> full-bleed markup for the chrome layer measure."""
    if not isinstance(background, dict):
        raise SPBError("`background` must be an object with base/layers/slots.")
    base = background.get("base")
    if isinstance(base, dict):
        stops = ", ".join(
            f"{resolve_color(stop.get('color'), tokens)} {_pct(stop.get('at', 0)):.0f}%"
            for stop in base.get("stops") or []
        )
        base_css = f"background:linear-gradient({num(base.get('angle', 180)):.0f}deg,{stops});"
    else:
        base_css = f"background:{resolve_color(base, tokens) if base else 'transparent'};"

    family = tokens["type"].get("family", "Segoe UI")
    parts = [
        "<style>",
        ".spb-scene{position:relative;width:100vw;height:100vh;overflow:hidden;box-sizing:border-box;"
        f"font-family:'{family}',system-ui,sans-serif;",
        "}",
        "</style>",
        f"<div class='spb-scene' style='{base_css}pointer-events:none;'>",
    ]
    layers = background.get("layers") or []
    for layer in layers:
        if not layer.get("over"):
            parts.append(_layer(layer, tokens, width, height))

    # Slot frames last: they are the anchor the data visuals sit inside.
    for name, slot in (background.get("slots") or {}).items():
        frame = slot.get("frame") or {}
        if not frame:
            continue
        fill = resolve_color(frame.get("fill", "token:surface"), tokens)
        stroke = frame.get("stroke")
        border = f"border:1px solid {resolve_color(stroke, tokens)};" if stroke else ""
        parts.append(
            f"<div style='position:absolute;{_rect(slot)}background:{fill};{border}"
            f"border-radius:{_radius(frame.get('radius', 12))};{_shadow(frame.get('shadow'))}'></div>"
        )

    # Annotations (titles, labels) paint on top of the slot frames.
    for layer in layers:
        if layer.get("over"):
            parts.append(_layer(layer, tokens, width, height))

    parts.append("</div>")
    return "".join(parts)


def slot_box(slot: dict[str, Any]) -> dict[str, float]:
    """Rect with the frame padding applied — where the visual actually goes."""
    frame = slot.get("frame") or {}
    pad = float(num(frame.get("padding", 0), 0)) if frame else 0.0
    return {
        "x": num(slot.get("x")) + pad,
        "y": num(slot.get("y")) + pad,
        "width": max(1.0, num(slot.get("width")) - 2 * pad),
        "height": max(1.0, num(slot.get("height")) - 2 * pad),
    }
