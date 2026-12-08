"""KPI card helpers — a thin wrapper over `html_components.kpi_tile`.

There is exactly one card generator: `html_components.kpi_tile`. This module keeps
the legacy call site `spb_add_html_card` working (and the compose path that
renders native KPI cards as HTML). New pages should use
`spb_add_html_component(kind="kpi_tile")` or a scene slot instead.
"""

from __future__ import annotations

from typing import Any

from . import html_components
from .html_components import VALUE_MARKER, kpi_tile_markup
from .util import mix

FONT = "Segoe UI"


def card_html(label: str, value: str, fill: str, tokens: dict[str, Any], unit: str = "") -> str:
    """A finished card (static number) — same markup the DAX builder emits."""
    return kpi_tile_markup(tokens, label, unit, fill).replace(VALUE_MARKER, str(value))


def card_dax(
    label: str,
    measure: str,
    fill: str,
    tokens: dict[str, Any],
    number_format: str = "#,##0",
    unit: str = "",
    scale: int | None = None,
) -> str:
    """DAX for a live card — delegates to the single generator."""
    return html_components.kpi_tile(
        tokens,
        label=label,
        measure=measure,
        number_format=number_format,
        unit=unit,
        scale=scale,
        fill=fill,
    )
