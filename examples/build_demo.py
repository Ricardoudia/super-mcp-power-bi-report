"""Build a two-page demo report end to end, without Power BI Desktop.

Run from the repository root:

    python examples/build_demo.py

It creates examples/demo/, seeds a small TMDL semantic model (so field bindings
are real), composes two pages, audits them and writes SVG previews.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from spb import build, project as project_mod, validate  # noqa: E402
from spb.audit import audit_page, audit_report  # noqa: E402
from spb.project import Project  # noqa: E402
from spb.preview import write_preview  # noqa: E402

DEMO = ROOT / "examples" / "demo"

SALES_TMDL = """\
table Sales

\tcolumn Region
\t\tdataType: string
\t\tlineageTag: 41f0c5a4-6f6b-4a01-9d5e-000000000001

\tcolumn Country
\t\tdataType: string
\t\tlineageTag: 41f0c5a4-6f6b-4a01-9d5e-000000000002

\tcolumn Amount
\t\tdataType: double
\t\tformatString: #,0
\t\tlineageTag: 41f0c5a4-6f6b-4a01-9d5e-000000000003

\tcolumn Cost
\t\tdataType: double
\t\tformatString: #,0
\t\tlineageTag: 41f0c5a4-6f6b-4a01-9d5e-000000000004

\tcolumn Units
\t\tdataType: int64
\t\tformatString: #,0
\t\tlineageTag: 41f0c5a4-6f6b-4a01-9d5e-000000000005

\tmeasure 'Total Sales' = SUM(Sales[Amount])
\t\tformatString: #,0
\t\tlineageTag: 41f0c5a4-6f6b-4a01-9d5e-000000000006

\tmeasure 'Units Sold' = SUM(Sales[Units])
\t\tformatString: #,0
\t\tlineageTag: 41f0c5a4-6f6b-4a01-9d5e-000000000007

\tmeasure 'Avg Order Value' = DIVIDE([Total Sales], [Units Sold])
\t\tformatString: #,0.00
\t\tlineageTag: 41f0c5a4-6f6b-4a01-9d5e-000000000008

\tmeasure 'Margin %' = DIVIDE([Total Sales] - SUM(Sales[Cost]), [Total Sales])
\t\tformatString: 0.0%
\t\tlineageTag: 41f0c5a4-6f6b-4a01-9d5e-000000000009
"""

DATE_TMDL = """\
table Date

\tcolumn Year
\t\tdataType: int64
\t\tformatString: 0
\t\tlineageTag: 41f0c5a4-6f6b-4a01-9d5e-000000000011

\tcolumn Month
\t\tdataType: string
\t\tlineageTag: 41f0c5a4-6f6b-4a01-9d5e-000000000012

\tcolumn Date
\t\tdataType: dateTime
\t\tformatString: dd/mm/yyyy
\t\tlineageTag: 41f0c5a4-6f6b-4a01-9d5e-000000000013
"""

PRODUCT_TMDL = """\
table Product

\tcolumn Name
\t\tdataType: string
\t\tlineageTag: 41f0c5a4-6f6b-4a01-9d5e-000000000021

\tcolumn Category
\t\tdataType: string
\t\tlineageTag: 41f0c5a4-6f6b-4a01-9d5e-000000000022
"""


def seed_model(project: Project) -> Path:
    model_path = project.model_path
    if model_path is None:
        raise SystemExit("Semantic model folder was not scaffolded")
    tables = model_path / "definition" / "tables"
    tables.mkdir(parents=True, exist_ok=True)
    (tables / "Sales.tmdl").write_text(SALES_TMDL, encoding="utf-8")
    (tables / "Date.tmdl").write_text(DATE_TMDL, encoding="utf-8")
    (tables / "Product.tmdl").write_text(PRODUCT_TMDL, encoding="utf-8")
    (model_path / "definition" / "model.tmdl").write_text(
        "model Model\n\tculture: en-US\n", encoding="utf-8"
    )
    project.invalidate()
    return model_path


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if DEMO.exists():
        shutil.rmtree(DEMO)
    DEMO.mkdir(parents=True)

    project = Project.create(DEMO, "Sales Performance", design_system="corporate_light")
    seed_model(project)

    overview = project.resolve_page("Overview")
    page_spec = {
        "title": "Sales Performance",
        "subtitle": "FY 2025  ·  All regions  ·  Data as of 31 Dec 2025",
        "slicers": [{"table": "Date", "field": "Year", "title": "Year"}],
        "kpis": [
            {"label": "Total sales", "table": "Sales", "measure": "Total Sales"},
            {"label": "Units sold", "table": "Sales", "measure": "Units Sold"},
            {"label": "Avg order value", "table": "Sales", "measure": "Avg Order Value"},
            {"label": "Margin %", "table": "Sales", "measure": "Margin %"},
        ],
        "charts": [
            {"kind": "column", "title": "Revenue by month", "table": "Date", "field": "Month", "measure": "Total Sales"},
            {"kind": "line", "title": "Trend by month", "table": "Date", "field": "Month", "measure": "Total Sales"},
        ],
        "tables": [
            {"title": "Top products", "table": "Product", "fields": ["Name", "Category"], "measures": ["Total Sales"]}
        ],
    }
    first = build.compose_page(project, overview, page_spec, replace=True)

    breakdown = project.add_page("Regional breakdown", width=1280, height=720, activate=True)
    second = build.compose_page(
        project,
        breakdown,
        {
            "title": "Where the revenue comes from",
            "subtitle": "FY 2025  ·  Region and category mix",
            "charts": [
                {"kind": "bar", "title": "Revenue by region", "table": "Sales", "field": "Region", "measure": "Total Sales"},
                {"kind": "donut", "title": "Revenue by category", "table": "Product", "field": "Category", "measure": "Total Sales"},
            ],
            "insights": [
                {
                    "heading": "What stands out",
                    "text": "EMEA carries the largest share of revenue; Home & Office is the fastest growing category.",
                }
            ],
        },
        replace=True,
    )

    reports = {}
    for page_id in project.page_ids():
        page = project.load_page(page_id)
        audit = audit_page(project, page_id)
        svg = write_preview(project, page_id, f"previews/{page_id}.svg")
        reports[page.get("displayName", page_id)] = {
            "page": page_id,
            "visuals": len(project.visual_ids(page_id)),
            "score": audit["score"],
            "grade": audit["grade"],
            "issues": [f"{i['severity']}: {i['message']}" for i in audit["issues"]],
            "preview": svg,
        }

    check = validate.validate_project(project)
    summary = {
        "project": str(project.root),
        "pages": reports,
        "audit": audit_report(project),
        "validation": {
            "ok": check["ok"],
            "errors": check["errors"],
            "warnings": check["warnings"][:5],
            "summary": check["summary"],
        },
        "compose": {"overview": first["visualCount"], "breakdown": second["visualCount"]},
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    return 0 if check["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
