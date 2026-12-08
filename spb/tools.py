"""Tool registry: the surface the model actually sees.

Design rules followed here (the "best of each" exercise):
  * few, high-level tools — `compose_page` instead of fifteen positional calls;
  * every tool names what it needs and what it returns, so a model can chain them;
  * reads never mutate, writes snapshot first and can be undone;
  * errors are explicit (`SPBError`) and say what to do next.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from . import audit as audit_mod
from . import build, design, layout, preview, validate
from .project import Project, project_fields, summarize_visual
from .util import SPBError, norm_hex, num, round2

_ACTIVE: dict[str, str | None] = {"path": None}

CANVAS_PRESETS = {
    "16:9": (1280, 720),
    "16:10": (1280, 800),
    "4:3": (1024, 768),
    "a4_landscape": (1123, 794),
    "a4_portrait": (794, 1123),
    "full_hd": (1920, 1080),
    "vertical": (1080, 1920),
}


# ---------------------------------------------------------------- helpers

def _project(args: dict[str, Any]) -> Project:
    path = args.get("project_path") or _ACTIVE["path"]
    if not path:
        raise SPBError(
            "No project is loaded. Call spb_open with a .pbip / .Report path first, "
            "or pass project_path on this call."
        )
    project = Project(path)
    _ACTIVE["path"] = str(project.root)
    return project


def _page(project: Project, args: dict[str, Any]) -> str:
    return project.resolve_page(args.get("page"))


def _rect_from_args(args: dict[str, Any]) -> dict[str, float] | None:
    keys = ("x", "y", "width", "height")
    if all(args.get(key) is not None for key in keys):
        return {key: float(args[key]) for key in keys}
    if args.get("width") is not None and args.get("height") is not None:
        return {
            "x": float(args.get("x", 24)),
            "y": float(args.get("y", 24)),
            "width": float(args["width"]),
            "height": float(args["height"]),
        }
    return None


def _clean(result: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in result.items() if value is not None}


# ---------------------------------------------------------------- tools

def tool_new_project(args: dict[str, Any]) -> dict[str, Any]:
    folder = args.get("folder") or "."
    project = Project.create(
        folder=folder,
        name=str(args["name"]),
        page_display_name=args.get("page_display_name", "Overview"),
        page_name=args.get("page_name"),
        width=float(args.get("page_width", 1280)),
        height=float(args.get("page_height", 720)),
        design_system=args.get("design_system", "corporate_light"),
    )
    _ACTIVE["path"] = str(project.root)
    info = project.info()
    return _clean(
        {
            **info,
            "nextSteps": [
                "Create tables/measures with Microsoft's powerbi-modeling-mcp, then",
                "call spb_compose_page with kpis/charts/tables to build the page,",
                "then spb_audit and spb_preview to check the result.",
            ],
        }
    )


def tool_open(args: dict[str, Any]) -> dict[str, Any]:
    project = Project(args["project_path"])
    _ACTIVE["path"] = str(project.root)
    check = validate.validate_project(project)
    return {
        **project.info(),
        "valid": check["ok"],
        "errors": check["errors"][:5],
        "warnings": check["warnings"][:5],
    }


def tool_info(args: dict[str, Any]) -> dict[str, Any]:
    project = _project(args)
    info = project.info()
    info["theme"] = str(project.theme_file())
    info["historyEntries"] = len(project.history())
    return info


def tool_read_model(args: dict[str, Any]) -> dict[str, Any]:
    project = _project(args)
    model = project.model
    payload = model.as_dict(include_expression=bool(args.get("include_expressions", False)))
    if model.empty:
        payload["hint"] = (
            "No TMDL found. Build the semantic model first (powerbi-modeling-mcp exportToTmdl), "
            "otherwise field bindings cannot be validated."
        )
    return payload


def tool_list_pages(args: dict[str, Any]) -> dict[str, Any]:
    project = _project(args)
    meta = project.pages_meta()
    return {
        "activePage": meta.get("activePageName"),
        "pages": [
            {
                "id": page_id,
                "displayName": project.load_page(page_id).get("displayName", ""),
                "width": project.load_page(page_id).get("width"),
                "height": project.load_page(page_id).get("height"),
                "visuals": len(project.visual_ids(page_id)),
            }
            for page_id in project.page_ids()
        ],
    }


def tool_list_visuals(args: dict[str, Any]) -> dict[str, Any]:
    project = _project(args)
    page_id = _page(project, args)
    visuals = project.visuals(page_id)
    return {
        "page": page_id,
        "count": len(visuals),
        "visuals": [
            {
                "id": v["id"],
                "visualType": v["visualType"],
                "title": v["title"],
                "position": v["position"],
                "wells": v["wells"],
            }
            for v in visuals
        ],
        "overlaps": layout.collision_pairs(visuals),
    }


def tool_get_visual(args: dict[str, Any]) -> dict[str, Any]:
    project = _project(args)
    page_id = _page(project, args)
    data = project.load_visual(page_id, str(args["visual_id"]))
    return {"page": page_id, "visual": data}


def tool_list_design_systems(args: dict[str, Any]) -> dict[str, Any]:
    return {
        "designSystems": design.list_presets(),
        "note": "Pass one of these ids to spb_set_design_system, or build a custom palette with spb_brand_palette.",
    }


def tool_set_design_system(args: dict[str, Any]) -> dict[str, Any]:
    project = _project(args)
    project.snapshot("set-design-system")
    tokens = project.set_design_system(args.get("design_system"), args.get("tokens"))
    restyled = 0
    if args.get("restyle_existing", True):
        for page_id in project.page_ids():
            project.style_page_background(page_id)
            for visual_id in project.visual_ids(page_id):
                data = project.load_visual(page_id, visual_id)
                title = design_extract_title(data)
                design.style_visual(data, tokens, title=title)
                project.save_visual(page_id, visual_id, data)
                restyled += 1
    project.install_theme()
    return {
        "designSystem": tokens.get("name"),
        "mode": tokens["mode"],
        "palette": tokens["palette"],
        "themeFile": str(project.theme_file()),
        "restyledVisuals": restyled,
    }


def design_extract_title(data: dict[str, Any]) -> str:
    block = (((data.get("visual") or {}).get("visualContainerObjects") or {}).get("title") or [{}])[0]
    raw = ((block.get("properties") or {}).get("text") or {}).get("expr", {}).get("Literal", {}).get("Value")
    return str(raw or "").strip("'")


def tool_brand_palette(args: dict[str, Any]) -> dict[str, Any]:
    brand = norm_hex(args["brand"])
    accent = args.get("accent")
    tokens = design.build_tokens(
        primary=brand,
        accent=norm_hex(accent) if accent else None,
        mode=args.get("mode", "light"),
        name=args.get("name", "Brand"),
    )
    return {
        "tokens": tokens,
        "usage": "Pass this object as `tokens` to spb_set_design_system to apply it to a project.",
    }


def tool_create_page(args: dict[str, Any]) -> dict[str, Any]:
    project = _project(args)
    project.snapshot("create-page")
    preset = args.get("preset")
    width, height = float(args.get("width", 1280)), float(args.get("height", 720))
    if preset and preset in CANVAS_PRESETS:
        width, height = CANVAS_PRESETS[preset]
    page_id = project.add_page(
        display_name=args.get("display_name") or args.get("name") or "New page",
        page_name=args.get("page_name"),
        width=width,
        height=height,
        activate=bool(args.get("activate", True)),
    )
    return {"page": page_id, "displayName": project.load_page(page_id).get("displayName"), "width": width, "height": height}


def tool_add_visual(args: dict[str, Any]) -> dict[str, Any]:
    project = _project(args)
    page_id = _page(project, args)
    project.snapshot("add-visual")
    visual_id = build.add_visual(
        project,
        page_id,
        kind=str(args.get("kind", "card")),
        title=args.get("title"),
        table=args.get("table"),
        field=args.get("field"),
        measure=args.get("measure"),
        series=args.get("series"),
        fields=args.get("fields"),
        measures=args.get("measures"),
        wells=args.get("wells"),
        area=args.get("area", "auto"),
        rect=_rect_from_args(args),
        text=args.get("text"),
        sort=args.get("sort"),
        labels=bool(args.get("labels", False)),
        alt_text=args.get("alt_text"),
        surface=bool(args.get("surface", True)),
        slot=args.get("slot"),
        link_page=args.get("link_page"),
    )
    data = project.load_visual(page_id, visual_id)
    summary = summarize_visual(visual_id, data)
    hint = None
    if layout.collision_pairs(project.visuals(page_id)):
        hint = "There are overlapping visuals — call spb_layout to resolve."
    elif summary["position"]["y"] + summary["position"]["height"] > project.page_rect(page_id)[1]:
        hint = "The visual falls below the canvas — call spb_layout."
    return {"visual": summary, "hint": hint}


def tool_bind_fields(args: dict[str, Any]) -> dict[str, Any]:
    project = _project(args)
    page_id = _page(project, args)
    visual_id = str(args["visual_id"])
    project.snapshot("bind-fields")
    data = project.load_visual(page_id, visual_id)
    mode = str(args.get("mode", "replace")).lower()
    query = data.setdefault("visual", {}).setdefault("query", {}).setdefault("queryState", {})
    incoming = args.get("wells") or {}
    for well, entries in incoming.items():
        projections = [
            project_fields(entry[0], entry[1], entry[2] if len(entry) > 2 else "auto", model=project.model)
            for entry in entries
        ]
        if mode == "add":
            query.setdefault(well, {}).setdefault("projections", []).extend(projections)
        else:
            query[well] = {"projections": projections}
    project.save_visual(page_id, visual_id, data)
    return {"page": page_id, "visual": summarize_visual(visual_id, data), "mode": mode}


def tool_compose_page(args: dict[str, Any]) -> dict[str, Any]:
    project = _project(args)
    page_id = _page(project, args)
    spec = args.get("spec")
    if not isinstance(spec, dict):
        raise SPBError("spb_compose_page needs a `spec` object: {title, subtitle, kpis, charts, tables, slicers, insights}.")
    project.snapshot("compose-page")
    result = build.compose_page(project, page_id, spec, replace=bool(args.get("replace", True)))
    result["audit"] = {
        key: value
        for key, value in audit_mod.audit_page(project, page_id).items()
        if key in ("score", "grade", "counts")
    }
    return result


def tool_page(args: dict[str, Any]) -> dict[str, Any]:
    """Page operations: rename, reorder, duplicate, activate."""
    project = _project(args)
    action = str(args.get("action", "")).lower()
    if action not in ("rename", "reorder", "duplicate", "activate"):
        raise SPBError("action must be one of: rename, reorder, duplicate, activate")

    project.snapshot(f"page-{action}")
    if action == "rename":
        page_id = project.resolve_page(args.get("page"))
        if not args.get("display_name"):
            raise SPBError("action=rename needs `display_name`.")
        result = project.rename_page(page_id, str(args["display_name"]))
    elif action == "reorder":
        order_arg = args.get("order") or []
        if not order_arg:
            raise SPBError("action=reorder needs `order` listing every page.")
        order = [project.resolve_page(str(item)) for item in order_arg]
        result = {"order": project.reorder_pages(order)}
    elif action == "duplicate":
        page_id = project.resolve_page(args.get("page"))
        new_id = project.duplicate_page(page_id, args.get("display_name"))
        result = {"source": page_id, "page": new_id, "displayName": project.load_page(new_id).get("displayName")}
    else:
        result = {"activePage": project.set_active_page(project.resolve_page(args.get("page")))}

    meta = project.pages_meta()
    return {
        **result,
        "pages": [
            {"id": pid, "displayName": project.load_page(pid).get("displayName", "")}
            for pid in project.page_ids()
        ],
        "activePage": meta.get("activePageName"),
    }


def tool_layout(args: dict[str, Any]) -> dict[str, Any]:
    from . import html_components as comps

    project = _project(args)
    page_id = _page(project, args)
    project.snapshot("layout")
    page_width, page_height = project.page_rect(page_id)
    visuals = project.visuals(page_id)
    m = layout.metrics(page_width, page_height, project.tokens)

    if any(layout._is_full_bleed(visual, page_width, page_height) for visual in visuals) and not args.get("force"):
        raise SPBError(
            "This page has a full-bleed design layer (chrome) drawn for the current positions; "
            "re-laying the visuals would desync the panels. Re-run spb_compose_page for this page, "
            "or pass force=true to arrange the data visuals anyway."
        )

    # Span per visual: components keep their kind width, everything else keeps
    # the width it already has (layout should not silently reshape a chart).
    spans: dict[str, int] = {}
    for visual in visuals:
        kind = str(visual.get("kind") or "")
        if kind in comps.SPANS:
            spans[visual["id"]] = int(comps.SPANS[kind])
            continue
        width = float(visual["position"]["width"])
        span = round((width + m["gutter"]) / (m["col_w"] + m["gutter"]))
        spans[visual["id"]] = int(max(1, min(12, span)))

    moves = layout.arrange(
        visuals,
        page_width,
        page_height,
        project.tokens,
        template=args.get("template", "auto"),
        spans=spans,
    )
    for move in moves:
        data = project.load_visual(page_id, move["id"])
        data["position"].update(move["after"])
        project.save_visual(page_id, move["id"], data)

    if args.get("snap_to_grid", True):
        # The full-bleed design layer is not on the grid: never re-snap it.
        summaries = [
            visual
            for visual in project.visuals(page_id)
            if not layout._is_full_bleed(visual, page_width, page_height) and not visual.get("slot")
        ]
        before = {v["id"]: dict(v["position"]) for v in summaries}
        layout.snap(summaries, project.tokens, page_width)
        for summary in summaries:
            if summary["position"] == before[summary["id"]]:
                continue
            data = project.load_visual(page_id, summary["id"])
            data["position"].update(summary["position"])
            project.save_visual(page_id, summary["id"], data)

    final = project.visuals(page_id)
    return {
        "page": page_id,
        "moved": len(moves),
        "moves": moves,
        "overlaps": layout.collision_pairs(final),
    }


def tool_resize_page(args: dict[str, Any]) -> dict[str, Any]:
    project = _project(args)
    page_id = _page(project, args)
    preset = args.get("preset")
    width, height = args.get("width"), args.get("height")
    if preset:
        if preset not in CANVAS_PRESETS:
            raise SPBError(f"Unknown preset {preset!r}. Use: {', '.join(CANVAS_PRESETS)}")
        width, height = CANVAS_PRESETS[preset]
    if not width or not height:
        raise SPBError("Pass width and height, or a preset.")
    project.snapshot("resize-page")
    result = project.resize_page(page_id, float(width), float(height))
    return {**result, "hint": "Call spb_layout afterwards: visuals are not rescaled automatically."}


def tool_apply_style(args: dict[str, Any]) -> dict[str, Any]:
    project = _project(args)
    pages = [project.resolve_page(args["page"])] if args.get("page") else project.page_ids()
    project.snapshot("apply-style")
    changed = 0
    for page_id in pages:
        project.style_page_background(page_id)
        for visual_id in project.visual_ids(page_id):
            data = project.load_visual(page_id, visual_id)
            design.style_visual(data, project.tokens, title=design_extract_title(data))
            project.save_visual(page_id, visual_id, data)
            changed += 1
    return {"pages": len(pages), "restyledVisuals": changed, "designSystem": project.tokens.get("name")}


def tool_style_visual(args: dict[str, Any]) -> dict[str, Any]:
    project = _project(args)
    page_id = _page(project, args)
    visual_id = str(args["visual_id"])
    project.snapshot("style-visual")
    data = project.load_visual(page_id, visual_id)
    tokens = project.tokens
    title = args.get("title", design_extract_title(data))
    design.style_visual(data, tokens, title=title)
    container = data["visual"].setdefault("visualContainerObjects", {})
    if args.get("background") is not None:
        show = bool(args["background"])
        container["background"] = [
            {"properties": {"show": {"expr": {"Literal": {"Value": "true" if show else "false"}}}}}
        ]
    if args.get("alt_text") is not None:
        text = str(args["alt_text"]).replace("'", "''")
        container["general"] = [{"properties": {"altText": {"expr": {"Literal": {"Value": f"'{text}'"}}}}}]
    project.save_visual(page_id, visual_id, data)
    return {"page": page_id, "visual": summarize_visual(visual_id, data)}


def tool_delete_page(args: dict[str, Any]) -> dict[str, Any]:
    project = _project(args)
    page_id = project.resolve_page(args.get("page"))
    project.snapshot("delete-page")
    project.delete_page(page_id)
    return {"deleted": page_id, "pages": project.page_ids()}


def tool_add_html_card(args: dict[str, Any]) -> dict[str, Any]:
    project = _project(args)
    page_id = _page(project, args)
    project.snapshot("add-html-card")
    return build.add_html_card(
        project,
        page_id,
        label=str(args["label"]),
        measure=str(args["measure"]),
        fill=args.get("fill"),
        rect=_rect_from_args(args),
        area=args.get("area", "kpi"),
        number_format=args.get("number_format", "#,##0"),
        unit=args.get("unit", ""),
        scale=args.get("scale"),
    )


def tool_enable_html_content(args: dict[str, Any]) -> dict[str, Any]:
    project = _project(args)
    project.snapshot("enable-html-content")
    return build.enable_html_content(project)


def tool_add_html_component(args: dict[str, Any]) -> dict[str, Any]:
    project = _project(args)
    page_id = _page(project, args)
    project.snapshot("add-html-component")
    keys = (
        "label",
        "measure",
        "number_format",
        "unit",
        "scale",
        "trend",
        "heading",
        "text",
        "rows",
        "badges",
        "title",
        "subtitle",
        "band",
        "html",
        "template",
        "placeholders",
        "fill",
        "compact",
        "size",
    )
    params = {key: args[key] for key in keys if args.get(key) is not None}
    return build.add_html_component(
        project,
        page_id,
        str(args["kind"]),
        rect=args.get("rect") or _rect_from_args(args),
        area=args.get("area", "auto"),
        span=args.get("span"),
        slot=args.get("slot"),
        **params,
    )


def tool_delete_visual(args: dict[str, Any]) -> dict[str, Any]:
    project = _project(args)
    page_id = _page(project, args)
    project.snapshot("delete-visual")
    project.delete_visual(page_id, str(args["visual_id"]))
    return {"page": page_id, "deleted": args["visual_id"], "remaining": len(project.visual_ids(page_id))}


def tool_list_custom_visuals(args: dict[str, Any]) -> dict[str, Any]:
    from . import custom as custom_mod

    project = _project(args)
    visuals = custom_mod.list_custom_visuals(project)
    viewer = custom_mod.find_html_viewer(visuals)
    return {
        "customVisuals": visuals,
        "htmlViewer": viewer,
        "hint": (
            "Insert the HTML Viewer once in Power BI Desktop (Insert > More visuals), save, "
            "and re-run the build to use the html chrome backend."
        )
        if viewer is None
        else "HTML viewer is available; spb_compose_page with chrome='html' will use it.",
    }


def tool_audit(args: dict[str, Any]) -> dict[str, Any]:
    project = _project(args)
    if args.get("page"):
        return audit_mod.audit_page(project, project.resolve_page(args["page"]))
    return audit_mod.audit_report(project)


def tool_preview(args: dict[str, Any]) -> dict[str, Any]:
    project = _project(args)
    page_id = _page(project, args)
    page = project.load_page(page_id)
    svg = preview.render_page(project, page_id)
    target = args.get("path") or f".spb/previews/{page_id}.svg"
    written = preview.write_preview(project, page_id, str(target))
    payload: dict[str, Any] = {
        "page": page_id,
        "file": written,
        "width": page.get("width"),
        "height": page.get("height"),
        "visuals": len(project.visual_ids(page_id)),
        "note": "Open the SVG to see the geometry, or pass inline=true to get the markup.",
    }
    if args.get("inline"):
        payload["svg"] = svg
    return payload


def tool_validate(args: dict[str, Any]) -> dict[str, Any]:
    project = _project(args)
    return validate.validate_project(project, check_bindings=bool(args.get("check_bindings", True)))


def tool_undo(args: dict[str, Any]) -> dict[str, Any]:
    project = _project(args)
    return project.undo()


def tool_history(args: dict[str, Any]) -> dict[str, Any]:
    project = _project(args)
    entries = project.history()
    return {"entries": entries[: int(args.get("limit", 10))], "total": len(entries)}


# ---------------------------------------------------------------- registry

def _schema(properties: dict[str, Any], required: list[str] | None = None, **extra: Any) -> dict[str, Any]:
    schema: dict[str, Any] = {"type": "object", "properties": properties, "additionalProperties": False}
    if required:
        schema["required"] = required
    schema.update(extra)
    return schema


PATH = {"type": "string", "description": "Path to the .pbip, .Report folder or project folder. Optional after spb_open."}
PAGE = {"type": "string", "description": "Page id or display name. Defaults to the active page."}

PROJECT_PATH = {"project_path": PATH}


TOOLS: list[dict[str, Any]] = [
    {
        "name": "spb_new_project",
        "description": (
            "Scaffold a new PBIP report project (report + empty semantic model stub) with a design system already installed. "
            "Start here when building a report from scratch, then add a model (powerbi-modeling-mcp) and call spb_compose_page."
        ),
        "inputSchema": _schema(
            {
                "folder": {"type": "string", "description": "Existing parent folder."},
                "name": {"type": "string", "description": "Project name, e.g. 'Supplier Dashboard'."},
                "design_system": {"type": "string", "description": "corporate_light | corporate_dark | executive | editorial | minimal"},
                "page_display_name": {"type": "string", "default": "Overview"},
                "page_name": {"type": "string"},
                "page_width": {"type": "number", "default": 1280},
                "page_height": {"type": "number", "default": 720},
            },
            ["folder", "name"],
        ),
        "handler": tool_new_project,
    },
    {
        "name": "spb_open",
        "description": "Load an existing PBIR project (locally on disk). Sets it as the active project for the other tools and returns a validation summary.",
        "inputSchema": _schema({"project_path": PATH}, ["project_path"]),
        "handler": tool_open,
    },
    {
        "name": "spb_info",
        "description": "Overview of the active project: pages, visuals per page, semantic model size, design system and theme path.",
        "inputSchema": _schema(PROJECT_PATH),
        "handler": tool_info,
    },
    {
        "name": "spb_read_model",
        "description": "Read the semantic model (tables, columns, measures) from TMDL. Use it to learn the exact entity/property names before binding fields.",
        "inputSchema": _schema(
            {
                **PROJECT_PATH,
                "include_expressions": {"type": "boolean", "default": False, "description": "Include DAX for measures/columns."},
            }
        ),
        "handler": tool_read_model,
    },
    {
        "name": "spb_list_pages",
        "description": "List pages with id, display name, canvas size and visual count.",
        "inputSchema": _schema(PROJECT_PATH),
        "handler": tool_list_pages,
    },
    {
        "name": "spb_list_visuals",
        "description": "List the visuals of a page with position and field wells. Use it to find a visual_id before styling or rebinding.",
        "inputSchema": _schema({**PROJECT_PATH, "page": PAGE}),
        "handler": tool_list_visuals,
    },
    {
        "name": "spb_get_visual",
        "description": "Return the full visual.json of one visual (formatting objects included).",
        "inputSchema": _schema(
            {**PROJECT_PATH, "page": PAGE, "visual_id": {"type": "string"}},
            ["visual_id"],
        ),
        "handler": tool_get_visual,
    },
    {
        "name": "spb_list_design_systems",
        "description": "List the built-in design systems (palette + type scale + spacing) and why each one exists.",
        "inputSchema": _schema({}),
        "handler": tool_list_design_systems,
    },
    {
        "name": "spb_set_design_system",
        "description": (
            "Install a design system: writes a Power BI theme, recolours the canvas and restyles every visual container "
            "(title, surface, border, no visual header). This is the one call that makes a whole report look designed."
        ),
        "inputSchema": _schema(
            {
                **PROJECT_PATH,
                "design_system": {"type": "string", "description": "Id from spb_list_design_systems."},
                "tokens": {"type": "object", "description": "Custom token overrides (palette/type/space/canvas)."},
                "restyle_existing": {"type": "boolean", "default": True},
            }
        ),
        "handler": tool_set_design_system,
    },
    {
        "name": "spb_brand_palette",
        "description": "Derive a complete, contrast-checked design token set from one brand colour. Returns tokens to pass to spb_set_design_system.",
        "inputSchema": _schema(
            {
                "brand": {"type": "string", "description": "Brand colour, e.g. #0F6CBD."},
                "accent": {"type": "string"},
                "mode": {"type": "string", "enum": ["light", "dark"], "default": "light"},
                "name": {"type": "string"},
            },
            ["brand"],
        ),
        "handler": tool_brand_palette,
    },
    {
        "name": "spb_create_page",
        "description": "Create a new page (canvas preset or explicit size) using the active design system. Optionally activates it.",
        "inputSchema": _schema(
            {
                **PROJECT_PATH,
                "display_name": {"type": "string"},
                "page_name": {"type": "string"},
                "preset": {"type": "string", "enum": sorted(CANVAS_PRESETS)},
                "width": {"type": "number"},
                "height": {"type": "number"},
                "activate": {"type": "boolean", "default": True},
            },
            ["display_name"],
        ),
        "handler": tool_create_page,
    },
    {
        "name": "spb_page",
        "description": (
            "Page operations: rename, reorder (pass every page once, in the new order), "
            "duplicate (copies the page and its visuals) or activate a page."
        ),
        "inputSchema": _schema(
            {
                **PROJECT_PATH,
                "action": {"type": "string", "enum": ["rename", "reorder", "duplicate", "activate"]},
                "page": PAGE,
                "display_name": {"type": "string", "description": "For rename / duplicate."},
                "order": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "For reorder: every page id or display name, in the new order.",
                },
            },
            ["action"],
        ),
        "handler": tool_page,
    },
    {
        "name": "spb_delete_page",
        "description": "Delete a page (snapshotted, so spb_undo can restore it). Refuses to delete the last page.",
        "inputSchema": _schema({**PROJECT_PATH, "page": PAGE}),
        "handler": tool_delete_page,
    },
    {
        "name": "spb_add_visual",
        "description": (
            "Add one visual. kind: card | bar | column | line | area | pie | donut | table | matrix | slicer | text. "
            "Charts need table+field (category) and measure; cards need table+measure. Use `wells` for full control "
            "({\"Values\": [[\"Sales\",\"Total Sales\",\"measure\"]]}). area: auto | kpi | half | third | hero | fill."
        ),
        "inputSchema": _schema(
            {
                **PROJECT_PATH,
                "page": PAGE,
                "kind": {"type": "string", "enum": sorted(build.KINDS)},
                "title": {"type": "string"},
                "table": {"type": "string"},
                "field": {"type": "string", "description": "Category field (or the sliced column)."},
                "measure": {"type": "string"},
                "series": {"type": "string", "description": "Optional series/legend column."},
                "fields": {"type": "array", "items": {"type": "string"}, "description": "Table columns."},
                "measures": {"type": "array", "items": {"type": "string"}},
                "wells": {
                    "type": "object",
                    "description": "Explicit wells: {well: [[table, name, kind?]]} with kind auto|column|measure|sum|avg|count|min|max.",
                    "additionalProperties": {"type": "array", "items": {"type": "array", "items": {"type": "string"}}},
                },
                "slot": {
                    "type": "string",
                    "description": "Name of a `background.slots` entry — positions the visual inside that slot.",
                },
                "link_page": {
                    "type": "string",
                    "description": "For kind=button: page (name or display name) to navigate to.",
                },
                "area": {"type": "string", "enum": ["auto", "kpi", "half", "third", "hero", "fill"]},
                "x": {"type": "number"},
                "y": {"type": "number"},
                "width": {"type": "number"},
                "height": {"type": "number"},
                "text": {"type": "string", "description": "For kind=text: the textbox content."},
                "sort": {
                    "type": "string",
                    "enum": ["desc", "asc"],
                    "description": "Sort the visual by its value field (rankings read top-down).",
                },
                "labels": {"type": "boolean", "default": False, "description": "Show data labels on charts."},
                "alt_text": {"type": "string", "description": "Accessibility text for the visual."},
                "surface": {
                    "type": "boolean",
                    "default": True,
                    "description": "false removes the card background/border, for charts inside an HTML frame.",
                },
            },
            ["kind"],
        ),
        "handler": tool_add_visual,
    },
    {
        "name": "spb_bind_fields",
        "description": "Set or append field wells on an existing visual (replace or add). Useful after duplicating a visual or when a binding is wrong.",
        "inputSchema": _schema(
            {
                **PROJECT_PATH,
                "page": PAGE,
                "visual_id": {"type": "string"},
                "wells": {"type": "object", "additionalProperties": {"type": "array", "items": {"type": "array", "items": {"type": "string"}}}},
                "mode": {"type": "string", "enum": ["replace", "add"], "default": "replace"},
            },
            ["visual_id", "wells"],
        ),
        "handler": tool_bind_fields,
    },
    {
        "name": "spb_compose_page",
        "description": (
            "Build an entire page from a declarative spec and arrange it on the grid. "
            "spec = {title, subtitle, chrome, kpis:[{label,table,measure|field}], "
            "charts:[{kind,title,table,field,measure,series?,span?,labels?,sort?}], "
            "tables:[{title,table,fields,measures,sort?}], "
            "slicers:[{table,field,title?}], insights:[{heading,text}], "
            "html:[{kind, ...same fields as spb_add_html_component}]. "
            "chrome: true = best available (HTML viewer if installed, else PNG background), "
            "'html', 'png' or false. This is the fastest path to a professional page."
        ),
        "inputSchema": _schema(
            {
                **PROJECT_PATH,
                "page": PAGE,
                "spec": {"type": "object"},
                "replace": {"type": "boolean", "default": True, "description": "Clear the page before composing."},
            },
            ["spec"],
        ),
        "handler": tool_compose_page,
    },
    {
        "name": "spb_layout",
        "description": (
            "Arrange every visual on the page on the 12-column grid: consistent gutter, equal heights per row, "
            "no overlaps, KPI row above charts, tables full width. template: auto | kpi_row | two_column | three_column | hero | stack."
        ),
        "inputSchema": _schema(
            {
                **PROJECT_PATH,
                "page": PAGE,
                "template": {"type": "string", "enum": ["auto", "kpi_row", "two_column", "three_column", "hero", "stack"]},
                "snap_to_grid": {"type": "boolean", "default": True},
                "force": {
                    "type": "boolean",
                    "default": False,
                    "description": "Arrange even when a chrome design layer would be desynced.",
                },
            }
        ),
        "handler": tool_layout,
    },
    {
        "name": "spb_resize_page",
        "description": "Change the canvas size (16:9, 16:10, 4:3, a4_landscape, a4_portrait, full_hd, vertical) or an explicit width/height.",
        "inputSchema": _schema(
            {
                **PROJECT_PATH,
                "page": PAGE,
                "preset": {"type": "string", "enum": sorted(CANVAS_PRESETS)},
                "width": {"type": "number"},
                "height": {"type": "number"},
            }
        ),
        "handler": tool_resize_page,
    },
    {
        "name": "spb_apply_style",
        "description": "Re-apply the active design system to a page (or the whole report): canvas background + every visual container.",
        "inputSchema": _schema({**PROJECT_PATH, "page": PAGE}),
        "handler": tool_apply_style,
    },
    {
        "name": "spb_style_visual",
        "description": "Style a single visual: title text, surface on/off, alt text. Keeps the rest of its formatting untouched.",
        "inputSchema": _schema(
            {
                **PROJECT_PATH,
                "page": PAGE,
                "visual_id": {"type": "string"},
                "title": {"type": "string"},
                "background": {"type": "boolean"},
                "alt_text": {"type": "string"},
            },
            ["visual_id"],
        ),
        "handler": tool_style_visual,
    },
    {
        "name": "spb_delete_visual",
        "description": "Delete one visual (snapshotted, so spb_undo can restore it).",
        "inputSchema": _schema({**PROJECT_PATH, "page": PAGE, "visual_id": {"type": "string"}}, ["visual_id"]),
        "handler": tool_delete_visual,
    },
    {
        "name": "spb_list_custom_visuals",
        "description": (
            "List the custom visuals installed in the report (GUID, display name, data roles). "
            "Use it to confirm an HTML viewer is available before composing pages with chrome='html'."
        ),
        "inputSchema": _schema(PROJECT_PATH),
        "handler": tool_list_custom_visuals,
    },
    {
        "name": "spb_add_html_card",
        "description": (
            "LEGACY: add a KPI card rendered as HTML. Prefer spb_add_html_component(kind='kpi_tile'), which "
            "is the same generator with slots, fill/compact options and automatic alt text. Kept for "
            "older pages; both produce identical markup."
        ),
        "inputSchema": _schema(
            {
                **PROJECT_PATH,
                "page": PAGE,
                "label": {"type": "string", "description": "Card label (drawn uppercase)."},
                "measure": {"type": "string", "description": "Measure shown, e.g. 'População total'."},
                "fill": {"type": "string", "description": "Panel colour (hex). Defaults to the first palette colour tint."},
                "number_format": {"type": "string", "default": "#,##0"},
                "unit": {"type": "string", "description": "Suffix shown small next to the number, e.g. 'mi' or '%'."},
                "scale": {"type": "integer", "description": "Divide the value before formatting (e.g. 1000000)."},
                "area": {"type": "string", "enum": ["kpi", "half", "third", "hero", "auto"]},
                "x": {"type": "number"},
                "y": {"type": "number"},
                "width": {"type": "number"},
                "height": {"type": "number"},
            },
            ["label", "measure"],
        ),
        "handler": tool_add_html_card,
    },
    {
        "name": "spb_enable_html_content",
        "description": (
            "Make the report able to render HTML components: detects which HTML Content edition "
            "(Secure/Regular) is installed, registers its GUID in publicCustomVisuals and stores the "
            "choice in .spb/config.json. Idempotent — call once per project."
        ),
        "inputSchema": _schema(PROJECT_PATH),
        "handler": tool_enable_html_content,
    },
    {
        "name": "spb_add_html_component",
        "description": (
            "Add an HTML/CSS component rendered by the HTML Content visual, styled with the active design "
            "system tokens. kind: kpi_tile | insight_card | status_table | badge_row | header_banner | custom. "
            "kpi_tile needs label+measure (+number_format, unit, scale, trend); insight_card needs heading+text; "
            "status_table needs rows[{label,measure,status}]; badge_row needs badges[{label,value}]; "
            "header_banner needs title+subtitle; custom needs html or template+placeholders. "
            "Values stay live: the measure concatenates HTML with FORMAT([measure], ...)."
        ),
        "inputSchema": _schema(
            {
                **PROJECT_PATH,
                "page": PAGE,
                "kind": {
                    "type": "string",
                    "enum": ["kpi_tile", "insight_card", "status_table", "badge_row", "header_banner", "custom"],
                },
                "label": {"type": "string"},
                "measure": {"type": "string", "description": "Business measure shown by the component."},
                "number_format": {"type": "string", "default": "#,##0"},
                "unit": {"type": "string", "description": "Suffix next to the number, e.g. 'mi' or '%'."},
                "scale": {"type": "integer", "description": "Divide the value before formatting."},
                "trend": {"type": "string", "description": "Measure whose sign picks the ▲ good / ▼ bad arrow."},
                "heading": {"type": "string"},
                "text": {"type": "string"},
                "rows": {"type": "array", "items": {"type": "object"}},
                "badges": {"type": "array", "items": {"type": "object"}},
                "title": {"type": "string"},
                "subtitle": {"type": "string"},
                "band": {"type": "boolean", "default": True},
                "html": {"type": "string", "description": "For kind=custom: literal markup."},
                "template": {"type": "string", "description": "For kind=custom: markup with {placeholders}."},
                "placeholders": {"type": "object"},
                "fill": {"type": "string"},
                "compact": {
                    "type": "boolean",
                    "description": "Drops the label and card chrome — for a number inside a scene slot.",
                },
                "size": {"type": "integer", "description": "Value font size in px."},
                "span": {"type": "integer", "description": "Width in grid columns (1-12)."},
                "rect": {
                    "type": "object",
                    "description": "Explicit placement {x, y, width, height} in px (skips the area logic).",
                },
                "slot": {
                    "type": "string",
                    "description": "Name of a `background.slots` entry — the visual lands inside it.",
                },
                "area": {"type": "string", "enum": ["auto", "kpi", "half", "third", "hero", "fill"]},
                "x": {"type": "number"},
                "y": {"type": "number"},
                "width": {"type": "number"},
                "height": {"type": "number"},
            },
            ["kind"],
        ),
        "handler": tool_add_html_component,
    },
    {
        "name": "spb_audit",
        "description": (
            "Score the design 0-100 and list concrete issues: overlaps, out-of-bounds, untitled visuals, uneven gaps, "
            "font-scale sprawl, contrast below WCAG AA, overcrowded pages, missing alt text. "
            "Omit `page` to audit the whole report."
        ),
        "inputSchema": _schema({**PROJECT_PATH, "page": PAGE}),
        "handler": tool_audit,
    },
    {
        "name": "spb_preview",
        "description": "Render the page geometry to an SVG file (charts as mock marks) so the layout can be reviewed without Power BI Desktop.",
        "inputSchema": _schema(
            {
                **PROJECT_PATH,
                "page": PAGE,
                "path": {"type": "string", "description": "Output .svg path. Defaults to .spb/previews/<page>.svg."},
                "inline": {"type": "boolean", "default": False, "description": "Also return the SVG markup."},
            }
        ),
        "handler": tool_preview,
    },
    {
        "name": "spb_validate",
        "description": "Structural check: required files, JSON integrity, page/visual identity, and whether every bound field exists in the semantic model.",
        "inputSchema": _schema({**PROJECT_PATH, "check_bindings": {"type": "boolean", "default": True}}),
        "handler": tool_validate,
    },
    {
        "name": "spb_undo",
        "description": "Restore the previous state of the definition folder (one step). Every mutating tool snapshots first.",
        "inputSchema": _schema(PROJECT_PATH),
        "handler": tool_undo,
    },
    {
        "name": "spb_history",
        "description": "List the snapshots taken by mutating tools (newest first).",
        "inputSchema": _schema({**PROJECT_PATH, "limit": {"type": "integer", "default": 10}}),
        "handler": tool_history,
    },
]


def tool_index() -> dict[str, dict[str, Any]]:
    return {tool["name"]: tool for tool in TOOLS}


# Tools that used to exist here. Semantic model authoring is not SPB's job any
# more, so a call to them points at the MCP that does it properly.
REMOVED_TOOLS = {
    "spb_model_add_measure": (
        "Measure authoring was removed from SPB. Use Microsoft's powerbi-modeling-mcp "
        "(measure_operations / Create) to write DAX measures — it validates the expression, "
        "handles lineage and supports calculation groups and translations."
    ),
    "spb_model_add_calculated_column": (
        "Calculated column authoring was removed from SPB. Use Microsoft's powerbi-modeling-mcp "
        "(column_operations / Create) — it validates DAX and keeps lineage tags consistent."
    ),
}


def public_tools() -> list[dict[str, Any]]:
    return [{"name": tool["name"], "description": tool["description"], "inputSchema": tool["inputSchema"]} for tool in TOOLS]


def call_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name in REMOVED_TOOLS:
        raise SPBError(f"{name} is no longer available. {REMOVED_TOOLS[name]}")
    entry = tool_index().get(name)
    if entry is None:
        raise SPBError(f"Unknown tool {name!r}")
    handler: Callable[[dict[str, Any]], dict[str, Any]] = entry["handler"]
    return handler(args or {})
