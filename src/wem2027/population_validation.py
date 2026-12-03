"""Reconcile WPP country/area population totals with the published World aggregate."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from wem2027.population import SOURCE_DATASET, SOURCE_ID, SOURCE_URL, _open_csv, load_wpp_population


def build_population_validation(
    path: str | Path,
    *,
    year: int = 2027,
    retrieved_at: str | None = None,
) -> dict[str, Any]:
    """Build a provenance manifest and compare country/area sum with World aggregate.

    The published World row is used only as a reconciliation reference and is
    never added to the country/area observations.
    """
    source_path = Path(path)
    records = load_wpp_population(source_path, year=year)

    world_values: list[Decimal] = []
    with _open_csv(source_path) as stream:
        reader = csv.DictReader(stream)
        for row_number, row in enumerate(reader, start=2):
            try:
                row_year = int(row["Time"])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Invalid Time at CSV row {row_number}") from exc
            if row_year != year:
                continue
            if (row["LocTypeName"] or "").strip() != "World":
                continue
            if (row["Location"] or "").strip() != "World":
                continue
            try:
                value = Decimal(row["TPopulation1July"])
            except (InvalidOperation, TypeError) as exc:
                raise ValueError(
                    f"Invalid World TPopulation1July at CSV row {row_number}"
                ) from exc
            if not value.is_finite() or value <= 0:
                raise ValueError(
                    f"World population must be finite and positive at CSV row {row_number}"
                )
            world_values.append(value)

    if len(world_values) != 1:
        raise ValueError(
            f"Expected exactly one World aggregate for {year}; found {len(world_values)}"
        )

    world_total_persons = int(world_values[0] * Decimal(1000))
    country_area_total_persons = sum(record.population_persons for record in records)
    difference_persons = country_area_total_persons - world_total_persons
    difference_percent = (
        Decimal(difference_persons) / Decimal(world_total_persons) * Decimal(100)
    )

    digest = hashlib.sha256()
    with source_path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)

    return {
        "source_id": SOURCE_ID,
        "source_dataset": SOURCE_DATASET,
        "source_url": SOURCE_URL,
        "reference_year": year,
        "population_variant": "Medium",
        "source_file": source_path.name,
        "source_size_bytes": source_path.stat().st_size,
        "source_sha256": digest.hexdigest(),
        "retrieved_at": retrieved_at or datetime.now(UTC).isoformat(),
        "country_area_count": len(records),
        "country_area_total_persons": country_area_total_persons,
        "world_aggregate_persons": world_total_persons,
        "difference_persons": difference_persons,
        "difference_percent": float(difference_percent),
        "reconciliation_status": "exact" if difference_persons == 0 else "difference_reported",
        "note": (
            "The World aggregate is a reference only and is excluded from country/area "
            "records. Investigate any non-zero difference before accepting the baseline."
        ),
    }


def main() -> None:
    """Command-line entry point for WPP population reconciliation."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_file", help="Official WPP demographic-indicators CSV or CSV.GZ")
    parser.add_argument("--year", type=int, default=2027)
    parser.add_argument(
        "--output",
        default="data/derived/population_2027_validation.json",
        help="Path for the JSON validation manifest",
    )
    parser.add_argument(
        "--max-difference-percent",
        type=float,
        default=None,
        help="Optional absolute difference threshold; exceeding it exits with an error",
    )
    args = parser.parse_args()

    manifest = build_population_validation(args.input_file, year=args.year)
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(
        f"Validated {manifest['country_area_count']} country/area rows for {args.year}; "
        f"sum-to-World difference: {manifest['difference_percent']:.6f}%."
    )
    if (
        args.max_difference_percent is not None
        and abs(manifest["difference_percent"]) > args.max_difference_percent
    ):
        raise SystemExit(
            "Population reconciliation exceeds --max-difference-percent; "
            "inspect the manifest and source release."
        )


if __name__ == "__main__":
    main()
