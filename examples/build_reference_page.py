"""Reproduce the reference analytics screen 1:1, at 1600x1200.

Everything is data: the frame, rails, icons, cards, dividers and labels are
`background.layers`; live values, the chart and the three HTML blocks sit in
named slots. Coordinates mirror the reference image directly.

Uso:
    python examples/build_reference_page.py "C:\\caminho\\Teste MCP.pbip"
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from spb import tools  # noqa: E402
from spb.project import Project  # noqa: E402

PAGE = "Analytics Studio"
W, H = 1600, 1200

# --- palette taken from the reference ------------------------------------
BG = "#E9EBEF"
CARD = "#FFFFFF"
RAIL = "#FCFCFD"
TEXT = "#1E2430"
MUTED = "#8A93A3"
GRID = "#EFF1F4"
ORANGE = "#F7871F"
PURPLE = "#5B4FCF"
PINK = "#FF6B81"
GREEN = "#2BB673"
SOFT_ORANGE = "#FFF3E6"

# geometry (reference pixels)
APP = (80, 100, 1440, 1000)
LEFT = (80, 100, 280, 1000)
RIGHT = (1190, 100, 330, 1000)
MAIN_L, MAIN_R = 360, 1190


def text(x, y, value, size, weight=400, color=TEXT, align="left", width=None, **extra):
    layer = {"type": "text", "x": x, "y": y, "text": value, "size": size,
             "weight": weight, "color": color, "over": True, **extra}
    if align != "left":
        layer["align"] = align
    if width:
        layer["width"] = width
    return layer


def rect(x, y, w, h, fill, radius=0, stroke=None, shadow=False, opacity=1.0, over=False):
    layer = {"type": "rect", "rect": {"x": x, "y": y, "width": w, "height": h},
             "radius": radius, "fill": fill, "opacity": opacity}
    if stroke:
        layer["stroke"] = stroke
    if shadow:
        layer["shadow"] = True
    if over:
        layer["over"] = True
    return layer


def circle(x, y, size, fill, glyph="", glyph_size=0, glyph_color="#FFFFFF"):
    layers = [rect(x, y, size, size, fill, radius=size // 2, over=True)]
    if glyph:
        layers.append(text(x, y + size / 2 - glyph_size * 0.42, glyph, glyph_size, 700,
                           glyph_color, align="center", width=size))
    return layers


def line(x1, y1, x2, y2, color=GRID, width=1):
    return {"type": "line", "x1": x1, "y1": y1, "x2": x2, "y2": y2, "color": color, "width": width}


def build_scene() -> dict:
    layers: list[dict] = [
        rect(*APP, CARD, radius=18, shadow=True),
        rect(*LEFT, RAIL, radius="18px 0 0 18px"),
        rect(*RIGHT, RAIL, radius="0 18px 18px 0"),
        line(LEFT[0] + LEFT[2], 100, LEFT[0] + LEFT[2], 1100),
        line(RIGHT[0], 100, RIGHT[0], 1100),
        # window dots + collapse
        *[rect(104 + i * 18, 122, 10, 10, c, radius=5) for i, c in enumerate(("#FF6B6B", "#FFC93C", "#4ECB71"))],
        text(246, 118, "▭  ‹  ›", 11, 400, MUTED),
        # profile
        rect(104, 150, 48, 48, ORANGE, radius=14),
        text(104, 164, "AR", 14, 700, "#FFFFFF", align="center", width=48),
        text(164, 156, "AR Shakir", 14, 700),
        text(164, 178, "Sr. Visual Designer", 10, 400, MUTED),
        # teams
        text(104, 216, "Teams", 11, 500, MUTED),
        rect(104, 232, 232, 34, CARD, radius=8, stroke=GRID),
        text(118, 241, "Redwhale LLC", 11),
        text(318, 240, "⌄", 11, 400, MUTED),
        # menu header
        text(104, 290, "Menu", 11, 500, MUTED),
        # settings
        text(104, 494, "Settings & Beat", 11, 500, MUTED),
        # quick actions
        text(104, 588, "Quick Actions", 11, 500, MUTED),
        *[rect(104 + i * 44, 604, 36, 36, CARD, radius=10, stroke=GRID) for i in range(5)],
        *[text(104 + i * 44, 615, g, 12, 600, MUTED, align="center", width=36)
          for i, g in enumerate(("✎", "◉", "▤", "⚡", "★"))],
        # dashed invite
        {"type": "rect", "rect": {"x": 104, "y": 656, "width": 232, "height": 104},
         "radius": 12, "fill": "transparent", "stroke": "#D8DDE6"},
        *circle(204, 670, 32, ORANGE, "+", 16),
        text(104, 712, "Add New Invoice", 11, 700, TEXT, align="center", width=232),
        text(104, 730, "or use invite link", 9, 400, MUTED, align="center", width=232),
        # theme switch
        rect(104, 780, 232, 38, CARD, radius=10, stroke=GRID),
        text(104, 792, "☾  Dark", 10, 400, MUTED, align="center", width=116),
        rect(220, 784, 108, 30, CARD, radius=8, shadow=True),
        text(220, 792, "☀  Light", 10, 600, TEXT, align="center", width=108),
        # right rail top buttons
        rect(1214, 120, 40, 40, CARD, radius=12, stroke=GRID),
        text(1214, 130, "💬", 12, 400, MUTED, align="center", width=40),
        rect(1410, 120, 40, 40, CARD, radius=12, stroke=GRID),
        text(1410, 130, "🔔", 12, 400, MUTED, align="center", width=40),
        rect(1458, 118, 44, 44, CARD, radius=14, stroke=GRID),
        text(1458, 130, "👤", 12, 400, MUTED, align="center", width=44),
        # big avatar + ring
        {"type": "glow", "x": 85.6, "y": 21, "r": 12, "color": ORANGE, "opacity": 0.18},
        rect(1325, 196, 96, 96, ORANGE, radius=48),
        text(1325, 228, "AR", 24, 700, "#FFFFFF", align="center", width=96),
        rect(1334, 205, 78, 78, CARD, radius=39),
        text(1334, 232, "AR", 20, 700, ORANGE, align="center", width=78),
        text(1190, 312, "AR Shakir", 13, 700, TEXT, align="center", width=330),
        text(1190, 332, "Designer", 10, 400, MUTED, align="center", width=330),
        # right stats
        text(1206, 372, "457", 15, 700, TEXT, align="center", width=98),
        text(1206, 394, "Projects", 9, 400, MUTED, align="center", width=98),
        text(1306, 372, "450", 15, 700, TEXT, align="center", width=98),
        text(1306, 394, "Completed", 9, 400, MUTED, align="center", width=98),
        text(1406, 372, "12", 15, 700, TEXT, align="center", width=98),
        text(1406, 394, "Awards", 9, 400, MUTED, align="center", width=98),
        # project status
        text(1190, 700, "Project Status", 12, 700, TEXT, align="center", width=330),
        text(1190, 722, "121 / 143", 16, 700, TEXT, align="center", width=330),
        text(1190, 746, "tasks completed", 9, 400, MUTED, align="center", width=330),
        # main header
        text(384, 110, "Analytics", 30, 700, TEXT),
        text(384, 154, "Welcome back, Let’s get back to work.", 12, 400, MUTED),
        rect(860, 112, 260, 38, "#F4F6F9", radius=10),
        text(874, 123, "⌕   Search Dashboard", 11, 400, MUTED),
        rect(1132, 112, 36, 36, CARD, radius=10, stroke=GRID),
        text(1132, 121, "⚙", 13, 400, MUTED, align="center", width=36),
        # KPI internals
        *circle(400, 206, 36, PURPLE, "◉", 14),
        text(450, 214, "Total Connections", 10, 400, MUTED),
        *circle(666, 206, 36, PINK, "♡", 14),
        text(716, 214, "Security", 10, 400, MUTED),
        *circle(932, 206, 36, GREEN, "▣", 14),
        text(982, 214, "Total Items", 10, 400, MUTED),
        # KPI progress tracks + fills
        rect(400, 288, 220, 5, "#EDEFF4", radius=3),
        rect(400, 288, 160, 5, PURPLE, radius=3),
        rect(666, 288, 220, 5, "#EDEFF4", radius=3),
        rect(666, 288, 190, 5, PURPLE, radius=3),
        rect(932, 288, 220, 5, "#EDEFF4", radius=3),
        rect(932, 288, 90, 5, PURPLE, radius=3),
        text(400, 304, "▰  + 45%", 10, 600, PURPLE),
        text(666, 304, "▰  + 55%", 10, 600, PURPLE),
        text(932, 304, "▰  + 15%", 10, 600, PURPLE),
        # chart header stats
        text(400, 360, "Total Earnings", 10, 400, MUTED),
        text(400, 378, "500k", 13, 700, TEXT),
        text(560, 360, "Period", 10, 400, MUTED),
        text(560, 378, "1 Month", 13, 700, TEXT),
        text(720, 360, "Upcoming Projects", 10, 400, MUTED),
        text(720, 378, "245", 13, 700, TEXT),
        # mini cards
        rect(940, 340, 246, 96, CARD, radius=12, stroke=GRID),
        text(956, 356, "Personal Loans", 10, 400, MUTED),
        text(956, 374, "$45,000", 14, 700, TEXT),
        rect(940, 452, 246, 96, CARD, radius=12, stroke=GRID),
        text(956, 468, "Subscriptions", 10, 400, MUTED),
        text(956, 486, "$495", 14, 700, TEXT),
        rect(940, 564, 246, 96, CARD, radius=12, stroke=GRID),
        text(956, 580, "Income", 10, 400, MUTED),
        text(956, 598, "$15,000", 14, 700, TEXT),
        {"type": "grain", "opacity": 0.025},
    ]

    nav = [("Dashboard", "▤", ORANGE, True), ("Inbox", "✉", PINK, False),
           ("Accounts", "▦", PURPLE, False), ("Trending", "◔", "#F0A23C", False),
           ("Meetings", "▣", GREEN, False)]
    for index, (label, glyph, color, active) in enumerate(nav):
        top = 312 + index * 36
        if active:
            layers.append(rect(100, top - 8, 240, 34, SOFT_ORANGE, radius=8))
        layers.extend(circle(110, top - 4, 24, color, glyph, 10))
        layers.append(text(144, top, label, 11.5, 600 if active else 400,
                           ORANGE if active else MUTED))
        if label == "Meetings":
            layers.append(rect(310, top, 20, 18, ORANGE, radius=5))
            layers.append(text(310, top + 2, "3", 9, 700, "#FFFFFF", align="center", width=20))
    for index, (label, glyph, color) in enumerate((("Settings", "⚙", "#8A93A3"), ("Daily Beat", "◔", "#8A93A3"))):
        layers.extend(circle(110, 516 + index * 36, 24, color, glyph, 10))
        layers.append(text(144, 520 + index * 36, label, 11.5, 400, MUTED))

    rail_menu = [("Goals", "◎", PURPLE), ("Monthly Plan", "▤", PINK), ("Settings", "⚙", ORANGE)]
    for index, (label, glyph, color) in enumerate(rail_menu):
        top = 430 + index * 78
        layers.append(rect(1214, top, 282, 62, CARD, radius=14, shadow=True))
        layers.extend(circle(1230, top + 15, 32, ("#F1F3F8", "#FDECEF", "#FFF3E6")[index], glyph, 12, color))
        layers.append(text(1274, top + 24, label, 12, 600, TEXT))
        layers.append(text(1470, top + 22, "›", 15, 600, MUTED))

    return {
        "base": BG,
        "layers": layers,
        "slots": {
            "kpi1": {"x": 384, "y": 190, "width": 252, "height": 118,
                     "frame": {"fill": CARD, "radius": 12, "padding": 0, "stroke": GRID}},
            "kpi2": {"x": 650, "y": 190, "width": 252, "height": 118,
                     "frame": {"fill": CARD, "radius": 12, "padding": 0, "stroke": GRID}},
            "kpi3": {"x": 916, "y": 190, "width": 252, "height": 118,
                     "frame": {"fill": CARD, "radius": 12, "padding": 0, "stroke": GRID}},
            "v1": {"x": 450, "y": 232, "width": 176, "height": 34},
            "v2": {"x": 716, "y": 232, "width": 176, "height": 34},
            "v3": {"x": 982, "y": 232, "width": 176, "height": 34},
            "chart": {"x": 384, "y": 340, "width": 540, "height": 360,
                      "frame": {"fill": CARD, "radius": 12, "padding": 12, "stroke": GRID}},
            "customers": {"x": 384, "y": 724, "width": 380, "height": 300,
                          "frame": {"fill": CARD, "radius": 12, "padding": 16, "stroke": GRID}},
            "status": {"x": 780, "y": 724, "width": 392, "height": 300,
                       "frame": {"fill": CARD, "radius": 12, "padding": 16, "stroke": GRID}},
            "gauge": {"x": 1230, "y": 772, "width": 250, "height": 260},
        },
    }


def customers_html() -> str:
    rows = ""
    for index, (name, color) in enumerate((
        ("Harry Joe", "#F0A23C"), ("Martha June", "#F0A23C"),
        ("Sarah Altman", "#FF6B81"), ("Michael Clark", "#F0A23C"),
    )):
        rows += (
            "<div style='display:flex;align-items:center;gap:12px;padding:9px 0;'>"
            f"<div style='width:38px;height:38px;border-radius:50%;background:{color};flex:none;"
            "display:flex;align-items:center;justify-content:center;font-size:14px;font-weight:700;"
            f"color:#FFFFFF;'>{name[0]}</div>"
            "<div style='min-width:0;'>"
            f"<div style='font-size:11px;font-weight:600;color:{TEXT};'>{name}</div>"
            f"<div style='font-size:9px;color:{MUTED};'>24 Purchases  |  123 Likes</div>"
            "</div>"
            f"<div style='margin-left:auto;width:34px;height:34px;border-radius:10px;border:1px solid {GRID};"
            f"display:flex;align-items:center;justify-content:center;font-size:11px;color:{MUTED};'>✉</div>"
            "</div>"
        )
    return (
        "<div style='width:100vw;height:100vh;box-sizing:border-box;background:transparent;"
        "font-family:Segoe UI,system-ui,sans-serif;display:flex;flex-direction:column;'>"
        "<div style='display:flex;justify-content:space-between;align-items:center;'>"
        f"<div style='font-size:12px;font-weight:700;color:{TEXT};'>Latest Customers</div>"
        f"<div style='font-size:9px;color:{MUTED};'>View All</div></div>"
        f"{rows}</div>"
    )


def status_html() -> str:
    return (
        "<div style='width:100vw;height:100vh;box-sizing:border-box;background:transparent;"
        "font-family:Segoe UI,system-ui,sans-serif;display:flex;flex-direction:column;'>"
        f"<div style='font-size:12px;font-weight:700;color:{TEXT};'>Your Professional Status</div>"
        f"<div style='display:flex;justify-content:space-between;align-items:flex-start;margin-top:12px;'>"
        "<div>"
        f"<div style='font-size:10px;color:{MUTED};'>Current Level</div>"
        f"<div style='font-size:12px;font-weight:700;color:{TEXT};'>Expert</div>"
        f"<div style='font-size:10px;color:{MUTED};margin-top:14px;'>Spent</div>"
        f"<div style='font-size:12px;font-weight:700;color:{TEXT};'>$1,550 "
        f"<span style='color:{MUTED};font-weight:500;'>/ $3,500</span></div>"
        "</div>"
        "<svg xmlns='http://www.w3.org/2000/svg' width='150' height='150' viewBox='0 0 120 120'>"
        f"<circle cx='60' cy='60' r='46' fill='none' stroke='{GRID}' stroke-width='11'/>"
        f"<circle cx='60' cy='60' r='46' fill='none' stroke='{PURPLE}' stroke-width='11' "
        "stroke-dasharray='289' stroke-dashoffset='0' stroke-linecap='round' transform='rotate(-90 60 60)'/>"
        f"<circle cx='60' cy='60' r='46' fill='none' stroke='{PINK}' stroke-width='11' "
        "stroke-dasharray='90 289' stroke-linecap='round' transform='rotate(118 60 60)'/>"
        f"<circle cx='60' cy='60' r='46' fill='none' stroke='{GREEN}' stroke-width='11' "
        "stroke-dasharray='60 289' stroke-linecap='round' transform='rotate(196 60 60)'/>"
        f"<text x='60' y='66' text-anchor='middle' font-size='17' font-weight='700' fill='{TEXT}'>50%</text>"
        "</svg></div>"
        f"<div style='margin-top:auto;font-size:10px;color:{ORANGE};background:{SOFT_ORANGE};"
        f"border-radius:10px;padding:9px 12px;text-align:center;'>🚀 You'll get new Subscription offers</div>"
        "</div>"
    )


def gauge_html() -> str:
    return (
        "<div style='width:100vw;height:100vh;box-sizing:border-box;background:transparent;"
        "font-family:Segoe UI,system-ui,sans-serif;display:flex;align-items:center;justify-content:center;'>"
        "<svg xmlns='http://www.w3.org/2000/svg' width='250' height='160' viewBox='0 0 250 160'>"
        f"<path d='M25,130 A100,100 0 0 1 225,130' fill='none' stroke='{GRID}' stroke-width='26' stroke-linecap='round'/>"
        f"<path d='M25,130 A100,100 0 0 1 225,130' fill='none' stroke='{ORANGE}' stroke-width='26' "
        "stroke-linecap='round' stroke-dasharray='314' stroke-dashoffset='47'/>"
        f"<path d='M44,120 A90,90 0 0 1 206,120' fill='none' stroke='{SOFT_ORANGE}' stroke-width='3' "
        "stroke-dasharray='2 11'/>"
        f"<line x1='125' y1='130' x2='125' y2='52' stroke='{ORANGE}' stroke-width='4' "
        "stroke-linecap='round' transform='rotate(63 125 130)'/>"
        f"<circle cx='125' cy='130' r='9' fill='{ORANGE}'/>"
        f"<circle cx='125' cy='130' r='4' fill='#FFFFFF'/>"
        "</svg></div>"
    )


def build(project: Project) -> dict:
    tools.call_tool("spb_open", {"project_path": str(project.root)})
    tools.call_tool("spb_enable_html_content", {"project_path": str(project.root)})

    existing = next((pid for pid in project.page_ids()
                     if project.load_page(pid).get("displayName") == PAGE), None)
    page = existing or tools.call_tool(
        "spb_create_page",
        {"project_path": str(project.root), "display_name": PAGE,
         "width": W, "height": H, "activate": True},
    )["page"]
    tools.call_tool("spb_resize_page", {"project_path": str(project.root), "page": page, "width": W, "height": H})

    result = tools.call_tool(
        "spb_compose_page",
        {"project_path": str(project.root), "page": page,
         "spec": {"background": build_scene(), "arrange": False}},
    )

    values = [("v1", "População total", "#,##0", "mi", 1000000),
              ("v2", "Densidade (hab/km²)", "#,##0", "", None),
              ("v3", "IPCA 12m", "0.00", "%", None)]
    made = []
    for slot, measure, fmt, unit, scale in values:
        made.append(tools.call_tool("spb_add_html_component", {
            "project_path": str(project.root), "page": page, "kind": "kpi_tile",
            "label": measure, "measure": measure, "number_format": fmt, "unit": unit,
            "scale": scale, "fill": "none", "compact": True, "size": 18, "slot": slot,
        }))

    chart = tools.call_tool("spb_add_visual", {
        "project_path": str(project.root), "page": page, "kind": "combo",
        "table": "dCalendario", "field": "Mês", "measure": "IPCA mês", "series": "IPCA 12m",
        "slot": "chart", "alt_text": "IPCA mensal e acumulado em 12 meses",
    })

    # colunas laranja, como na referência (o tema padrão pinta de outra cor)
    data = project.load_visual(page, chart["visual"]["id"])
    data["visual"].setdefault("objects", {})["dataPoint"] = [
        {"properties": {"fill": {"solid": {"color": {"expr": {"Literal": {"Value": "'#F7871F'"}}}}}}}
    ]
    project.save_visual(page, chart["visual"]["id"], data)

    for slot, html in (("customers", customers_html()), ("status", status_html()), ("gauge", gauge_html())):
        made.append(tools.call_tool("spb_add_html_component", {
            "project_path": str(project.root), "page": page, "kind": "custom",
            "html": html, "slot": slot,
        }))

    audit = tools.call_tool("spb_audit", {"project_path": str(project.root), "page": page})
    validate = tools.call_tool("spb_validate", {"project_path": str(project.root)})
    preview = tools.call_tool("spb_preview", {"project_path": str(project.root), "page": page})
    return {
        "page": page,
        "size": [W, H],
        "components": len(made),
        "chart": chart["visual"]["id"],
        "chrome": result.get("chrome", {}).get("backend"),
        "audit": {"score": audit["score"], "grade": audit["grade"], "issues": [i["code"] for i in audit["issues"]]},
        "validate": {"ok": validate["ok"], "errors": len(validate["errors"])},
        "preview": preview["file"],
    }


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    target = argv[1] if len(argv) > 1 else r"C:\Users\ricar\Downloads\TESTE\Teste MCP.pbip"
    print(json.dumps(build(Project(target)), indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
