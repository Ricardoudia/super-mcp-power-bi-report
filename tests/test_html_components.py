from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from spb import layout, tools
from spb.html_components import REGULAR_GUID, SECURE_GUID
from spb.project import Project


class HtmlComponentTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="spb-html-"))
        self.project = Project.create(self.tmp, "HTML Report", design_system="warm_pastel")

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _call(self, name: str, **args):
        return tools.call_tool(name, {"project_path": str(self.project.root), **args})

    def _measure(self, name: str):
        self.project.invalidate()
        return self.project.model.object("Layout", name)

    # ------------------------------------------------------------ enable
    def test_enable_registers_secure_guid(self) -> None:
        result = self._call("spb_enable_html_content")
        self.assertEqual(result["edition"], "secure")
        self.assertEqual(result["guid"], SECURE_GUID)
        self.assertTrue(result["registered"])

        report = json.loads((self.project.definition / "report.json").read_text(encoding="utf-8"))
        self.assertIn(SECURE_GUID, report["publicCustomVisuals"])

        config = json.loads((self.project.state_dir / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(config["html_content_edition"], "secure")

    def test_enable_is_idempotent(self) -> None:
        self._call("spb_enable_html_content")
        again = self._call("spb_enable_html_content")
        self.assertFalse(again["registered"])
        report = json.loads((self.project.definition / "report.json").read_text(encoding="utf-8"))
        self.assertEqual(report["publicCustomVisuals"].count(SECURE_GUID), 1)

    def test_enable_detects_regular_edition_in_use(self) -> None:
        page = self.project.resolve_page(None)
        self.project.ensure_layout_table()
        self.project.add_raw_measure("Layout", "HTML_X", '"<div>x</div>"')
        visual = {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.9.0/schema.json",
            "position": {"x": 0, "y": 0, "z": 0, "width": 200, "height": 100},
            "visual": {"visualType": REGULAR_GUID, "query": {"queryState": {"content": {"projections": []}}}},
        }
        self.project.add_visual(page, visual)
        result = self._call("spb_enable_html_content")
        self.assertEqual(result["edition"], "regular")
        self.assertTrue(result["detected"])
        self.assertEqual(result["guid"], REGULAR_GUID)

    # ------------------------------------------------------------ components
    def test_kpi_tile_uses_tokens_and_live_measure(self) -> None:
        result = self._call(
            "spb_add_html_component",
            kind="kpi_tile",
            label="População",
            measure="População total",
            unit="mi",
            scale=1000000,
            number_format="#,##0.0",
        )
        self.assertEqual(result["kind"], "kpi_tile")
        measure = self._measure(result["measure"])
        self.assertIsNotNone(measure)
        self.assertIn("FORMAT(DIVIDE([População total], 1000000)", measure.expression)
        self.assertIn("spb-fill", measure.expression)
        self.assertIn("linear-gradient", measure.expression)
        self.assertIn("mi", measure.expression)

        visual = self.project.load_visual(self.project.page_ids()[0], result["visual"])
        self.assertEqual(visual["visual"]["visualType"], SECURE_GUID)
        self.assertEqual(list(visual["visual"]["query"]["queryState"].keys()), ["content"])
        self.assertEqual(visual["annotations"][0]["value"], "kpi_tile")

    def test_insight_card_renders_heading(self) -> None:
        result = self._call(
            "spb_add_html_component",
            kind="insight_card",
            heading="Leitura do período",
            text="O Sudeste concentra 41% da população.",
        )
        measure = self._measure(result["measure"])
        self.assertIn("Leitura do período", measure.expression)
        self.assertIn("Sudeste", measure.expression)

    def test_status_table_has_one_format_per_row(self) -> None:
        result = self._call(
            "spb_add_html_component",
            kind="status_table",
            title="Semáforo",
            rows=[
                {"label": "Receita", "measure": "Total Sales", "status": "good"},
                {"label": "Custo", "measure": "Cost", "status": "bad"},
            ],
        )
        measure = self._measure(result["measure"])
        self.assertEqual(measure.expression.count("FORMAT(["), 2)
        self.assertIn("spb-dot", measure.expression)

    def test_badge_row_and_banner(self) -> None:
        badges = self._call(
            "spb_add_html_component",
            kind="badge_row",
            badges=[{"label": "UFs", "value": "27"}, {"label": "Regiões", "value": "5"}],
        )
        self.assertIn("spb-badge", self._measure(badges["measure"]).expression)

        banner = self._call("spb_add_html_component", kind="header_banner", title="Painel", subtitle="2026")
        html = self._measure(banner["measure"]).expression
        self.assertIn("spb-banner-title", html)
        self.assertIn("Painel", html)

    def test_custom_template_placeholders(self) -> None:
        result = self._call(
            "spb_add_html_component",
            kind="custom",
            template="<div class='x'>{texto}</div>",
            placeholders={"texto": "olá"},
        )
        self.assertIn("olá", self._measure(result["measure"]).expression)

    # ------------------------------------------------------------ compose
    def test_compose_accepts_html_block(self) -> None:
        page = self.project.resolve_page(None)
        result = self._call(
            "spb_compose_page",
            page=page,
            spec={
                "html": [
                    {"kind": "header_banner", "title": "Painel", "subtitle": "2026"},
                    {"kind": "kpi_tile", "label": "UF", "measure": "População total", "span": 3},
                    {"kind": "insight_card", "heading": "Nota", "text": "texto"},
                ]
            },
        )
        self.assertEqual(len(result.get("html", [])), 3)
        visuals = self.project.visuals(page)
        html_visuals = [v for v in visuals if v["visualType"] == SECURE_GUID]
        self.assertEqual(len(html_visuals), 3)
        self.assertEqual(layout.collision_pairs(visuals), [])
        positions = {v["kind"]: v["position"] for v in html_visuals}
        self.assertLess(positions["header_banner"]["y"], positions["kpi_tile"]["y"])

    def test_compose_html_and_native_together(self) -> None:
        page = self.project.resolve_page(None)
        self.project.ensure_layout_table()
        self._call(
            "spb_compose_page",
            page=page,
            spec={
                "html": [{"kind": "kpi_tile", "label": "UF", "measure": "População total", "span": 3}],
                "insights": [{"heading": "Nota", "text": "texto"}],
            },
        )
        visuals = self.project.visuals(page)
        self.assertEqual(layout.collision_pairs(visuals), [])
        self.assertTrue(any(v["visualType"] == SECURE_GUID for v in visuals))

    # ------------------------------------------------------------ markup source
    def test_card_and_kpi_tile_share_one_markup(self) -> None:
        from spb import cards, html_components

        tokens = self.project.tokens
        fill = "#DCEBE5"
        params = dict(label="População", measure="População total", number_format="#,##0.0", unit="mi", scale=1000000, fill=fill)
        self.assertEqual(
            cards.card_dax(
                "População",
                "População total",
                fill,
                tokens,
                number_format="#,##0.0",
                unit="mi",
                scale=1000000,
            ),
            html_components.kpi_tile(tokens, **params),
        )

        made = self._call(
            "spb_add_html_card",
            label="População",
            measure="População total",
            fill=fill,
            unit="mi",
            scale=1000000,
            number_format="#,##0.0",
        )
        self.assertEqual(self._measure(made["measure"]).expression, html_components.kpi_tile(tokens, **params))

    # ------------------------------------------------------------ layout heights
    def test_compose_uses_natural_height_per_kind(self) -> None:
        from spb import html_components as comps

        page = self.project.resolve_page(None)
        self._call(
            "spb_compose_page",
            page=page,
            spec={
                "html": [
                    {"kind": "header_banner", "title": "Painel", "subtitle": "2026"},
                    {"kind": "kpi_tile", "label": "UF", "measure": "População total", "span": 3},
                    {"kind": "insight_card", "heading": "Nota", "text": "texto", "span": 12},
                ]
            },
        )
        visuals = {v["kind"]: v["position"] for v in self.project.visuals(page) if v.get("kind")}
        self.assertAlmostEqual(visuals["kpi_tile"]["height"], comps.HEIGHTS["kpi_tile"], delta=1.0)
        self.assertAlmostEqual(visuals["insight_card"]["height"], comps.HEIGHTS["insight_card"], delta=1.0)
        self.assertLessEqual(visuals["header_banner"]["height"], comps.HEIGHTS["header_banner"] + 1)
        self.assertEqual(layout.collision_pairs(self.project.visuals(page)), [])

    # ------------------------------------------------------------ preview
    def test_preview_renders_components_not_guids(self) -> None:
        from spb.preview import render_page

        page = self.project.resolve_page(None)
        self._call(
            "spb_compose_page",
            page=page,
            spec={
                "chrome": "html",
                "title": "Painel X",
                "html": [{"kind": "kpi_tile", "label": "UF", "measure": "População total", "span": 3}],
            },
        )
        svg = render_page(self.project, page)
        self.assertNotIn(SECURE_GUID, svg)
        self.assertIn("<foreignObject", svg)
        self.assertIn("Painel X", svg)  # chrome layer panels, not the GUID
        self.assertIn("spb-fill", svg)  # the component markup


    # ------------------------------------------------------------ layout
    def test_layout_respects_component_kind_and_layer(self) -> None:
        page = self.project.resolve_page(None)
        made = self._call("spb_add_html_component", kind="kpi_tile", label="UF", measure="População total", span=3)
        # a full-bleed chrome layer must never be moved by spb_layout
        layer = self.project.add_visual(
            page,
            {
                "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.9.0/schema.json",
                "position": {"x": 0, "y": 0, "z": 0, "width": 1280, "height": 720},
                "visual": {"visualType": SECURE_GUID, "query": {"queryState": {}}},
            },
        )
        self._call("spb_layout", page=page, force=True)

        visuals = {v["id"]: v for v in self.project.visuals(page)}
        card = visuals[made["visual"]]
        self.assertAlmostEqual(card["position"]["height"], 104, delta=1)
        self.assertLess(card["position"]["width"], 330)
        self.assertEqual(visuals[layer]["position"]["x"], 0)
        self.assertEqual(visuals[layer]["position"]["width"], 1280)


    def test_layout_refuses_chrome_page_without_force(self) -> None:
        from spb.util import SPBError

        page = self.project.resolve_page(None)
        self.project.add_visual(
            page,
            {
                "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.9.0/schema.json",
                "position": {"x": 0, "y": 0, "z": 0, "width": 1280, "height": 720},
                "visual": {"visualType": SECURE_GUID, "query": {"queryState": {}}},
            },
        )
        with self.assertRaises(SPBError):
            self._call("spb_layout", page=page)


    def test_component_zeroes_visual_padding(self) -> None:
        page = self.project.resolve_page(None)
        made = self._call("spb_add_html_component", kind="kpi_tile", label="X", measure="M")
        data = self.project.load_visual(page, made["visual"])
        padding = data["visual"]["visualContainerObjects"]["padding"][0]["properties"]
        for side in ("top", "right", "bottom", "left"):
            self.assertEqual(padding[side]["expr"]["Literal"]["Value"], "0D")

    # ------------------------------------------------------------ audit rules
    def test_audit_flags_component_without_measure(self) -> None:
        from spb.audit import audit_page

        page = self.project.resolve_page(None)
        made = self._call("spb_add_html_component", kind="kpi_tile", label="X", measure="M")
        data = self.project.load_visual(page, made["visual"])
        data["visual"]["query"] = {"queryState": {}}
        self.project.save_visual(page, made["visual"], data)

        codes = {issue["code"] for issue in audit_page(self.project, page)["issues"]}
        self.assertIn("html-no-measure", codes)

    def test_audit_flags_large_markup(self) -> None:
        from spb.audit import audit_page
        from spb.html_components import MAX_MARKUP

        page = self.project.resolve_page(None)
        self._call(
            "spb_add_html_component",
            kind="custom",
            html="<div>" + ("x" * (MAX_MARKUP + 10)) + "</div>",
        )
        codes = {issue["code"] for issue in audit_page(self.project, page)["issues"]}
        self.assertIn("html-markup-large", codes)

    def test_audit_flags_regular_edition_and_off_token_custom(self) -> None:
        from spb.audit import audit_page

        page = self.project.resolve_page(None)
        made = self._call(
            "spb_add_html_component",
            kind="custom",
            html="<div style='color:#FF00FF'>x</div>",
        )
        data = self.project.load_visual(page, made["visual"])
        data["visual"]["visualType"] = REGULAR_GUID
        self.project.save_visual(page, made["visual"], data)

        codes = {issue["code"] for issue in audit_page(self.project, page)["issues"]}
        self.assertIn("html-unsafe-custom", codes)
        self.assertIn("html-off-tokens", codes)

    # ------------------------------------------------------------ alt text
    def test_component_gets_alt_text(self) -> None:
        page = self.project.resolve_page(None)
        made = self._call("spb_add_html_component", kind="kpi_tile", label="População", measure="M")
        data = self.project.load_visual(page, made["visual"])
        alt = data["visual"]["visualContainerObjects"]["general"][0]["properties"]["altText"]["expr"]["Literal"]["Value"]
        self.assertIn("População", alt)

    # ------------------------------------------------------------ DAX escaping
    def test_hostile_measure_name_and_format_are_escaped(self) -> None:
        from spb import html_components

        tokens = self.project.tokens
        expression = html_components.kpi_tile(tokens, "X", 'Total]Sales "x"', '0.0"%"')
        self.assertIn('[Total]]Sales "x"]', expression)
        self.assertIn('"0.0""%"""', expression)

        table = html_components.status_table(
            tokens,
            "T",
            [{"label": "L", "measure": "A]B", "status": "good"}],
        )
        self.assertIn("[A]]B]", table)


if __name__ == "__main__":
    unittest.main()
