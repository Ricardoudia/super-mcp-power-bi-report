"""Design audit: the difference between "it renders" and "it looks professional".

Every rule here is computable from the definition files — no screenshot, no
guessing. That is the point: an agent can build a page, call the audit, and get a
concrete, ranked list of what a designer would object to.
"""

from __future__ import annotations

import re
from typing import Any

from . import layout
from .project import Project, summarize_visual
from .util import contrast_ratio, num, round2

SEVERITY_WEIGHT = {"error": 18, "warning": 4, "note": 0}

# Visual types where a title is expected in a business report.
TITLED_TYPES = {
    "clusteredBarChart",
    "clusteredColumnChart",
    "barChart",
    "columnChart",
    "lineChart",
    "areaChart",
    "pieChart",
    "donutChart",
    "tableEx",
    "pivotTable",
    "card",
    "gauge",
    "map",
    "filledMap",
    "scatterChart",
}

_FONT_EXPR = re.compile(r"([\d.]+)")


def _issue(severity: str, code: str, message: str, fix: str = "", **extra: Any) -> dict[str, Any]:
    payload = {"severity": severity, "code": code, "message": message, **extra}
    if fix:
        payload["fix"] = fix
    return payload


def _literal_value(node: Any) -> Any:
    try:
        return node["expr"]["Literal"]["Value"]
    except (KeyError, TypeError):
        return None


def _title_of(visual: dict[str, Any]) -> str:
    block = ((visual.get("visual") or {}).get("visualContainerObjects") or {}).get("title") or []
    if not block:
        return ""
    value = _literal_value((block[0].get("properties") or {}).get("text"))
    return str(value or "").strip("'")


def _font_of(visual: dict[str, Any]) -> float | None:
    block = ((visual.get("visual") or {}).get("visualContainerObjects") or {}).get("title") or []
    if not block:
        return None
    raw = _literal_value((block[0].get("properties") or {}).get("fontSize"))
    if raw is None:
        return None
    match = _FONT_EXPR.search(str(raw))
    return float(match.group(1)) if match else None


def _textbox_sizes(visual: dict[str, Any]) -> list[float]:
    sizes: list[float] = []
    paragraphs = (
        (((visual.get("visual") or {}).get("objects") or {}).get("general") or [{}])[0]
        .get("properties", {})
        .get("paragraphs", [])
    )
    for paragraph in paragraphs or []:
        for run in paragraph.get("textRuns", []) or []:
            raw = (run.get("textStyle") or {}).get("fontSize", "")
            match = _FONT_EXPR.search(str(raw))
            if match:
                sizes.append(float(match.group(1)))
    return sizes


def _alt_text(visual: dict[str, Any]) -> str:
    value = _literal_value(
        ((((visual.get("visual") or {}).get("visualContainerObjects") or {}).get("general") or [{}])[0].get("properties", {}) or {}).get("altText")
    )
    return str(value or "").strip("'")


def audit_page(project: Project, page_id: str) -> dict[str, Any]:
    page = project.load_page(page_id)
    width, height = float(page.get("width", 1280)), float(page.get("height", 720))
    tokens = project.tokens
    palette = tokens["palette"]
    m = layout.metrics(width, height, tokens)
    raw = [project.load_visual(page_id, vid) for vid in project.visual_ids(page_id)]
    visuals = [summarize_visual(v.get("name", ""), v) for v in raw]
    raw_by_id = {visual["id"]: data for visual, data in zip(visuals, raw)}
    # A full-bleed visual is the design layer (HTML or image), not content: it
    # is expected to sit behind everything and must not count as an overlap.
    layer_ids = {
        visual["id"]
        for visual in visuals
        if visual["position"]["x"] <= 0.5
        and visual["position"]["y"] <= 0.5
        and visual["position"]["width"] >= width - 1
        and visual["position"]["height"] >= height - 1
    }
    content = [visual for visual in visuals if visual["id"] not in layer_ids]
    # A page whose design is a background image or a layer carries its labels
    # in that design, not in the visuals.
    chrome_page = bool(
        ((page.get("objects") or {}).get("background") or [{}])[0].get("properties", {}).get("image")
    ) or bool(layer_ids)
    issues: list[dict[str, Any]] = []

    if not content:
        issues.append(_issue("error", "empty-page", "The page has no visuals.", "Call spb_compose_page or spb_add_visual."))

    # --- geometry -------------------------------------------------------
    for a, b in layout.collision_pairs(content):
        issues.append(
            _issue(
                "error",
                "overlap",
                f"Visuals {a} and {b} overlap.",
                "Call spb_layout — the grid engine resolves collisions deterministically.",
                visuals=[a, b],
            )
        )

    for visual in content:
        position = visual["position"]
        x, y = position["x"], position["y"]
        right, bottom = x + position["width"], y + position["height"]
        # With a chrome background the panels are drawn in the image, so the
        # inner visual rect is intentionally smaller than the panel.
        if not chrome_page and (
            x < m["margin"] - 1
            or y < m["margin"] - 1
            or right > width - m["margin"] + 1
            or bottom > height - m["margin"] + 1
        ):
            issues.append(
                _issue(
                    "error",
                    "out-of-bounds",
                    f"{visual['id']} ({visual['visualType']}) breaks the {int(m['margin'])}px safe margin or leaves the canvas.",
                    "Call spb_layout to snap it back onto the grid.",
                    visualId=visual["id"],
                )
            )
        # A compact value tile lives inside a card frame: small by design.
        hit_area = visual.get("visualType") in ("actionButton", "shape")
        compact_tile = visual.get("kind") == "kpi_tile" and position["height"] <= 40 or hit_area
        if not compact_tile and (
            position["width"] < 120
            or (position["height"] < 60 and visual["visualType"] not in ("slicer", "advancedSlicerVisual"))
        ):
            issues.append(
                _issue(
                    "warning",
                    "tiny-visual",
                    f"{visual['id']} is only {position['width']:.0f}x{position['height']:.0f}px — too small to read.",
                    "Give it at least 240x120, or remove it.",
                    visualId=visual["id"],
                )
            )

    gaps = layout.row_gaps(content, tokens)
    if not chrome_page and len(gaps) >= 2 and (max(gaps) - min(gaps)) > 6:
        issues.append(
            _issue(
                "warning",
                "uneven-gaps",
                f"Horizontal gaps inside rows vary between {min(gaps):.0f}px and {max(gaps):.0f}px.",
                "Call spb_layout for one consistent gutter.",
                gaps=gaps,
            )
        )

    # --- hierarchy / labelling -----------------------------------------
    headers = [v for v in content if v["visualType"] == "textbox" and v["position"]["y"] <= m["margin"] + 8]
    if not headers and visuals and not chrome_page:
        issues.append(
            _issue(
                "warning",
                "no-header",
                "The page has no title block at the top.",
                "Add one textbox with the report title + a subtitle (period, scope).",
            )
        )

    for visual in content:
        raw_visual = raw_by_id.get(visual["id"], {})
        if visual["visualType"] in TITLED_TYPES and not _title_of(raw_visual) and not chrome_page:
            issues.append(
                _issue(
                    "warning",
                    "untitled-visual",
                    f"{visual['id']} ({visual['visualType']}) has no title — readers cannot tell what it shows.",
                    "Give every chart, table and card a short, specific title.",
                    visualId=visual["id"],
                )
            )
        if visual["visualType"] not in ("textbox",) and not _alt_text(raw_visual):
            issues.append(
                _issue(
                    "note",
                    "no-alt-text",
                    f"{visual['id']} has no alt text.",
                    "Add alt text for screen-reader users (accessibility).",
                    visualId=visual["id"],
                )
            )
        if visual["visualType"] in ("pieChart", "donutChart") and len((visual.get("wells") or {}).get("Category", [])) > 6:
            issues.append(
                _issue(
                    "warning",
                    "overcrowded-pie",
                    f"{visual['id']} is a pie with more than 6 categories.",
                    "Use a bar chart; pies stop being readable past ~5 slices.",
                    visualId=visual["id"],
                )
            )
        if visual["visualType"] in ("tableEx", "pivotTable") and len(
            (visual.get("wells") or {}).get("Values", [])
        ) > 9:
            issues.append(
                _issue(
                    "warning",
                    "wide-table",
                    f"{visual['id']} has more than 9 columns — it will truncate or scroll.",
                    "Keep tables to the 6-9 columns the question actually needs.",
                    visualId=visual["id"],
                )
            )

    # --- type scale -----------------------------------------------------
    sizes: list[float] = []
    for raw_visual in raw:
        size = _font_of(raw_visual)
        if size:
            sizes.append(size)
        sizes.extend(_textbox_sizes(raw_visual))
    distinct = sorted({round(size, 1) for size in sizes})
    # Display numbers (KPI callouts) are a deliberate size, not part of the text
    # scale; counting them made every good dashboard look like sprawl.
    text_sizes = sorted({size for size in distinct if size <= 20})
    if len(text_sizes) > 4:
        issues.append(
            _issue(
                "warning",
                "font-scale-sprawl",
                f"{len(text_sizes)} different text sizes on one page ({', '.join(str(int(s)) for s in text_sizes)}).",
                "Keep to a 3-4 step scale: title, subtitle, body, caption.",
            )
        )

    # --- HTML components ------------------------------------------------
    _audit_html_components(project, page_id, content, raw_by_id, issues)

    # --- density --------------------------------------------------------
    if len(content) > 12:
        issues.append(
            _issue(
                "warning",
                "overcrowded",
                f"{len(content)} visuals on one page.",
                "Split into two pages or drop the least decision-relevant visuals.",
            )
        )

    # --- colour / contrast ---------------------------------------------
    ratios = {
        "text-on-surface": round2(contrast_ratio(palette["text"], palette["surface"])),
        "muted-on-surface": round2(contrast_ratio(palette["muted"], palette["surface"])),
        "primary-on-bg": round2(contrast_ratio(palette["primary"], palette["bg"])),
    }
    if ratios["text-on-surface"] < 4.5:
        issues.append(
            _issue(
                "error",
                "contrast-body",
                f"Body text on the visual surface is {ratios['text-on-surface']}:1 — below WCAG AA (4.5:1).",
                "Darken the text token or lighten the surface.",
            )
        )
    if ratios["muted-on-surface"] < 3.0:
        issues.append(
            _issue(
                "warning",
                "contrast-muted",
                f"Secondary text is {ratios['muted-on-surface']}:1 — too faint for labels.",
                "Raise the muted colour until it clears 3:1.",
            )
        )
    data_colors = palette.get("data") or []
    if len(data_colors) > 8:
        issues.append(
            _issue(
                "warning",
                "too-many-colours",
                f"{len(data_colors)} categorical colours in the theme.",
                "Cap the palette at 6-8 and let one accent carry emphasis.",
            )
        )

    # One message per code per page: ten identical warnings help nobody.
    seen: set[str] = set()
    unique: list[dict[str, Any]] = []
    for issue in issues:
        key = str(issue.get("code"))
        if key in seen and issue.get("severity") == "warning":
            continue
        seen.add(key)
        unique.append(issue)
    issues = unique

    # --- score ----------------------------------------------------------
    penalty = sum(SEVERITY_WEIGHT.get(issue["severity"], 0) for issue in issues)
    score = max(0, min(100, 100 - penalty))
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D"
    counts = {severity: sum(1 for i in issues if i["severity"] == severity) for severity in ("error", "warning", "note")}

    fixes: list[str] = []
    for issue in issues:
        fix = issue.get("fix")
        if fix and fix not in fixes:
            fixes.append(fix)

    return {
        "page": page_id,
        "displayName": page.get("displayName", ""),
        "score": score,
        "grade": grade,
        "counts": counts,
        "issues": issues,
        "metrics": {
            "visuals": len(content),
            "types": _type_counts(visuals),
            "fontSizes": distinct,
            "contrast": ratios,
            "paletteSize": len(data_colors),
            "canvas": {"width": width, "height": height},
        },
        "nextActions": fixes[:5],
    }


def _token_colors(tokens: dict[str, Any]) -> set[str]:
    palette = tokens.get("palette") or {}
    keys = ("primary", "accent", "bg", "surface", "text", "muted", "grid", "good", "warn", "bad")
    values = [palette.get(key) for key in keys] + list(palette.get("data") or [])
    return {str(value).upper() for value in values if value}


def _scene_colors(project: Project, page_id: str) -> set[str]:
    """Colors the page's own scene declares: they are design system for that page."""
    try:
        scene = project.load_scene(page_id) or {}
    except Exception:  # noqa: BLE001 - a broken scene must not break the audit
        return set()
    found: set[str] = set()

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            for key, item in value.items():
                if key in ("fill", "stroke", "color", "base") and isinstance(item, str) and item.startswith("#"):
                    found.add(item.upper())
                else:
                    walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)

    walk(scene)
    return found


def _audit_html_components(
    project: Project,
    page_id: str,
    content: list[dict[str, Any]],
    raw_by_id: dict[str, dict[str, Any]],
    issues: list[dict[str, Any]],
) -> None:
    """Rules that need no render: binding, size, edition and token drift."""
    from . import custom as custom_mod
    from . import html_components as comps

    edition: str | None = None
    token_colors = _token_colors(project.tokens) | _scene_colors(project, page_id)
    for visual in content:
        if not str(visual["visualType"]).startswith("htmlContent"):
            continue
        raw = raw_by_id.get(visual["id"], {})
        query_state = ((raw.get("visual") or {}).get("query") or {}).get("queryState") or {}
        projections = [p for state in query_state.values() for p in state.get("projections") or []]
        if not projections:
            issues.append(
                _issue(
                    "error",
                    "html-no-measure",
                    f"{visual['id']} is an HTML component without a measure in the content role.",
                    "Bind one with spb_add_html_component — an empty HTML visual renders nothing.",
                    visualId=visual["id"],
                )
            )
            continue

        reference = str(projections[0].get("queryRef", ""))
        table, _, name = reference.partition(".")
        obj = project.model.object(table, name) if table else None
        expression = obj.expression if obj is not None else ""

        if len(expression) > comps.MAX_MARKUP:
            issues.append(
                _issue(
                    "warning",
                    "html-markup-large",
                    f"{visual['id']}: markup has {len(expression)} characters (cap {comps.MAX_MARKUP}).",
                    "Large strings are slow to render in the sandbox — simplify the component.",
                    visualId=visual["id"],
                )
            )

        if visual.get("kind") != "custom":
            continue
        if edition is None:
            edition, _, _ = custom_mod.detect_html_edition(project)
        if edition == "regular":
            issues.append(
                _issue(
                    "warning",
                    "html-unsafe-custom",
                    f"{visual['id']}: 'custom' markup runs on the Regular edition, which does not sanitize HTML.",
                    "Install the Secure edition (spb_enable_html_content) or avoid kind=custom.",
                    visualId=visual["id"],
                )
            )
        used = {match.upper() for match in re.findall(r"#[0-9A-Fa-f]{6}", expression)}
        outside = sorted(used - token_colors)
        if outside:
            issues.append(
                _issue(
                    "warning",
                    "html-off-tokens",
                    f"{visual['id']}: 'custom' uses colors outside the design tokens ({', '.join(outside[:4])}).",
                    "Use the palette so the component follows the design system.",
                    visualId=visual["id"],
                )
            )


def _type_counts(visuals: list[dict[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for visual in visuals:
        counts[visual["visualType"]] = counts.get(visual["visualType"], 0) + 1
    return counts


def audit_report(project: Project) -> dict[str, Any]:
    pages = [audit_page(project, page_id) for page_id in project.page_ids()]
    if not pages:
        return {"score": 0, "grade": "D", "pages": [], "message": "Report has no pages."}
    score = round2(sum(page["score"] for page in pages) / len(pages))
    grade = "A" if score >= 90 else "B" if score >= 75 else "C" if score >= 60 else "D"
    worst = sorted(pages, key=lambda page: page["score"])[:3]
    return {
        "score": score,
        "grade": grade,
        "pages": [
            {
                "page": page["page"],
                "displayName": page["displayName"],
                "score": page["score"],
                "grade": page["grade"],
                "counts": page["counts"],
                "topIssues": [i["message"] for i in page["issues"][:3]],
            }
            for page in pages
        ],
        "weakest": [{"page": page["page"], "score": page["score"]} for page in worst],
        "nextActions": [fix for page in worst for fix in page["nextActions"]][:6],
    }
