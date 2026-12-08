"""SVG preview of a page layout.

Power BI Desktop cannot be driven headlessly, so "did this look right?" is
usually answered by opening the file and squinting. This renders the geometry
that actually exists in the definition files — blocks, titles, mock chart marks —
so layout problems are visible in a second, and so an agent has something to
show a human before the file is ever opened.
"""

from __future__ import annotations

from typing import Any

from .project import Project
from .util import num, write_text

FONT = "Segoe UI, Arial, sans-serif"
MOCK = "layout preview — data is illustrative, geometry is real"


def _esc(value: Any) -> str:
    text = str(value)
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _fit(text: str, width: float, size: float) -> str:
    limit = max(4, int(width / (size * 0.56)))
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _title(data: dict[str, Any]) -> str:
    block = (((data.get("visual") or {}).get("visualContainerObjects") or {}).get("title") or [{}])[0]
    raw = ((block.get("properties") or {}).get("text") or {}).get("expr", {}).get("Literal", {}).get("Value")
    return str(raw or "").strip("'")


def _paragraphs(data: dict[str, Any]) -> list[tuple[str, float, bool]]:
    general = (((data.get("visual") or {}).get("objects") or {}).get("general") or [{}])[0]
    paragraphs = (general.get("properties") or {}).get("paragraphs") or []
    out: list[tuple[str, float, bool]] = []
    for paragraph in paragraphs:
        runs = paragraph.get("textRuns") or []
        text = "".join(str(run.get("value", "")) for run in runs)
        size = 10.0
        bold = False
        if runs:
            style = runs[0].get("textStyle") or {}
            raw = str(style.get("fontSize", ""))
            digits = "".join(ch for ch in raw if ch.isdigit() or ch == ".")
            size = float(digits) if digits else 10.0
            bold = str(style.get("fontWeight", "")).lower() == "bold"
        if text:
            out.append((text, size, bold))
    return out


def _bg_color(data: dict[str, Any]) -> str | None:
    """The container background actually written in the file, if any."""
    try:
        props = data["visual"]["visualContainerObjects"]["background"][0]["properties"]
        show = str(props["show"]["expr"]["Literal"]["Value"]).lower()
        if show != "true":
            return None
        return str(props["color"]["solid"]["color"]["expr"]["Literal"]["Value"]).strip("'")
    except (KeyError, IndexError, TypeError):
        return None


def _container_visible(data: dict[str, Any]) -> bool:
    try:
        raw = data["visual"]["visualContainerObjects"]["background"][0]["properties"]["show"]["expr"]["Literal"]["Value"]
        return str(raw).lower() == "true"
    except (KeyError, IndexError, TypeError):
        return False


def _component_html(project: Project, data: dict[str, Any]) -> str | None:
    """Turn an HTML component's measure back into illustrative markup."""
    from . import html_components

    query_state = ((data.get("visual") or {}).get("query") or {}).get("queryState", {}) or {}
    for state in query_state.values():
        for projection in state.get("projections") or []:
            reference = str(projection.get("queryRef", ""))
            if "." not in reference:
                continue
            table, name = reference.split(".", 1)
            obj = project.model.object(table, name)
            if obj is not None and obj.expression:
                return html_components.to_preview_html(obj.expression)
    return None


def _foreign_html(markup: str, x: float, y: float, w: float, h: float) -> str:
    return (
        f'<foreignObject x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}">'
        '<div xmlns="http://www.w3.org/1999/xhtml" '
        'style="width:100%;height:100%;overflow:hidden;position:relative;">'
        f"{markup}</div></foreignObject>"
    )


def _background_image(project: Project, page: dict[str, Any]) -> str | None:
    """Base64 the page's chrome image so the preview stays one file."""
    try:
        import base64

        background = ((page.get("objects") or {}).get("background") or [{}])[0].get("properties", {})
        image = (background.get("image") or {}).get("image") or {}
        item = image["url"]["expr"]["ResourcePackageItem"]["ItemName"]
        path = project.root / "StaticResources" / "RegisteredResources" / item
        if not path.exists():
            return None
        payload = base64.b64encode(path.read_bytes()).decode("ascii")
        return f"data:image/png;base64,{payload}"
    except (KeyError, TypeError, OSError):
        return None


def render_page(project: Project, page_id: str) -> str:
    page = project.load_page(page_id)
    width = num(page.get("width"), 1280)
    height = num(page.get("height"), 720)
    tokens = project.tokens
    palette = tokens["palette"]
    data_colors = palette.get("data") or [palette["primary"]]

    parts: list[str] = []
    parts.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" height="{height:.0f}" '
        f'viewBox="0 0 {width:.0f} {height:.0f}" font-family="{FONT}">'
    )
    parts.append(f'<rect width="{width:.0f}" height="{height:.0f}" fill="{palette["bg"]}"/>')

    background = _background_image(project, page)
    if background:
        parts.append(f'<image x="0" y="0" width="{width:.0f}" height="{height:.0f}" href="{background}"/>')

    visuals = []
    for visual_id in project.visual_ids(page_id):
        data = project.load_visual(page_id, visual_id)
        position = data.get("position") or {}
        visuals.append((visual_id, data, position))

    # The full-bleed HTML layer is the page design: render it behind everything.
    layer_ids: set[str] = set()
    for visual_id, data, position in visuals:
        vtype = str((data.get("visual") or {}).get("visualType", ""))
        full_bleed = (
            num(position.get("x")) <= 0.5
            and num(position.get("y")) <= 0.5
            and num(position.get("width")) >= width - 1
            and num(position.get("height")) >= height - 1
        )
        if vtype.startswith("htmlContent") and full_bleed:
            markup = _component_html(project, data)
            if markup:
                parts.append(_foreign_html(markup, 0, 0, width, height))
            layer_ids.add(visual_id)

    for visual_id, data, position in visuals:
        if visual_id in layer_ids:
            continue
        x, y = num(position.get("x")), num(position.get("y"))
        w, h = num(position.get("width")), num(position.get("height"))
        vtype = str((data.get("visual") or {}).get("visualType")) or "unknown"
        title = _title(data)
        radius = tokens["space"]["radius"]

        if vtype in ("actionButton", "shape"):
            continue  # invisible hit area: the scene draws the label

        if vtype.startswith("htmlContent"):
            markup = _component_html(project, data)
            if markup:
                parts.append(_foreign_html(markup, x, y, w, h))
                continue

        if vtype == "textbox":
            if _container_visible(data):
                fill = _bg_color(data) or palette["surface"]
                parts.append(
                    f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{radius}" '
                    f'fill="{fill}" stroke="none" stroke-width="1"/>'
                )
            parts.append(_textbox(data, x, y, w, h, palette))
            continue

        fill = _bg_color(data)
        if fill:
            parts.append(
                f'<g><rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{radius}" '
                f'fill="{fill}" stroke="{palette["grid"]}" stroke-width="1"/>'
            )
        else:
            parts.append("<g>")
        if title:
            size = tokens["type"]["title"]
            parts.append(
                f'<text x="{x + 12:.1f}" y="{y + 16 + size * 0.35:.1f}" font-size="{size}" '
                f'font-weight="600" fill="{palette["text"]}">{_esc(_fit(title, w - 24, size))}</text>'
            )
        body_y = y + (26 if title else 12)
        body_h = h - (body_y - y) - 10
        parts.append(_content(vtype, data, x, y, w, h, body_y, body_h, title, palette, data_colors, tokens))
        parts.append("</g>")

    parts.append(
        f'<text x="{width / 2:.0f}" y="{height - 6:.0f}" font-size="9" fill="{palette["muted"]}" '
        f'text-anchor="middle">{_esc(MOCK)}</text>'
    )
    parts.append("</svg>")
    return "\n".join(parts)


def _textbox(data: dict[str, Any], x: float, y: float, w: float, h: float, palette: dict[str, Any]) -> str:
    out = [f'<g><rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" fill="none"/>']
    cursor = y + 6
    for text, size, bold in _paragraphs(data):
        cursor += size * 1.25
        weight = "700" if bold else "400"
        out.append(
            f'<text x="{x + 2:.1f}" y="{cursor:.1f}" font-size="{size}" font-weight="{weight}" '
            f'fill="{palette["text"] if bold else palette["muted"]}">{_esc(_fit(text, w - 4, size))}</text>'
        )
    out.append("</g>")
    return "".join(out)


def _value_count(data: dict[str, Any]) -> int:
    """How many fields sit in the value wells — one measure = one colour."""
    state = ((data.get("visual") or {}).get("query") or {}).get("queryState") or {}
    total = 0
    for well in ("Y", "Values", "Data"):
        total += len((state.get(well) or {}).get("projections") or [])
    return total


def _content(
    vtype: str,
    data: dict[str, Any],
    x: float,
    y: float,
    w: float,
    h: float,
    body_y: float,
    body_h: float,
    title: str,
    palette: dict[str, Any],
    colors: list[str],
    tokens: dict[str, Any],
) -> str:
    if vtype == "card":
        size = tokens["type"]["kpi"]
        return (
            f'<text x="{x + 14:.1f}" y="{body_y + body_h / 2 + size * 0.32:.1f}" font-size="{size}" '
            f'font-weight="600" fill="{palette["text"]}">1,240</text>'
        )

    if vtype in ("clusteredBarChart", "barChart"):
        # as many rows as the height allows, so the mock matches a 27-category chart
        count = max(4, min(24, int(body_h // 22)))
        bar_h = max(6.0, (body_h - (count - 1) * 6) / count)
        step = body_h / count
        single = _value_count(data) <= 1
        return "".join(
            f'<rect x="{x + 14:.1f}" y="{body_y + i * step:.1f}" width="{(w - 28) * (0.35 + 0.11 * (i % 5)):.1f}" '
            f'height="{bar_h - 2:.1f}" rx="2" fill="{colors[0] if single else colors[i % len(colors)]}"/>'
            for i in range(count)
        )

    if vtype in ("clusteredColumnChart", "columnChart", "areaChart", "lineChart", "waterfallChart",
                 "lineClusteredColumnComboChart", "lineStackedColumnComboChart",
                 "stackedColumnChart", "hundredPercentStackedColumnChart"):
        count = max(6, min(18, int((w - 28) // 42)))
        step = (w - 28) / count
        points = []
        for i in range(count):
            ratio = 0.25 + 0.12 * ((i * 7) % 5)
            points.append((x + 14 + step * (i + 0.5), body_y + body_h * (1 - ratio)))
        if vtype == "lineChart" or vtype == "areaChart":
            poly = " ".join(f"{px:.1f},{py:.1f}" for px, py in points)
            if vtype == "areaChart":
                base = body_y + body_h
                return (
                    f'<polygon points="{x + 14:.1f},{base:.1f} {poly} {x + 14 + step * (count - 1):.1f},{base:.1f}" '
                    f'fill="{colors[0]}" opacity="0.18"/>'
                    f'<polyline points="{poly}" fill="none" stroke="{colors[0]}" stroke-width="2.5"/>'
                )
            return f'<polyline points="{poly}" fill="none" stroke="{colors[0]}" stroke-width="2.5"/>'
        bar_w = step * 0.55
        single = _value_count(data) <= 1
        return "".join(
            f'<rect x="{px - bar_w / 2:.1f}" y="{py:.1f}" width="{bar_w:.1f}" height="{body_y + body_h - py:.1f}" '
            f'rx="2" fill="{colors[0] if single else colors[i % len(colors)]}"/>'
            for i, (px, py) in enumerate(points)
        )

    if vtype in ("pieChart", "donutChart"):
        cx, cy = x + w / 2, body_y + body_h / 2
        radius = max(18.0, min(w, body_h) / 2 - 14)
        if vtype == "donutChart":
            ring = radius * 0.42
            radius = max(14.0, radius - ring / 2)  # stroke sits on the radius line
            return (
                f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{radius:.1f}" fill="none" '
                f'stroke="{colors[0]}" stroke-width="{ring:.1f}" stroke-dasharray="{radius * 2.2:.1f} {radius * 1.4:.1f}"/>'
                f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{radius:.1f}" fill="none" '
                f'stroke="{colors[1 % len(colors)]}" stroke-width="{ring:.1f}" '
                f'stroke-dasharray="{radius * 1.4:.1f} {radius * 3.4:.1f}" stroke-dashoffset="{-radius * 2.2:.1f}"/>'
            )
        return (
            f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{radius:.1f}" fill="{colors[0]}" opacity="0.9"/>'
            f'<path d="M {cx:.1f} {cy:.1f} L {cx:.1f} {cy - radius:.1f} A {radius:.1f} {radius:.1f} 0 0 1 '
            f'{cx + radius * 0.87:.1f} {cy + radius * 0.5:.1f} Z" fill="{colors[1 % len(colors)]}"/>'
        )

    if vtype in ("tableEx", "pivotTable"):
        columns = min(5, max(1, len(((data.get("visual") or {}).get("query") or {}).get("queryState", {}).get("Values", {}).get("projections", []) or [None])))
        rows = max(3, min(6, int(body_h // 26)))
        col_w = (w - 28) / columns
        out = [f'<rect x="{x + 14:.1f}" y="{body_y:.1f}" width="{w - 28:.1f}" height="20" fill="{palette["grid"]}" opacity="0.55"/>']
        for row in range(rows):
            ry = body_y + 20 + row * 24
            out.append(
                f'<line x1="{x + 14:.1f}" y1="{ry + 16:.1f}" x2="{x + w - 14:.1f}" y2="{ry + 16:.1f}" '
                f'stroke="{palette["grid"]}" stroke-width="1"/>'
            )
            for column in range(columns):
                cw = col_w * (0.4 + 0.18 * ((column + row) % 4))
                out.append(
                    f'<rect x="{x + 18 + column * col_w:.1f}" y="{ry + 4:.1f}" width="{cw:.1f}" height="7" '
                    f'rx="2" fill="{palette["muted"]}" opacity="0.35"/>'
                )
        return "".join(out)

    if vtype in ("slicer", "advancedSlicerVisual"):
        rows = max(1, min(3, int((h - 34) // 22)))
        out = []
        for index in range(rows):
            ry = body_y + 4 + index * 22
            out.append(
                f'<rect x="{x + 14:.1f}" y="{ry:.1f}" width="11" height="11" rx="2" '
                f'fill="none" stroke="{palette["muted"]}"/>'
            )
            out.append(
                f'<rect x="{x + 33:.1f}" y="{ry + 3:.1f}" width="{(w - 60) * (0.7 - 0.12 * index):.1f}" '
                f'height="6" rx="2" fill="{palette["muted"]}" opacity="0.4"/>'
            )
        return "".join(out)

    label = "custom visual" if len(vtype) > 20 else vtype
    return (
        f'<text x="{x + 14:.1f}" y="{body_y + 20:.1f}" font-size="10" fill="{palette["muted"]}">'
        f'{_esc(label)}</text>'
    )


def write_preview(project: Project, page_id: str, path: str) -> str:
    from pathlib import Path

    svg = render_page(project, page_id)
    target = Path(path).expanduser()
    if not target.is_absolute():
        target = (project.root / path).resolve()
    write_text(target, svg)
    return str(target)
