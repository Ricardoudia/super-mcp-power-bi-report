"""Styled background in HTML, everything else native.

The page proves the split: `background` draws the chrome (sidebar, header band,
card frames, decorations) and every piece of content is a **native Power BI
visual** placed in a slot — no HTML component, no custom visual.

Uso:
    python examples/build_scene_native_page.py "C:\\caminho\\Teste MCP.pbip"
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from spb import tools  # noqa: E402
from spb.project import Project  # noqa: E402

PAGE = "Cena + Nativos"
W, H = 1280, 720

BG = "#E8EBF2"
CARD = "#FFFFFF"
SIDE = "#1D2A44"
SIDE_MUTED = "#9AA6C4"
INK = "#182033"
MUTED = "#6B7793"
GRID = "#E4E8F1"
ACCENT = "#4C6FFF"
ACCENT_2 = "#7A5CFF"


def text(x, y, value, size, weight=400, color=INK, align="left", width=None, letterSpacing=None):
    layer = {"type": "text", "x": x, "y": y, "text": value, "size": size,
             "weight": weight, "color": color, "over": True}
    if letterSpacing:
        layer["letterSpacing"] = letterSpacing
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


def build_scene() -> dict:
    menu = [("Visão geral", True), ("Vendas", False), ("Clientes", False), ("Produtos", False), ("Relatórios", False)]
    layers: list[dict] = [
        # decorative mesh + glow sit on the canvas, behind the app card
        {"type": "mesh", "blobs": [
            {"x": 88, "y": 2, "r": 26, "color": ACCENT},
            {"x": 99, "y": 8, "r": 18, "color": ACCENT_2},
        ]},
        {"type": "glow", "x": 96, "y": -4, "r": 22, "color": ACCENT_2, "opacity": 0.22},
        # canvas + app card
        rect(16, 16, 1248, 688, CARD, radius=18, shadow=True),
        # dark sidebar
        rect(16, 16, 224, 688, SIDE, radius="18px 0 0 18px"),
        rect(40, 40, 34, 34, ACCENT, radius=11),
        text(40, 48, "▦", 13, 700, "#FFFFFF", align="center", width=34),
        text(84, 44, "CONTOSO", 11, 700, "#FFFFFF", letterSpacing=1.2),
        text(84, 60, "Analytics", 9, 400, SIDE_MUTED),
        # header band
        {"type": "linear", "rect": {"x": 240, "y": 16, "width": 1024, "height": 64},
         "angle": 100, "stops": [{"at": 0, "color": ACCENT}, {"at": 100, "color": ACCENT_2}]},
        text(264, 28, "Visão geral", 19, 700, "#FFFFFF"),
        text(264, 54, "Cena HTML no fundo · conteúdo 100% nativo", 9.5, 400, "#D9E1FF"),
        text(1000, 34, "1 de dezembro, 2026", 9.5, 500, "#E6EBFF"),
        # sidebar menu
        text(40, 100, "MENU", 8.5, 700, SIDE_MUTED),
        text(40, 640, "Fonte: IBGE", 8.5, 400, SIDE_MUTED),
        {"type": "grain", "opacity": 0.03},
    ]

    for index, (label, active) in enumerate(menu):
        top = 120 + index * 34
        if active:
            layers.append(rect(32, top - 6, 192, 30, "#2B3A5E", radius=9))
        layers.append(rect(44, top, 4, 14, ACCENT if active else "#3A4A70", radius=2, over=True))
        layers.append(text(60, top, label, 10.5, 600 if active else 400,
                           "#FFFFFF" if active else SIDE_MUTED))

    return {
        "base": BG,
        "layers": layers,
        "slots": {
            "kpi1": {"x": 256, "y": 104, "width": 300, "height": 96,
                     "frame": {"fill": CARD, "radius": 12, "padding": 14, "stroke": GRID}},
            "kpi2": {"x": 574, "y": 104, "width": 300, "height": 96,
                     "frame": {"fill": CARD, "radius": 12, "padding": 14, "stroke": GRID}},
            "kpi3": {"x": 892, "y": 104, "width": 300, "height": 96,
                     "frame": {"fill": CARD, "radius": 12, "padding": 14, "stroke": GRID}},
            "combo": {"x": 256, "y": 216, "width": 604, "height": 292,
                      "frame": {"fill": CARD, "radius": 12, "padding": 12, "stroke": GRID}},
            "table": {"x": 878, "y": 216, "width": 314, "height": 292,
                      "frame": {"fill": CARD, "radius": 12, "padding": 12, "stroke": GRID}},
            "columns": {"x": 256, "y": 524, "width": 452, "height": 164,
                        "frame": {"fill": CARD, "radius": 12, "padding": 10, "stroke": GRID}},
            "bars": {"x": 726, "y": 524, "width": 466, "height": 164,
                     "frame": {"fill": CARD, "radius": 12, "padding": 10, "stroke": GRID}},
        },
    }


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

    # --- native visuals only -------------------------------------------------
    added = []
    kpis = [
        ("kpi1", "População total"),
        ("kpi2", "Densidade (hab/km²)"),
        ("kpi3", "IPCA 12m"),
    ]
    for slot, measure in kpis:
        added.append(tools.call_tool("spb_add_visual", {
            "project_path": str(project.root), "page": page, "kind": "card",
            "table": "Estados" if "IPCA" not in measure else "dCalendario",
            "measure": measure, "slot": slot, "alt_text": measure,
        }))

    added.append(tools.call_tool("spb_add_visual", {
        "project_path": str(project.root), "page": page, "kind": "combo",
        "table": "dCalendario", "field": "Mês", "measure": "IPCA mês",
        "series": "IPCA 12m", "slot": "combo",
        "alt_text": "IPCA mensal e acumulado em 12 meses",
    }))
    added.append(tools.call_tool("spb_add_visual", {
        "project_path": str(project.root), "page": page, "kind": "table",
        "table": "Estados", "fields": ["Estado", "Região"],
        "measures": ["População total"], "slot": "table",
        "alt_text": "Estados por população",
    }))
    added.append(tools.call_tool("spb_add_visual", {
        "project_path": str(project.root), "page": page, "kind": "column",
        "table": "Estados", "field": "Região", "measure": "População total",
        "slot": "columns", "sort": "desc", "alt_text": "População por região",
    }))
    added.append(tools.call_tool("spb_add_visual", {
        "project_path": str(project.root), "page": page, "kind": "bar",
        "table": "Estados", "field": "Estado", "measure": "População total",
        "slot": "bars", "sort": "desc", "alt_text": "Estados mais populosos",
    }))

    # --- botões transparentes na sidebar (ações de navegação entram depois) ---
    buttons = []
    for index, label in enumerate(("Visão geral", "Vendas", "Clientes", "Produtos", "Relatórios")):
        buttons.append(tools.call_tool("spb_add_visual", {
            "project_path": str(project.root), "page": page, "kind": "button",
            "x": 32, "y": 114 + index * 34, "width": 192, "height": 30,
            "alt_text": f"Ir para {label}",
        }))

    audit = tools.call_tool("spb_audit", {"project_path": str(project.root), "page": page})
    validate = tools.call_tool("spb_validate", {"project_path": str(project.root)})
    preview = tools.call_tool("spb_preview", {"project_path": str(project.root), "page": page})
    return {
        "page": page,
        "size": [W, H],
        "native_visuals": len(added),
        "buttons": len(buttons),
        "html_components": 0,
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
