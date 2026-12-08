from __future__ import annotations

import json
import shutil
import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from spb import design, layout, tools, validate
from spb.audit import audit_page, audit_report
from spb.preview import render_page, write_preview
from spb.project import Project

SALES = """\
table Sales

\tcolumn Region
\t\tdataType: string

\tcolumn Amount
\t\tdataType: double
\t\tformatString: #,0

\tmeasure 'Total Sales' = SUM(Sales[Amount])
\t\tformatString: #,0

\tmeasure 'Units Sold' = COUNTROWS(Sales)
"""

DATE = """\
table Date

\tcolumn Month
\t\tdataType: string

\tcolumn Year
\t\tdataType: int64
"""


class SPBTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="spb-test-"))
        self.project = Project.create(self.tmp, "Test Report", design_system="corporate_light")
        model = self.project.model_path
        assert model is not None
        tables = model / "definition" / "tables"
        tables.mkdir(parents=True, exist_ok=True)
        (tables / "Sales.tmdl").write_text(SALES, encoding="utf-8")
        (tables / "Date.tmdl").write_text(DATE, encoding="utf-8")
        self.project.invalidate()

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ------------------------------------------------------------ scaffold
    def test_scaffold_layout(self) -> None:
        root = self.project.root
        self.assertTrue((self.tmp / "Test Report.pbip").exists())
        self.assertTrue((root / "definition.pbir").exists())
        self.assertTrue((root / ".platform").exists())
        self.assertTrue((root / "definition" / "pages" / "pages.json").exists())
        self.assertTrue((root / "StaticResources" / "RegisteredResources" / "spb-theme.json").exists())
        report = json.loads((root / "definition" / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["themeCollection"]["customTheme"]["name"], "spb-theme.json")
        names = {item["name"] for pkg in report["resourcePackages"] for item in pkg["items"]}
        self.assertIn("spb-theme.json", names)

    def test_theme_has_palette_and_style(self) -> None:
        theme = json.loads(self.project.theme_file().read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(theme["dataColors"]), 5)
        self.assertIn("textClasses", theme)
        self.assertIn("*", theme["visualStyles"])

    # ------------------------------------------------------------ model
    def test_read_model(self) -> None:
        model = self.project.model
        self.assertEqual(sorted(model.tables), ["Date", "Sales"])
        self.assertTrue(model.is_measure("Sales", "Total Sales"))
        self.assertTrue(model.is_column("Sales", "Region"))
        self.assertFalse(model.is_measure("Sales", "Region"))

    # ------------------------------------------------------------ compose
    def test_compose_page(self) -> None:
        page = self.project.resolve_page(None)
        result = tools.call_tool(
            "spb_compose_page",
            {
                "project_path": str(self.project.root),
                "page": page,
                "spec": {
                    "title": "Sales",
                    "subtitle": "2025",
                    "kpis": [
                        {"label": "Sales", "table": "Sales", "measure": "Total Sales"},
                        {"label": "Units", "table": "Sales", "measure": "Units Sold"},
                    ],
                    "charts": [
                        {"kind": "column", "title": "By month", "table": "Date", "field": "Month", "measure": "Total Sales"}
                    ],
                    "tables": [{"title": "Rows", "table": "Sales", "fields": ["Region"], "measures": ["Total Sales"]}],
                },
            },
        )
        self.assertEqual(result["visualCount"], 5)  # header + 2 kpi + chart + table
        self.assertEqual(result["layout"]["overlaps"], [])
        self.assertGreaterEqual(result["audit"]["score"], 90)

        check = validate.validate_project(self.project)
        self.assertTrue(check["ok"], check["errors"])
        self.assertEqual(check["warnings"], [])

        audit = audit_page(self.project, page)
        self.assertEqual(audit["grade"], "A")
        self.assertEqual(audit["counts"]["error"], 0)

    def test_chart_measure_resolved_to_its_own_table(self) -> None:
        page = self.project.resolve_page(None)
        tools.call_tool(
            "spb_compose_page",
            {
                "project_path": str(self.project.root),
                "spec": {
                    "charts": [
                        {"kind": "column", "title": "By month", "table": "Date", "field": "Month", "measure": "Total Sales"}
                    ]
                },
            },
        )
        visuals = self.project.visuals(page)
        chart = [v for v in visuals if v["visualType"] == "clusteredColumnChart"][0]
        self.assertEqual(chart["wells"]["Category"], ["Date.Month"])
        self.assertEqual(chart["wells"]["Y"], ["Sales.Total Sales"])

    # ------------------------------------------------------------ layout
    def test_layout_resolves_overlap(self) -> None:
        page = self.project.resolve_page(None)
        project = self.project
        for title in ("A", "B"):
            tools.call_tool(
                "spb_add_visual",
                {
                    "project_path": str(project.root),
                    "page": page,
                    "kind": "column",
                    "title": title,
                    "table": "Date",
                    "field": "Month",
                    "measure": "Total Sales",
                    "x": 100,
                    "y": 100,
                    "width": 400,
                    "height": 200,
                },
            )
        self.assertTrue(layout.collision_pairs(project.visuals(page)))
        result = tools.call_tool("spb_layout", {"project_path": str(project.root), "page": page})
        self.assertEqual(result["overlaps"], [])
        self.assertGreater(result["moved"], 0)

    def test_compose_fits_canvas(self) -> None:
        page = self.project.resolve_page(None)
        tools.call_tool(
            "spb_compose_page",
            {
                "project_path": str(self.project.root),
                "spec": {
                    "title": "Busy page",
                    "slicers": [{"table": "Date", "field": "Year"}],
                    "kpis": [
                        {"label": f"K{i}", "table": "Sales", "measure": "Total Sales"} for i in range(4)
                    ],
                    "charts": [
                        {"kind": "line", "table": "Date", "field": "Month", "measure": "Total Sales"} for _ in range(4)
                    ],
                    "tables": [{"table": "Sales", "fields": ["Region"], "measures": ["Total Sales"]}],
                },
            },
        )
        width, height = self.project.page_rect(page)
        for visual in self.project.visuals(page):
            pos = visual["position"]
            self.assertLessEqual(pos["x"] + pos["width"], width + 1)
            self.assertLessEqual(pos["y"] + pos["height"], height + 1)
            self.assertGreaterEqual(pos["x"], 0)
        self.assertEqual(layout.collision_pairs(self.project.visuals(page)), [])

    # ------------------------------------------------------------ style / design
    def test_design_system_switch_restyles(self) -> None:
        page = self.project.resolve_page(None)
        tools.call_tool(
            "spb_add_visual",
            {
                "project_path": str(self.project.root),
                "page": page,
                "kind": "card",
                "title": "Sales",
                "table": "Sales",
                "measure": "Total Sales",
            },
        )
        result = tools.call_tool(
            "spb_set_design_system",
            {"project_path": str(self.project.root), "design_system": "executive"},
        )
        self.assertEqual(result["designSystem"], "Executive")
        self.assertEqual(result["restyledVisuals"], 1)
        theme = json.loads(self.project.theme_file().read_text(encoding="utf-8"))
        self.assertIn("#16324F", [c.upper() for c in theme["dataColors"]])

    def test_brand_palette_is_readable(self) -> None:
        result = tools.call_tool("spb_brand_palette", {"brand": "#7B2D26"})
        palette = result["tokens"]["palette"]
        self.assertGreaterEqual(design.contrast_ratio(palette["text"], palette["bg"]), 4.5)
        self.assertGreaterEqual(design.contrast_ratio(palette["muted"], palette["surface"]), 3.0)
        self.assertEqual(len(palette["data"]), 6)
        for color in palette["data"]:
            self.assertRegex(color, r"^#[0-9A-F]{6}$")

    def test_partial_token_override_merges(self) -> None:
        tokens = design.merge_tokens(design.base_tokens(), {"palette": {"primary": "#0b4f9e"}})
        self.assertEqual(tokens["palette"]["primary"], "#0B4F9E")
        self.assertEqual(tokens["palette"]["accent"], "#E8A33D")  # untouched default
        self.assertGreaterEqual(len(tokens["palette"]["data"]), 5)

    def test_dark_system(self) -> None:
        tokens = design.preset_tokens("corporate_dark")
        self.assertGreater(design.contrast_ratio(tokens["palette"]["text"], tokens["palette"]["bg"]), 7)
        self.assertEqual(tokens["mode"], "dark")

    # ------------------------------------------------------------ preview / undo
    def test_preview_svg_is_valid_xml(self) -> None:
        page = self.project.resolve_page(None)
        tools.call_tool(
            "spb_compose_page",
            {
                "project_path": str(self.project.root),
                "spec": {"title": "T", "kpis": [{"label": "K", "table": "Sales", "measure": "Total Sales"}]},
            },
        )
        path = write_preview(self.project, page, "preview.svg")
        tree = ET.parse(path)
        self.assertEqual(tree.getroot().tag.endswith("svg"), True)
        self.assertIn("<rect", Path(path).read_text(encoding="utf-8"))

    def test_undo_restores_previous_state(self) -> None:
        page = self.project.resolve_page(None)
        before = len(self.project.visuals(page))
        tools.call_tool(
            "spb_add_visual",
            {
                "project_path": str(self.project.root),
                "page": page,
                "kind": "card",
                "title": "Sales",
                "table": "Sales",
                "measure": "Total Sales",
            },
        )
        self.assertEqual(len(self.project.visuals(page)), before + 1)
        tools.call_tool("spb_undo", {"project_path": str(self.project.root)})
        self.assertEqual(len(self.project.visuals(page)), before)

    def test_checker_survives_broken_binding(self) -> None:
        page = self.project.resolve_page(None)
        tools.call_tool(
            "spb_add_visual",
            {
                "project_path": str(self.project.root),
                "page": page,
                "kind": "card",
                "title": "Ghost",
                "table": "Sales",
                "measure": "Does Not Exist",
            },
        )
        check = validate.validate_project(self.project)
        self.assertTrue(check["ok"])
        self.assertTrue(any(w["code"] == "unknown-field" for w in check["warnings"]))

    def test_validator_catches_schema_property(self) -> None:
        """sortDefinition belongs in /visual/query — the visual root rejects it."""
        page = self.project.resolve_page(None)
        tools.call_tool(
            "spb_add_visual",
            {
                "project_path": str(self.project.root),
                "page": page,
                "kind": "bar",
                "title": "Por região",
                "table": "Sales",
                "field": "Region",
                "measure": "Total Sales",
                "sort": "desc",
            },
        )
        visual_id = self.project.visual_ids(page)[0]
        data = self.project.load_visual(page, visual_id)
        self.assertIn("sortDefinition", data["visual"]["query"])

        # Break it the way Power BI Desktop does not accept.
        data["visual"]["sortDefinition"] = data["visual"]["query"].pop("sortDefinition")
        self.project.save_visual(page, visual_id, data)

        check = validate.validate_project(self.project)
        codes = {error["code"] for error in check["errors"]}
        self.assertIn("schema-property", codes)

    def test_audit_detects_overlap_and_untitled(self) -> None:
        page = self.project.resolve_page(None)
        project = self.project
        tools.call_tool(
            "spb_add_visual",
            {
                "project_path": str(project.root),
                "page": page,
                "kind": "column",
                "title": "",
                "table": "Date",
                "field": "Month",
                "measure": "Total Sales",
                "x": 100,
                "y": 100,
                "width": 500,
                "height": 300,
            },
        )
        tools.call_tool(
            "spb_add_visual",
            {
                "project_path": str(project.root),
                "page": page,
                "kind": "column",
                "title": "",
                "table": "Date",
                "field": "Month",
                "measure": "Total Sales",
                "x": 200,
                "y": 150,
                "width": 500,
                "height": 300,
            },
        )
        result = audit_page(project, page)
        codes = {issue["code"] for issue in result["issues"]}
        self.assertIn("overlap", codes)
        self.assertIn("untitled-visual", codes)
        self.assertLess(result["score"], 100)


    # ------------------------------------------------------------ page ops
    def test_page_operations(self) -> None:
        page = self.project.page_ids()[0]
        result = tools.call_tool(
            "spb_page",
            {
                "project_path": str(self.project.root),
                "action": "rename",
                "page": page,
                "display_name": "Resumo",
            },
        )
        self.assertEqual(result["pages"][0]["displayName"], "Resumo")

        before = len(self.project.visual_ids(page))
        duplicated = tools.call_tool(
            "spb_page",
            {"project_path": str(self.project.root), "action": "duplicate", "page": page},
        )
        new_page = duplicated["page"]
        self.assertIn(new_page, self.project.page_ids())
        self.assertEqual(len(self.project.visual_ids(new_page)), before)

        order = list(reversed(self.project.page_ids()))
        tools.call_tool(
            "spb_page",
            {"project_path": str(self.project.root), "action": "reorder", "order": order},
        )
        self.assertEqual(self.project.pages_meta()["pageOrder"], order)

        tools.call_tool(
            "spb_page",
            {"project_path": str(self.project.root), "action": "activate", "page": page},
        )
        self.assertEqual(self.project.pages_meta()["activePageName"], page)

    def test_page_reorder_requires_every_page(self) -> None:
        from spb.util import SPBError

        with self.assertRaises(SPBError):
            tools.call_tool(
                "spb_page",
                {"project_path": str(self.project.root), "action": "reorder", "order": ["nao-existe"]},
            )

    # ------------------------------------------------------------ custom visual guard
    def test_validate_flags_unregistered_custom_visual(self) -> None:
        from spb.html_components import SECURE_GUID

        page = self.project.page_ids()[0]
        visual = self.project.add_visual(
            page,
            {
                "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.9.0/schema.json",
                "position": {"x": 0, "y": 0, "z": 0, "width": 300, "height": 100},
                "visual": {"visualType": SECURE_GUID, "query": {"queryState": {}}},
            },
        )
        codes = {error["code"] for error in validate.validate_project(self.project)["errors"]}
        self.assertIn("custom-visual-unregistered", codes)

        self.project.register_custom_visual(SECURE_GUID)
        codes = {error["code"] for error in validate.validate_project(self.project)["errors"]}
        self.assertNotIn("custom-visual-unregistered", codes)
        self.assertTrue(visual)

class ToolRegistryTest(unittest.TestCase):
    def test_every_tool_has_schema_and_description(self) -> None:
        names = set()
        for tool in tools.public_tools():
            self.assertTrue(tool["description"], tool["name"])
            self.assertEqual(tool["inputSchema"]["type"], "object")
            self.assertNotIn(tool["name"], names)
            names.add(tool["name"])
        self.assertGreaterEqual(len(names), 20)


    def test_unknown_tool_raises(self) -> None:
        from spb.util import SPBError

        with self.assertRaises(SPBError):
            tools.call_tool("spb_nope", {})

    def test_removed_model_tools_point_to_modeling_mcp(self) -> None:
        from spb.util import SPBError

        names = {tool["name"] for tool in tools.public_tools()}
        self.assertNotIn("spb_model_add_measure", names)
        self.assertNotIn("spb_model_add_calculated_column", names)

        for removed in ("spb_model_add_measure", "spb_model_add_calculated_column"):
            with self.assertRaises(SPBError) as caught:
                tools.call_tool(removed, {"table": "Sales", "name": "x", "expression": "1"})
            self.assertIn("powerbi-modeling-mcp", str(caught.exception))

    def test_tool_count(self) -> None:
        # 28 before the model-writing removal, minus 2, plus the HTML tools and spb_page.
        self.assertEqual(len(tools.public_tools()), 30)


if __name__ == "__main__":
    unittest.main()
