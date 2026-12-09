"""Validated, provenance-aware FAOSTAT product relations and conversion factors.

This module stores reference metadata only. It never infers product relations
from item-code ranges and never treats historical factors as current defaults.
"""
from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

RelationType = Literal[
    "classification_correspondence",
    "hierarchy_parent_child",
    "aggregate_membership",
    "primary_to_derived",
    "byproduct",
]
ReferenceStatus = Literal[
    "validated", "provisional", "historical_reference", "scenario_assumption"
]

RELATION_TYPES = {
    "classification_correspondence",
    "hierarchy_parent_child",
    "aggregate_membership",
    "primary_to_derived",
    "byproduct",
}
REFERENCE_STATUSES = {
    "validated", "provisional", "historical_reference", "scenario_assumption"
}
_RELATION_COLUMNS = {
    "source_item_code", "source_code_system", "target_item_code",
    "target_code_system", "relation_type", "source_id", "source_version",
    "source_url", "valid_from_year", "valid_to_year", "geography_code",
    "status", "notes",
}
_FACTOR_COLUMNS = {
    "input_item_code", "input_code_system", "output_item_code",
    "output_code_system", "input_quantity", "input_unit", "output_quantity",
    "output_unit", "factor_type", "source_id", "source_version", "source_url",
    "valid_from_year", "valid_to_year", "geography_code", "status", "notes",
}


@dataclass(frozen=True)
class ProductRelation:
    source_item_code: str
    source_code_system: str
    target_item_code: str
    target_code_system: str
    relation_type: RelationType
    source_id: str
    source_version: str
    source_url: str
    valid_from_year: int | None
    valid_to_year: int | None
    geography_code: str
    status: ReferenceStatus
    notes: str


@dataclass(frozen=True)
class ConversionFactor:
    input_item_code: str
    input_code_system: str
    output_item_code: str
    output_code_system: str
    input_quantity: float
    input_unit: str
    output_quantity: float
    output_unit: str
    factor_type: str
    source_id: str
    source_version: str
    source_url: str
    valid_from_year: int | None
    valid_to_year: int | None
    geography_code: str
    status: ReferenceStatus
    notes: str

    @property
    def factor(self) -> float:
        """Output quantity per one input quantity, with units kept explicit."""
        return self.output_quantity / self.input_quantity


def _read_rows(path: str | Path, required: set[str]) -> list[dict[str, str]]:
    with Path(path).open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        columns = set(reader.fieldnames or ())
        missing = required - columns
        if missing:
            raise ValueError(
                f"Reference CSV is missing columns: {', '.join(sorted(missing))}"
            )
        return list(reader)


def _required_text(row: dict[str, str], field: str, row_number: int) -> str:
    value = (row.get(field) or "").strip()
    if not value:
        raise ValueError(f"Missing {field} in reference CSV row {row_number}")
    return value


def _optional_year(row: dict[str, str], field: str, row_number: int) -> int | None:
    raw = (row.get(field) or "").strip()
    if not raw:
        return None
    try:
        year = int(raw)
    except ValueError as exc:
        raise ValueError(
            f"Invalid {field} in reference CSV row {row_number}: {raw!r}"
        ) from exc
    if not 1900 <= year <= 2200:
        raise ValueError(f"Out-of-range {field} in reference CSV row {row_number}")
    return year


def _validate_period(
    start: int | None, end: int | None, row_number: int
) -> None:
    if start is not None and end is not None and start > end:
        raise ValueError(f"valid_from_year exceeds valid_to_year in row {row_number}")


def _validate_status(row: dict[str, str], row_number: int) -> ReferenceStatus:
    status = _required_text(row, "status", row_number)
    if status not in REFERENCE_STATUSES:
        raise ValueError(f"Unsupported status {status!r} in reference CSV row {row_number}")
    return status  # type: ignore[return-value]


def load_product_relations(path: str | Path) -> tuple[ProductRelation, ...]:
    """Load explicit product/classification relations with complete provenance."""
    relations: list[ProductRelation] = []
    seen: set[tuple[str, ...]] = set()
    for row_number, row in enumerate(_read_rows(path, _RELATION_COLUMNS), start=2):
        relation_type = _required_text(row, "relation_type", row_number)
        if relation_type not in RELATION_TYPES:
            raise ValueError(
                f"Unsupported relation_type {relation_type!r} in row {row_number}"
            )
        start = _optional_year(row, "valid_from_year", row_number)
        end = _optional_year(row, "valid_to_year", row_number)
        _validate_period(start, end, row_number)
        relation = ProductRelation(
            source_item_code=_required_text(row, "source_item_code", row_number),
            source_code_system=_required_text(row, "source_code_system", row_number),
            target_item_code=_required_text(row, "target_item_code", row_number),
            target_code_system=_required_text(row, "target_code_system", row_number),
            relation_type=relation_type,  # type: ignore[arg-type]
            source_id=_required_text(row, "source_id", row_number),
            source_version=_required_text(row, "source_version", row_number),
            source_url=_required_text(row, "source_url", row_number),
            valid_from_year=start,
            valid_to_year=end,
            geography_code=(row.get("geography_code") or "*").strip() or "*",
            status=_validate_status(row, row_number),
            notes=(row.get("notes") or "").strip(),
        )
        if (
            relation.source_item_code == relation.target_item_code
            and relation.source_code_system == relation.target_code_system
        ):
            raise ValueError(f"Self-referential product relation in row {row_number}")
        key = (
            relation.source_item_code, relation.source_code_system,
            relation.target_item_code, relation.target_code_system,
            relation.relation_type, relation.source_id, relation.source_version,
            relation.geography_code, str(start), str(end),
        )
        if key in seen:
            raise ValueError(f"Duplicate product relation in row {row_number}")
        seen.add(key)
        relations.append(relation)
    return tuple(relations)


def load_conversion_factors(path: str | Path) -> tuple[ConversionFactor, ...]:
    """Load scoped factors; no value is assumed or generated by this loader."""
    factors: list[ConversionFactor] = []
    seen: set[tuple[str, ...]] = set()
    for row_number, row in enumerate(_read_rows(path, _FACTOR_COLUMNS), start=2):
        try:
            input_quantity = float(_required_text(row, "input_quantity", row_number))
            output_quantity = float(_required_text(row, "output_quantity", row_number))
        except ValueError as exc:
            raise ValueError(f"Invalid quantity in conversion factor row {row_number}") from exc
        if (
            not math.isfinite(input_quantity) or input_quantity <= 0
            or not math.isfinite(output_quantity) or output_quantity <= 0
        ):
            raise ValueError(
                f"Conversion quantities must be finite and positive in row {row_number}"
            )
        start = _optional_year(row, "valid_from_year", row_number)
        end = _optional_year(row, "valid_to_year", row_number)
        _validate_period(start, end, row_number)
        factor = ConversionFactor(
            input_item_code=_required_text(row, "input_item_code", row_number),
            input_code_system=_required_text(row, "input_code_system", row_number),
            output_item_code=_required_text(row, "output_item_code", row_number),
            output_code_system=_required_text(row, "output_code_system", row_number),
            input_quantity=input_quantity,
            input_unit=_required_text(row, "input_unit", row_number),
            output_quantity=output_quantity,
            output_unit=_required_text(row, "output_unit", row_number),
            factor_type=_required_text(row, "factor_type", row_number),
            source_id=_required_text(row, "source_id", row_number),
            source_version=_required_text(row, "source_version", row_number),
            source_url=_required_text(row, "source_url", row_number),
            valid_from_year=start,
            valid_to_year=end,
            geography_code=(row.get("geography_code") or "*").strip() or "*",
            status=_validate_status(row, row_number),
            notes=(row.get("notes") or "").strip(),
        )
        key = (
            factor.input_item_code, factor.input_code_system,
            factor.output_item_code, factor.output_code_system,
            factor.source_id, factor.source_version, factor.geography_code,
            str(start), str(end), factor.factor_type,
        )
        if key in seen:
            raise ValueError(f"Duplicate conversion factor in row {row_number}")
        seen.add(key)
        factors.append(factor)
    return tuple(factors)


def select_conversion_factor(
    factors: tuple[ConversionFactor, ...],
    *,
    input_item_code: str,
    input_code_system: str,
    output_item_code: str,
    output_code_system: str,
    factor_type: str,
    input_unit: str,
    output_unit: str,
    reference_year: int,
    geography_code: str,
) -> ConversionFactor:
    """Select one validated factor; exact geography takes precedence over '*'.

    Provisional, historical and scenario factors are never silently applied.
    Overlapping validated factors at the same scope are considered ambiguous.
    """
    if not 1900 <= reference_year <= 2200:
        raise ValueError("reference_year must be between 1900 and 2200")
    matches = [
        factor for factor in factors
        if factor.status == "validated"
        and factor.input_item_code == input_item_code
        and factor.input_code_system == input_code_system
        and factor.output_item_code == output_item_code
        and factor.output_code_system == output_code_system
        and factor.factor_type == factor_type
        and factor.input_unit == input_unit
        and factor.output_unit == output_unit
        and factor.geography_code in {geography_code, "*"}
        and (factor.valid_from_year is None or factor.valid_from_year <= reference_year)
        and (factor.valid_to_year is None or reference_year <= factor.valid_to_year)
    ]
    if not matches:
        raise LookupError("No validated conversion factor matches the requested scope")
    exact = [factor for factor in matches if factor.geography_code == geography_code]
    preferred = exact or matches
    if len(preferred) != 1:
        raise LookupError("Multiple validated conversion factors match the requested scope")
    return preferred[0]


def convert_quantity(quantity: float, factor: ConversionFactor) -> float:
    """Convert an input quantity using a previously selected, scoped factor."""
    if not math.isfinite(quantity):
        raise ValueError("quantity must be finite")
    if factor.status != "validated":
        raise ValueError("Only validated conversion factors can be applied")
    return quantity * factor.factor
