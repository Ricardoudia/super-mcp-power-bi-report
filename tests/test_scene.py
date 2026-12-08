from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from spb import design, scene, tools
from spb.html_components import SECURE_GUID
from spb.project import Project


def _light() -> dict:
    return {
        "base": "#F2F4F1",
        "layers": [
            {"type": "mesh", "blobs": [{"x": 18, "y": 8, "r": 38, "color": "token:primary"}]},
            {"type": "blob", "rect": {"x": 60, "y": 40, "width": 120, "height": 90}, "radius": "50% 50% 45% 55%", "fill": "token:data.1"},
            {"type": "glow", "x": 82, "y": 18, "r": 22, "color": "token:data.2"},
            {"type": "grain", "opacity": 0.05},
            {"type": "rect", "rect": {"x": 16, "y": 16, "width": 1248, "height": 688}, "radius": 20, "fill": "token:surface", "shadow": True},
            {"type": "text", "x": 300, "y": 24, "text": "Analytics", "size": 22, "weight": 700},
            {"type": "line", "x1": 284, "y1": 16, "x2": 284, "y2": 704, "color": "token:grid"},
            {"type": "linear", "rect": {"x": 0, "y": 0, "width": 16, "height": 720}, "angle": 90, "stops": [{"at": 0, "color": "token:bg"}, {"at": 100, "color": "token:primary"}]},
        ],
        "slots": {
            "kpi": {"x": 300, "y": 90, "width": 200, "height": 92,
                    "frame": {"fill": "token:surface", "radius": 12, "padding": 12, "stroke": "token:grid"}},
            "chart": {"x": 300, "y": 200, "width": 404, "height": 260,
                      "frame": {"fill": "token:surface", "radius": 12, "padding": 14}},
        },
    }


def _dark() -> dict:
    return {
        "base": "#101614",
        "layers": [
            {"type": "glow", "x": 70, "y": 10, "r": 40, "color": "token:primary", "opacity": 0.5},
            {"type": "rect", "rect": {"x": 16, "y": 16, "width": 1248, "height": 688}, "radius": 20, "fill": "#18211E"},
            {"type": "text", "x": 40, "y": 30, "text": "Editorial", "size": 26, "weight": 700, "color": "#FFFFFF"},
            {"type": "line", "x1": 40, "y1": 70, "x2": 1240, "y2": 70, "color": "#2C3833"},
        ],
        "slots": {"kpi": {"x": 40, "y": 100, "width": 200, "height": 92,
                          "frame": {"fill": "#1E2925", "radius": 12, "padding": 12}}},
    }


class SceneTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tokens = design.preset_tokens("warm_pastel")

    # ------------------------------------------------------------ renderer
    def test_every_layer_type_renders(self) -> None:
        markup = scene.render_scene(_light(), self.tokens, 1280, 720)
        for marker in ("radial-gradient", "border-radius:50% 50% 45% 55%", "<svg", "linear-gradient", "box-shadow", ">Analytics<", "data:image/svg+xml"):
            self.assertIn(marker, markup, f"missing {marker}")

    def test_two_scenes_same_renderer_differ(self) -> None:
        light = scene.render_scene(_light(), self.tokens, 1280, 720)
        dark = scene.render_scene(_dark(), self.tokens, 1280, 720)
        self.assertNotEqual(light, dark)
        self.assertIn(">Editorial<", dark)
        self.assertIn(">Analytics<", light)

    def test_unknown_token_and_layer_fail_with_guidance(self) -> None:
        from spb.util import SPBError

        with self.assertRaises(SPBError):
            scene.render_scene({"base": "token:nope"}, self.tokens, 1280, 720)
        with self.assertRaises(SPBError):
            scene.render_scene({"base": "#fff", "layers": [{"type": "hologram"}]}, self.tokens, 1280, 720)

    def test_grain_is_xml_safe(self) -> None:
        markup = scene.render_scene({"base": "#fff", "layers": [{"type": "grain", "opacity": 0.05}]}, self.tokens, 1280, 720)
        fragment = markup[markup.index("url(") : markup.index("url(") + 160]
        self.assertIn("%3Csvg", fragment)
        self.assertNotIn("<svg", fragment)

    def test_slot_box_applies_padding(self) -> None:
        box = scene.slot_box(_light()["slots"]["kpi"])
        self.assertEqual((box["x"], box["y"]), (312.0, 102.0))
        self.assertEqual((box["width"], box["height"]), (176.0, 68.0))


class SceneComposeTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="spb-scene-"))
        self.project = Project.create(self.tmp, "Scene", design_system="warm_pastel")
        self.page = self.project.resolve_page(None)
        tools.call_tool("spb_enable_html_content", {"project_path": str(self.project.root)})

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _call(self, name: str, **args):
        return tools.call_tool(name, {"project_path": str(self.project.root), **args})

    def _audit_codes(self) -> set[str]:
        from spb.audit import audit_page

        return {issue["code"] for issue in audit_page(self.project, self.page)["issues"]}

    def test_scene_renders_and_slot_pins_the_visual(self) -> None:
        result = self._call(
            "spb_compose_page",
            page=self.page,
            spec={
                "background": _light(),
                "charts": [
                    {"kind": "column", "table": "Estados", "field": "Região",
                     "measure": "População total", "slot": "chart"}
                ],
                "arrange": True,
            },
        )
        self.assertEqual(result["chrome"]["backend"], "html")
        visuals = self.project.visuals(self.page)
        chart = next(v for v in visuals if v["visualType"] == "clusteredColumnChart")
        box = scene.slot_box(_light()["slots"]["chart"])
        self.assertAlmostEqual(chart["position"]["x"], box["x"], delta=0.6)
        self.assertAlmostEqual(chart["position"]["width"], box["width"], delta=0.6)

        data = self.project.load_visual(self.page, chart["id"])
        self.assertEqual(
            data["visual"]["visualContainerObjects"]["background"][0]["properties"]["show"]["expr"]["Literal"]["Value"],
            "false",
        )

        # spb_layout must not move a pinned visual
        before = dict(chart["position"])
        self._call("spb_layout", page=self.page, force=True)
        after = {v["id"]: v for v in self.project.visuals(self.page)}[chart["id"]]["position"]
        self.assertEqual((after["x"], after["y"]), (before["x"], before["y"]))

    def test_moving_a_slot_moves_frame_and_visual(self) -> None:
        self._call(
            "spb_compose_page",
            page=self.page,
            spec={"background": _light(), "charts": [
                {"kind": "column", "table": "Estados", "field": "Região", "measure": "População total", "slot": "chart"}
            ]},
        )
        first = next(v for v in self.project.visuals(self.page) if v["visualType"] == "clusteredColumnChart")

        moved = _light()
        moved["slots"]["chart"]["x"] += 40
        moved["slots"]["chart"]["y"] += 24
        self._call("spb_compose_page", page=self.page, spec={
            "background": moved, "charts": [
                {"kind": "column", "table": "Estados", "field": "Região", "measure": "População total", "slot": "chart"}
            ]},
        )
        second = next(v for v in self.project.visuals(self.page) if v["visualType"] == "clusteredColumnChart")
        self.assertAlmostEqual(second["position"]["x"] - first["position"]["x"], 40, delta=0.6)
        self.assertAlmostEqual(second["position"]["y"] - first["position"]["y"], 24, delta=0.6)

    def test_html_component_in_slot_and_unknown_slot_errors(self) -> None:
        from spb.util import SPBError

        self._call("spb_compose_page", page=self.page, spec={"background": _light()})
        made = self._call(
            "spb_add_html_component",
            page=self.page,
            kind="kpi_tile",
            label="UF",
            measure="População total",
            slot="kpi",
        )
        visual = self.project.load_visual(self.page, made["visual"])
        box = scene.slot_box(_light()["slots"]["kpi"])
        self.assertAlmostEqual(visual["position"]["x"], box["x"], delta=0.6)
        self.assertAlmostEqual(visual["position"]["width"], box["width"], delta=0.6)

        with self.assertRaises(SPBError):
            self._call("spb_add_html_component", page=self.page, kind="kpi_tile",
                       label="X", measure="Y", slot="nao-existe")

    def test_page_without_background_still_uses_the_grid(self) -> None:
        self._call("spb_compose_page", page=self.page, spec={
            "title": "Sem cena",
            "kpis": [{"label": "UF", "table": "Estados", "measure": "População total"}],
        })
        visuals = self.project.visuals(self.page)
        self.assertGreaterEqual(len(visuals), 1)
        self.assertGreater(visuals[0]["position"]["y"], 0)


if __name__ == "__main__":
    unittest.main()
