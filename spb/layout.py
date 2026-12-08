"""Layout: the 12-column grid, automatic placement and page arrangement.

A report looks amateur mostly because of geometry: uneven gutters, visuals that
almost line up, three different heights in one row. Everything here snaps to one
grid derived from the design tokens, so alignment is a property of the system
rather than of whoever placed the visual.

Sections are stacks of rows. A row carries `(visual, span)` pairs, so a page can
mix a wide trend line with a narrow donut without leaving the grid.
"""

from __future__ import annotations

from typing import Any

from .util import SPBError, clamp, num, round2

COLUMNS = 12


def _is_html(visual: dict[str, Any]) -> bool:
    return str(visual.get("visualType", "")).startswith("htmlContent")


def _html_height(items: list[dict[str, Any]]) -> float:
    """Natural height of a row of HTML components (they never stretch)."""
    from . import html_components as comps

    heights = [comps.HEIGHTS.get(str(v.get("kind") or ""), 140) for v in items]
    return float(max(heights)) if heights else 140.0


def _pack_rows(items: list[dict[str, Any]], spans: dict[str, int], default_span: int) -> list[list[dict[str, Any]]]:
    """Greedy row packing by column span."""
    rows: list[list[dict[str, Any]]] = []
    current: list[dict[str, Any]] = []
    used = 0
    for visual in items:
        span = int(clamp(spans.get(visual["id"], default_span), 1, COLUMNS))
        if current and used + span > COLUMNS:
            rows.append(current)
            current, used = [], 0
        current.append(visual)
        used += span
    if current:
        rows.append(current)
    return rows


def metrics(page_width: float, page_height: float, tokens: dict[str, Any]) -> dict[str, Any]:
    margin = num(tokens["space"]["margin"], 24)
    gutter = num(tokens["space"]["gutter"], 16)
    content = page_width - margin * 2
    col_w = (content - gutter * (COLUMNS - 1)) / COLUMNS
    return {
        "width": float(page_width),
        "height": float(page_height),
        "margin": margin,
        "gutter": gutter,
        "content": content,
        "col_w": col_w,
        "bottom": float(page_height) - margin,
    }


def _tighten(m: dict[str, Any]) -> dict[str, Any]:
    tight = dict(m)
    tight["margin"] = max(12.0, m["margin"] - 8)
    tight["gutter"] = max(10.0, m["gutter"] - 6)
    tight["content"] = tight["width"] - tight["margin"] * 2
    tight["col_w"] = (tight["content"] - tight["gutter"] * (COLUMNS - 1)) / COLUMNS
    return tight


def cell(m: dict[str, Any], column: int, span: int, y: float, height: float) -> dict[str, float]:
    column = int(clamp(column, 0, COLUMNS - 1))
    span = int(clamp(span, 1, COLUMNS - column))
    x = m["margin"] + column * (m["col_w"] + m["gutter"])
    width = m["col_w"] * span + m["gutter"] * (span - 1)
    return {"x": round2(x), "y": round2(y), "width": round2(width), "height": round2(height)}


def span_for(count: int, maximum: int = 12) -> int:
    """Widest even span that fits `count` items in a row."""
    if count <= 0:
        return maximum
    return max(1, min(maximum, COLUMNS // count))


# ---------------------------------------------------------------- placement

def bottom_of(visuals: list[dict[str, Any]], margin: float) -> float:
    bottom = margin
    for visual in visuals:
        position = visual.get("position", {})
        bottom = max(bottom, num(position.get("y")) + num(position.get("height")))
    return bottom


def place_area(
    area: str,
    m: dict[str, Any],
    existing: list[dict[str, Any]],
    height: float | None = None,
) -> dict[str, float]:
    """Rect for `area` given what is already on the page."""
    heights = {"kpi": 104.0, "hero": 240.0, "chart": 236.0, "row": 200.0, "insight": 68.0}
    area = (area or "auto").lower()

    if area in ("hero", "fill"):
        return cell(m, 0, 12, m["margin"], height or heights["hero"])

    if area == "kpi":
        y = m["margin"] if not existing else bottom_of(existing, m["margin"]) + m["gutter"]
        return cell(m, 0, 3, y, height or heights["kpi"])

    if area == "half":
        y = m["margin"] if not existing else bottom_of(existing, m["margin"]) + m["gutter"]
        return cell(m, 0, 6, y, height or heights["chart"])

    if area == "third":
        y = m["margin"] if not existing else bottom_of(existing, m["margin"]) + m["gutter"]
        return cell(m, 0, 4, y, height or heights["row"])

    y = bottom_of(existing, m["margin"]) + (m["gutter"] if existing else 0)
    rect = cell(m, 0, 4, y, height or heights["chart"])
    if rect["y"] + rect["height"] > m["bottom"]:
        rect["height"] = round2(max(80.0, m["bottom"] - rect["y"]))
    return rect


# ---------------------------------------------------------------- arrangement

def _classify(visual: dict[str, Any], m: dict[str, Any]) -> str:
    visual_type = visual.get("visualType", "")
    position = visual.get("position", {})
    height = num(position.get("height"))
    width = num(position.get("width"))
    y = num(position.get("y"))
    if visual_type == "textbox":
        return "header" if y <= m["margin"] + 8 else "insight"
    if visual_type in ("slicer", "advancedSlicerVisual"):
        return "slicer"
    if visual_type.startswith("htmlContent"):
        kind = visual.get("kind")
        if kind == "header_banner":
            return "header"
        if kind == "kpi_tile":
            return "kpi"
        return "chart"
    if visual_type == "card" or (height <= 132 and width <= m["content"] / 3.4):
        return "kpi"
    if visual_type in ("tableEx", "pivotTable", "matrix") or width >= m["content"] * 0.82:
        return "table"
    return "chart"


def _chunks(items: list[Any], size: int) -> list[list[Any]]:
    size = max(1, size)
    return [items[i : i + size] for i in range(0, len(items), size)]


def _is_full_bleed(visual: dict[str, Any], page_width: float, page_height: float) -> bool:
    """The design layer (chrome) covers the page: layout must leave it alone."""
    position = visual.get("position", {})
    return (
        num(position.get("x")) <= 0.5
        and num(position.get("y")) <= 0.5
        and num(position.get("width")) >= page_width - 1
        and num(position.get("height")) >= page_height - 1
    )


def arrange(
    visuals: list[dict[str, Any]],
    page_width: float,
    page_height: float,
    tokens: dict[str, Any],
    template: str = "auto",
    stats: dict[str, Any] | None = None,
    spans: dict[str, int] | None = None,
) -> list[dict[str, Any]]:
    """Return [{'id', 'before', 'after'}] — pure geometry, caller persists."""
    spans = spans or {}
    visuals = [
        visual
        for visual in visuals
        if not _is_full_bleed(visual, page_width, page_height) and not visual.get("slot")
    ]
    if not visuals:
        return []
    m = metrics(page_width, page_height, tokens)
    space = tokens["space"]
    template = (template or "auto").lower()

    kind_order = {"header": 0, "slicer": 1, "kpi": 2, "chart": 3, "table": 4, "insight": 5}
    buckets: dict[str, list[dict[str, Any]]] = {key: [] for key in kind_order}
    # Stable sort on (y, x): ties keep the order the caller handed us, which is
    # tabOrder — the same order the visuals were created in.
    for visual in sorted(
        visuals,
        key=lambda v: (num(v["position"].get("y")), num(v["position"].get("x"))),
    ):
        buckets[_classify(visual, m)].append(visual)

    def section(items: list[dict[str, Any]], default_span: int, height: float) -> dict[str, Any]:
        pairs = [
            (visual, int(clamp(spans.get(visual["id"], default_span), 1, 12)))
            for visual in items
        ]
        return {"items": pairs, "height": float(height)}

    sections: list[dict[str, Any]] = []

    if template == "stack":
        for key in sorted(kind_order, key=lambda k: kind_order[k]):
            for visual in buckets[key]:
                sections.append(section([visual], 12, num(space["chartH"], 228)))
    else:
        if buckets["header"]:
            sections.append(section(buckets["header"], 12, num(space["headerH"], 60)))
        if buckets["slicer"]:
            per_row = max(1, min(len(buckets["slicer"]), 4))
            for chunk in _chunks(buckets["slicer"], per_row):
                sections.append(section(chunk, span_for(len(chunk), maximum=3), 48.0))
        if buckets["kpi"]:
            per_row = len(buckets["kpi"]) if template == "kpi_row" else (4 if len(buckets["kpi"]) > 3 else len(buckets["kpi"]))
            for chunk in _chunks(buckets["kpi"], per_row):
                sections.append(section(chunk, span_for(len(chunk)), num(space["kpiH"], 104)))
        if buckets["chart"]:
            charts = buckets["chart"]
            chart_h = num(space["chartH"], 228)
            html_items = [visual for visual in charts if _is_html(visual)]
            charts = [visual for visual in charts if not _is_html(visual)]
            if template == "hero" and charts:
                sections.append(section([charts[0]], 12, chart_h))
                charts = charts[1:]
            if charts:
                if spans:
                    for row in _pack_rows(charts, spans, 6):
                        sections.append(section(row, span_for(len(row)), chart_h))
                else:
                    per_row = {"stack": 1, "three_column": 3}.get(template, 2)
                    for chunk in _chunks(charts, per_row):
                        sections.append(section(chunk, span_for(len(chunk)), chart_h))
            # HTML components keep their own height per kind — never the chart one.
            for row in _pack_rows(html_items, spans, 6):
                sections.append(section(row, span_for(len(row)), _html_height(row)))
        if buckets["table"]:
            for table in buckets["table"]:
                sections.append(section([table], 12, num(space["tableH"], 200)))
        if buckets["insight"]:
            sections.append(section(buckets["insight"], 12, num(space["insightH"], 62)))

    # Fit the stack into the canvas. Shrink only down to the minimum that still
    # renders (a card below ~104 px clips its own number); then tighten the
    # whitespace before accepting an overflow.
    fixed = (m["margin"] * 2) + m["gutter"] * max(0, len(sections) - 1)
    overflow = sum(s["height"] for s in sections) + fixed - page_height
    if overflow > 0:
        rooms = {
            index: sections[index]["height"] - _min_height([v for v, _ in sections[index]["items"]])
            for index in range(len(sections))
        }
        for index in sorted(rooms, key=lambda i: rooms[i], reverse=True):
            if overflow <= 0:
                break
            take = min(overflow, max(0.0, rooms[index]))
            if take > 0:
                sections[index]["height"] -= take
                overflow -= take
        if overflow > 0:
            m = _tighten(m)
            fixed = (m["margin"] * 2) + m["gutter"] * max(0, len(sections) - 1)
        if overflow > 0:
            total_h = sum(s["height"] for s in sections) or 1.0
            for section_item in sections:
                section_item["height"] = max(56.0, section_item["height"] - overflow * (section_item["height"] / total_h))
            if stats is not None:
                stats["overflow"] = round2(overflow)
                stats["hint"] = "Content does not fit the canvas; split the page or remove visuals."

    # Sparse pages look unfinished: let the data blocks grow into the empty space.
    total = sum(s["height"] for s in sections)
    slack = page_height - (total + fixed)
    if slack > 8 and sections:
        caps = [
            _growth_cap([v for v, _ in s["items"]], tokens, page_height) for s in sections
        ]
        remaining = slack
        for index in sorted(range(len(sections)), key=lambda i: caps[i] - sections[i]["height"], reverse=True):
            room = caps[index] - sections[index]["height"]
            if room <= 0 or remaining <= 1:
                continue
            add = min(room, remaining)
            sections[index]["height"] += add
            remaining -= add

    moves: list[dict[str, Any]] = []
    y = m["margin"]
    for section_item in sections:
        column = 0
        for visual, span in section_item["items"]:
            rect = cell(m, column, span, y, section_item["height"])
            before = visual["position"]
            after = {
                "x": rect["x"],
                "y": rect["y"],
                "width": rect["width"],
                "height": rect["height"],
            }
            if any(abs(num(before.get(k)) - v) > 0.5 for k, v in after.items()):
                moves.append({"id": visual["id"], "before": before, "after": after})
            column += span
        y += section_item["height"] + m["gutter"]
    return moves


def _min_height(chunk: list[dict[str, Any]]) -> float:
    """Smallest height in which the section still renders properly."""
    if chunk and all(_is_html(visual) for visual in chunk):
        return _html_height(chunk)
    types = {str(visual.get("visualType", "")) for visual in chunk}
    if types & {"tableEx", "pivotTable"}:
        return 150.0
    if types & {
        "lineChart",
        "areaChart",
        "clusteredBarChart",
        "clusteredColumnChart",
        "barChart",
        "columnChart",
        "pieChart",
        "donutChart",
        "scatterChart",
    }:
        return 170.0
    if types == {"textbox"}:
        return 48.0
    if types & {"slicer", "advancedSlicerVisual"}:
        return 44.0
    return 104.0  # cards: below this the value gets clipped


def _growth_cap(chunk: list[dict[str, Any]], tokens: dict[str, Any], page_height: float) -> float:
    """How tall a section may become when a page has spare room."""
    if chunk and all(_is_html(visual) for visual in chunk):
        return _html_height(chunk)  # components are fixed-height by design
    types = {str(visual.get("visualType", "")) for visual in chunk}
    if types & {"tableEx", "pivotTable"}:
        return page_height * 0.72
    if types & {
        "lineChart",
        "areaChart",
        "clusteredBarChart",
        "clusteredColumnChart",
        "barChart",
        "columnChart",
        "pieChart",
        "donutChart",
        "scatterChart",
    }:
        return page_height * 0.62
    if types == {"textbox"}:
        return num((tokens.get("space") or {}).get("insightH"), 62) + 24
    return 140.0


def collision_pairs(visuals: list[dict[str, Any]], tolerance: float = 1.0) -> list[tuple[str, str]]:
    rects = []
    for visual in visuals:
        position = visual["position"]
        rects.append(
            (
                visual["id"],
                num(position.get("x")),
                num(position.get("y")),
                num(position.get("width")),
                num(position.get("height")),
            )
        )
    hits: list[tuple[str, str]] = []
    for index, (a_id, ax, ay, aw, ah) in enumerate(rects):
        for b_id, bx, by, bw, bh in rects[index + 1 :]:
            overlap_w = min(ax + aw, bx + bw) - max(ax, bx)
            overlap_h = min(ay + ah, by + bh) - max(ay, by)
            if overlap_w > tolerance and overlap_h > tolerance:
                hits.append((a_id, b_id))
    return hits


def row_gaps(visuals: list[dict[str, Any]], tokens: dict[str, Any], tolerance: float = 4.0) -> list[float]:
    """Horizontal gaps between visuals that share a row — uneven = unprofessional."""
    m = metrics(
        num((tokens.get("canvas") or {}).get("width"), 1280),
        num((tokens.get("canvas") or {}).get("height"), 720),
        tokens,
    )
    rows: dict[int, list[dict[str, Any]]] = {}
    for visual in visuals:
        position = visual["position"]
        key = int(round(num(position.get("y")) / max(1, m["gutter"])))
        rows.setdefault(key, []).append(visual)
    gaps: list[float] = []
    for items in rows.values():
        if len(items) < 2:
            continue
        ordered = sorted(items, key=lambda v: num(v["position"].get("x")))
        for left, right in zip(ordered, ordered[1:]):
            gap = num(right["position"].get("x")) - (
                num(left["position"].get("x")) + num(left["position"].get("width"))
            )
            if gap > tolerance:
                gaps.append(round2(gap))
    return gaps


def snap(visuals: list[dict[str, Any]], tokens: dict[str, Any], page_width: float) -> int:
    """Snap x/width to the column grid; returns how many visuals moved."""
    m = metrics(page_width, 720, tokens)
    moved = 0
    for visual in visuals:
        position = visual["position"]
        x, width = num(position.get("x")), num(position.get("width"))
        column = round((x - m["margin"]) / (m["col_w"] + m["gutter"]))
        column = int(clamp(column, 0, COLUMNS - 1))
        span = max(1, round((width + m["gutter"]) / (m["col_w"] + m["gutter"])))
        span = int(clamp(span, 1, COLUMNS - column))
        target = cell(m, column, span, num(position.get("y")), num(position.get("height")))
        if abs(target["x"] - x) > 0.5 or abs(target["width"] - width) > 0.5:
            position.update({"x": target["x"], "width": target["width"]})
            moved += 1
    return moved
