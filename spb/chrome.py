"""Chrome renderer: draws the dashboard's *design* to a PNG page background.

Power BI always paints its own container chrome (a title band with a different
background, a border, hover affordances). Pastel cards with a white title strip
inside are what that produces — which is why the pretty part of the layout is
rendered here as a background image instead, and only the data visuals sit on
top with transparent containers.

Text drawn here is part of the image: it is decoration, not accessible content.
Keep live labels in the visuals when accessibility matters more than the look.
"""

from __future__ import annotations

import textwrap
from pathlib import Path
from typing import Any

from .util import SPBError, num

SCALE = 2  # render at 2x and let Power BI scale the background down


def _font(size: float, weight: str = "regular"):
    from PIL import ImageFont  # imported lazily: Pillow is optional

    candidates = {
        "bold": ["segoeuib.ttf", "arialbd.ttf"],
        "semibold": ["seguisb.ttf", "segoeuib.ttf", "arialbd.ttf"],
        "regular": ["segoeui.ttf", "arial.ttf"],
    }[weight]
    roots = [Path("C:/Windows/Fonts"), Path("/usr/share/fonts/truetype/dejavu"), Path("/Library/Fonts")]
    for root in roots:
        for name in candidates:
            path = root / name
            if path.exists():
                return ImageFont.truetype(str(path), int(size * SCALE))
    return ImageFont.load_default()


def _shadow_layer(size: tuple[int, int], rect: tuple[float, float, float, float], radius: float) -> Any:
    from PIL import Image, ImageDraw, ImageFilter

    layer = Image.new("RGBA", size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(layer)
    x, y, w, h = rect
    draw.rounded_rectangle(
        [x, y + 4 * SCALE, x + w, y + h + 4 * SCALE],
        radius=radius,
        fill=(28, 22, 16, 42),
    )
    return layer.filter(ImageFilter.GaussianBlur(10 * SCALE))


def render_chrome(
    panels: list[dict[str, Any]],
    tokens: dict[str, Any],
    width: float,
    height: float,
    out_path: str | Path,
) -> str:
    try:
        from PIL import Image, ImageDraw
    except ImportError as exc:  # pragma: no cover - optional dependency
        raise SPBError("Rendering the page chrome needs Pillow: pip install pillow") from exc

    palette = tokens["palette"]
    W, H = int(width * SCALE), int(height * SCALE)
    image = Image.new("RGB", (W, H), palette["bg"])
    draw = ImageDraw.Draw(image)

    f_title = _font(30, "bold")
    f_sub = _font(12, "regular")
    f_label = _font(10, "semibold")
    f_card = _font(15, "semibold")
    f_head = _font(11.5, "semibold")
    f_body = _font(11, "regular")

    for panel in panels:
        kind = panel.get("kind")
        rect = panel.get("rect") or {}
        x, y = num(rect.get("x")) * SCALE, num(rect.get("y")) * SCALE
        w, h = num(rect.get("width")) * SCALE, num(rect.get("height")) * SCALE
        radius = num(tokens["space"].get("radius"), 18) * SCALE

        if kind == "header":
            # Rendered without a panel: cream canvas, big dark title.
            draw.text((x, y + 4 * SCALE), str(panel.get("title", "")), font=f_title, fill=palette["text"])
            if panel.get("subtitle"):
                draw.text((x + 2 * SCALE, y + 46 * SCALE), str(panel["subtitle"]), font=f_sub, fill=palette["muted"])
            continue

        fill = panel.get("fill") or "#FFFFFF"
        shadow = _shadow_layer((W, H), (x, y, w, h), radius)
        image.paste(shadow, (0, 0), shadow)
        draw.rounded_rectangle([x, y, x + w, y + h], radius=radius, fill=fill, outline="#EDE6DA", width=max(1, SCALE))

        if kind == "kpi":
            draw.text((x + 14 * SCALE, y + 12 * SCALE), str(panel.get("label", "")).upper(), font=f_label, fill=palette["muted"])
        elif kind in ("chart", "table"):
            draw.text((x + 18 * SCALE, y + 14 * SCALE), str(panel.get("title", "")), font=f_card, fill=palette["text"])
        elif kind == "insight":
            draw.text((x + 18 * SCALE, y + 12 * SCALE), str(panel.get("title", "")), font=f_head, fill=palette["primary"])
            body = str(panel.get("text", ""))
            chars = max(20, int((w - 40 * SCALE) / (6.05 * SCALE)))
            lines = textwrap.wrap(body, width=chars)[:2]
            for index, line in enumerate(lines):
                draw.text((x + 18 * SCALE, y + 34 * SCALE + index * 15 * SCALE), line, font=f_body, fill=palette["text"])

    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    image.save(target, format="PNG")
    return str(target)
