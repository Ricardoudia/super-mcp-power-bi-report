"""Popula o modelo semântico do projeto "Teste MCP" e constrói a interface.

Fontes (API pública do IBGE, sem chave):
  * População estimada por UF — SIDRA 6579 (referência 2026)
  * Área territorial por UF — SIDRA 4714 (Censo 2022)
  * IPCA mensal — SIDRA 7060, variação do mês (%)
  * Regiões — API de Localidades

Os valores foram capturados em 06/12/2026 e ficam embutidos como #table no M, para
o relatório abrir e renderizar sem depender de rede.

Uso:
    python examples/build_teste_mcp.py "C:\\caminho\\Teste MCP.pbip"
"""

from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from spb import tools  # noqa: E402
from spb.project import Project  # noqa: E402

# --------------------------------------------------------------------- dados

# (código IBGE, sigla, nome, região, população 2026, área km² 2022)
ESTADOS = [
    (11, "RO", "Rondônia", "Norte", 1757338, 237754.172),
    (12, "AC", "Acre", "Norte", 887794, 164173.429),
    (13, "AM", "Amazonas", "Norte", 4360926, 1559255.881),
    (14, "RR", "Roraima", "Norte", 761012, 223644.530),
    (15, "PA", "Pará", "Norte", 8756324, 1245870.704),
    (16, "AP", "Amapá", "Norte", 809953, 142470.762),
    (17, "TO", "Tocantins", "Norte", 1595994, 277423.627),
    (21, "MA", "Maranhão", "Nordeste", 7024557, 329651.496),
    (22, "PI", "Piauí", "Nordeste", 3392617, 251755.481),
    (23, "CE", "Ceará", "Nordeste", 9302211, 148894.447),
    (24, "RN", "Rio Grande do Norte", "Nordeste", 3463737, 52809.599),
    (25, "PB", "Paraíba", "Nordeste", 4182828, 56467.242),
    (26, "PE", "Pernambuco", "Nordeste", 9583176, 98067.877),
    (27, "AL", "Alagoas", "Nordeste", 3221128, 27830.661),
    (28, "SE", "Sergipe", "Nordeste", 2307255, 21938.188),
    (29, "BA", "Bahia", "Nordeste", 14889472, 564760.429),
    (31, "MG", "Minas Gerais", "Sudeste", 21460311, 586513.983),
    (32, "ES", "Espírito Santo", "Sudeste", 4150692, 46074.448),
    (33, "RJ", "Rio de Janeiro", "Sudeste", 17225410, 43750.425),
    (35, "SP", "São Paulo", "Sudeste", 46179008, 248219.485),
    (41, "PR", "Paraná", "Sul", 11952456, 199298.981),
    (42, "SC", "Santa Catarina", "Sul", 8312759, 95730.690),
    (43, "RS", "Rio Grande do Sul", "Sul", 11233317, 281707.151),
    (50, "MS", "Mato Grosso do Sul", "Centro-Oeste", 2946317, 357142.082),
    (51, "MT", "Mato Grosso", "Centro-Oeste", 3950330, 903208.361),
    (52, "GO", "Goiás", "Centro-Oeste", 7495033, 340242.859),
    (53, "DF", "Distrito Federal", "Centro-Oeste", 3009996, 5760.784),
]

# (AAAAMM, variação % no mês)
IPCA = [
    (202411, 0.39), (202412, 0.52), (202501, 0.16), (202502, 1.31),
    (202503, 0.56), (202504, 0.43), (202505, 0.26), (202506, 0.24),
    (202507, 0.26), (202508, -0.11), (202509, 0.48), (202510, 0.09),
    (202511, 0.18), (202512, 0.33), (202601, 0.33), (202602, 0.70),
    (202603, 0.88), (202604, 0.67), (202605, 0.58), (202606, 0.16),
    (202607, 0.07), (202608, -0.32), (202609, 0.82), (202610, 0.14),
]

MESES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def mes_curto(periodo: int) -> str:
    return f"{MESES[periodo % 100 - 1]}/{str(periodo)[2:4]}"


def trimestre(periodo: int) -> str:
    ano, mes = str(periodo)[:4], periodo % 100
    return f"{(mes - 1) // 3 + 1}T{ano}"


# --------------------------------------------------------------------- TMDL

def m_table(headers: list[str], rows: list[list[object]], types: dict[str, str]) -> list[str]:
    """Build the M lines of an embedded #table with explicit column types."""
    lines = ["let", "    Fonte = #table("]
    lines.append("        {" + ", ".join(f'"{h}"' for h in headers) + "},")
    lines.append("        {")
    for index, row in enumerate(rows):
        cells = []
        for value in row:
            if isinstance(value, str):
                cells.append('"' + value.replace('"', '""') + '"')
            elif isinstance(value, int):
                cells.append(str(value))
            elif isinstance(value, float):
                cells.append(repr(value))
            else:
                cells.append(str(value))
        comma = "," if index < len(rows) - 1 else ""
        lines.append("            {" + ", ".join(cells) + "}" + comma)
    lines.append("        }")
    lines.append("    ),")
    transforms = ", ".join(f'{{"{name}", {kind}}}' for name, kind in types.items())
    lines.append(f"    Tipada = Table.TransformColumnTypes(Fonte, {{{transforms}}})")
    lines.append("in")
    lines.append("    Tipada")
    return lines


def q(name: str) -> str:
    return name if name.replace("_", "").isalnum() and name[0].isalpha() else f"'{name}'"


def column(name: str, dtype: str, fmt: str = "", summarize: str = "none", sort_by: str = "", source: str = "") -> list[str]:
    out = [f"\tcolumn {q(name)}", f"\t\tdataType: {dtype}"]
    if fmt:
        out.append(f"\t\tformatString: {fmt}")
    if sort_by:
        out.append(f"\t\tsortByColumn: {q(sort_by)}")
    out.append(f"\t\tsummarizeBy: {summarize}")
    if source:
        out.append(f"\t\tsourceColumn: {source}")
    out.append(f"\t\tlineageTag: {uuid.uuid4()}")
    return out


def measure(name: str, expression: str, fmt: str = "") -> list[str]:
    out = [f"\tmeasure {q(name)} = {expression}"]
    if fmt:
        out.append(f"\t\tformatString: {fmt}")
    out.append(f"\t\tlineageTag: {uuid.uuid4()}")
    return out


def partition(name: str, m_lines: list[str]) -> list[str]:
    out = [f"\tpartition {q(name)} = m", "\t\tmode: import", "\t\tsource ="]
    for line in m_lines:
        out.append("\t\t\t\t" + line if line else "")
    out.append("")
    out.append("\tannotation PBI_ResultType = Table")
    return out


def write_table(model_dir: Path, name: str, body: list[str]) -> Path:
    path = model_dir / "tables" / f"{name}.tmdl"
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "\n".join([f"table {q(name)}", f"\tlineageTag: {uuid.uuid4()}", ""] + body) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")
    return path


def build_model(project: Project) -> dict[str, object]:
    model_path = project.model_path
    if model_path is None:
        raise SystemExit("SemanticModel não encontrado ao lado do relatório")
    model_dir = model_path / "definition"
    (model_dir / "tables").mkdir(parents=True, exist_ok=True)

    est_body: list[str] = []
    est_body += column("UF", "string", source="UF")
    est_body += [""]
    est_body += column("Estado", "string", source="Estado")
    est_body += [""]
    est_body += column("Região", "string", source="Região")
    est_body += [""]
    est_body += column("População", "int64", fmt="#,0", summarize="sum", source="População")
    est_body += [""]
    est_body += column("Área", "double", fmt="#,0.0", summarize="sum", source="Área")
    est_body += [""]
    est_body += measure("População total", "SUM(Estados[População])", "#,0")
    est_body += [""]
    est_body += measure("Densidade (hab/km²)", "DIVIDE([População total], SUM(Estados[Área]))", "#,0.0")
    est_body += [""]
    est_body += measure(
        "Participação",
        "DIVIDE([População total], CALCULATE([População total], ALL(Estados)))",
        "0.0%",
    )
    est_body += [""]
    est_body += partition(
        "Estados",
        m_table(
            ["UF", "Estado", "Região", "População", "Área"],
            [[sigla, nome, regiao, pop, area] for _, sigla, nome, regiao, pop, area in ESTADOS],
            {"População": "Int64.Type", "Área": "type number"},
        ),
    )
    write_table(model_dir, "Estados", est_body)

    ipca_body: list[str] = []
    ipca_body += column("Data", "dateTime", fmt="dd/mm/yyyy", source="Data")
    ipca_body += [""]
    ipca_body += column("Mês", "string", source="Mês")
    ipca_body += [""]
    ipca_body += column("Valor", "double", fmt="0.00", summarize="sum", source="Valor")
    ipca_body += [""]
    ipca_body += measure("IPCA mês", "SUM(IPCA[Valor])", "0.00")
    ipca_body += [""]
    ipca_rows = []
    for periodo, valor in IPCA:
        ano, mes = str(periodo)[:4], periodo % 100
        ipca_rows.append([f"{ano}-{mes:02d}-01", mes_curto(periodo), valor])
    ipca_body += partition(
        "IPCA",
        m_table(["Data", "Mês", "Valor"], ipca_rows, {"Data": "type date", "Valor": "type number"}),
    )
    write_table(model_dir, "IPCA", ipca_body)

    cal_body: list[str] = []
    cal_body += column("Data", "dateTime", fmt="dd/mm/yyyy", source="Data")
    cal_body += [""]
    cal_body += column("Ano", "int64", fmt="0", summarize="none", source="Ano")
    cal_body += [""]
    cal_body += column("Mês", "string", sort_by="MesAno", source="Mês")
    cal_body += [""]
    cal_body += column("MesAno", "string", source="MesAno")
    cal_body += [""]
    cal_body += column("Trimestre", "string", source="Trimestre")
    cal_body += [""]
    # Deliberately not TIME INTELLIGENCE: SUMX/TOPN works whether or not the
    # calendar is marked as a date table, so the card never comes up blank.
    cal_body += measure(
        "IPCA 12m",
        "SUMX(TOPN(12, VALUES(dCalendario[Data]), dCalendario[Data], DESC), [IPCA mês])",
        "0.00",
    )
    cal_body += [""]
    cal_rows = []
    for periodo, _ in IPCA:
        ano, mes = str(periodo)[:4], periodo % 100
        cal_rows.append([f"{ano}-{mes:02d}-01", int(ano), mes_curto(periodo), f"{ano}-{mes:02d}", trimestre(periodo)])
    cal_body += partition(
        "dCalendario",
        m_table(
            ["Data", "Ano", "Mês", "MesAno", "Trimestre"],
            cal_rows,
            {"Data": "type date", "Ano": "Int64.Type"},
        ),
    )
    write_table(model_dir, "dCalendario", cal_body)

    rel = (
        f"relationship {uuid.uuid4()}\n"
        "\tfromColumn: IPCA.Data\n"
        "\ttoColumn: dCalendario.Data\n"
    )
    (model_dir / "relationships.tmdl").write_text(rel, encoding="utf-8", newline="\n")

    model_file = model_dir / "model.tmdl"
    text = model_file.read_text(encoding="utf-8")
    refs = "\n".join(f"ref table {q(name)}" for name in ("Estados", "IPCA", "dCalendario"))
    if "ref table Estados" not in text:
        text = text.replace("ref cultureInfo en-US", refs + "\n\nref cultureInfo en-US")
    model_file.write_text(text, encoding="utf-8", newline="\n")

    project.invalidate()
    return {
        "model": str(model_path),
        "tables": ["Estados", "IPCA", "dCalendario"],
        "rows": {"Estados": len(ESTADOS), "IPCA": len(IPCA), "dCalendario": len(IPCA)},
    }


# --------------------------------------------------------------------- interface

def build_report(project: Project) -> dict[str, object]:
    tools.call_tool("spb_open", {"project_path": str(project.root)})
    tools.call_tool("spb_set_design_system", {"design_system": "warm_pastel", "restyle_existing": True})

    page = next(
        (pid for pid in project.page_ids() if "Brasil" in str(project.load_page(pid).get("displayName", ""))),
        project.page_ids()[0],
    )
    tools.call_tool("spb_resize_page", {"page": page, "width": 1280, "height": 720})

    overview = tools.call_tool(
        "spb_compose_page",
        {
            "page": page,
            "spec": {
                "chrome": "html",
                "title": "Brasil em números",
                "kpi_render": "html",
                "subtitle": "População 2026  ·  Área territorial 2022  ·  IPCA nov/2024–out/2026  ·  Fonte: IBGE",
                "kpis": [
                    {"label": "População estimada", "table": "Estados", "measure": "População total",
                     "number_format": "#,##0.0", "unit": "mi", "scale": 1000000},
                    {"label": "Densidade (hab/km²)", "table": "Estados", "measure": "Densidade (hab/km²)"},
                    {"label": "IPCA 12 meses (%)", "table": "dCalendario", "measure": "IPCA 12m", "number_format": "0.00"},
                    {"label": "IPCA no mês (%)", "table": "IPCA", "measure": "IPCA mês", "number_format": "0.00"},
                ],
                "charts": [
                    {
                        "kind": "line",
                        "title": "IPCA mensal (%)",
                        "table": "dCalendario",
                        "field": "Mês",
                        "measure": "IPCA mês",
                        "span": 8,
                    },
                    {
                        "kind": "bar",
                        "title": "População por região",
                        "table": "Estados",
                        "field": "Região",
                        "measure": "População total",
                        "span": 4,
                        "labels": True,
                    },
                ],
                "insights": [
                    {
                        "heading": "Leitura do período",
                        "text": (
                            "O Sudeste concentra 41,6% da população (89,1 mi), mais que Norte e "
                            "Centro-Oeste somados. O IPCA voltou a acelerar em set/26 (0,82%), "
                            "após dois meses em queda."
                        ),
                    }
                ],
            },
        },
    )

    ranking_page = next(
        (
            pid
            for pid in project.page_ids()
            if pid.startswith("Ranking") or "Ranking" in str(project.load_page(pid).get("displayName", ""))
        ),
        None,
    )
    if ranking_page is None:
        ranking_page = tools.call_tool(
            "spb_create_page",
            {"display_name": "Ranking", "width": 1280, "height": 720, "activate": True},
        )["page"]

    ranking = tools.call_tool(
        "spb_compose_page",
        {
            "page": ranking_page,
            "spec": {
                "chrome": "html",
                "title": "Ranking por UF",
                "subtitle": "População estimada 2026 · barras da maior para a menor",
                "charts": [
                    {
                        "kind": "bar",
                        "title": "População por UF",
                        "table": "Estados",
                        "field": "Estado",
                        "measure": "População total",
                        "sort": "desc",
                    }
                ],
            },
        },
    )

    detail_page = next(
        (
            pid
            for pid in project.page_ids()
            if pid.startswith(("Detalhe", "Base")) or "Base de dados" in str(project.load_page(pid).get("displayName", ""))
        ),
        None,
    )
    if detail_page is None:
        detail_page = tools.call_tool(
            "spb_create_page",
            {"display_name": "Base de dados", "width": 1280, "height": 720, "activate": False},
        )["page"]

    detail = tools.call_tool(
        "spb_compose_page",
        {
            "page": detail_page,
            "spec": {
                "chrome": "html",
                "title": "Base de dados",
                "subtitle": "27 unidades da federação · ordenado por população",
                "tables": [
                    {
                        "title": "Unidades da federação",
                        "table": "Estados",
                        "fields": ["Estado", "Região"],
                        "measures": ["População total", "Densidade (hab/km²)", "Participação"],
                        "sort": "desc",
                    }
                ],
            },
        },
    )

    audit = tools.call_tool("spb_audit", {})
    validation = tools.call_tool("spb_validate", {})
    previews = {}
    for page_id in project.page_ids():
        previews[page_id] = tools.call_tool("spb_preview", {"page": page_id})["file"]

    return {
        "overview": overview.get("visualCount"),
        "ranking": ranking.get("visualCount"),
        "detail": detail.get("visualCount"),
        "chrome": overview.get("chrome"),
        "audit": {"score": audit["score"], "grade": audit["grade"]},
        "validation": {"ok": validation["ok"], "errors": validation["errors"][:5]},
        "previews": previews,
    }


def main(argv: list[str]) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    target = argv[1] if len(argv) > 1 else r"C:\Users\ricar\Downloads\TESTE\Teste MCP.pbip"
    project = Project(target)
    model = build_model(project)
    report = build_report(project)
    print(json.dumps({"project": str(project.root), "model": model, "report": report}, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
