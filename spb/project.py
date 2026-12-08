"""PBIR project layer: files, pages, visuals, theme, undo.

Everything here talks to disk only. No auth, no cloud, no service to be up —
which is what makes the loop fast enough to iterate on design.
"""

from __future__ import annotations

import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from . import design
from .model import ModelInfo, read_model, resolve_model_path
from .util import SPBError, as_name, ensure_dir, new_id, read_json, round2, stamp, write_json, write_text

PAGE_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.0.0/schema.json"
PAGES_METADATA_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/pagesMetadata/1.1.0/schema.json"
REPORT_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/report/3.0.0/schema.json"
VERSION_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/versionMetadata/1.0.0/schema.json"
VISUAL_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.9.0/schema.json"
PLATFORM_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json"
PBIP_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/pbip/pbipProperties/1.0.0/schema.json"
DEFINITION_PBIR_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definitionProperties/2.0.0/schema.json"
DEFINITION_PBISM_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json"

DEFAULT_THEME_NAME = "CY26SU05"
DEFAULT_THEME_VERSION = {"visual": "2.9.0", "page": "2.0.0", "report": "3.0.0"}
DEFAULT_REPORT_SETTINGS = {
    "useStylableVisualContainerHeader": True,
    "exportDataMode": "AllowSummarized",
    "defaultDrillFilterOtherVisuals": True,
    "useEnhancedTooltips": True,
}

MAX_SNAPSHOTS = 30


# ---------------------------------------------------------------- resolution

def resolve_report_root(project_path: str | Path) -> Path:
    raw = Path(project_path).expanduser()
    path = raw.resolve(strict=False)
    if not path.exists():
        raise SPBError(f"Path does not exist: {path}")

    if path.suffix.lower() == ".pbip":
        try:
            data = read_json(path)
            for artifact in data.get("artifacts", []):
                rel = (artifact.get("report") or {}).get("path")
                if rel:
                    candidate = (path.parent / rel).resolve()
                    if (candidate / "definition.pbir").exists():
                        return candidate
        except SPBError:
            pass
        return _single_report(path.parent)

    if path.is_dir():
        if path.suffix.lower() == ".report" and (path / "definition.pbir").exists():
            return path
        if path.name.lower() == "definition" and (path.parent / "definition.pbir").exists():
            return path.parent
        if (path / "definition.pbir").exists() and (path / "definition").is_dir():
            return path
        reports = [c for c in path.iterdir() if c.is_dir() and c.suffix.lower() == ".report" and (c / "definition.pbir").exists()]
        if len(reports) == 1:
            return reports[0]
        if len(reports) > 1:
            raise SPBError(
                "Multiple .Report folders here; pass one explicitly: " + ", ".join(str(p) for p in reports)
            )

    for parent in path.parents:
        if (parent / "definition.pbir").exists() and (parent / "definition").is_dir():
            return parent

    raise SPBError(
        "Could not resolve a PBIR report. Pass a .pbip file, a .Report folder, "
        "a definition folder, or a project folder containing one."
    )


def _single_report(root: Path) -> Path:
    reports = [c for c in root.iterdir() if c.is_dir() and c.suffix.lower() == ".report" and (c / "definition.pbir").exists()]
    if not reports:
        raise SPBError(f"No .Report folder with definition.pbir next to {root}")
    if len(reports) > 1:
        raise SPBError("Project has multiple .Report folders; pass the intended one directly.")
    return reports[0]


# ---------------------------------------------------------------- project

class Project:
    def __init__(self, path: str | Path) -> None:
        self.root = resolve_report_root(path)
        self.definition = self.root / "definition"
        self.pages_dir = self.definition / "pages"
        self._model: ModelInfo | None = None
        self._tokens: dict[str, Any] | None = None

    # ------------------------------------------------------------ meta
    @property
    def name(self) -> str:
        return self.root.name[:-7] if self.root.name.lower().endswith(".report") else self.root.name

    @property
    def state_dir(self) -> Path:
        parent = self.root.parent
        return parent / ".spb" if (parent / f"{self.name}.pbip").exists() else self.root / ".spb"

    @property
    def model_path(self) -> Path | None:
        return resolve_model_path(self.root)

    @property
    def model(self) -> ModelInfo:
        if self._model is None:
            self._model = read_model(self.model_path)
        return self._model

    def invalidate(self) -> None:
        self._model = None
        self._tokens = None

    # ------------------------------------------------------------ config / tokens
    def config(self) -> dict[str, Any]:
        path = self.state_dir / "config.json"
        if path.exists():
            try:
                return read_json(path)
            except SPBError:
                pass
        return {"design_system": "corporate_light"}

    def save_config(self, patch: dict[str, Any]) -> dict[str, Any]:
        data = {**self.config(), **patch}
        write_json(self.state_dir / "config.json", data)
        self._tokens = None
        return data

    @property
    def tokens(self) -> dict[str, Any]:
        if self._tokens is None:
            config = self.config()
            custom = config.get("tokens")
            if custom:
                self._tokens = design.merge_tokens(design.base_tokens(), custom)
            else:
                self._tokens = design.preset_tokens(config.get("design_system", "corporate_light"))
        return self._tokens

    def set_design_system(self, name: str | None = None, tokens: dict[str, Any] | None = None) -> dict[str, Any]:
        if tokens:
            base = design.preset_tokens(name or "corporate_light") if name else design.base_tokens()
            merged = design.merge_tokens(base, tokens)
            self.save_config({"design_system": name or "custom", "tokens": merged})
            self._tokens = merged
        elif name:
            merged = design.preset_tokens(name)
            # A preset replaces any custom token block; keeping both would make
            # the stale block silently win on the next read.
            data = self.config()
            data.pop("tokens", None)
            data["design_system"] = name
            write_json(self.state_dir / "config.json", data)
            self._tokens = merged
        else:
            raise SPBError("Pass either a design system name or explicit tokens.")
        self.install_theme()
        return self.tokens

    # ------------------------------------------------------------ scaffold
    @classmethod
    def create(
        cls,
        folder: str | Path,
        name: str,
        page_display_name: str = "Overview",
        page_name: str | None = None,
        width: float = 1280,
        height: float = 720,
        design_system: str = "corporate_light",
    ) -> "Project":
        parent = Path(folder).expanduser().resolve()
        if not parent.exists():
            raise SPBError(f"Parent folder does not exist: {parent}")
        report_folder = parent / f"{name}.Report"
        semantic_folder = parent / f"{name}.SemanticModel"
        pbip = parent / f"{name}.pbip"
        for existing in (report_folder, semantic_folder, pbip):
            if existing.exists():
                raise SPBError(f"Already exists: {existing}")

        write_json(
            pbip,
            {
                "$schema": PBIP_SCHEMA,
                "version": "1.0",
                "artifacts": [{"report": {"path": f"{name}.Report"}}],
                "settings": {"enableAutoRecovery": True},
            },
        )
        write_json(
            report_folder / ".platform",
            {
                "$schema": PLATFORM_SCHEMA,
                "metadata": {"type": "Report", "displayName": name},
                "config": {"version": "2.0", "logicalId": new_id(32)},
            },
        )
        write_json(
            report_folder / "definition.pbir",
            {
                "$schema": DEFINITION_PBIR_SCHEMA,
                "version": "4.0",
                "datasetReference": {"byPath": {"path": f"../{name}.SemanticModel"}},
            },
        )

        definition = report_folder / "definition"
        write_json(
            definition / "report.json",
            {
                "$schema": REPORT_SCHEMA,
                "themeCollection": {
                    "baseTheme": {
                        "name": DEFAULT_THEME_NAME,
                        "reportVersionAtImport": dict(DEFAULT_THEME_VERSION),
                        "type": "SharedResources",
                    }
                },
                "resourcePackages": [
                    {
                        "name": "SharedResources",
                        "type": "SharedResources",
                        "items": [
                            {
                                "name": DEFAULT_THEME_NAME,
                                "path": f"BaseThemes/{DEFAULT_THEME_NAME}.json",
                                "type": "BaseTheme",
                            }
                        ],
                    }
                ],
                "settings": dict(DEFAULT_REPORT_SETTINGS),
            },
        )
        write_json(definition / "version.json", {"$schema": VERSION_SCHEMA, "version": "2.0.0"})

        identifier = as_name(page_name or "Overview", "page name")
        write_json(
            definition / "pages" / "pages.json",
            {"$schema": PAGES_METADATA_SCHEMA, "pageOrder": [identifier], "activePageName": identifier},
        )
        write_json(
            definition / "pages" / identifier / "page.json",
            {
                "$schema": PAGE_SCHEMA,
                "name": identifier,
                "displayName": page_display_name,
                "displayOption": "FitToPage",
                "width": float(width),
                "height": float(height),
            },
        )
        ensure_dir(definition / "pages" / identifier / "visuals")

        write_json(
            semantic_folder / ".platform",
            {
                "$schema": PLATFORM_SCHEMA,
                "metadata": {"type": "SemanticModel", "displayName": name},
                "config": {"version": "2.0", "logicalId": new_id(32)},
            },
        )
        write_json(
            semantic_folder / "definition.pbism",
            {"$schema": DEFINITION_PBISM_SCHEMA, "version": "4.0", "settings": {"qnaEnabled": False}},
        )

        project = cls(report_folder)
        project.save_config({"design_system": design_system, "createdAt": datetime.now(timezone.utc).isoformat()})
        project.install_theme()
        project.style_page_background(identifier)
        return project

    # ------------------------------------------------------------ snapshots
    def snapshot(self, label: str) -> Path | None:
        if not self.definition.exists():
            return None
        target = self.state_dir / "history" / f"{stamp()}-{as_name(label, 'label')}"
        ensure_dir(target.parent)
        shutil.copytree(self.definition, target / "definition")
        write_json(
            target / "meta.json",
            {"label": label, "at": datetime.now(timezone.utc).isoformat(), "project": str(self.root)},
        )
        self._prune()
        return target

    def _prune(self) -> None:
        history = sorted((self.state_dir / "history").glob("*")) if (self.state_dir / "history").is_dir() else []
        live = [p for p in history if p.is_dir() and not p.name.endswith(".undone")]
        for old in live[:-MAX_SNAPSHOTS]:
            shutil.rmtree(old, ignore_errors=True)

    def history(self) -> list[dict[str, Any]]:
        folder = self.state_dir / "history"
        if not folder.is_dir():
            return []
        rows = []
        for entry in sorted(folder.iterdir(), reverse=True):
            if not entry.is_dir():
                continue
            meta: dict[str, Any] = {}
            if (entry / "meta.json").exists():
                try:
                    meta = read_json(entry / "meta.json")
                except SPBError:
                    meta = {}
            rows.append(
                {
                    "id": entry.name,
                    "label": meta.get("label", "?"),
                    "at": meta.get("at"),
                    "undone": entry.name.endswith(".undone"),
                }
            )
        return rows

    def undo(self) -> dict[str, Any]:
        folder = self.state_dir / "history"
        candidates = (
            [p for p in sorted(folder.iterdir(), reverse=True) if p.is_dir() and not p.name.endswith(".undone")]
            if folder.is_dir()
            else []
        )
        if not candidates:
            raise SPBError("Nothing to undo: the history is empty.")
        latest = candidates[0]
        if not (latest / "definition").exists():
            raise SPBError(f"Snapshot is incomplete: {latest}")
        if self.definition.exists():
            shutil.rmtree(self.definition)
        shutil.copytree(latest / "definition", self.definition)
        latest.rename(latest.with_name(latest.name + ".undone"))
        self.invalidate()
        return {"restored": latest.name, "remaining": len(self.history())}

    # ------------------------------------------------------------ pages
    def pages_meta(self) -> dict[str, Any]:
        path = self.pages_dir / "pages.json"
        data = read_json(path) if path.exists() else {"$schema": PAGES_METADATA_SCHEMA, "pageOrder": []}
        data.setdefault("$schema", PAGES_METADATA_SCHEMA)
        data.setdefault("pageOrder", [])
        return data

    def save_pages_meta(self, data: dict[str, Any]) -> None:
        write_json(self.pages_dir / "pages.json", data)

    def page_path(self, page: str) -> Path:
        return self.pages_dir / page / "page.json"

    def page_ids(self) -> list[str]:
        return [str(p) for p in self.pages_meta().get("pageOrder", []) if (self.pages_dir / str(p) / "page.json").exists()]

    def resolve_page(self, identifier: str | None) -> str:
        ids = self.page_ids()
        if not ids:
            raise SPBError("This report has no pages yet. Call spb_create_page first.")
        if not identifier:
            active = self.pages_meta().get("activePageName")
            return active if active in ids else ids[0]
        target = str(identifier)
        if target in ids:
            return target
        for page_id in ids:
            page = self.load_page(page_id)
            if str(page.get("displayName", "")).casefold() == target.casefold():
                return page_id
        slug = as_name(target, "page").casefold()
        for page_id in ids:
            if page_id.casefold() == slug:
                return page_id
        raise SPBError(f"Page {identifier!r} not found. Pages: " + ", ".join(self.page_labels()))

    def page_labels(self) -> list[str]:
        return [f"{p} ({self.load_page(p).get('displayName', '')})" for p in self.page_ids()]

    def load_page(self, page_id: str) -> dict[str, Any]:
        path = self.page_path(page_id)
        if not path.exists():
            raise SPBError(f"Page not found: {page_id}")
        return read_json(path)

    def save_page(self, page_id: str, data: dict[str, Any]) -> None:
        write_json(self.page_path(page_id), data)

    def add_page(
        self,
        display_name: str,
        page_name: str | None = None,
        width: float = 1280,
        height: float = 720,
        activate: bool = True,
    ) -> str:
        identifier = as_name(page_name or display_name, "page name")
        existing = [p.name for p in self.pages_dir.iterdir()] if self.pages_dir.is_dir() else []
        base, counter = identifier, 2
        while identifier in existing:
            identifier = f"{base}{counter}"
            counter += 1
        write_json(
            self.page_path(identifier),
            {
                "$schema": PAGE_SCHEMA,
                "name": identifier,
                "displayName": display_name,
                "displayOption": "FitToPage",
                "width": float(width),
                "height": float(height),
            },
        )
        ensure_dir(self.pages_dir / identifier / "visuals")
        meta = self.pages_meta()
        meta.setdefault("pageOrder", []).append(identifier)
        if activate:
            meta["activePageName"] = identifier
        self.save_pages_meta(meta)
        page = self.load_page(identifier)
        self.style_page_background(identifier)
        return identifier

    def rename_page(self, page_id: str, display_name: str) -> dict[str, Any]:
        page = self.load_page(page_id)
        page["displayName"] = display_name
        self.save_page(page_id, page)
        return {"page": page_id, "displayName": display_name}

    def reorder_pages(self, order: list[str]) -> list[str]:
        """Reorder pages; `order` must list every page exactly once."""
        current = self.page_ids()
        if sorted(order) != sorted(current):
            raise SPBError(
                "The new order must contain every page exactly once. "
                f"Pages: {', '.join(current)}"
            )
        meta = self.pages_meta()
        meta["pageOrder"] = list(order)
        self.save_pages_meta(meta)
        return list(order)

    def set_active_page(self, page_id: str) -> str:
        meta = self.pages_meta()
        meta["activePageName"] = page_id
        self.save_pages_meta(meta)
        return page_id

    def duplicate_page(self, page_id: str, display_name: str | None = None) -> str:
        """Copy a page (and its visuals) right after the source page."""
        page = self.load_page(page_id)
        base = as_name(page_id, "page name")
        existing = self.page_ids()
        new_id = f"{base}_copy"
        counter = 2
        while new_id in existing:
            new_id = f"{base}_copy{counter}"
            counter += 1

        source = self.pages_dir / page_id
        target = self.pages_dir / new_id
        shutil.copytree(source, target)
        copied = self.load_page(new_id)
        copied["name"] = new_id
        copied["displayName"] = display_name or f"{page.get('displayName', page_id)} (cópia)"
        self.save_page(new_id, copied)

        meta = self.pages_meta()
        order = [pid for pid in meta.get("pageOrder", [])]
        if page_id in order:
            order.insert(order.index(page_id) + 1, new_id)
        else:
            order.append(new_id)
        meta["pageOrder"] = order
        self.save_pages_meta(meta)
        return new_id

    def style_page_background(self, page_id: str) -> None:
        page = self.load_page(page_id)
        design.style_page_background(page, self.tokens)
        self.save_page(page_id, page)

    def ensure_layout_table(self, table: str = "Layout") -> str:
        """A one-row table that exists only to host layout measures (HTML chrome)."""
        model_path = self.model_path
        if model_path is None:
            raise SPBError("No SemanticModel folder next to this report.")
        definition = model_path / "definition"
        tables_dir = ensure_dir(definition / "tables")
        model_file = definition / "model.tmdl"
        if not model_file.exists():
            model_file.write_text(
                "model Model\n\tculture: en-US\n\tdefaultPowerBIDataSourceVersion: powerBI_V3\n"
                "\tsourceQueryCulture: en-US\n\nref cultureInfo en-US\n",
                encoding="utf-8",
                newline="\n",
            )
        path = tables_dir / f"{table}.tmdl"
        if not path.exists():
            body = (
                f"table {table}\n"
                f"\tlineageTag: {new_id(32)}\n"
                "\n"
                "\tcolumn Value\n"
                "\t\tdataType: int64\n"
                "\t\tsummarizeBy: sum\n"
                f"\t\tlineageTag: {new_id(32)}\n"
                "\n"
                f"\tpartition {table} = m\n"
                "\t\tmode: import\n"
                "\t\tsource =\n"
                "\t\t\t\tlet\n"
                '\t\t\t\t    Fonte = #table({"Value"}, {{1}})\n'
                "\t\t\t\tin\n"
                "\t\t\t\t    Fonte\n"
                "\n"
                "\tannotation PBI_ResultType = Table\n"
            )
            path.write_text(body, encoding="utf-8", newline="\n")

        text = model_file.read_text(encoding="utf-8")
        ref = f"ref table {table}"
        if ref not in text:
            if "ref cultureInfo" in text:
                text = text.replace("ref cultureInfo", ref + "\n\nref cultureInfo", 1)
            else:
                text = text.rstrip() + "\n\n" + ref + "\n"
            model_file.write_text(text, encoding="utf-8", newline="\n")
        self.invalidate()
        return str(path)

    def save_scene(self, page_id: str, scene: dict[str, Any]) -> None:
        """Persist the page's declarative background so slots resolve later."""
        directory = self.state_dir / "scenes"
        directory.mkdir(parents=True, exist_ok=True)
        (directory / f"{page_id}.json").write_text(
            json.dumps(scene, indent=2, ensure_ascii=False), encoding="utf-8"
        )

    def load_scene(self, page_id: str) -> dict[str, Any]:
        path = self.state_dir / "scenes" / f"{page_id}.json"
        if not path.exists():
            return {}
        return json.loads(path.read_text(encoding="utf-8"))

    def register_custom_visual(self, guid: str) -> bool:
        """Register an AppSource visual GUID in report.json. Returns True if new."""
        report_path = self.definition / "report.json"
        report = read_json(report_path) if report_path.exists() else {"$schema": REPORT_SCHEMA}
        visuals = report.setdefault("publicCustomVisuals", [])
        if guid in visuals:
            return False
        visuals.append(guid)
        write_json(report_path, report)
        return True

    def delete_measure(self, table: str, name: str) -> bool:
        """Remove one measure from a table's TMDL. Returns True when removed."""
        model_path = self.model_path
        if model_path is None:
            return False
        path = model_path / "definition" / "tables" / f"{table}.tmdl"
        if not path.exists():
            return False
        lines = path.read_text(encoding="utf-8").splitlines()
        out: list[str] = []
        removed = False
        index = 0
        while index < len(lines):
            line = lines[index]
            stripped = line.strip()
            if stripped.startswith("measure "):
                head = stripped[len("measure ") :].split("=", 1)[0].strip().strip("'")
                if head == name:
                    removed = True
                    index += 1
                    # skip the continuation (indented deeper) lines
                    while index < len(lines) and lines[index].startswith("\t\t"):
                        index += 1
                    continue
            out.append(line)
            index += 1
        if removed:
            path.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
            self.invalidate()
        return removed

    def add_raw_measure(self, table: str, name: str, expression: str) -> dict[str, Any]:
        """Append a measure to an SPB-owned table (used by the HTML chrome backend).

        This is not model authoring: it writes only into the table SPB itself
        created for layout measures. Model measures belong to powerbi-modeling-mcp.
        """
        model_path = self.model_path
        if model_path is None:
            raise SPBError("No SemanticModel folder next to this report.")
        path = model_path / "definition" / "tables" / f"{table}.tmdl"
        if not path.exists():
            raise SPBError(f"Table {table!r} is not an SPB-managed table ({path} missing).")
        text = path.read_text(encoding="utf-8")
        if re.search(rf"^\tmeasure '?{re.escape(name)}'? =", text, re.M):
            raise SPBError(f"{table}[{name}] already exists.")
        block = f"\tmeasure {name} = {expression}\n\t\tlineageTag: {new_id(32)}\n"
        path.write_text(text.rstrip("\n") + "\n\n" + block, encoding="utf-8", newline="\n")
        self.invalidate()
        return {"table": table, "measure": name, "file": str(path)}

    def set_page_background_image(self, page_id: str, image_path: str | Path, name: str | None = None) -> str:
        """Register an image as a report resource and use it as the page background."""
        target_dir = ensure_dir(self.root / "StaticResources" / "RegisteredResources")
        source = Path(image_path)
        item_name = name or source.name
        shutil.copyfile(source, target_dir / item_name)

        report_path = self.definition / "report.json"
        report = read_json(report_path) if report_path.exists() else {"$schema": REPORT_SCHEMA}
        packages = report.setdefault("resourcePackages", [])
        registered = next((p for p in packages if p.get("name") == "RegisteredResources"), None)
        if registered is None:
            registered = {"name": "RegisteredResources", "type": "RegisteredResources", "items": []}
            packages.append(registered)
        items = registered.setdefault("items", [])
        if not any(item.get("name") == item_name for item in items):
            items.append({"name": item_name, "path": item_name, "type": "Image"})
        write_json(report_path, report)

        page = self.load_page(page_id)
        page.setdefault("objects", {})["background"] = [
            {
                "properties": {
                    "image": {
                        "image": {
                            "name": {"expr": {"Literal": {"Value": f"'{item_name}'"}}},
                            "url": {
                                "expr": {
                                    "ResourcePackageItem": {
                                        "PackageName": "RegisteredResources",
                                        "PackageType": 1,
                                        "ItemName": item_name,
                                    }
                                }
                            },
                            "scaling": {"expr": {"Literal": {"Value": "'Fit'"}}},
                        }
                    },
                    "transparency": {"expr": {"Literal": {"Value": "0D"}}},
                }
            }
        ]
        self.save_page(page_id, page)
        return str(target_dir / item_name)

    def delete_page(self, page_id: str) -> None:
        ids = self.page_ids()
        if page_id not in ids:
            raise SPBError(f"Page not found: {page_id}")
        if len(ids) <= 1:
            raise SPBError("A report needs at least one page; refusing to delete the last one.")
        meta = self.pages_meta()
        meta["pageOrder"] = [pid for pid in meta["pageOrder"] if pid != page_id]
        if meta.get("activePageName") == page_id:
            meta["activePageName"] = meta["pageOrder"][0]
        self.save_pages_meta(meta)
        shutil.rmtree(self.pages_dir / page_id, ignore_errors=True)

    def resize_page(self, page_id: str, width: float, height: float) -> dict[str, Any]:
        page = self.load_page(page_id)
        page["width"] = round2(width)
        page["height"] = round2(height)
        self.save_page(page_id, page)
        self.save_config({"canvas": {"width": round2(width), "height": round2(height)}})
        return {"page": page_id, "width": page["width"], "height": page["height"]}

    # ------------------------------------------------------------ visuals
    def visual_path(self, page_id: str, visual_id: str) -> Path:
        return self.pages_dir / page_id / "visuals" / visual_id / "visual.json"

    def visual_ids(self, page_id: str) -> list[str]:
        folder = self.pages_dir / page_id / "visuals"
        if not folder.is_dir():
            return []
        return sorted(p.name for p in folder.iterdir() if (p / "visual.json").exists())

    def load_visual(self, page_id: str, visual_id: str) -> dict[str, Any]:
        path = self.visual_path(page_id, visual_id)
        if not path.exists():
            raise SPBError(f"Visual not found: {visual_id} on page {page_id}")
        return read_json(path)

    def save_visual(self, page_id: str, visual_id: str, data: dict[str, Any]) -> None:
        data.setdefault("$schema", VISUAL_SCHEMA)
        data["name"] = visual_id
        write_json(self.visual_path(page_id, visual_id), data)

    def add_visual(self, page_id: str, visual: dict[str, Any], identifier: str | None = None) -> str:
        visual_id = as_name(identifier, "visual id") if identifier else new_id()
        visual.setdefault("$schema", VISUAL_SCHEMA)
        visual["name"] = visual_id
        position = visual.setdefault("position", {})
        position.setdefault("z", 0)
        position.setdefault("tabOrder", self._next_tab_order(page_id))
        ensure_dir(self.visual_path(page_id, visual_id).parent)
        self.save_visual(page_id, visual_id, visual)
        return visual_id

    def _next_tab_order(self, page_id: str) -> int:
        top = 0
        for visual_id in self.visual_ids(page_id):
            try:
                top = max(top, int(self.load_visual(page_id, visual_id).get("position", {}).get("tabOrder", 0)))
            except (SPBError, TypeError, ValueError):
                continue
        return top + 1000

    def delete_visual(self, page_id: str, visual_id: str) -> None:
        folder = self.visual_path(page_id, visual_id).parent
        if not folder.exists():
            raise SPBError(f"Visual not found: {visual_id}")
        shutil.rmtree(folder)

    def visuals(self, page_id: str) -> list[dict[str, Any]]:
        out = []
        for visual_id in self.visual_ids(page_id):
            data = self.load_visual(page_id, visual_id)
            summary = summarize_visual(visual_id, data)
            position = data.get("position") or {}
            summary["_order"] = int(position.get("tabOrder") or 0)
            out.append(summary)
        # Reading order: top-to-bottom, left-to-right; tabOrder keeps creation order on ties.
        out.sort(key=lambda item: (item["position"]["y"], item["position"]["x"], item["_order"]))
        for item in out:
            item.pop("_order", None)
        return out

    def page_rect(self, page_id: str) -> tuple[float, float]:
        page = self.load_page(page_id)
        return float(page.get("width", 1280)), float(page.get("height", 720))

    # ------------------------------------------------------------ theme
    def theme_file(self) -> Path:
        return self.root / "StaticResources" / "RegisteredResources" / "spb-theme.json"

    def install_theme(self) -> Path:
        theme = design.theme_from_tokens(self.tokens)
        path = self.theme_file()
        write_json(path, theme)
        report_path = self.definition / "report.json"
        report = read_json(report_path) if report_path.exists() else {"$schema": REPORT_SCHEMA}
        report.setdefault("themeCollection", {})["customTheme"] = {
            "name": "spb-theme.json",
            "reportVersionAtImport": dict(DEFAULT_THEME_VERSION),
            "type": "RegisteredResources",
        }
        packages = report.setdefault("resourcePackages", [])
        registered = next((p for p in packages if p.get("name") == "RegisteredResources"), None)
        if registered is None:
            registered = {"name": "RegisteredResources", "type": "RegisteredResources", "items": []}
            packages.append(registered)
        items = registered.setdefault("items", [])
        if not any(item.get("name") == "spb-theme.json" for item in items):
            items.append({"name": "spb-theme.json", "path": "spb-theme.json", "type": "Image"})
        write_json(report_path, report)
        return path

    # ------------------------------------------------------------ info
    def info(self) -> dict[str, Any]:
        pages = []
        for page_id in self.page_ids():
            page = self.load_page(page_id)
            pages.append(
                {
                    "id": page_id,
                    "displayName": page.get("displayName", ""),
                    "width": page.get("width", 1280),
                    "height": page.get("height", 720),
                    "visuals": len(self.visual_ids(page_id)),
                }
            )
        meta = self.pages_meta()
        model = self.model
        return {
            "project": self.name,
            "reportRoot": str(self.root),
            "semanticModel": str(self.model_path) if self.model_path else None,
            "designSystem": self.config().get("design_system"),
            "tokens": {"mode": self.tokens["mode"], "primary": self.tokens["palette"]["primary"], "background": self.tokens["palette"]["bg"]},
            "activePage": meta.get("activePageName"),
            "pages": pages,
            "model": {
                "tables": len(model.tables),
                "columns": sum(len(t.columns) for t in model.tables.values()),
                "measures": sum(len(t.measures) for t in model.tables.values()),
            },
        }


# ---------------------------------------------------------------- visual summary

def summarize_visual(visual_id: str, data: dict[str, Any]) -> dict[str, Any]:
    visual = data.get("visual", {}) or {}
    position = data.get("position", {}) or {}
    wells: dict[str, list[str]] = {}
    for well, state in ((visual.get("query", {}) or {}).get("queryState", {}) or {}).items():
        refs = [str(p.get("queryRef", "")) for p in state.get("projections", []) or []]
        if refs:
            wells[well] = refs
    annotations = data.get("annotations") or []
    kind = ""
    slot = ""
    for annotation in annotations:
        if annotation.get("name") == "spb.kind":
            kind = str(annotation.get("value", ""))
        elif annotation.get("name") == "spb.slot":
            slot = str(annotation.get("value", ""))
    return {
        "id": visual_id,
        "visualType": visual.get("visualType", "unknown"),
        "kind": kind,
        "slot": slot,
        "title": design._current_title(data),
        "position": {
            "x": round2(position.get("x", 0)),
            "y": round2(position.get("y", 0)),
            "width": round2(position.get("width", 0)),
            "height": round2(position.get("height", 0)),
        },
        "wells": wells,
    }


# ---------------------------------------------------------------- field refs

def field_ref(table: str, name: str, kind: str = "auto", model: ModelInfo | None = None) -> dict[str, Any]:
    """Build a PBIR field expression: Column, Measure, or Aggregation."""
    kind = (kind or "auto").lower()
    if kind == "auto" and model is not None:
        if model.is_measure(table, name):
            kind = "measure"
        elif model.is_column(table, name):
            kind = "column"
        else:
            kind = "column"
    expression = {"SourceRef": {"Entity": table}}
    if kind == "measure":
        return {"Measure": {"Expression": expression, "Property": name}}
    column = {"Column": {"Expression": expression, "Property": name}}
    if kind in ("column", "auto"):
        return column
    function = {"sum": 0, "avg": 1, "count": 2, "min": 3, "max": 4}.get(kind)
    if function is None:
        raise SPBError(f"Unknown field kind {kind!r}. Use auto, column, measure, sum, avg, count, min or max.")
    return {"Aggregation": {"Expression": {"Column": {"Expression": expression, "Property": name}}, "Function": function}}


def project_fields(
    table: str,
    field: str,
    kind: str = "auto",
    display: str | None = None,
    model: ModelInfo | None = None,
) -> dict[str, Any]:
    ref = field_ref(table, field, kind, model)
    effective = kind
    if effective == "auto":
        effective = "measure" if model is not None and model.is_measure(table, field) else "column"
    ref_id = f"{table}.{field}"
    projection: dict[str, Any] = {
        "field": ref,
        "queryRef": ref_id,
        "nativeQueryRef": field,
    }
    if display:
        projection["displayName"] = display
    return projection


def wells_from_query(visual: dict[str, Any]) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for well, state in ((visual.get("visual", {}) or {}).get("query", {}) or {}).get("queryState", {}).items():
        refs = [str(p.get("queryRef", "")) for p in state.get("projections", []) or []]
        if refs:
            out[well] = refs
    return out
