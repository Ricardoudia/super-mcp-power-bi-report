from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from spb import custom, html, tools
from spb.project import Project

GUID = "HtmlViewerA1B2C3"


class CustomVisualTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="spb-custom-"))
        self.project = Project.create(self.tmp, "Custom Report", design_system="warm_pastel")
        self._install_fake_html_viewer()

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _install_fake_html_viewer(self) -> None:
        folder = self.project.root / "CustomVisuals" / GUID
        (folder / "resources").mkdir(parents=True)
        (folder / "package.json").write_text(
            json.dumps(
                {
                    "visual": {"guid": GUID, "displayName": "HTML Viewer", "version": "1.0.0"},
                    "resources": [{"file": f"resources/{GUID}.pbiviz.json"}],
                }
            ),
            encoding="utf-8",
        )
        (folder / "resources" / f"{GUID}.pbiviz.json").write_text(
            json.dumps(
                {
                    "visual": {"guid": GUID},
                    "capabilities": {
                        "dataRoles": [
                            {"name": "html", "displayName": "HTML", "kind": "Measure"},
                            {"name": "values", "displayName": "Values", "kind": "Grouping"},
                        ]
                    },
                }
            ),
            encoding="utf-8",
        )
        report_path = self.project.definition / "report.json"
        report = json.loads(report_path.read_text(encoding="utf-8"))
        report.setdefault("publicCustomVisuals", []).append(GUID)
        report.setdefault("resourcePackages", []).append(
            {"name": GUID, "type": "CustomVisual", "items": [{"name": f"{GUID}.pbiviz.json", "path": f"{GUID}.pbiviz.json", "type": "CustomVisualMetadata"}]}
        )
        report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    def test_lists_and_finds_html_viewer(self) -> None:
        visuals = custom.list_custom_visuals(self.project)
        self.assertEqual(len(visuals), 1)
        self.assertEqual(visuals[0]["displayName"], "HTML Viewer")
        self.assertEqual(len(visuals[0]["dataRoles"]), 2)
        viewer = custom.find_html_viewer(visuals)
        self.assertIsNotNone(viewer)
        self.assertEqual(custom.measure_role(viewer), "html")

    def test_html_renderer_output(self) -> None:
        tokens = self.project.tokens
        panels = [
            {"kind": "header", "rect": {"x": 28, "y": 0, "width": 1200, "height": 76}, "title": "Vendas", "subtitle": "2026"},
            {"kind": "kpi", "rect": {"x": 28, "y": 90, "width": 280, "height": 104}, "label": "Receita", "fill": "#DCEBE5"},
            {"kind": "chart", "rect": {"x": 28, "y": 210, "width": 600, "height": 300}, "title": "Tendência"},
        ]
        document = html.render_chrome_html(panels, tokens, 1280, 720)
        self.assertIn("<!DOCTYPE html>", document)
        self.assertIn("Vendas", document)
        self.assertIn("RECEITA", document)
        self.assertIn("#DCEBE5", document)
        self.assertIn("border-radius:18px", document)
        self.assertIn("pointer-events:none", document)

    def test_compose_with_html_chrome(self) -> None:
        page = self.project.resolve_page(None)
        result = tools.call_tool(
            "spb_compose_page",
            {
                "project_path": str(self.project.root),
                "page": page,
                "spec": {
                    "chrome": "html",
                    "title": "Painel",
                    "subtitle": "teste",
                    "kpis": [{"label": "Valor", "table": "Layout", "measure": "SPB_HTML"}] if False else [],
                },
            },
        )
        self.assertEqual(result["chrome"]["backend"], "html")
        self.assertIn("html", result["chrome"]["roles"])

        visuals = self.project.visuals(page)
        layer = [v for v in visuals if v["visualType"] == GUID]
        self.assertEqual(len(layer), 1, "the HTML layer should be created")
        self.assertEqual(layer[0]["position"]["x"], 0)
        self.assertEqual(layer[0]["position"]["width"], 1280)

        model = self.project.model
        layer_measures = [m.name for m in (model.table("Layout").measures if model.table("Layout") else []) if m.name.startswith("SPB_HTML")]
        self.assertEqual(len(layer_measures), 1, "one layer measure per page")
        measure = model.object("Layout", layer_measures[0])
        self.assertIn("DOCTYPE html", measure.expression)

    def test_add_html_card_binds_measure(self) -> None:
        page = self.project.resolve_page(None)
        result = tools.call_tool(
            "spb_add_html_card",
            {
                "project_path": str(self.project.root),
                "page": page,
                "label": "População",
                "measure": "População total",
                "unit": "mi",
                "scale": 1000000,
                "number_format": "#,##0.0",
            },
        )
        self.assertEqual(result["viewer"], "HTML Viewer")
        self.assertIn("html", result["roles"])

        measure = self.project.model.object("Layout", result["measure"])
        self.assertIsNotNone(measure)
        self.assertIn("FORMAT(DIVIDE([População total], 1000000)", measure.expression)

        visuals = self.project.visuals(page)
        card = [v for v in visuals if v["visualType"] == GUID]
        self.assertEqual(len(card), 1)
        self.assertEqual(card[0]["position"]["width"] > 0, True)

    def test_measure_role_requires_roles(self) -> None:
        from spb.util import SPBError

        with self.assertRaises(SPBError):
            custom.measure_role({"displayName": "x", "dataRoles": []})


if __name__ == "__main__":
    unittest.main()
