"""HTML chrome: the page design as real HTML/CSS, rendered by a custom visual.

Same `panels` contract as chrome.py, but the output is markup instead of pixels:
gradients, shadows, letter-spacing, whatever CSS allows. The visual sits behind
the data visuals, so the numbers stay native and interactive.
"""

from __future__ import annotations

from typing import Any

from .util import num


def _esc(value: Any) -> str:
    return (
        str(value)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _pos(rect: dict[str, Any]) -> str:
    return (
        f"left:{num(rect.get('x')):.2f}px;top:{num(rect.get('y')):.2f}px;"
        f"width:{num(rect.get('width')):.2f}px;height:{num(rect.get('height')):.2f}px;"
    )


def render_chrome_html(
    panels: list[dict[str, Any]],
    tokens: dict[str, Any],
    width: float,
    height: float,
) -> str:
    palette = tokens["palette"]
    typo = tokens["type"]
    space = tokens["space"]
    radius = num(space.get("radius"), 18)
    family = typo.get("family", "Segoe UI")

    blocks: list[str] = []
    for panel in panels:
        kind = panel.get("kind")
        rect = panel.get("rect") or {}
        if kind == "header":
            blocks.append(
                f'<div class="hdr" style="{_pos(rect)}">'
                f'<div class="h1">{_esc(panel.get("title", ""))}</div>'
                f'<div class="sub">{_esc(panel.get("subtitle", ""))}</div></div>'
            )
            continue

        fill = panel.get("fill") or "#FFFFFF"
        inner = ""
        if kind == "kpi":
            inner = f'<div class="kpi-label">{_esc(panel.get("label", "")).upper()}</div>'
        elif kind in ("chart", "table"):
            inner = f'<div class="card-title">{_esc(panel.get("title", ""))}</div>'
        elif kind == "insight":
            inner = (
                f'<div class="insight-head">{_esc(panel.get("title", ""))}</div>'
                f'<div class="insight-body">{_esc(panel.get("text", ""))}</div>'
            )
        blocks.append(
            f'<div class="panel" style="{_pos(rect)}background:{fill};">{inner}</div>'
        )

    return (
        "<!DOCTYPE html><html><head><meta charset=\"utf-8\"><style>"
        "*{box-sizing:border-box;}"
        "html,body{margin:0;padding:0;background:transparent;overflow:hidden;"
        f"width:{width:.0f}px;height:{height:.0f}px;"
        f"font-family:'{family}',system-ui,sans-serif;color:{palette['text']};"
        "pointer-events:none;-webkit-font-smoothing:antialiased;}"
        ".panel{position:absolute;border-radius:" + f"{radius:g}px;" +
        "box-shadow:0 4px 18px rgba(30,27,22,.10);"
        "border:1px solid rgba(30,27,22,.05);}"
        ".hdr{position:absolute;}"
        ".h1{font-size:30px;font-weight:700;letter-spacing:-0.4px;line-height:1.1;}"
        ".sub{font-size:12px;color:" + palette["muted"] + ";margin-top:8px;}"
        ".kpi-label{position:absolute;left:16px;top:14px;font-size:10px;font-weight:600;"
        "letter-spacing:.10em;text-transform:uppercase;color:" + palette["muted"] + ";}"
        ".card-title{position:absolute;left:18px;top:15px;font-size:15px;font-weight:600;}"
        ".insight-head{position:absolute;left:18px;top:12px;font-size:11.5px;font-weight:600;color:"
        + palette["primary"] + ";}"
        ".insight-body{position:absolute;left:18px;top:32px;right:18px;font-size:11px;line-height:1.45;}"
        "</style></head><body>" + "".join(blocks) + "</body></html>"
    )
