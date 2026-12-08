"""Structural validation: does this report load, and are the bindings real?

This is the cheap gate that runs before anything else: file layout, JSON shape,
page/visual identity, and whether every field a visual points at actually exists
in the semantic model. It does not judge beauty — see audit.py for that.
"""

from __future__ import annotations

from typing import Any

from .model import ModelInfo
from .project import Project
from .util import SPBError, num, read_json

# From the official schema (visualConfiguration 2.3.0 / visualContainer 2.9.0).
# Both objects declare additionalProperties:false, so an extra key makes Power BI
# refuse to open the file — this is exactly the kind of bug a validator must catch.
CONTAINER_KEYS = {
    "$schema",
    "name",
    "position",
    "visual",
    "visualGroup",
    "parentGroupName",
    "filterConfig",
    "isHidden",
    "annotations",
    "howCreated",
}
VISUAL_KEYS = {
    "visualType",
    "autoSelectVisualType",
    "query",
    "expansionStates",
    "objects",
    "visualContainerObjects",
    "syncGroup",
    "drillFilterOtherVisuals",
}
QUERY_KEYS = {"sortDefinition", "options", "queryState", "isDrillDisabled"}
OBJECTS_KEYS = {
    "title",
    "subTitle",
    "divider",
    "spacing",
    "background",
    "padding",
    "lockAspect",
    "general",
    "border",
    "dropShadow",
    "visualLink",
    "visualTooltip",
    "stylePreset",
    "visualHeader",
    "visualHeaderTooltip",
}

# Native visual types SPB can emit plus the common ones a hand-built page uses.
# Anything else is a custom visual and must be registered in publicCustomVisuals,
# otherwise Desktop refuses to load it.
NATIVE_VISUAL_TYPES = {
    "textbox",
    "card",
    "cardVisual",
    "kpi",
    "slicer",
    "advancedSlicerVisual",
    "clusteredBarChart",
    "clusteredColumnChart",
    "barChart",
    "columnChart",
    "lineChart",
    "lineClusteredColumnComboChart",
    "lineStackedColumnComboChart",
    "stackedColumnChart",
    "stackedBarChart",
    "hundredPercentStackedColumnChart",
    "hundredPercentStackedBarChart",
    "areaChart",
    "pieChart",
    "donutChart",
    "tableEx",
    "pivotTable",
    "matrix",
    "scatterChart",
    "waterfallChart",
    "funnel",
    "treemap",
    "ribbonChart",
    "gauge",
    "map",
    "filledMap",
    "image",
    "shape",
    "actionButton",
    "actionButton",
    "pageNavigator",
    "bookmarkNavigator",
    "qnaVisual",
    "decompositionTreeVisual",
    "keyInfluencers",
}


def _issue(severity: str, code: str, message: str, **extra: Any) -> dict[str, Any]:
    return {"severity": severity, "code": code, "message": message, **extra}


def validate_project(project: Project, check_bindings: bool = True) -> dict[str, Any]:
    errors: list[dict[str, Any]] = []
    warnings: list[dict[str, Any]] = []

    required = [
        project.definition / "report.json",
        project.definition / "version.json",
        project.pages_dir / "pages.json",
        project.root / "definition.pbir",
    ]
    for path in required:
        if not path.exists():
            errors.append(_issue("error", "missing-file", f"Missing required file: {path}"))

    if errors:
        return {
            "ok": False,
            "errors": errors,
            "warnings": warnings,
            "summary": {"pages": 0, "visuals": 0, "bindings": 0},
        }

    meta = project.pages_meta()
    order = [str(p) for p in meta.get("pageOrder", [])]
    active = meta.get("activePageName")

    if not order:
        errors.append(_issue("error", "no-pages", "pages.json has an empty pageOrder."))
    if active and active not in order:
        warnings.append(_issue("warning", "active-page-unknown", f"activePageName {active!r} is not in pageOrder."))

    seen_visual_ids: dict[str, str] = {}
    binding_count = 0
    model: ModelInfo = project.model
    registered_visuals: set[str] = set()
    report_file = project.definition / "report.json"
    if report_file.exists():
        try:
            registered_visuals = {str(item) for item in (read_json(report_file).get("publicCustomVisuals") or [])}
        except SPBError:
            registered_visuals = set()

    for page_id in order:
        page_file = project.page_path(page_id)
        if not page_file.exists():
            errors.append(_issue("error", "page-missing", f"pageOrder lists {page_id!r} but its page.json is missing."))
            continue
        try:
            page = read_json(page_file)
        except SPBError as exc:
            errors.append(_issue("error", "page-json", f"{page_id}: {exc}"))
            continue
        if page.get("name") and page["name"] != page_id:
            warnings.append(
                _issue("warning", "page-name-mismatch", f"{page_id}: page.json name is {page['name']!r}.")
            )
        for key in ("width", "height"):
            if num(page.get(key)) <= 0:
                errors.append(_issue("error", "page-size", f"{page_id}: invalid {key} {page.get(key)!r}."))
        display = page.get("displayName")
        if not display:
            warnings.append(_issue("warning", "page-untitled", f"{page_id}: page has no displayName."))

        for visual_id in project.visual_ids(page_id):
            try:
                visual = project.load_visual(page_id, visual_id)
            except SPBError as exc:
                errors.append(_issue("error", "visual-json", f"{page_id}/{visual_id}: {exc}"))
                continue
            if visual.get("name") and visual["name"] != visual_id:
                warnings.append(
                    _issue("warning", "visual-name-mismatch", f"{page_id}/{visual_id}: name is {visual['name']!r}.")
                )
            if visual_id in seen_visual_ids:
                warnings.append(
                    _issue("warning", "duplicate-visual-id", f"{visual_id} appears on {seen_visual_ids[visual_id]} and {page_id}.")
                )
            seen_visual_ids[visual_id] = page_id

            position = visual.get("position") or {}
            if any(num(position.get(k)) <= 0 for k in ("width", "height")):
                errors.append(
                    _issue("error", "visual-size", f"{page_id}/{visual_id}: width/height must be positive.", visualId=visual_id)
                )
            block = visual.get("visual") or {}
            if not block.get("visualType"):
                errors.append(
                    _issue("error", "visual-type", f"{page_id}/{visual_id}: visual.visualType is missing.", visualId=visual_id)
                )
            else:
                visual_type = str(block["visualType"])
                if visual_type not in NATIVE_VISUAL_TYPES and visual_type not in registered_visuals:
                    errors.append(
                        _issue(
                            "error",
                            "custom-visual-unregistered",
                            f"{page_id}/{visual_id}: '{visual_type}' is a custom visual that is not in "
                            "report.json/publicCustomVisuals — Power BI will not render it.",
                            fix="Call spb_enable_html_content (HTML Content) or add the visual once in Desktop and save.",
                            visualId=visual_id,
                        )
                    )

            for key in sorted(set(visual) - CONTAINER_KEYS):
                errors.append(
                    _issue(
                        "error",
                        "schema-property",
                        f"{page_id}/{visual_id}: '{key}' is not valid at the visual.json root — Power BI refuses to open the file.",
                        visualId=visual_id,
                    )
                )
            for key in sorted(set(block) - VISUAL_KEYS):
                errors.append(
                    _issue(
                        "error",
                        "schema-property",
                        f"{page_id}/{visual_id}: '{key}' is not allowed inside /visual (try /visual/query).",
                        visualId=visual_id,
                    )
                )
            for key in sorted(set(block.get("query") or {}) - QUERY_KEYS):
                errors.append(
                    _issue(
                        "error",
                        "schema-property",
                        f"{page_id}/{visual_id}: '{key}' is not allowed inside /visual/query.",
                        visualId=visual_id,
                    )
                )
            for key in sorted(set(block.get("visualContainerObjects") or {}) - OBJECTS_KEYS):
                errors.append(
                    _issue(
                        "error",
                        "schema-property",
                        f"{page_id}/{visual_id}: '{key}' is not a valid container object.",
                        visualId=visual_id,
                    )
                )

            if not check_bindings or model.empty:
                continue
            query_state = ((block.get("query") or {}).get("queryState")) or {}
            for well, state in query_state.items():
                for projection in state.get("projections", []) or []:
                    ref = projection.get("field") or {}
                    entity, prop, kind = _field_parts(ref)
                    if not entity:
                        continue
                    binding_count += 1
                    table = model.table(entity)
                    if table is None:
                        warnings.append(
                            _issue(
                                "warning",
                                "unknown-table",
                                f"{page_id}/{visual_id} [{well}]: table {entity!r} does not exist in the model.",
                                visualId=visual_id,
                            )
                        )
                        continue
                    if prop and not model.is_measure(entity, prop) and not model.is_column(entity, prop):
                        warnings.append(
                            _issue(
                                "warning",
                                "unknown-field",
                                f"{page_id}/{visual_id} [{well}]: {entity}[{prop}] is not in the model.",
                                visualId=visual_id,
                            )
                        )
                    elif kind == "measure" and prop and not model.is_measure(entity, prop):
                        warnings.append(
                            _issue(
                                "warning",
                                "kind-mismatch",
                                f"{page_id}/{visual_id} [{well}]: {entity}[{prop}] is bound as a measure but the model has it as a column.",
                                visualId=visual_id,
                            )
                        )

    return {
        "ok": not errors,
        "errors": errors,
        "warnings": warnings,
        "summary": {
            "pages": len(order),
            "visuals": len(seen_visual_ids),
            "bindings": binding_count,
            "modelTables": len(model.tables),
        },
    }


def _field_parts(ref: dict[str, Any]) -> tuple[str, str, str]:
    if "Aggregation" in ref:
        expression = ((ref["Aggregation"].get("Expression") or {}).get("Column") or {})
        source = ((expression.get("Expression") or {}).get("SourceRef") or {}).get("Entity", "")
        return str(source), str(expression.get("Property", "")), "aggregation"
    for kind in ("Column", "Measure", "HierarchyLevel", "ColumnAggregation"):
        if kind in ref:
            node = ref[kind]
            source = ((node.get("Expression") or {}).get("SourceRef") or {}).get("Entity", "")
            return str(source), str(node.get("Property", "")), kind.lower()
    return "", "", ""
