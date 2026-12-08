"""Semantic model support: read TMDL, author measures and calculated columns.

The report layer only needs *names* (to validate field bindings), so reading is
deliberately tolerant: it parses the TMDL declarations, not the whole language.
Authoring is limited to the two operations that are safe to append as text
(measures and calculated columns); everything heavier belongs to Microsoft's
powerbi-modeling-mcp, which owns real model surgery.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .util import SPBError, read_json

_TABLE = re.compile(r"^table\s+(?:'([^']+)'|([^\s=]+))\s*$")
_COLUMN = re.compile(r"^\s*column\s+(?:'([^']+)'|([^\s=]+))(?:\s*=\s*(.*))?$")
_MEASURE = re.compile(r"^\s*measure\s+(?:'([^']+)'|([^\s=]+))\s*=\s*(.*)$")
_FORMAT = re.compile(r"^\s*formatString:\s*(.+)\s*$")
_DATATYPE = re.compile(r"^\s*dataType:\s*(.+)\s*$")
_DESC = re.compile(r"^\s*description:\s*(.+)\s*$")
_PARTITION = re.compile(r"^\s*partition\s+(?:'([^']+)'|([^\s=]+))\s*=\s*(\w+)")


def _grab(match: re.Match[str]) -> str:
    return (match.group(1) or match.group(2) or "").strip()


def _unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] == '"':
        return value[1:-1]
    if len(value) >= 2 and value[0] == value[-1] == "'":
        return value[1:-1]
    return value


@dataclass
class ModelObject:
    name: str
    kind: str  # "column" | "measure"
    table: str
    expression: str = ""
    data_type: str = ""
    format_string: str = ""
    description: str = ""

    def as_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "kind": self.kind,
            "table": self.table,
            "dataType": self.data_type,
            "formatString": self.format_string,
            "expression": self.expression,
            "description": self.description,
        }


@dataclass
class Table:
    name: str
    columns: list[ModelObject] = field(default_factory=list)
    measures: list[ModelObject] = field(default_factory=list)
    partitions: list[str] = field(default_factory=list)

    @property
    def is_calculated(self) -> bool:
        return any(p == "calculated" for p in self.partitions)

    def as_dict(self, include_expression: bool = False) -> dict[str, Any]:
        def project(items: list[ModelObject]) -> list[dict[str, Any]]:
            return [
                item.as_dict() if include_expression else {"name": item.name, "dataType": item.data_type}
                for item in items
            ]

        return {
            "name": self.name,
            "columns": project(self.columns),
            "measures": project(self.measures),
            "calculated": self.is_calculated,
        }


class ModelInfo:
    """Parsed view of a PBIP semantic model (TMDL folder or model.tmdl)."""

    def __init__(self, tables: dict[str, Table] | None = None, source: Path | None = None) -> None:
        self.tables: dict[str, Table] = tables or {}
        self.source = source
        self._lookup = {name.casefold(): name for name in self.tables}

    # -------------------------------------------------------------- lookup
    def table(self, name: str) -> Table | None:
        key = self._lookup.get(str(name).casefold())
        return self.tables.get(key) if key else None

    def object(self, table: str, name: str) -> ModelObject | None:
        found = self.table(table)
        if not found:
            return None
        target = str(name).casefold()
        for item in found.measures + found.columns:
            if item.name.casefold() == target:
                return item
        return None

    def is_measure(self, table: str, name: str) -> bool:
        found = self.table(table)
        if not found:
            return False
        target = str(name).casefold()
        return any(item.name.casefold() == target for item in found.measures)

    def is_column(self, table: str, name: str) -> bool:
        found = self.table(table)
        if not found:
            return False
        target = str(name).casefold()
        return any(item.name.casefold() == target for item in found.columns)

    # -------------------------------------------------------------- summary
    @property
    def empty(self) -> bool:
        return not self.tables

    def as_dict(self, include_expression: bool = False) -> dict[str, Any]:
        return {
            "source": str(self.source) if self.source else None,
            "tableCount": len(self.tables),
            "columnCount": sum(len(t.columns) for t in self.tables.values()),
            "measureCount": sum(len(t.measures) for t in self.tables.values()),
            "tables": [t.as_dict(include_expression) for t in self.tables.values()],
        }


# ---------------------------------------------------------------- reading

def parse_tmdl(text: str, model: ModelInfo) -> None:
    current: Table | None = None
    last: ModelObject | None = None

    for raw in text.splitlines():
        line = raw.rstrip()
        if not line.strip() or line.lstrip().startswith("///"):
            continue

        table_match = _TABLE.match(line)
        if table_match:
            name = _grab(table_match)
            current = model.tables.get(name)
            if current is None:
                current = Table(name=name)
                model.tables[name] = current
                model._lookup[name.casefold()] = name
            last = None
            continue

        if current is None:
            continue

        measure_match = _MEASURE.match(line)
        if measure_match:
            last = ModelObject(
                name=_grab(measure_match),
                kind="measure",
                table=current.name,
                expression=measure_match.group(3).strip(),
            )
            current.measures.append(last)
            continue

        column_match = _COLUMN.match(line)
        if column_match:
            last = ModelObject(
                name=_grab(column_match),
                kind="column",
                table=current.name,
                expression=(column_match.group(3) or "").strip(),
            )
            current.columns.append(last)
            continue

        partition_match = _PARTITION.match(line)
        if partition_match:
            current.partitions.append(partition_match.group(3))
            last = None
            continue

        if last is not None:
            fmt = _FORMAT.match(line)
            if fmt:
                last.format_string = _unquote(fmt.group(1))
                continue
            dtype = _DATATYPE.match(line)
            if dtype:
                last.data_type = _unquote(dtype.group(1))
                continue
            desc = _DESC.match(line)
            if desc:
                last.description = _unquote(desc.group(1))
                continue


def read_model(path: Path | None) -> ModelInfo:
    """Read a semantic model folder (definition/tables/*.tmdl) or model.tmdl."""
    model = ModelInfo(source=path)
    if path is None or not path.exists():
        return model
    definition = path / "definition" if (path / "definition").exists() else path
    files: list[Path] = []
    single = definition / "model.tmdl"
    if single.exists():
        files.append(single)
    tables_dir = definition / "tables"
    if tables_dir.is_dir():
        files.extend(sorted(tables_dir.glob("*.tmdl")))
    for file in files:
        parse_tmdl(file.read_text(encoding="utf-8-sig", errors="replace"), model)
    return model


# ---------------------------------------------------------------- writing
# nenhuma: autoria de modelo (medidas, colunas, relacionamentos) é do
# powerbi-modeling-mcp. Este módulo só lê TMDL — ver README/docs/DESIGN.md.


# ---------------------------------------------------------------- helpers

def resolve_model_path(report_root: Path) -> Path | None:
    """Find the SemanticModel folder referenced by definition.pbir."""
    pbir = report_root / "definition.pbir"
    if pbir.exists():
        try:
            data = read_json(pbir)
            by_path = (data.get("datasetReference") or {}).get("byPath") or {}
            rel = by_path.get("path")
            if rel:
                candidate = (report_root / rel).resolve()
                if candidate.exists():
                    return candidate
        except SPBError:
            pass
    name = report_root.name
    if name.lower().endswith(".report"):
        sibling = report_root.with_name(name[:-7] + ".SemanticModel")
        if sibling.exists():
            return sibling
    return None
