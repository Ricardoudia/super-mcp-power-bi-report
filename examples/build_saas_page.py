"""Build the "Painel SaaS" page: app shell (HTML) + live components + one chart.

Style reference: tinted backdrop, dark sidebar, top bar with search pill, white
rounded cards. Everything decorative comes from the HTML layer; the data comes
from HTML components (live DAX) and one native chart. Colors come from the
active design tokens so the page stays inside the design contract.

Uso:
    python examples/build_saas_page.py "C:\\caminho\\Teste MCP.pbip"
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from spb import html_components as comps, tools  # noqa: E402
from spb.project import Project  # noqa: E402

PAGE = "Painel SaaS"


def _css(tokens: dict) -> dict[str, str]:
    palette = tokens["palette"]
    return {
        "text": palette["text"],
        "muted": palette["muted"],
        "surface": palette["surface"],
        "grid": palette.get("grid") or palette["muted"],
        "primary": palette["primary"],
        "data": palette.get("data") or [palette["primary"]],
    }


def card_open(css: dict, title: str, subtitle: str = "") -> str:
    head = f"<div style='font-size:12px;font-weight:700;color:{css['text']};'>{title}</div>"
    if subtitle:
        head += f"<div style='font-size:10px;color:{css['muted']};margin-top:2px;'>{subtitle}</div>"
    return (
        f"<div style='width:100vw;height:100vh;box-sizing:border-box;background:{css['surface']};"
        "border-radius:12px;padding:14px 16px;overflow:hidden;"
        "box-shadow:0 2px 10px rgba(20,50,40,.06);font-family:Segoe UI,system-ui,sans-serif;'>"
        + head
    )


def sparkline(points: str, color: str) -> str:
    return (
        "<svg width='96' height='22' viewBox='0 0 96 22' style='display:block;margin-top:6px;'>"
        f"<polyline points='{points}' fill='none' stroke='{color}' stroke-width='2' "
        "stroke-linecap='round' stroke-linejoin='round'/></svg>"
    )


def visitors_html(css: dict) -> str:
    def cell(value: str, points: str) -> str:
        return (
            "<div>"
            f"<div style='font-size:17px;font-weight:700;color:{css['text']};'>{value}</div>"
            f"<div style='font-size:10px;color:{css['muted']};'>Lorem ipsum</div>"
            f"{sparkline(points, css['primary'])}"
            "</div>"
        )

    return (
        card_open(css, "Visitantes")
        + "<div style='display:grid;grid-template-columns:1fr 1fr;gap:14px 18px;margin-top:14px;'>"
        + cell("12.9K", "0,16 16,9 32,13 48,6 64,11 80,5 96,8")
        + cell("65%", "0,14 16,12 32,8 48,11 64,6 80,9 96,4")
        + cell("212.9K", "0,18 16,14 32,10 48,13 64,7 80,10 96,5")
        + cell("1m 45s", "0,12 16,15 32,9 48,12 64,8 80,11 96,6")
        + "</div></div>"
    )


def rings_html(css: dict) -> str:
    colors = css["data"]

    def ring(percent: int, color: str, total: str) -> str:
        return (
            "<div style='text-align:center;'>"
            f"<div style='width:92px;height:92px;border-radius:50%;background:conic-gradient({color} 0 {percent}%, {css['grid']} {percent}% 100%);"
            "display:flex;align-items:center;justify-content:center;'>"
            "<div style='width:68px;height:68px;border-radius:50%;background:"
            f"{css['surface']};display:flex;align-items:center;justify-content:center;"
            f"font-size:14px;font-weight:700;color:{css['text']};'>{percent}%</div></div>"
            f"<div style='font-size:10px;color:{css['muted']};margin-top:8px;line-height:1.5;'>Lorem ipsum<br>"
            f"<b style='color:{css['text']};font-size:11px;'>{total}</b></div></div>"
        )

    return (
        card_open(css, "Progresso", "Metas do trimestre")
        + "<div style='display:flex;gap:34px;margin-top:10px;'>"
        + ring(85, colors[3], "222")
        + ring(40, colors[2], "100")
        + ring(65, colors[4], "780")
        + "</div></div>"
    )


def lists_html(css: dict) -> str:
    def column(title: str, rows: list[str]) -> str:
        body = "".join(
            "<div style='display:flex;justify-content:space-between;font-size:10.5px;"
            f"color:{css['text']};padding:5px 0;border-bottom:1px solid {css['grid']};'>"
            f"<span>{row}</span><span style='color:{css['muted']};'>›</span></div>"
            for row in rows
        )
        return (
            "<div style='flex:1;'>"
            f"<div style='font-size:11px;font-weight:700;color:{css['text']};margin-bottom:4px;'>{title}</div>"
            f"{body}</div>"
        )

    return (
        card_open(css, "Top Produtos & Compradores")
        + "<div style='display:flex;gap:18px;margin-top:10px;'>"
        + column("Top Produtos", ["Lorem ipsum", "Lorem ipsum", "Lorem ipsum"])
        + column("Top Compradores", ["Lorem ipsum", "Lorem ipsum", "Lorem ipsum"])
        + "</div></div>"
    )


def build(project: Project) -> dict:
    tools.call_tool("spb_open", {"project_path": str(project.root)})
    tools.call_tool("spb_enable_html_content", {"project_path": str(project.root)})

    existing = next(
        (pid for pid in project.page_ids() if project.load_page(pid).get("displayName") == PAGE),
        None,
    )
    page = existing or tools.call_tool(
        "spb_create_page",
        {"project_path": str(project.root), "display_name": PAGE, "width": 1280, "height": 720, "activate": True},
    )["page"]
    if existing:
        tools.call_tool("spb_page", {"project_path": str(project.root), "action": "activate", "page": page})

    tokens = project.tokens
    css = _css(tokens)
    shell = comps.saas_shell(
        tokens,
        1280,
        720,
        cards=[{"x": 206, "y": 202, "width": 640, "height": 300, "title": "Analytics", "subtitle": "Últimos 6 meses"}],
        app_title="Visão geral",
        initials="IN",
    )

    tools.call_tool(
        "spb_compose_page",
        {
            "project_path": str(project.root),
            "page": page,
            "spec": {"chrome": "html", "chrome_html": shell, "arrange": False},
        },
    )

    kpis = [
        ("População", "População total", "#,##0.0", "mi", 1000000, 206),
        ("Densidade", "Densidade (hab/km²)", "#,##0.0", "", None, 470),
        ("IPCA 12 meses", "IPCA 12m", "0.00", "%", None, 734),
        ("IPCA no mês", "IPCA mês", "0.00", "%", None, 998),
    ]
    made = []
    for label, measure, fmt, unit, scale, x in kpis:
        made.append(
            tools.call_tool(
                "spb_add_html_component",
                {
                    "project_path": str(project.root),
                    "page": page,
                    "kind": "kpi_tile",
                    "label": label,
                    "measure": measure,
                    "number_format": fmt,
                    "unit": unit,
                    "scale": scale,
                    "fill": css["surface"],
                    "rect": {"x": x, "y": 96, "width": 252, "height": 92},
                },
            )
        )

    for html, rect in (
        (visitors_html(css), {"x": 862, "y": 202, "width": 388, "height": 300}),
        (rings_html(css), {"x": 206, "y": 514, "width": 640, "height": 180}),
        (lists_html(css), {"x": 862, "y": 514, "width": 388, "height": 180}),
    ):
        made.append(
            tools.call_tool(
                "spb_add_html_component",
                {"project_path": str(project.root), "page": page, "kind": "custom", "html": html, "rect": rect},
            )
        )

    chart = tools.call_tool(
        "spb_add_visual",
        {
            "project_path": str(project.root),
            "page": page,
            "kind": "column",
            "title": "",
            "table": "Estados",
            "field": "Região",
            "measure": "População total",
            "x": 222,
            "y": 246,
            "width": 608,
            "height": 238,
            "alt_text": "População por região",
            "surface": False,
        },
    )

    audit = tools.call_tool("spb_audit", {"project_path": str(project.root), "page": page})
    preview = tools.call_tool("spb_preview", {"project_path": str(project.root), "page": page})
    return {
        "page": page,
        "components": len(made),
        "chart": chart["visual"]["id"],
        "audit": {"score": audit["score"], "grade": audit["grade"], "issues": [i["code"] for i in audit["issues"]]},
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
