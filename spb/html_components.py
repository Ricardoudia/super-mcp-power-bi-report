"""HTML components: markup + DAX builders for the HTML Content visual.

Each renderer returns a **DAX expression** that evaluates to the component's
markup: static components are a plain string literal, live ones concatenate the
template around FORMAT([measure], ...). That is what the HTML Content visual
consumes in its `content` role.

Geometry contract (the visual wraps our markup in ~10px of its own padding):

  html,body  fill the visual, no margins, overflow hidden
  .spb-fill  positioned absolute with inset:-10px on BOTH axes, border-box,
             overflow hidden — so the box ends exactly at the visual edge on all
             four sides and nothing can produce a scrollbar;

The value never overflows: single line, ellipsis, min-width:0.

Rules kept here:
  * tokens drive the CSS (palette, type, radius, good/warn/bad);
  * no external assets — the visual runs sandboxed;
  * single quotes inside the markup (DAX segments are double-quoted strings);
  * measure names and format strings are escaped for DAX.
"""

from __future__ import annotations

import re
from typing import Any

from .util import SPBError, mix, num

SECURE_GUID = "htmlContent443BE3AD55E043BF878BED274D3A6865"
REGULAR_GUID = "htmlContent443BE3AD55E043BF878BED274D3A6855"
EDITION_BY_GUID = {SECURE_GUID: "secure", REGULAR_GUID: "regular"}
GUID_BY_EDITION = {"secure": SECURE_GUID, "regular": REGULAR_GUID}

KINDS = ("kpi_tile", "insight_card", "status_table", "badge_row", "header_banner", "custom")

# span (columns of 12) and natural height per kind — the layout engine uses these
SPANS = {"kpi_tile": 3, "insight_card": 6, "status_table": 12, "badge_row": 12, "header_banner": 12, "custom": 6}
HEIGHTS = {"kpi_tile": 104, "insight_card": 132, "status_table": 220, "badge_row": 88, "header_banner": 76, "custom": 160}

#: markup above this many characters is a render-performance concern
MAX_MARKUP = 20_000
VALUE_MARKER = "@@VALUE@@"


# ---------------------------------------------------------------- escaping

def _esc(value: Any) -> str:
    return (
        str(value)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
        .replace("'", "&#39;")
    )


def measure_ref(name: str) -> str:
    """DAX column/measure reference, escaping `]` as `]]`."""
    return "[" + str(name).replace("]", "]]") + "]"


def format_literal(value: str) -> str:
    """DAX string literal for a format string, escaping `"` as `""`."""
    return '"' + str(value).replace('"', '""') + '"'


def _dax_literal(markup: str) -> str:
    return '"' + markup.replace('"', '""') + '"'


# ---------------------------------------------------------------- css

def _base_css(tokens: dict[str, Any]) -> str:
    """CSS for one component.

    The HTML Content visual injects our markup into `#htmlViewer`
    (`width:100vw;height:100vh;overflow:auto`) — there is no html/body of ours
    and the stylesheet is global, so every rule is scoped under `.spb-fill` and
    the root sizes itself in `vw/vh`, exactly like the host container. That
    removes both the scrollbar (content equals the viewport) and the dead
    padding (no negative margins to compensate).
    """
    palette, typo, space = tokens["palette"], tokens["type"], tokens["space"]
    radius = int(space.get("radius", 16))
    return (
        "<style>"
        ".spb-fill{width:100vw;height:100vh;box-sizing:border-box;overflow:hidden;"
        "display:flex;flex-direction:column;justify-content:space-between;"
        f"border-radius:{radius}px;padding:12px 16px;color:{palette['text']};"
        f"font-family:'{typo.get('family', 'Segoe UI')}',system-ui,sans-serif;"
        "font-size:12px;line-height:1.3;}"
        ".spb-fill *{box-sizing:border-box;font-family:inherit;}"
        f".spb-label{{font-size:10px;letter-spacing:.12em;text-transform:uppercase;"
        f"font-weight:600;color:{palette['muted']};white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}}"
        ".spb-value{font-size:30px;font-weight:700;line-height:1.05;min-width:0;max-width:100%;"
        "white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}"
        f".spb-unit{{font-size:15px;font-weight:600;color:{palette['muted']};margin-left:4px;}}"
        f".spb-fill .good{{color:{palette['good']};}}"
        f".spb-fill .warn{{color:{palette['warn']};}}"
        f".spb-fill .bad{{color:{palette['bad']};}}"
        ".spb-row{display:flex;justify-content:space-between;align-items:center;gap:12px;"
        "padding:5px 0;border-bottom:1px solid rgba(30,27,22,.08);font-size:12px;}"
        ".spb-row:last-child{border-bottom:none;}"
        ".spb-dot{width:8px;height:8px;border-radius:50%;display:inline-block;margin-right:8px;flex:none;}"
        ".spb-badge{display:inline-flex;align-items:center;gap:6px;padding:6px 12px;"
        f"border-radius:999px;font-size:12px;font-weight:600;background:{mix(palette['surface'], '#000000', 0.05)};}}"
        ".spb-insight-head{font-size:11.5px;font-weight:700;margin-bottom:6px;}"
        ".spb-insight-body{font-size:11px;line-height:1.5;overflow:hidden;}"
        ".spb-banner{display:flex;flex-direction:column;justify-content:center;height:100%;}"
        ".spb-banner-title{font-size:22px;font-weight:700;letter-spacing:-.3px;"
        "white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}"
        ".spb-banner-sub{font-size:11.5px;opacity:.8;margin-top:6px;"
        "white-space:nowrap;overflow:hidden;text-overflow:ellipsis;}"
        "</style>"
    )


def _wrap(tokens: dict[str, Any], inner: str, style: str = "", extra: str = "") -> str:
    background = f"background:{style};" if style else ""
    return f"{_base_css(tokens)}<div class='spb-fill' style='{background}{extra}'>{inner}</div>"


def _with_value(markup: str, expression: str, extra: str | None = None) -> str:
    prefix, _, suffix = markup.partition(VALUE_MARKER)
    if extra:
        return f"{_dax_literal(prefix)} & {expression} & {extra} & {_dax_literal(suffix)}"
    return f"{_dax_literal(prefix)} & {expression} & {_dax_literal(suffix)}"


def _join_parts(parts: list[Any]) -> str:
    chunks: list[str] = []
    for part in parts:
        if isinstance(part, str):
            if part:
                chunks.append(_dax_literal(part))
            continue
        _, measure, fmt, scale = part
        ref = measure_ref(measure)
        if scale:
            chunks.append(f"FORMAT(DIVIDE({ref}, {int(scale)}), {format_literal(fmt)})")
        else:
            chunks.append(f"FORMAT({ref}, {format_literal(fmt)})")
    return " & ".join(chunks) if chunks else '""'


# ---------------------------------------------------------------- builders

def kpi_tile_markup(
    tokens: dict[str, Any],
    label: str,
    unit: str = "",
    fill: str | None = None,
    compact: bool = False,
    size: int | None = None,
) -> str:
    """The card's HTML with a `@@VALUE@@` marker where the number goes.

    Shared by the DAX builder and by previews, so both render the same markup.
    `compact` drops the label and the card chrome — for a number that lives
    inside a frame drawn by the page shell.
    """
    palette = tokens["palette"]
    plain = fill is None or str(fill).lower() in ("", "none", "transparent")
    if plain and not compact:
        fill = mix((palette.get("data") or [palette["primary"]])[0], "#FFFFFF", 0.72)
        plain = False
    background = "" if plain else f"linear-gradient(135deg,{fill},{mix(str(fill), '#FFFFFF', 0.45)})"
    unit_markup = f"<span class='spb-unit'>{_esc(unit)}</span>" if unit else ""
    value_style = f" style='font-size:{int(size)}px;'" if size else ""
    if compact:
        inner = f"<div class='spb-value'{value_style}>{VALUE_MARKER}{unit_markup}</div>"
        return _wrap(tokens, inner, background, "justify-content:center;padding:0;border-radius:0;")
    inner = (
        f"<div class='spb-label'>{_esc(label).upper()}</div>"
        f"<div class='spb-value'{value_style}>{VALUE_MARKER}{unit_markup}</div>"
    )
    return _wrap(tokens, inner, background)


def kpi_tile(
    tokens: dict[str, Any],
    label: str,
    measure: str,
    number_format: str = "#,##0",
    unit: str = "",
    scale: int | None = None,
    trend: str | None = None,
    fill: str | None = None,
    compact: bool = False,
    size: int | None = None,
) -> str:
    ref = measure_ref(measure)
    value_expr = (
        f"FORMAT(DIVIDE({ref}, {int(scale)}), {format_literal(number_format)})"
        if scale
        else f"FORMAT({ref}, {format_literal(number_format)})"
    )
    trend_expr = None
    if trend:
        trend_expr = (
            f"IF({measure_ref(trend)} >= 0, \"<span style='font-size:14px;margin-left:8px;' class='good'>▲</span>\", "
            "\"<span style='font-size:14px;margin-left:8px;' class='bad'>▼</span>\")"
        )
    return _with_value(kpi_tile_markup(tokens, label, unit, fill, compact, size), value_expr, trend_expr)


def insight_card(tokens: dict[str, Any], heading: str, text: str, measure: str | None = None, number_format: str = "#,##0") -> str:
    palette = tokens["palette"]
    markup = _wrap(
        tokens,
        f"<div class='spb-insight-head' style='color:{palette['primary']};'>{_esc(heading)}</div>"
        f"<div class='spb-insight-body'>{VALUE_MARKER}</div>",
        f"{palette['surface']}",
        "justify-content:flex-start;",
    )
    if measure:
        expression = f"FORMAT({measure_ref(measure)}, {format_literal(number_format)})"
    else:
        expression = _dax_literal(_esc(text))
    return _with_value(markup, expression)


def status_table(tokens: dict[str, Any], title: str, rows: list[dict[str, Any]], number_format: str = "#,##0") -> str:
    palette = tokens["palette"]
    colors = {"good": palette["good"], "warn": palette["warn"], "bad": palette["bad"]}
    parts: list[Any] = [
        f"{_base_css(tokens)}<div class='spb-fill' style='background:{palette['surface']};justify-content:flex-start;'>"
        f"<div class='spb-label' style='margin-bottom:8px'>{_esc(title).upper()}</div>"
    ]
    for row in rows:
        status = str(row.get("status", "good"))
        color = colors.get(status, palette["text"])
        label = _esc(row.get("label", ""))
        parts.append(
            f"<div class='spb-row'><span><span class='spb-dot' style='background:{color}'></span>{label}</span>"
            f"<span class='spb-value' style='font-size:13px;color:{color}'>"
        )
        parts.append(("measure", str(row["measure"]), number_format, row.get("scale")))
        parts.append("</span></div>")
    parts.append("</div>")
    return _join_parts(parts)


def badge_row(tokens: dict[str, Any], badges: list[dict[str, Any]]) -> str:
    palette = tokens["palette"]
    items = []
    for badge in badges:
        color = badge.get("color") or palette["primary"]
        items.append(
            f"<span class='spb-badge' style='color:{color};border:1px solid {mix(color, '#FFFFFF', 0.6)};'>"
            f"{_esc(badge.get('label', ''))}<strong>{_esc(badge.get('value', ''))}</strong></span>"
        )
    head = f"{_base_css(tokens)}<div class='spb-fill' style='justify-content:center;'><div style='display:flex;gap:10px;flex-wrap:wrap;'>"
    return _dax_literal(head + "".join(items) + "</div></div>")


def header_banner(tokens: dict[str, Any], title: str, subtitle: str = "", band: bool = True) -> str:
    palette = tokens["palette"]
    background = palette["primary"] if band else "transparent"
    color = "#FFFFFF" if band else palette["text"]
    inner = (
        f"<div class='spb-banner' style='color:{color};'>"
        f"<div class='spb-banner-title'>{_esc(title)}</div>"
        + (f"<div class='spb-banner-sub'>{_esc(subtitle)}</div>" if subtitle else "")
        + "</div>"
    )
    return _dax_literal(_wrap(tokens, inner, background, "border-radius:0;" if band else ""))


def custom(tokens: dict[str, Any], html: str | None = None, template: str | None = None, placeholders: dict[str, Any] | None = None) -> str:
    if template:
        markup = template
        for key, value in (placeholders or {}).items():
            markup = markup.replace("{" + str(key) + "}", _esc(value))
    elif html:
        markup = html
    else:
        raise SPBError("kind 'custom' needs `html` or `template`.")
    return _dax_literal(markup)


def build(kind: str, tokens: dict[str, Any], **params: Any) -> str:
    """Dispatch to the renderer for `kind`, returning a DAX expression."""
    kind = str(kind or "").lower()
    if kind not in KINDS:
        raise SPBError(f"Unknown html component kind {kind!r}. Use one of: {', '.join(KINDS)}")
    if kind == "kpi_tile":
        return kpi_tile(
            tokens,
            label=params.get("label") or params.get("title") or "KPI",
            measure=params["measure"],
            number_format=params.get("number_format", "#,##0"),
            unit=params.get("unit", ""),
            scale=params.get("scale"),
            trend=params.get("trend"),
            fill=params.get("fill"),
            compact=bool(params.get("compact", False)),
            size=params.get("size"),
        )
    if kind == "insight_card":
        return insight_card(
            tokens,
            heading=params.get("heading") or params.get("title") or "Insight",
            text=params.get("text", ""),
            measure=params.get("measure"),
            number_format=params.get("number_format", "#,##0"),
        )
    if kind == "status_table":
        rows = params.get("rows") or []
        if not rows:
            raise SPBError("kind 'status_table' needs `rows` with {label, measure, status}.")
        return status_table(
            tokens,
            title=params.get("title") or params.get("label") or "Status",
            rows=rows,
            number_format=params.get("number_format", "#,##0"),
        )
    if kind == "badge_row":
        badges = params.get("badges") or []
        if not badges:
            raise SPBError("kind 'badge_row' needs `badges` with {label, value}.")
        return badge_row(tokens, badges=badges)
    if kind == "header_banner":
        return header_banner(
            tokens,
            title=params.get("title") or params.get("label") or "Dashboard",
            subtitle=params.get("subtitle", ""),
            band=bool(params.get("band", True)),
        )
    return custom(
        tokens,
        html=params.get("html"),
        template=params.get("template"),
        placeholders=params.get("placeholders"),
    )


def saas_shell(
    tokens: dict[str, Any],
    width: float,
    height: float,
    sidebar: int = 176,
    topbar: int = 64,
    inset: int = 14,
    cards: list[dict[str, Any]] | None = None,
    app_title: str = "Painel",
    nav: list[str] | None = None,
    initials: str = "IN",
) -> str:
    """Full-page app shell: tinted backdrop, dark sidebar, top bar, card frames.

    Used as the `chrome` layer of a page (the measure is a complete document).
    Only the frames of native visuals are drawn here — HTML components carry
    their own card, so they must not be framed twice. Colors come from tokens.
    """
    palette = tokens["palette"]
    family = tokens["type"].get("family", "Segoe UI")
    radius = int(tokens["space"].get("radius", 16))
    deep = palette["primary"]
    tint = mix(deep, "#FFFFFF", 0.86)
    surface = palette["surface"]
    text = palette["text"]
    muted = palette["muted"]
    grid = palette.get("grid") or mix(text, surface, 0.88)
    items = nav or ["Dashboard", "Relatórios", "Mensagens", "Definições", "Privacidade"]
    glyphs = ["⌂", "▤", "✉", "⚙", "⚿"]

    frames = "".join(
        f"<div class='spb-card' style='left:{num(card['x']):.0f}px;top:{num(card['y']):.0f}px;"
        f"width:{num(card['width']):.0f}px;height:{num(card['height']):.0f}px;'>"
        f"<div class='spb-card-title'>{_esc(card.get('title', ''))}</div>"
        f"<div class='spb-card-sub'>{_esc(card.get('subtitle', ''))}</div></div>"
        for card in (cards or [])
    )
    links = "".join(
        f"<div class='spb-nav{' spb-nav-active' if index == 0 else ''}'>"
        f"<span class='spb-nav-ico'>{glyphs[index] if index < len(glyphs) else '·'}</span>{_esc(label)}</div>"
        for index, label in enumerate(items)
    )
    return (
        "<style>"
        "html,body{margin:0;padding:0;overflow:hidden;background:transparent;}"
        f".spb-shell{{position:relative;width:100vw;height:100vh;box-sizing:border-box;"
        f"background:{tint};font-family:'{family}',system-ui,sans-serif;overflow:hidden;}}"
        f".spb-app{{position:absolute;left:{inset}px;top:{inset}px;right:{inset}px;bottom:{inset}px;"
        f"background:{mix(deep, '#FFFFFF', 0.94)};border-radius:{radius + 8}px;overflow:hidden;}}"
        f".spb-side{{position:absolute;left:0;top:0;bottom:0;width:{sidebar}px;background:{deep};"
        f"border-radius:{radius + 8}px 0 0 {radius + 8}px;padding:22px 18px;box-sizing:border-box;"
        "display:flex;flex-direction:column;}"
        ".spb-logo{color:#FFFFFF;font-size:13.5px;font-weight:700;letter-spacing:.02em;"
        "display:flex;align-items:center;gap:8px;margin-bottom:34px;}"
        f".spb-bolt{{width:18px;height:18px;border-radius:6px;background:{mix(deep, '#FFFFFF', 0.55)};display:inline-block;}}"
        ".spb-nav{color:rgba(255,255,255,.62);font-size:11.5px;display:flex;align-items:center;gap:10px;"
        "padding:9px 10px;border-radius:9px;margin-bottom:4px;}"
        ".spb-nav-active{background:rgba(255,255,255,.14);color:#FFFFFF;font-weight:600;}"
        ".spb-nav-ico{width:14px;text-align:center;font-size:12px;opacity:.8;flex:none;}"
        ".spb-nav-active .spb-nav-ico{opacity:1;}"
        ".spb-logout{margin-top:auto;background:#FFFFFF;font-size:11.5px;font-weight:600;"
        f"text-align:center;padding:10px;border-radius:999px;color:{deep};}}"
        f".spb-top{{position:absolute;left:{sidebar}px;right:0;top:0;height:{topbar}px;"
        "display:flex;align-items:center;justify-content:space-between;padding:0 18px;box-sizing:border-box;}"
        f".spb-search{{background:{surface};border-radius:999px;height:34px;width:300px;"
        f"display:flex;align-items:center;gap:8px;padding:0 14px;color:{muted};font-size:11px;"
        f"box-shadow:0 1px 2px rgba(20,50,40,.06);}}"
        f".spb-search-key{{margin-left:auto;font-size:10px;color:{grid};}}"
        ".spb-top-right{display:flex;align-items:center;gap:10px;}"
        f".spb-pill{{background:{deep};color:#FFFFFF;font-size:11px;font-weight:600;"
        "border-radius:999px;padding:9px 16px;}"
        f".spb-avatar{{width:34px;height:34px;border-radius:50%;background:{surface};color:{deep};"
        "font-size:11px;font-weight:700;display:flex;align-items:center;justify-content:center;"
        "box-shadow:0 1px 2px rgba(20,50,40,.08);}"
        f".spb-card{{position:absolute;background:{surface};border-radius:{max(8, radius - 4)}px;"
        "box-shadow:0 2px 10px rgba(20,50,40,.06);padding:14px 16px;box-sizing:border-box;}"
        f".spb-card-title{{font-size:12px;font-weight:700;color:{text};}}"
        f".spb-card-sub{{font-size:10px;color:{muted};margin-top:3px;}}"
        "</style>"
        f"<div class='spb-shell'><div class='spb-app'>"
        f"<div class='spb-side'><div class='spb-logo'><span class='spb-bolt'></span>Logo Here</div>"
        f"{links}<div class='spb-logout'>Sair</div></div>"
        f"<div class='spb-top'><div class='spb-search'>Search...<span class='spb-search-key'>Ctrl K</span></div>"
        f"<div class='spb-top-right'><div class='spb-pill'>{_esc(app_title)}</div>"
        f"<div class='spb-avatar'>{_esc(initials)}</div></div></div>"
        f"{frames}</div></div>"
    )


def analytics_shell(tokens: dict[str, Any], width: float = 1280, height: float = 720) -> str:
    """Three-column analytics studio: rail, main area and right panel.

    The whole screen frame is drawn here (navigation, cards, lists, gauge); the
    live numbers are overlaid by `kpi_tile` components in compact mode and one
    native combo chart lands inside the chart card.
    """
    palette = tokens["palette"]
    family = tokens["type"].get("family", "Segoe UI")
    text = palette["text"]
    muted = palette["muted"]
    surface = palette["surface"]
    grid = palette.get("grid") or mix(text, surface, 0.9)
    deep = palette["primary"]
    data = palette.get("data") or [deep]
    accent = data[1] if len(data) > 1 else mix(deep, "#FFFFFF", 0.3)
    soft = mix(accent, "#FFFFFF", 0.86)
    rail = mix(deep, "#FFFFFF", 0.965)

    def ico(size: int, color: str, radius: int = 999) -> str:
        return (
            f"<span style='display:inline-flex;align-items:center;justify-content:center;"
            f"width:{size}px;height:{size}px;border-radius:{radius}px;background:{color};"
            f"color:#FFFFFF;font-size:11px;font-weight:700;flex:none;'>•</span>"
        )

    menu = [("Dashboard", True), ("Inbox", False), ("Contas", False), ("Tendências", False), ("Reuniões", False)]
    menu_html = ""
    for index, (label, active) in enumerate(menu):
        top = 176 + index * 32
        background = soft if active else "transparent"
        color = accent if active else muted
        badge = (
            "<span style='margin-left:auto;background:" + accent + ";color:#FFFFFF;font-size:9px;"
            "font-weight:700;border-radius:6px;padding:1px 6px;'>3</span>"
            if label == "Reuniões"
            else ""
        )
        menu_html += (
            f"<div style='position:absolute;left:16px;top:{top}px;width:252px;height:28px;"
            f"display:flex;align-items:center;gap:10px;padding:0 10px;box-sizing:border-box;"
            f"border-radius:8px;background:{background};color:{color};font-size:11px;'>"
            f"{ico(18, accent if active else grid, 6)}<span style='font-weight:{700 if active else 500};'>"
            f"{_esc(label)}</span>{badge}</div>"
        )

    settings = ""
    for index, label in enumerate(("Definições", "Ritmo diário")):
        top = 352 + index * 32
        settings += (
            f"<div style='position:absolute;left:16px;top:{top}px;width:252px;height:26px;"
            f"display:flex;align-items:center;gap:10px;padding:0 10px;box-sizing:border-box;"
            f"color:{muted};font-size:11px;'>{ico(18, grid, 6)}{_esc(label)}</div>"
        )

    quick = ""
    for index in range(5):
        left = 16 + index * 38
        quick += (
            f"<div style='position:absolute;left:{left}px;top:436px;width:30px;height:30px;"
            f"border-radius:8px;background:{surface};border:1px solid {grid};'></div>"
        )

    def kpi_frame(left: int, icon_color: str, label: str, percent: int, delta: str) -> str:
        track = 176
        return (
            f"<div style='position:absolute;left:{left}px;top:100px;width:200px;height:92px;"
            f"background:{surface};border:1px solid {grid};border-radius:12px;box-sizing:border-box;'>"
            f"<div style='position:absolute;left:12px;top:12px;'>{ico(26, icon_color, 13)}</div>"
            f"<div style='position:absolute;left:48px;top:14px;font-size:9px;color:{muted};'>{_esc(label)}</div>"
            f"<div style='position:absolute;left:12px;top:62px;width:{track}px;height:4px;"
            f"border-radius:2px;background:{grid};'>"
            f"<div style='width:{round(track * percent / 100)}px;height:4px;border-radius:2px;"
            f"background:{icon_color};'></div></div>"
            f"<div style='position:absolute;left:12px;top:71px;font-size:9px;color:{muted};'>"
            f"<span style='color:{accent};font-weight:700;'>{_esc(delta)}</span> no período</div>"
            "</div>"
        )

    def mini_card(top: int, label: str, value: str, icon_color: str) -> str:
        return (
            f"<div style='position:absolute;left:420px;top:{top}px;width:208px;height:80px;"
            f"background:{surface};border:1px solid {grid};border-radius:12px;box-sizing:border-box;"
            f"padding:12px 14px;'>"
            f"<div style='font-size:9px;color:{muted};'>{_esc(label)}</div>"
            f"<div style='font-size:15px;font-weight:700;color:{text};margin-top:4px;'>{_esc(value)}</div>"
            f"<div style='position:absolute;right:12px;top:12px;'>{ico(20, icon_color, 7)}</div></div>"
        )

    rows = ""
    for index, (name, sub, mail) in enumerate(
        (("Ana Ribeiro", "24 compras · 123 curtidas", "A"), ("Bruno Lima", "18 compras · 96 curtidas", "B"),
         ("Carla Souza", "31 compras · 210 curtidas", "C"))
    ):
        top = 58 + index * 42
        rows += (
            f"<div style='position:absolute;left:28px;top:{top}px;width:380px;height:36px;"
            f"display:flex;align-items:center;gap:10px;'>"
            f"{ico(28, mix(data[index % len(data)], '#FFFFFF', 0.35))}"
            f"<div><div style='font-size:10.5px;font-weight:600;color:{text};'>{_esc(name)}</div>"
            f"<div style='font-size:9px;color:{muted};'>{_esc(sub)}</div></div>"
            f"<div style='margin-left:auto;width:26px;height:26px;border-radius:8px;border:1px solid {grid};"
            f"display:flex;align-items:center;justify-content:center;font-size:10px;color:{muted};'>✉</div></div>"
        )

    rail_menu = ""
    for index, label in enumerate(("Metas", "Plano mensal", "Configurações", "Relatórios")):
        top = 250 + index * 52
        rail_menu += (
            f"<div style='position:absolute;left:16px;top:{top}px;width:292px;height:44px;"
            f"display:flex;align-items:center;gap:12px;background:{surface};border-radius:12px;"
            f"box-shadow:0 1px 4px rgba(20,50,40,.05);padding:0 12px;box-sizing:border-box;'>"
            f"{ico(28, mix(data[index % len(data)], '#FFFFFF', 0.55))}"
            f"<span style='font-size:11px;font-weight:600;color:{text};'>{_esc(label)}</span>"
            f"<span style='margin-left:auto;color:{muted};font-size:12px;'>›</span></div>"
        )

    return (
        "<style>"
        f".an-shell{{width:100vw;height:100vh;box-sizing:border-box;background:{mix(deep, '#FFFFFF', 0.93)};"
        f"font-family:'{family}',system-ui,sans-serif;overflow:hidden;padding:16px;}}"
        f".an-app{{position:relative;width:100%;height:100%;background:{surface};border-radius:18px;"
        "overflow:hidden;box-shadow:0 10px 30px rgba(20,50,40,.10);display:flex;}"
        f".an-left{{position:relative;width:284px;height:100%;background:{rail};"
        f"border-right:1px solid {grid};flex:none;}}"
        f".an-main{{position:relative;flex:1;height:100%;}}"
        f".an-right{{position:relative;width:324px;height:100%;background:{rail};"
        f"border-left:1px solid {grid};flex:none;}}"
        "</style>"
        "<div class='an-shell'><div class='an-app'>"
        # ---- left rail
        f"<div class='an-left'>"
        f"<div style='position:absolute;left:16px;top:16px;display:flex;gap:5px;'>"
        f"<span style='width:9px;height:9px;border-radius:50%;background:#F27059;'></span>"
        f"<span style='width:9px;height:9px;border-radius:50%;background:#F5BF4F;'></span>"
        f"<span style='width:9px;height:9px;border-radius:50%;background:#63C57B;'></span></div>"
        f"<div style='position:absolute;right:16px;top:14px;color:{muted};font-size:11px;letter-spacing:4px;'>‹ ›</div>"
        f"<div style='position:absolute;left:16px;top:44px;width:44px;height:44px;border-radius:14px;"
        f"background:linear-gradient(135deg,{accent},{mix(accent, deep, 0.5)});color:#FFFFFF;display:flex;"
        f"align-items:center;justify-content:center;font-size:14px;font-weight:700;'>RS</div>"
        f"<div style='position:absolute;left:70px;top:50px;font-size:12px;font-weight:700;color:{text};'>Ricardo Silva</div>"
        f"<div style='position:absolute;left:70px;top:68px;font-size:9.5px;color:{muted};'>Analista de dados</div>"
        f"<div style='position:absolute;left:16px;top:104px;font-size:9.5px;font-weight:700;color:{muted};'>TIMES</div>"
        f"<div style='position:absolute;left:16px;top:118px;width:252px;height:30px;border:1px solid {grid};"
        f"border-radius:9px;display:flex;align-items:center;padding:0 10px;font-size:10.5px;color:{text};"
        f"box-sizing:border-box;'>Brasil — IBGE<span style='margin-left:auto;color:{muted};'>⌄</span></div>"
        f"<div style='position:absolute;left:16px;top:160px;font-size:9.5px;font-weight:700;color:{muted};'>MENU</div>"
        f"{menu_html}"
        f"<div style='position:absolute;left:16px;top:336px;font-size:9.5px;font-weight:700;color:{muted};'>AJUSTES</div>"
        f"{settings}"
        f"<div style='position:absolute;left:16px;top:420px;font-size:9.5px;font-weight:700;color:{muted};'>AÇÕES RÁPIDAS</div>"
        f"{quick}"
        f"<div style='position:absolute;left:16px;top:486px;width:252px;height:82px;border:1px dashed {grid};"
        f"border-radius:12px;display:flex;flex-direction:column;align-items:center;justify-content:center;'>"
        f"<div style='width:28px;height:28px;border-radius:50%;background:{accent};color:#FFFFFF;display:flex;"
        f"align-items:center;justify-content:center;font-size:15px;'>+</div>"
        f"<div style='font-size:10px;font-weight:600;color:{text};margin-top:8px;'>Adicionar painel</div>"
        f"<div style='font-size:8.5px;color:{muted};'>ou use um modelo</div></div>"
        f"<div style='position:absolute;left:16px;top:600px;width:252px;height:34px;background:{surface};"
        f"border:1px solid {grid};border-radius:10px;display:flex;align-items:center;font-size:10px;"
        f"color:{muted};overflow:hidden;'>"
        f"<span style='flex:1;text-align:center;'>🌙 Noturno</span>"
        f"<span style='flex:1;text-align:center;height:100%;display:flex;align-items:center;"
        f"justify-content:center;background:{soft};color:{accent};font-weight:700;border-radius:10px;'>☀ Claro</span>"
        "</div></div>"
        # ---- main
        f"<div class='an-main'>"
        f"<div style='position:absolute;left:16px;top:18px;font-size:22px;font-weight:700;color:{text};"
        f"letter-spacing:-.5px;'>Analytics</div>"
        f"<div style='position:absolute;left:16px;top:48px;font-size:10.5px;color:{muted};'>"
        f"Bem-vindo de volta. Vamos ao trabalho.</div>"
        f"<div style='position:absolute;right:70px;top:18px;width:210px;height:30px;background:{mix(deep,'#FFFFFF',0.96)};"
        f"border-radius:9px;display:flex;align-items:center;gap:8px;padding:0 12px;font-size:10px;color:{muted};"
        f"box-sizing:border-box;'>⌕ Buscar painel</div>"
        f"<div style='position:absolute;right:16px;top:18px;width:30px;height:30px;border-radius:9px;"
        f"border:1px solid {grid};display:flex;align-items:center;justify-content:center;color:{muted};'>⇅</div>"
        f"{kpi_frame(16, data[5] if len(data) > 5 else deep, 'População', 72, '+45%')}"
        f"{kpi_frame(228, data[1], 'Densidade', 55, '+12%')}"
        f"{kpi_frame(440, data[3] if len(data) > 3 else deep, 'IPCA 12 meses', 38, '+4%')}"
        # chart card
        f"<div style='position:absolute;left:16px;top:204px;width:404px;height:268px;background:{surface};"
        f"border:1px solid {grid};border-radius:12px;box-sizing:border-box;'></div>"
        f"<div style='position:absolute;left:28px;top:216px;font-size:9px;color:{muted};'>Total de vendas</div>"
        f"<div style='position:absolute;left:28px;top:228px;font-size:13px;font-weight:700;color:{text};'>500k</div>"
        f"<div style='position:absolute;left:160px;top:216px;font-size:9px;color:{muted};'>Período</div>"
        f"<div style='position:absolute;left:160px;top:228px;font-size:13px;font-weight:700;color:{text};'>1 mês</div>"
        f"<div style='position:absolute;left:280px;top:216px;font-size:9px;color:{muted};'>Projetos</div>"
        f"<div style='position:absolute;left:280px;top:228px;font-size:13px;font-weight:700;color:{text};'>245</div>"
        f"{mini_card(204, 'Empréstimos', 'R$ 45.000', data[5] if len(data) > 5 else deep)}"
        f"{mini_card(292, 'Assinaturas', 'R$ 495', data[2])}"
        f"{mini_card(380, 'Receita', 'R$ 15.000', data[3] if len(data) > 3 else deep)}"
        # bottom cards
        f"<div style='position:absolute;left:16px;top:484px;width:404px;height:190px;background:{surface};"
        f"border:1px solid {grid};border-radius:12px;box-sizing:border-box;'></div>"
        f"<div style='position:absolute;left:28px;top:496px;font-size:11px;font-weight:700;color:{text};'>"
        "Clientes recentes</div>"
        f"<div style='position:absolute;right:28px;top:498px;font-size:9px;color:{muted};'>Ver todos</div>"
        f"{rows}"
        f"<div style='position:absolute;left:420px;top:484px;width:208px;height:190px;background:{surface};"
        f"border:1px solid {grid};border-radius:12px;box-sizing:border-box;'></div>"
        f"<div style='position:absolute;left:432px;top:496px;font-size:11px;font-weight:700;color:{text};'>"
        "Status profissional</div>"
        f"<div style='position:absolute;left:432px;top:520px;font-size:9px;color:{muted};'>Nível atual</div>"
        f"<div style='position:absolute;left:432px;top:532px;font-size:11px;font-weight:700;color:{text};'>Especialista</div>"
        f"<div style='position:absolute;left:432px;top:556px;font-size:9px;color:{muted};'>Investido</div>"
        f"<div style='position:absolute;left:432px;top:568px;font-size:11px;font-weight:700;color:{text};'>"
        "R$ 1.550 <span style=\'font-size:9px;color:" + muted + ";font-weight:500;\'>/ R$ 3.500</span></div>"
        f"<div style='position:absolute;left:500px;top:520px;'>"
        f"<svg width='96' height='96' viewBox='0 0 96 96'>"
        f"<circle cx='48' cy='48' r='38' fill='none' stroke='{grid}' stroke-width='10'/>"
        f"<circle cx='48' cy='48' r='38' fill='none' stroke='{accent}' stroke-width='10' "
        f"stroke-dasharray='239' stroke-dashoffset='120' stroke-linecap='round' "
        f"transform='rotate(-90 48 48)'/>"
        f"<text x='48' y='53' text-anchor='middle' font-size='16' font-weight='700' fill='{text}'>50%</text>"
        "</svg></div>"
        f"<div style='position:absolute;left:420px;top:640px;width:208px;height:26px;background:{soft};"
        f"border-radius:8px;display:flex;align-items:center;justify-content:center;font-size:9px;"
        f"color:{accent};font-weight:600;'>✦ Novas ofertas chegando</div>"
        "</div>"
        # ---- right rail
        f"<div class='an-right'>"
        f"<div style='position:absolute;left:16px;top:16px;width:32px;height:32px;border-radius:10px;"
        f"background:{surface};border:1px solid {grid};display:flex;align-items:center;justify-content:center;"
        f"font-size:12px;color:{muted};'>✉</div>"
        f"<div style='position:absolute;right:60px;top:16px;width:32px;height:32px;border-radius:10px;"
        f"background:{soft};display:flex;align-items:center;justify-content:center;font-size:12px;"
        f"color:{accent};'>☾</div>"
        f"<div style='position:absolute;right:16px;top:16px;width:32px;height:32px;border-radius:10px;"
        f"background:{surface};border:1px solid {grid};display:flex;align-items:center;justify-content:center;"
        f"font-size:12px;color:{muted};'>◔</div>"
        f"<div style='position:absolute;left:121px;top:64px;width:82px;height:82px;border-radius:50%;"
        f"border:3px solid {accent};display:flex;align-items:center;justify-content:center;'>"
        f"<div style='width:70px;height:70px;border-radius:50%;background:linear-gradient(135deg,{deep},"
        f"{mix(deep, accent, 0.5)});color:#FFFFFF;display:flex;align-items:center;justify-content:center;"
        "font-size:18px;font-weight:700;'>RS</div></div>"
        f"<div style='position:absolute;left:0;top:158px;width:100%;text-align:center;font-size:12px;"
        f"font-weight:700;color:{text};'>Ricardo Silva</div>"
        f"<div style='position:absolute;left:0;top:176px;width:100%;text-align:center;font-size:9.5px;"
        f"color:{muted};'>Analista</div>"
        f"<div style='position:absolute;left:0;top:204px;width:100%;display:flex;justify-content:space-around;"
        f"font-size:9px;color:{muted};text-align:center;'>"
        f"<div><div style='font-size:13px;font-weight:700;color:{text};'>457</div>Painéis</div>"
        f"<div><div style='font-size:13px;font-weight:700;color:{text};'>450</div>Concluídos</div>"
        f"<div><div style='font-size:13px;font-weight:700;color:{text};'>12</div>Prêmios</div></div>"
        f"{rail_menu}"
        f"<div style='position:absolute;left:0;top:470px;width:100%;text-align:center;font-size:11px;"
        f"font-weight:700;color:{text};'>Status do projeto</div>"
        f"<div style='position:absolute;left:0;top:490px;width:100%;text-align:center;'>"
        f"<span style='font-size:16px;font-weight:700;color:{text};'>121</span>"
        f"<span style='font-size:10px;color:{muted};'> /143</span>"
        f"<div style='font-size:8.5px;color:{muted};margin-top:2px;'>tarefas concluídas</div></div>"
        f"<div style='position:absolute;left:62px;top:530px;'>"
        f"<svg width='200' height='110' viewBox='0 0 200 110'>"
        f"<path d='M20,100 A80,80 0 0 1 180,100' fill='none' stroke='{grid}' stroke-width='16' stroke-linecap='round'/>"
        f"<path d='M20,100 A80,80 0 0 1 180,100' fill='none' stroke='{accent}' stroke-width='16' "
        f"stroke-linecap='round' stroke-dasharray='251' stroke-dashoffset='39'/>"
        f"<circle cx='100' cy='100' r='6' fill='{accent}'/>"
        "</svg></div>"
        "</div>"
        "</div></div>"
    )


# ---------------------------------------------------------------- preview

_FORMAT_RE = re.compile(r"^FORMAT\((.*)\)$")


def _sample_value(expression: str) -> str:
    if "%" in expression:
        return "4,5%"
    if "0.00" in expression or "0.0" in expression:
        return "25,2"
    return "2.140"


def _normalize_for_svg(html: str) -> str:
    """Make component markup XML-safe for a foreignObject."""
    html = re.sub(r"<(br|hr|img|input|meta|link)((?:\s[^>]*?)?)\s*/?>", r"<\1\2/>", html, flags=re.I)
    # a bare & (not an entity) is illegal in XML
    html = re.sub(r"&(?!(?:[a-zA-Z][a-zA-Z0-9]*|#\d+|#x[0-9a-fA-F]+);)", "&amp;", html)
    return html.replace("100vw", "100%").replace("100vh", "100%")


def to_preview_html(expression: str, markup_only: bool = False) -> str:
    """Turn a component's DAX expression into illustrative HTML for the preview.

    Literals are decoded verbatim; FORMAT(...) becomes a sample number and the
    trend IF(...) becomes a neutral arrow. Nothing is evaluated.
    """
    text = str(expression).strip()
    segments = _split_dax(text)
    if len(segments) == 1:
        only = segments[0].strip()
        if only.startswith('"') and only.endswith('"'):
            # static component: a single quoted literal
            return _normalize_for_svg(only[1:-1].replace('""', '"'))
    pieces: list[str] = []
    for segment in segments:
        segment = segment.strip()
        if segment.startswith('"') and segment.endswith('"'):
            pieces.append(segment[1:-1].replace('""', '"'))
        elif segment.startswith("FORMAT("):
            pieces.append(_sample_value(segment))
        elif segment.startswith("IF("):
            pieces.append("<span style='font-size:14px;margin-left:8px;'>&#9650;</span>")
        else:
            pieces.append("")
    html = "".join(pieces)
    if markup_only:
        html = re.sub(r"<style>.*?</style>", "", html, flags=re.S)
    return _normalize_for_svg(html)


def _split_dax(expression: str) -> list[str]:
    """Split a DAX concatenation on top-level ' & ', respecting quotes/parens."""
    parts: list[str] = []
    buffer: list[str] = []
    depth = 0
    in_string = False
    index = 0
    while index < len(expression):
        char = expression[index]
        if char == '"':
            in_string = not in_string
            buffer.append(char)
            index += 1
            continue
        if not in_string:
            if char == "(":
                depth += 1
            elif char == ")":
                depth = max(0, depth - 1)
            elif depth == 0 and expression[index : index + 3] == " & ":
                parts.append("".join(buffer))
                buffer = []
                index += 3
                continue
        buffer.append(char)
        index += 1
    if buffer:
        parts.append("".join(buffer))
    return parts
