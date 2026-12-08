"""Custom visuals: discover what is installed in a report and how to bind it.

A custom visual is a package registered in report.json and stored under
CustomVisuals/<guid>/. Its capabilities (the data roles it accepts) live in the
package's .pbiviz.json — that is what tells us how to hand HTML to a viewer.
"""

from __future__ import annotations

import json
import zipfile
from pathlib import Path
from typing import Any

from .project import Project
from .util import SPBError, read_json


def _roles_from_capabilities(capabilities: dict[str, Any]) -> list[dict[str, Any]]:
    roles = []
    for role in capabilities.get("dataRoles", []) or []:
        roles.append(
            {
                "name": role.get("name"),
                "displayName": role.get("displayName"),
                "kind": role.get("kind"),
            }
        )
    return roles


def _read_package(folder: Path) -> dict[str, Any]:
    """Return {displayName, version, dataRoles, objects} for one custom visual."""
    info: dict[str, Any] = {"displayName": folder.name, "version": None, "dataRoles": [], "objects": []}
    package = folder / "package.json"
    payload: dict[str, Any] | None = None
    if package.exists():
        try:
            payload = read_json(package)
        except SPBError:
            payload = None
    if payload:
        visual = payload.get("visual") or {}
        info["displayName"] = visual.get("displayName") or folder.name
        info["version"] = visual.get("version")
        for resource in payload.get("resources", []) or []:
            candidate = folder / str(resource.get("file", ""))
            if candidate.exists() and candidate.suffix == ".json":
                try:
                    capabilities = read_json(candidate).get("capabilities") or {}
                except SPBError:
                    continue
                info["dataRoles"] = _roles_from_capabilities(capabilities)
                info["objects"] = list((capabilities.get("objects") or {}).keys())
                break
    else:
        # Some exports keep only the packed .pbiviz next to the folder.
        for packed in folder.glob("*.pbiviz"):
            try:
                with zipfile.ZipFile(packed) as archive:
                    for name in archive.namelist():
                        if name.endswith(".pbiviz.json"):
                            data = json.loads(archive.read(name).decode("utf-8-sig"))
                            visual = data.get("visual") or {}
                            info["displayName"] = visual.get("displayName") or folder.name
                            info["version"] = visual.get("version")
                            info["dataRoles"] = _roles_from_capabilities(data.get("capabilities") or {})
                            info["objects"] = list((data.get("capabilities", {}).get("objects") or {}).keys())
                            break
            except (zipfile.BadZipFile, OSError, json.JSONDecodeError):
                continue
    return info


def list_custom_visuals(project: Project) -> list[dict[str, Any]]:
    report_path = project.definition / "report.json"
    if not report_path.exists():
        return []
    report = read_json(report_path)
    registered = {str(name) for name in report.get("publicCustomVisuals", []) or []}
    seen: set[str] = set()
    out: list[dict[str, Any]] = []
    for package in report.get("resourcePackages", []) or []:
        if package.get("type") != "CustomVisual":
            continue
        guid = str(package.get("name"))
        seen.add(guid)
        folder = project.root / "CustomVisuals" / guid
        info = _read_package(folder) if folder.exists() else {"displayName": guid, "version": None, "dataRoles": [], "objects": []}
        info.update(
            {
                "guid": guid,
                "folder": str(folder),
                "installed": folder.exists(),
                "public": guid in registered,
                "source": "file",
            }
        )
        out.append(info)

    # Visuals from AppSource are referenced only by GUID: the package lives in
    # the service, so there is no capabilities file to read locally.
    for guid in sorted(registered - seen):
        out.append(
            {
                "guid": guid,
                "displayName": guid.replace("htmlContent", "HTML Content ").strip(),
                "version": None,
                "dataRoles": [],
                "objects": [],
                "folder": None,
                "installed": False,
                "public": True,
                "source": "appsource",
            }
        )
    return out


def detect_html_edition(project: Project) -> tuple[str, str, bool]:
    """(edition, guid, detected) for the HTML Content visual in this project."""
    from . import html_components as comps

    config = project.config()
    edition = ""
    detected = False
    for page_id in project.page_ids():
        for visual_id in project.visual_ids(page_id):
            visual_type = str((project.load_visual(page_id, visual_id).get("visual") or {}).get("visualType", ""))
            if visual_type in comps.EDITION_BY_GUID:
                edition = comps.EDITION_BY_GUID[visual_type]
                detected = True
                break
        if edition:
            break
    if not edition:
        for visual in list_custom_visuals(project):
            if visual.get("guid") in comps.EDITION_BY_GUID:
                edition = comps.EDITION_BY_GUID[visual["guid"]]
                detected = True
                break
    if not edition:
        edition = str(config.get("html_content_edition") or "")
    if edition not in comps.GUID_BY_EDITION:
        edition = "secure"
    return edition, comps.GUID_BY_EDITION[edition], detected


def find_html_viewer(visuals: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Pick the visual most likely to render HTML."""
    for visual in visuals:
        name = (visual.get("displayName") or "").lower() + " " + (visual.get("guid") or "").lower()
        if "html" in name:
            return visual
    return None


def measure_role(visual: dict[str, Any]) -> str:
    """The role that accepts a measure — where the HTML string goes."""
    roles = visual.get("dataRoles") or []
    for role in roles:
        if str(role.get("kind", "")).lower() == "measure":
            return str(role["name"])
    if roles:
        return str(roles[0]["name"])
    raise SPBError(
        f"Visual {visual.get('displayName')!r} exposes no data roles; bind the HTML through its format pane instead."
    )


# AppSource visuals expose no local capabilities file. `content` is the role the
# CloudScope HTML Content visual uses (Power BI rewrites bindings to it on save);
# the others are kept as harmless fallbacks — unknown roles are ignored.
FALLBACK_ROLES = ["content", "values", "html"]


def roles_for(visual: dict[str, Any]) -> list[str]:
    declared = [str(role["name"]) for role in visual.get("dataRoles") or [] if role.get("name")]
    return declared or list(FALLBACK_ROLES)
