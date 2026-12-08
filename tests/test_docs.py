from __future__ import annotations

import re
import shutil
import tempfile
import unittest
from pathlib import Path

from spb import tools
from spb.project import Project

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"


class DocsTest(unittest.TestCase):
    """Docs drift silently; these two keep README honest."""

    def test_readme_counts_tools_correctly(self) -> None:
        text = README.read_text(encoding="utf-8")
        match = re.search(r"## Tools \((\d+)\)", text)
        self.assertIsNotNone(match, "README is missing the '## Tools (N)' heading")
        self.assertEqual(int(match.group(1)), len(tools.public_tools()))

    def test_readme_documents_every_tool(self) -> None:
        text = README.read_text(encoding="utf-8")
        missing = [tool["name"] for tool in tools.public_tools() if tool["name"] not in text]
        self.assertEqual(missing, [], f"tools missing from README: {missing}")

    def test_readme_lists_every_example(self) -> None:
        text = README.read_text(encoding="utf-8")
        examples = sorted(path.name for path in (ROOT / "examples").glob("*.py"))
        missing = [name for name in examples if name not in text]
        self.assertEqual(missing, [], f"examples missing from README: {missing}")


class ButtonTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="spb-button-"))
        self.project = Project.create(self.tmp, "Buttons", design_system="warm_pastel")
        self.page = self.project.resolve_page(None)
        tools.call_tool("spb_enable_html_content", {"project_path": str(self.project.root)})

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_button_is_transparent_and_can_navigate(self) -> None:
        target = tools.call_tool(
            "spb_create_page",
            {"project_path": str(self.project.root), "display_name": "Destino", "activate": False},
        )["page"]
        made = tools.call_tool(
            "spb_add_visual",
            {
                "project_path": str(self.project.root),
                "page": self.page,
                "kind": "button",
                "x": 32, "y": 114, "width": 192, "height": 30,
                "alt_text": "Ir para Destino",
                "link_page": "Destino",
            },
        )
        data = self.project.load_visual(self.page, made["visual"]["id"])
        visual = data["visual"]
        self.assertEqual(visual["visualType"], "actionButton")

        objects = visual["objects"]
        for key in ("fill", "outline"):
            show = objects[key][0]["properties"]["show"]["expr"]["Literal"]["Value"]
            self.assertEqual(show, "false", f"{key} must be hidden")
        self.assertEqual(objects["text"][0]["properties"]["text"]["expr"]["Literal"]["Value"], "''")

        container = visual["visualContainerObjects"]
        self.assertEqual(container["background"][0]["properties"]["show"]["expr"]["Literal"]["Value"], "false")
        self.assertEqual(container["dropShadow"][0]["properties"]["show"]["expr"]["Literal"]["Value"], "false")

        link = container["visualLink"][0]["properties"]
        self.assertEqual(link["type"]["expr"]["Literal"]["Value"], "'PageNavigation'")
        self.assertEqual(link["navigationSection"]["expr"]["Literal"]["Value"], f"'{target}'")


if __name__ == "__main__":
    unittest.main()
