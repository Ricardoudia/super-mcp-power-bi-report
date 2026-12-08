"""Visual factories and the page composer.

`spb_compose_page` is the tool people actually reach for: describe the page in
terms of intent (a title, four KPIs, two charts, a table) and get a complete,
aligned page instead of fifteen positional calls.
"""

from __future__ import annotations

import math
from typing import Any, Iterable

from . import design, layout, scene as scene_mod
from .project import VISUAL_SCHEMA, Project, project_fields, summarize_visual
from .util import SPBError, clamp, mix, num, round2

# kind -> (pbir visualType, role mapping)
KINDS: dict[str, tuple[str, dict[str, str]]] = {
    "card": ("card", {"value": "Values"}),
    "bar": ("clusteredBarChart", {"category": "Category", "value": "Y", "series": "Series"}),
    "column": ("clusteredColumnChart", {"category": "Category", "value": "Y", "series": "Series"}),
    "line": ("lineChart", {"category": "Category", "value": "Y", "series": "Series"}),
    "area": ("areaChart", {"category": "Category", "value": "Y", "series": "Series"}),
    "pie": ("pieChart", {"category": "Category", "value": "Y"}),
    "donut": ("donutChart", {"category": "Category", "value": "Y"}),
    "table": ("tableEx", {"values": "Values"}),
    "matrix": ("pivotTable", {"rows": "Rows", "values": "Values"}),
    "slicer": ("slicer", {"values": "Values"}),
    "combo": ("lineClusteredColumnComboChart", {"category": "Category", "value": "Y", "line": "Y2"}),
    "kpi": ("card", {"value": "Values"}),
    "text": ("textbox", {}),
    "button": ("actionButton", {}),
}

TITLES = {
    "card": "KPI",
    "bar": "Bar chart",
    "column": "Column chart",
    "line": "Trend",
    "area": "Area chart",
    "pie": "Share",
    "donut": "Share",
    "table": "Table",
    "matrix": "Matrix",
    "slicer": "Filter",
    "text": "",
    "button": "",
}


def _lit(value: Any) -> dict[str, Any]:
    if isinstance(value, bool):
        return {"expr": {"Literal": {"Value": "true" if value else "false"}}}
    if isinstance(value, (int, float)):
        return {"expr": {"Literal": {"Value": f"{float(value):g}D"}}}
    return {"expr": {"Literal": {"Value": "'" + str(value).replace("'", "''") + "'"}}}


def _solid(color: str) -> dict[str, Any]:
    return {"solid": {"color": _lit(color)}}


def build_query(wells: dict[str, list[dict[str, Any]]]) -> dict[str, Any] | None:
    state: dict[str, Any] = {}
    for well, projections in wells.items():
        if projections:
            state[well] = {"projections": projections}
    return {"queryState": state} if state else None


def card_objects(tokens: dict[str, Any]) -> dict[str, Any]:
    palette, typo = tokens["palette"], tokens["type"]
    return {
        "labels": [
            {
                "properties": {
                    "fontSize": _lit(typo["kpi"]),
                    "color": _solid(palette["text"]),
                    "fontFamily": _lit(typo["family"]),
                }
            }
        ],
        # The KPI label already sits in the card title; the automatic category
        # label below the number just clips at this height.
        "categoryLabels": [{"properties": {"show": _lit(False)}}],
    }


def make_visual(
    kind: str,
    wells: dict[str, list[dict[str, Any]]],
    title: str,
    rect: dict[str, float],
    tokens: dict[str, Any],
    alt_text: str = "",
    sort: str | None = None,
    hide_labels: bool = False,
    show_labels: bool = False,
    tint: str | None = None,
    surface: bool = True,
) -> dict[str, Any]:
    key = (kind or "card").lower()
    if key not in KINDS:
        raise SPBError(f"Unknown visual kind {kind!r}. Use one of: {', '.join(sorted(KINDS))}")
    visual_type, _ = KINDS[key]
    if key == "button":
        # Invisible hit area: the design lives in the background scene, the button
        # only carries the action (Page navigation, bookmark, web URL, ...).
        surface = False
        title = ""
    query = build_query(wells)
    visual: dict[str, Any] = {"visualType": visual_type}
    if query:
        visual["query"] = query
    if key == "button":
        visual["objects"] = {
            "text": [{"properties": {"text": _lit("")}}],
            "fill": [{"properties": {"show": _lit(False)}}],
            "outline": [{"properties": {"show": _lit(False)}}],
        }
    elif key in ("card", "kpi"):
        visual["objects"] = card_objects(tokens)
    elif key in ("pie", "donut"):
        # A labelled donut with five slices is a pile of leader lines.
        visual["objects"] = {"labels": [{"properties": {"show": _lit(bool(show_labels))}}]}
    elif show_labels:
        visual["objects"] = {"labels": [{"properties": {"show": _lit(True)}}]}
    elif hide_labels:
        visual["objects"] = {"labels": [{"properties": {"show": _lit(False)}}]}

    if sort:
        field = _sort_field(wells)
        if field is not None and query is not None:
            # The PBIR schema puts sorting inside the query, not on the visual:
            #  visual.query.sortDefinition  (visual has additionalProperties:false)
            query["sortDefinition"] = {
                "sort": [
                    {
                        "field": field,
                        "direction": "Descending" if str(sort).lower().startswith("desc") else "Ascending",
                    }
                ]
            }

    data: dict[str, Any] = {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.9.0/schema.json",
        "position": {
            "x": round2(rect.get("x", 0)),
            "y": round2(rect.get("y", 0)),
            "z": 1,
            "width": round2(rect.get("width", 320)),
            "height": round2(rect.get("height", 200)),
        },
        "visual": visual,
    }
    design.style_visual(data, tokens, title=title)
    if tint:
        # Soft per-card surface (the reference's pastel tiles).
        data["visual"].setdefault("visualContainerObjects", {})["background"] = [
            {"properties": {"show": _lit(True), "color": {"solid": {"color": _lit(tint)}}}}
        ]
    if not surface:
        # Frameless: the visual lives inside an HTML card, which paints the surface.
        # No drop shadow either — the scene already owns the card's depth.
        container = data["visual"].setdefault("visualContainerObjects", {})
        container["background"] = [{"properties": {"show": _lit(False)}}]
        container["border"] = [{"properties": {"show": _lit(False)}}]
        container["dropShadow"] = [{"properties": {"show": _lit(False)}}]
    if key in ("card", "kpi"):
        _card_title_style(data, tokens)
    if alt_text:
        data["visual"].setdefault("visualContainerObjects", {})["general"] = [
            {"properties": {"altText": _lit(alt_text)}}
        ]
    return data


def _card_title_style(data: dict[str, Any], tokens: dict[str, Any]) -> None:
    """KPI labels read as small caps in muted grey — the number is the hero."""
    block = data["visual"]["visualContainerObjects"]["title"][0]["properties"]
    block["text"] = _lit(str(block.get("text", {}).get("expr", {}).get("Literal", {}).get("Value", "")).strip("'").upper())
    block["fontColor"] = {"solid": {"color": _lit(tokens["palette"]["muted"])}}
    block["fontSize"] = _lit(tokens["type"]["caption"])


def _sort_field(wells: dict[str, list[dict[str, Any]]]) -> dict[str, Any] | None:
    for well in ("Y", "Values", "Data"):
        projections = wells.get(well) or []
        if projections:
            field = projections[0].get("field")
            if isinstance(field, dict):
                return field
    return None


def text_visual_for(
    title: str,
    subtitle: str,
    tokens: dict[str, Any],
    rect: dict[str, float],
    size: int | None = None,
    band: bool = False,
) -> dict[str, Any]:
    palette, typo = tokens["palette"], tokens["type"]
    title_color = "#FFFFFF" if band else palette["text"]
    subtitle_color = "#CFE0F5" if band else palette["muted"]
    paragraphs: list[dict[str, Any]] = []
    if title:
        paragraphs.append(
            {
                "textRuns": [
                    design.text_run(title, tokens, size or max(20, typo["title"] + 10), bold=True, color=title_color),
                ],
                "horizontalTextAlignment": "left",
            }
        )
    if subtitle:
        paragraphs.append(
            {
                "textRuns": [design.text_run(subtitle, tokens, typo["subtitle"], color=subtitle_color)],
                "horizontalTextAlignment": "left",
            }
        )
    data = {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.9.0/schema.json",
        "position": {
            "x": round2(rect.get("x", 0)),
            "y": round2(rect.get("y", 0)),
            "z": 0,
            "width": round2(rect.get("width", 800)),
            "height": round2(rect.get("height", 64)),
        },
        "visual": design.text_visual(paragraphs),
    }
    container = data["visual"].setdefault("visualContainerObjects", {})
    if band:
        # Full-bleed title bar: the anchor that stops the page reading as washed out.
        container["background"] = [
            {"properties": {"show": _lit(True), "color": {"solid": {"color": _lit(palette["primary"])}}}}
        ]
        container["border"] = [{"properties": {"show": _lit(False)}}]
    else:
        container["background"] = [{"properties": {"show": _lit(False)}}]
    container["title"] = [{"properties": {"show": _lit(False)}}]
    return data


def insight_visual(text: str, tokens: dict[str, Any], rect: dict[str, float], heading: str = "") -> dict[str, Any]:
    palette, typo = tokens["palette"], tokens["type"]
    paragraphs = []
    if heading:
        paragraphs.append(
            {
                "textRuns": [design.text_run(heading, tokens, typo["subtitle"], bold=True, color=palette["primary"])],
                "horizontalTextAlignment": "left",
            }
        )
    paragraphs.append(
        {
            "textRuns": [design.text_run(text, tokens, typo["body"])],
            "horizontalTextAlignment": "left",
        }
    )
    data = {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.9.0/schema.json",
        "position": {
            "x": round2(rect.get("x", 0)),
            "y": round2(rect.get("y", 0)),
            "z": 0,
            "width": round2(rect.get("width", 800)),
            "height": round2(rect.get("height", 68)),
        },
        "visual": design.text_visual(paragraphs),
    }
    design.style_visual(data, tokens, title="")
    return data


# ---------------------------------------------------------------- field plumbing

def _resolve_table(project: Project, table: str | None, name: str) -> str:
    """Find the table that actually owns a field.

    A page spec often says "category from Date, measure Total Sales" while the
    measure lives in another table. Resolving here keeps the specs natural and
    the bindings valid.
    """
    model = project.model
    if model.empty or not name:
        return table or ""
    if table:
        if model.is_measure(table, name) or model.is_column(table, name):
            return table
    target = name.casefold()
    for candidate in model.tables.values():
        if any(item.name.casefold() == target for item in candidate.measures):
            return candidate.name
    for candidate in model.tables.values():
        if any(item.name.casefold() == target for item in candidate.columns):
            return candidate.name
    return table or ""


def _projection(table: str, name: str, kind: str, project: Project, display: str | None = None) -> dict[str, Any]:
    owner = _resolve_table(project, table, name)
    return project_fields(owner, name, kind=kind, display=display, model=project.model)


def wells_for(
    kind: str,
    table: str | None,
    field: str | None,
    measure: str | None,
    series: str | None,
    fields: Iterable[str] | None,
    measures: Iterable[str] | None,
    project: Project,
) -> dict[str, list[dict[str, Any]]]:
    key = (kind or "card").lower()
    _, roles = KINDS[key]
    wells: dict[str, list[dict[str, Any]]] = {well: [] for well in roles.values()}

    if key in ("table", "matrix"):
        target = wells.get("Values" if key == "table" else "Values") or []
        for name in list(fields or []):
            target.append(_projection(table or "", name, "column", project))
        for name in list(measures or []):
            target.append(_projection(table or "", name, "measure", project))
        if not target and field:
            target.append(_projection(table or "", field, "auto", project))
        wells["Values"] = target
        return wells

    if key in ("text", "button"):
        return {}  # no data wells

    if key in ("card", "kpi"):
        source = measure or field
        if not source:
            raise SPBError(f"A {key} needs a measure (or a field with an aggregation kind).")
        wells["Values"] = [_projection(table or "", source, "measure" if measure else "auto", project)]
        return wells

    if key == "slicer":
        if not field:
            raise SPBError("A slicer needs a field (the column people filter on).")
        wells["Values"] = [_projection(table or "", field, "column", project)]
        return wells

    if key == "combo":
        if not (field and measure and series):
            raise SPBError("A combo needs a category field, a column measure and a line measure (series).")
        wells["Category"] = [_projection(table or "", field, "column", project)]
        wells["Y"] = [_projection(table or "", measure, "measure", project)]
        wells["Y2"] = [_projection(table or "", series, "measure", project)]
        return wells

    if not field:
        raise SPBError(f"A {key} needs a category field.")
    if not measure:
        raise SPBError(f"A {key} needs a measure for the value well.")
    wells["Category"] = [_projection(table or "", field, "column", project)]
    wells["Y"] = [_projection(table or "", measure, "measure", project)]
    if series:
        wells["Series"] = [_projection(table or "", series, "column", project)]
    return wells


def _auto_title(kind: str, field: str | None, measure: str | None) -> str:
    if kind in ("card", "kpi"):
        return measure or field or TITLES.get(kind, "KPI")
    if kind in ("bar", "column", "line", "area", "pie", "donut", "combo"):
        if measure and field:
            return f"{measure} by {field}"
        return measure or field or TITLES.get(kind, "")
    return TITLES.get(kind, "")


def add_visual(
    project: Project,
    page_id: str,
    kind: str,
    title: str | None = None,
    table: str | None = None,
    field: str | None = None,
    measure: str | None = None,
    series: str | None = None,
    fields: Iterable[str] | None = None,
    measures: Iterable[str] | None = None,
    wells: dict[str, list[list[str]]] | None = None,
    area: str = "auto",
    rect: dict[str, float] | None = None,
    text: str | None = None,
    sort: str | None = None,
    labels: bool = False,
    alt_text: str | None = None,
    surface: bool = True,
    slot: str | None = None,
    link_page: str | None = None,
) -> str:
    tokens = project.tokens
    page_width, page_height = project.page_rect(page_id)
    m = layout.metrics(page_width, page_height, tokens)
    existing = project.visuals(page_id)

    if slot:
        rect, framed = resolve_slot(project, page_id, slot)
        if framed:
            # the frame belongs to the scene; the visual goes in clean
            surface = False
            title = ""
    if rect is None:
        if area == "auto" and existing:
            rect = layout.place_area("third", m, existing)
        else:
            rect = layout.place_area(area, m, existing)

    if (kind or "").lower() == "text":
        data = text_visual_for(text or title or "", "", tokens, rect)
    else:
        if wells:
            resolved: dict[str, list[dict[str, Any]]] = {}
            for well, entries in wells.items():
                resolved[well] = [
                    _projection(entry[0], entry[1], entry[2] if len(entry) > 2 else "auto", project)
                    for entry in entries
                ]
        else:
            resolved = wells_for(kind, table, field, measure, series, fields, measures, project)
        # title=None -> a useful auto-caption; title="" -> deliberately untitled.
        if title is None:
            caption = _auto_title((kind or "").lower(), field, measure)
        else:
            caption = title
        data = make_visual(
            kind,
            resolved,
            caption,
            rect,
            tokens,
            sort=sort,
            show_labels=labels,
            alt_text=alt_text or "",
            surface=surface,
        )

    if slot:
        data.setdefault("annotations", []).append({"name": "spb.slot", "value": slot})
    if link_page:
        target = project.resolve_page(link_page)
        container = data["visual"].setdefault("visualContainerObjects", {})
        container["visualLink"] = [
            {
                "properties": {
                    "show": _lit(True),
                    "type": _lit("PageNavigation"),
                    "navigationSection": _lit(target),
                }
            }
        ]
    return project.add_visual(page_id, data)


# ---------------------------------------------------------------- composer

def clear_page(project: Project, page_id: str) -> int:
    removed = 0
    for visual_id in project.visual_ids(page_id):
        project.delete_visual(page_id, visual_id)
        removed += 1
    return removed



def _zero_padding(data: dict[str, Any]) -> None:
    """Remove the visual's own content padding (Format > General > Padding).

    The HTML Content visual ships 14px top / 16px sides by default; compensations
    in CSS cause scrollbars, so the padding is zeroed in the PBIR instead.
    """
    container = data["visual"].setdefault("visualContainerObjects", {})
    container["padding"] = [
        {
            "properties": {
                side: {"expr": {"Literal": {"Value": "0D"}}}
                for side in ("top", "right", "bottom", "left")
            }
        }
    ]


def _strip_container(data: dict[str, Any]) -> None:
    """Make the visual transparent: the design lives in the background image."""
    container = data["visual"].setdefault("visualContainerObjects", {})
    container["background"] = [{"properties": {"show": _lit(False)}}]
    container["border"] = [{"properties": {"show": _lit(False)}}]
    container["title"] = [{"properties": {"show": _lit(False)}}]
    container["dropShadow"] = [{"properties": {"show": _lit(False)}}]
    container["visualHeader"] = [{"properties": {"show": _lit(False)}}]


CHROME_INSETS = {
    "kpi": (14.0, 30.0, 14.0, 8.0),
    "chart": (18.0, 46.0, 18.0, 14.0),
    "table": (18.0, 46.0, 18.0, 14.0),
    "slicer": (12.0, 12.0, 12.0, 12.0),
}


def _chrome_backend(project: Project, spec: dict[str, Any]) -> str | None:
    """Which renderer to use: an explicit one, or the best available."""
    value = spec.get("chrome")
    if not value:
        return None
    if isinstance(value, str):
        key = value.lower()
        if key in ("png", "html"):
            return key
        if key in ("none", "off", "false"):
            return None
    try:
        from . import custom as custom_mod

        viewer = custom_mod.find_html_viewer(custom_mod.list_custom_visuals(project))
    except Exception:  # noqa: BLE001 - a missing package must not break the build
        viewer = None
    return "html" if viewer else "png"


def _apply_chrome(
    project: Project,
    page_id: str,
    created: list[dict[str, Any]],
    tokens: dict[str, Any],
    width: float,
    height: float,
    backend: str = "png",
    kpi_render: str = "native",
    chrome_html: str = "",
    pinned: set[str] | None = None,
) -> dict[str, Any]:
    """Render the page design behind the data, then inset the visuals into it."""
    from . import chrome as chrome_mod
    from . import custom as custom_mod
    from . import html as html_mod

    positions = {visual["id"]: visual["position"] for visual in project.visuals(page_id)}
    kpi_html = backend == "html" and str(kpi_render).lower() == "html"
    panels: list[dict[str, Any]] = []
    for item in created:
        if kpi_html and item["kind"] == "kpi":
            # The card draws its own surface, so the layer must not paint one.
            continue
        rect = positions.get(item["id"])
        if not rect:
            continue
        entry: dict[str, Any] = {"kind": item["kind"], "rect": dict(rect), "title": item.get("title", "")}
        if item["kind"] == "header":
            entry["subtitle"] = item.get("subtitle", "")
        elif item["kind"] == "kpi":
            entry["label"] = item.get("title", "")
            entry["fill"] = item.get("tint") or "#FFFFFF"
        elif item["kind"] == "insight":
            entry["text"] = item.get("text", "")
        panels.append(entry)

    info: dict[str, Any] = {"backend": backend}
    if backend == "html":
        viewer = custom_mod.find_html_viewer(custom_mod.list_custom_visuals(project))
        if viewer is None:
            raise SPBError(
                "Chrome backend 'html' was requested but no HTML custom visual is registered. "
                "In Power BI Desktop: Insert > More visuals > search 'HTML', add it once, save the project."
            )
        roles = custom_mod.roles_for(viewer)
        document = chrome_html or html_mod.render_chrome_html(panels, tokens, width, height)
        project.ensure_layout_table()
        # One measure per page: a shared name made every page's layer render the
        # last header written.
        measure = "SPB_HTML_" + _slug(page_id)
        try:
            project.add_raw_measure("Layout", measure, '"' + document.replace('"', '""') + '"')
        except SPBError:
            # Rebuild: replace the previous HTML measure in place.
            definition = project.model_path / "definition" if project.model_path else None
            if definition is None:
                raise
            path = definition / "tables" / "Layout.tmdl"
            text = path.read_text(encoding="utf-8")
            marker = f"\tmeasure {measure} = "
            if marker in text:
                head, _, tail = text.partition(marker)
                remainder = tail.split("\n\n", 1)
                rest = remainder[1] if len(remainder) > 1 else ""
                text = head + rest
            body_block = f'\tmeasure {measure} = "' + document.replace('"', '""') + '"\n'
            path.write_text(text.rstrip("\n") + "\n\n" + body_block, encoding="utf-8", newline="\n")
            project.invalidate()

        layer = {
            "visualType": viewer["guid"],
            "query": {
                "queryState": {
                    role: {
                        "projections": [
                            {
                                "field": {"Measure": {"Expression": {"SourceRef": {"Entity": "Layout"}}, "Property": measure}},
                                "queryRef": f"Layout.{measure}",
                                "nativeQueryRef": measure,
                            }
                        ]
                    }
                    for role in roles
                }
            },
        }
        from .project import VISUAL_SCHEMA

        data = {
            "$schema": VISUAL_SCHEMA,
            "position": {"x": 0, "y": 0, "z": 0, "width": round2(width), "height": round2(height)},
            "visual": layer,
        }
        _strip_container(data)
        _zero_padding(data)
        data["visual"]["visualContainerObjects"]["background"] = [{"properties": {"show": _lit(False)}}]
        project.add_visual(page_id, data)
        project.style_page_background(page_id)  # clears any page background image
        info["visual"] = viewer.get("displayName")
        info["roles"] = roles
        info["measure"] = f"Layout.{measure}"
    else:
        png = chrome_mod.render_chrome(panels, tokens, width, height, project.state_dir / f"chrome-{page_id}.png")
        project.set_page_background_image(page_id, png, name=f"chrome-{page_id}.png")
        info["background"] = png

    # Data visuals go on top of the layer, inset into the drawn panels.
    removed: list[str] = []
    adjusted = 0
    pinned = pinned or set()
    for item in created:
        if item["id"] in pinned:
            continue  # slot visuals own their geometry
        kind = item["kind"]
        if kind in ("header", "insight"):
            project.delete_visual(page_id, item["id"])
            removed.append(kind)
            continue
        if kind == "kpi" and kpi_html:
            rect = positions.get(item["id"]) or {}
            add_html_card(
                project,
                page_id,
                label=str(item.get("title", "KPI")),
                measure=str(item.get("measure", "")),
                fill=item.get("tint"),
                rect={
                    "x": num(rect.get("x")),
                    "y": num(rect.get("y")),
                    "width": num(rect.get("width"), 240),
                    "height": num(rect.get("height"), 104),
                },
                number_format=str(item.get("number_format", "#,##0")),
                unit=str(item.get("unit", "")),
                scale=item.get("scale"),
            )
            project.delete_visual(page_id, item["id"])
            removed.append("kpi-native")
            adjusted += 1
            continue
        inset = CHROME_INSETS.get(kind)
        data = project.load_visual(page_id, item["id"])
        position = data["position"]
        position["z"] = int(num(position.get("z"), 0)) + 1
        if inset:
            left, top, right, bottom = inset
            position["x"] = round2(position["x"] + left)
            position["y"] = round2(position["y"] + top)
            position["width"] = round2(max(40.0, position["width"] - left - right))
            position["height"] = round2(max(40.0, position["height"] - top - bottom))
        _strip_container(data)
        if kind == "kpi":
            labels = data["visual"].setdefault("objects", {}).get("labels") or [{"properties": {}}]
            labels[0].setdefault("properties", {})["fontSize"] = _lit(22)
            data["visual"]["objects"]["labels"] = labels
        project.save_visual(page_id, item["id"], data)
        adjusted += 1
    info["removed"] = removed
    info["adjusted"] = adjusted
    return info


def add_html_card(
    project: Project,
    page_id: str,
    label: str,
    measure: str,
    fill: str | None = None,
    rect: dict[str, float] | None = None,
    area: str = "kpi",
    number_format: str = "#,##0",
    unit: str = "",
    scale: int | None = None,
) -> dict[str, Any]:
    """A KPI card rendered as HTML by the installed HTML visual.

    The value stays live: the measure concatenates the card around
    FORMAT([<measure>], ...). Requires a registered HTML custom visual.
    """
    from . import cards as cards_mod
    from . import custom as custom_mod

    info = enable_html_content(project)
    viewer = custom_mod.find_html_viewer(custom_mod.list_custom_visuals(project))
    if viewer is None:
        raise SPBError(
            "No HTML custom visual is registered in this project. In Power BI Desktop: "
            "Insert > More visuals > 'HTML Content' > Add, then SAVE the project (Ctrl+S) "
            "so the visual is registered in report.json."
        )
    roles = custom_mod.roles_for(viewer)
    guid = str(viewer.get("guid") or info["guid"])

    tokens = project.tokens
    if fill is None:
        fill = mix((tokens["palette"].get("data") or ["#FFFFFF"])[0], "#FFFFFF", 0.72)
    if rect is None:
        page_width, page_height = project.page_rect(page_id)
        m = layout.metrics(page_width, page_height, tokens)
        rect = layout.place_area(area, m, project.visuals(page_id))

    project.ensure_layout_table()
    measure_name = _unique_measure_name(project, "HTML_" + _slug(label))
    expression = cards_mod.card_dax(
        label,
        measure,
        fill,
        tokens,
        number_format=number_format,
        unit=unit,
        scale=scale,
    )
    project.add_raw_measure("Layout", measure_name, expression)

    projection = {
        "field": {"Measure": {"Expression": {"SourceRef": {"Entity": "Layout"}}, "Property": measure_name}},
        "queryRef": f"Layout.{measure_name}",
        "nativeQueryRef": measure_name,
    }
    data: dict[str, Any] = {
        "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.9.0/schema.json",
        "position": {
            "x": round2(rect["x"]),
            "y": round2(rect["y"]),
            "z": 1,
            "width": round2(rect["width"]),
            "height": round2(rect["height"]),
        },
        "annotations": [{"name": "spb.kind", "value": "kpi_tile"}],
        "visual": {
            "visualType": guid,
            "query": {"queryState": {role: {"projections": [projection]} for role in roles}},
        },
    }
    _strip_container(data)
    _zero_padding(data)
    data["visual"]["visualContainerObjects"]["general"] = [
        {"properties": {"altText": _lit(str(label))}}
    ]
    visual_id = project.add_visual(page_id, data)
    return {"visual": visual_id, "measure": measure_name, "roles": roles, "viewer": viewer.get("displayName")}


def _slug(value: str) -> str:
    import unicodedata

    ascii_value = unicodedata.normalize("NFKD", str(value)).encode("ascii", "ignore").decode("ascii")
    cleaned = "".join(ch if ch.isalnum() else "_" for ch in ascii_value.upper())
    return "_".join(part for part in cleaned.split("_") if part)[:24] or "CARD"


def _unique_measure_name(project: Project, base: str) -> str:
    existing = {obj.name for obj in (project.model.table("Layout").measures if project.model.table("Layout") else [])}
    if base not in existing:
        return base
    index = 2
    while f"{base}{index}" in existing:
        index += 1
    return f"{base}{index}"


def resolve_slot(project: Project, page_id: str, name: str) -> tuple[dict[str, float], bool]:
    """(rect with the frame padding applied, has_frame) for a named slot."""
    slots = (project.load_scene(page_id) or {}).get("slots") or {}
    if name not in slots:
        raise SPBError(
            f"Slot '{name}' does not exist on this page. Slots: {sorted(slots) or 'none'} — "
            "declare it in the `background.slots` of spb_compose_page."
        )
    slot = slots[name]
    return scene_mod.slot_box(slot), bool(slot.get("frame") or {})


def html_edition(project: Project) -> tuple[str, str, bool]:
    """(edition, guid, detected) for the HTML Content visual in this project."""
    from . import custom as custom_mod

    return custom_mod.detect_html_edition(project)


def enable_html_content(project: Project) -> dict[str, Any]:
    """Make the report able to render HTML components (idempotent)."""
    edition, guid, detected = html_edition(project)
    registered = project.register_custom_visual(guid)
    project.save_config({"html_content_edition": edition})
    hint = None
    if not detected:
        hint = (
            f"GUID {guid} registrado em publicCustomVisuals. Se o visual HTML Content nunca foi "
            "aberto neste relatório, abra e salve uma vez no Power BI Desktop para que ele baixe "
            "o pacote do AppSource; depois os componentes renderizam."
        )
    return {"edition": edition, "guid": guid, "registered": registered, "detected": detected, "hint": hint}


def add_html_component(
    project: Project,
    page_id: str,
    kind: str,
    rect: dict[str, float] | None = None,
    area: str = "auto",
    span: int | None = None,
    slot: str | None = None,
    **params: Any,
) -> dict[str, Any]:
    """Create an HTML component: DAX measure in Layout + a container on the grid."""
    from . import html_components as comps

    info = enable_html_content(project)
    tokens = project.tokens
    kind = str(kind or "").lower()
    expression = comps.build(kind, tokens, **params)

    if slot:
        rect, _framed = resolve_slot(project, page_id, slot)

    project.ensure_layout_table()
    base = "HTML_" + _slug(kind.upper()[:10] + "_" + str(params.get("label") or params.get("title") or params.get("heading") or "C"))
    measure_name = _unique_measure_name(project, base)
    project.add_raw_measure("Layout", measure_name, expression)

    if rect is None:
        page_width, page_height = project.page_rect(page_id)
        m = layout.metrics(page_width, page_height, tokens)
        rect = layout.place_area(area, m, project.visuals(page_id), height=comps.HEIGHTS.get(kind, 160.0))

    projection = {
        "field": {"Measure": {"Expression": {"SourceRef": {"Entity": "Layout"}}, "Property": measure_name}},
        "queryRef": f"Layout.{measure_name}",
        "nativeQueryRef": measure_name,
    }
    data: dict[str, Any] = {
        "$schema": VISUAL_SCHEMA,
        "annotations": [{"name": "spb.kind", "value": kind}],
        "position": {
            "x": round2(rect["x"]),
            "y": round2(rect["y"]),
            "z": 1,
            "width": round2(rect["width"]),
            "height": round2(rect["height"]),
        },
        "visual": {
            "visualType": info["guid"],
            "query": {"queryState": {"content": {"projections": [projection]}}},
        },
    }
    _strip_container(data)
    _zero_padding(data)
    if slot:
        data.setdefault("annotations", []).append({"name": "spb.slot", "value": slot})
    alt = params.get("label") or params.get("title") or params.get("heading") or kind.replace("_", " ")
    data["visual"]["visualContainerObjects"]["general"] = [
        {"properties": {"altText": _lit(str(alt))}}
    ]
    visual_id = project.add_visual(page_id, data)
    return {
        "visual": visual_id,
        "measure": measure_name,
        "kind": kind,
        "edition": info["edition"],
        "span": int(span or comps.SPANS.get(kind, 6)),
        "html": expression[:600],
        "hint": info.get("hint"),
    }


def compose_page(project: Project, page_id: str, spec: dict[str, Any], replace: bool = True) -> dict[str, Any]:
    """Build a full page from a declarative spec, then arrange it on the grid."""
    tokens = project.tokens
    page_width, page_height = project.page_rect(page_id)
    m = layout.metrics(page_width, page_height, tokens)
    canvas = (tokens.get("canvas") or {})
    scene = spec.get("background")
    if scene:
        project.save_scene(page_id, scene)
    pinned: set[str] = set()

    # Measures this page owns are about to be regenerated: drop them first so a
    # rebuild never leaves a visual pointing at a deleted measure.
    for existing in project.visuals(page_id):
        for refs in (existing.get("wells") or {}).values():
            for reference in refs:
                table, _, name = str(reference).partition(".")
                if table == "Layout":
                    project.delete_measure("Layout", name)

    if replace:
        clear_page(project, page_id)
    else:
        page_width = num(canvas.get("width"), page_width)
        page_height = num(canvas.get("height"), page_height)

    page = project.load_page(page_id)
    if "title" in spec:
        page["displayName"] = spec.get("title") or page.get("displayName", "Overview")
        project.save_page(page_id, page)

    created: list[dict[str, Any]] = []
    chart_spans: dict[str, int] = {}

    # y hints only order the sections for layout.arrange(); they are replaced there.
    title = spec.get("title") or ""
    subtitle = spec.get("subtitle") or ""
    if title or subtitle:
        header_h = num(tokens["space"].get("headerH"), 64)
        rect = {"x": m["margin"], "y": 0, "width": m["content"], "height": header_h}
        data = text_visual_for(title, subtitle, tokens, rect)
        created.append(
            {"id": project.add_visual(page_id, data), "kind": "header", "title": title, "subtitle": subtitle}
        )

    for slicer in spec.get("slicers") or []:
        table = slicer.get("table")
        field = slicer.get("field") or slicer.get("column")
        if not table or not field:
            raise SPBError("Every slicer needs 'table' and 'field'.")
        wells = wells_for("slicer", table, field, None, None, None, None, project)
        rect = {"x": m["margin"], "y": 100, "width": m["col_w"] * 3, "height": 44}
        data = make_visual("slicer", wells, slicer.get("title", ""), rect, tokens, alt_text=f"Filter by {field}")
        created.append({"id": project.add_visual(page_id, data), "kind": "slicer"})

    tints = (
        [mix(color, "#FFFFFF", 0.72) for color in (tokens["palette"].get("data") or [])]
        if tokens.get("kpis_tinted")
        else []
    )
    for index, kpi in enumerate(spec.get("kpis") or []):
        table = kpi.get("table")
        name = kpi.get("measure") or kpi.get("field")
        if not table or not name:
            raise SPBError("Every KPI needs 'table' plus 'measure' (or 'field').")
        wells = wells_for("card", table, kpi.get("field"), kpi.get("measure"), None, None, None, project)
        rect = {"x": m["margin"], "y": 200, "width": m["col_w"] * 3, "height": num(tokens["space"]["kpiH"])}
        framed = False
        if kpi.get("slot"):
            rect, framed = resolve_slot(project, page_id, kpi["slot"])
        tint = tints[index % len(tints)] if tints else None
        data = make_visual(
            "card",
            wells,
            "" if framed else (kpi.get("label") or name),
            rect,
            tokens,
            alt_text=f"{kpi.get('label') or name}",
            tint=None if framed else tint,
            surface=not framed,
        )
        if kpi.get("slot"):
            data.setdefault("annotations", []).append({"name": "spb.slot", "value": kpi["slot"]})
        visual_id = project.add_visual(page_id, data)
        if kpi.get("slot"):
            pinned.add(visual_id)
        created.append(
            {
                "id": visual_id,
                "kind": "kpi",
                "title": kpi.get("label") or name,
                "tint": tint,
                "measure": name,
                "number_format": kpi.get("number_format", "#,##0"),
                "unit": kpi.get("unit", ""),
                "scale": kpi.get("scale"),
            }
        )

    for chart in spec.get("charts") or []:
        kind = (chart.get("kind") or "column").lower()
        table = chart.get("table")
        field = chart.get("field") or chart.get("category")
        measure = chart.get("measure")
        if not table or not field or not measure:
            raise SPBError("Every chart needs 'table', 'field' (category) and 'measure'.")
        wells = wells_for(kind, table, field, measure, chart.get("series"), None, None, project)
        rect = {"x": m["margin"], "y": 300, "width": m["col_w"] * 6, "height": num(tokens["space"]["chartH"])}
        # Rankings read top-down: sort categorical charts unless told otherwise.
        default_sort = "desc" if kind in ("bar", "pie", "donut") else None
        framed = False
        if chart.get("slot"):
            rect, framed = resolve_slot(project, page_id, chart["slot"])
        data = make_visual(
            kind,
            wells,
            "" if framed else (chart.get("title") or measure),
            rect,
            tokens,
            alt_text=chart.get("title") or measure,
            sort=chart.get("sort", default_sort),
            show_labels=bool(chart.get("labels")),
            surface=not framed,
        )
        if chart.get("slot"):
            data.setdefault("annotations", []).append({"name": "spb.slot", "value": chart["slot"]})
        visual_id = project.add_visual(page_id, data)
        if chart.get("slot"):
            pinned.add(visual_id)
        created.append({"id": visual_id, "kind": "chart", "title": chart.get("title") or measure})
        if chart.get("span"):
            chart_spans[visual_id] = int(clamp(chart["span"], 1, 12))

    for table_spec in spec.get("tables") or []:
        table = table_spec.get("table")
        fields = table_spec.get("fields") or table_spec.get("columns") or []
        measures = table_spec.get("measures") or []
        if not table:
            raise SPBError("Every table needs 'table'.")
        wells = wells_for("table", table, table_spec.get("field"), None, None, fields, measures, project)
        rect = {"x": m["margin"], "y": 400, "width": m["content"], "height": num(tokens["space"]["tableH"])}
        data = make_visual(
            "table",
            wells,
            table_spec.get("title") or "Detail",
            rect,
            tokens,
            alt_text=table_spec.get("title") or "Detalhe",
            sort=table_spec.get("sort"),
        )
        created.append(
            {"id": project.add_visual(page_id, data), "kind": "table", "title": table_spec.get("title") or "Detalhe"}
        )

    for item in spec.get("insights") or []:
        text = item if isinstance(item, str) else item.get("text", "")
        heading = "" if isinstance(item, str) else item.get("heading", "")
        if not text:
            continue
        rect = {"x": m["margin"], "y": 500, "width": m["content"], "height": 68}
        data = insight_visual(text, tokens, rect, heading=heading)
        created.append(
            {"id": project.add_visual(page_id, data), "kind": "insight", "title": heading, "text": text}
        )

    from . import html_components as comps

    html_spans: dict[str, int] = {}
    html_components: list[dict[str, Any]] = []
    for index, item in enumerate(spec.get("html") or []):
        if not isinstance(item, dict):
            raise SPBError("Each `html` block in the spec must be an object.")
        kind = str(item.get("kind", ""))
        params = {key: value for key, value in item.items() if key not in ("kind", "area", "span", "rect", "slot")}
        hint_rect = {
            "x": m["margin"],
            "y": 1200 + index * 20,
            "width": m["content"],
            "height": float(comps.HEIGHTS.get(kind, 160)),
        }
        component = add_html_component(
            project, page_id, kind, rect=hint_rect, slot=item.get("slot"), **params
        )
        if item.get("slot"):
            pinned.add(component["visual"])
        html_spans[component["visual"]] = int(item.get("span") or component["span"])
        html_components.append({"visual": component["visual"], "kind": kind, "measure": component["measure"]})

    # Position everything with the same engine used by spb_layout.
    snapshot = project.visuals(page_id)
    stats: dict[str, Any] = {}
    if spec.get("arrange", True):
        movable = [visual for visual in snapshot if visual["id"] not in pinned]
        moves = layout.arrange(
            movable,
            page_width,
            page_height,
            tokens,
            template="auto",
            stats=stats,
            spans={**chart_spans, **html_spans},
        )
        by_id = {move["id"]: move for move in moves}
        for visual in snapshot:
            move = by_id.get(visual["id"])
            if not move:
                continue
            data = project.load_visual(page_id, visual["id"])
            data["position"].update(move["after"])
            project.save_visual(page_id, visual["id"], data)

    chrome_info = None
    document = str(spec.get("chrome_html") or "")
    if scene:
        document = scene_mod.render_scene(scene, tokens, page_width, page_height)
        spec = {**spec, "chrome": "html"}
    backend = _chrome_backend(project, spec)
    if scene and backend != "html":
        raise SPBError(
            "A `background` scene needs the HTML Content visual to render. "
            "Call spb_enable_html_content first."
        )
    if backend:
        chrome_info = _apply_chrome(
            project,
            page_id,
            created,
            tokens,
            page_width,
            page_height,
            backend,
            str(spec.get("kpi_render", "native")),
            document,
            pinned,
        )

    final = project.visuals(page_id)
    result: dict[str, Any] = {
        "page": page_id,
        "created": created,
        "visualCount": len(final),
        "layout": {
            "visuals": [
                {
                    "id": v["id"],
                    "visualType": v["visualType"],
                    "x": v["position"]["x"],
                    "y": v["position"]["y"],
                    "width": v["position"]["width"],
                    "height": v["position"]["height"],
                }
                for v in final
            ],
            "overlaps": layout.collision_pairs(final),
        },
    }
    if stats.get("overflow"):
        result["warning"] = stats.get("hint")
        result["overflow"] = stats["overflow"]
    if chrome_info:
        result["chrome"] = chrome_info
    if html_components:
        result["html"] = html_components
    return result
