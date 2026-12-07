"""Profile normalized FAOSTAT Food Balances data without loading it into memory.

The profiler is descriptive: it does not classify geography as country/aggregate,
convert units, infer nutritional intake, or alter source observations.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sqlite3
import tempfile
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import TextIO

REQUIRED_COLUMNS = {
    "observation_id",
    "region_id",
    "area_code_m49",
    "area",
    "item_code",
    "item",
    "element_code",
    "element",
    "reference_year",
    "value",
    "unit",
    "flag",
    "flag_description",
}
SUMMARY_FILES = {
    "areas": "food_balance_areas.csv",
    "items": "food_balance_items.csv",
    "elements": "food_balance_elements.csv",
    "units": "food_balance_units.csv",
    "flags": "food_balance_flags.csv",
    "years": "food_balance_year_coverage.csv",
    "area_years": "food_balance_area_year_coverage.csv",
}


def _write_counter(
    output_dir: Path,
    filename: str,
    headers: tuple[str, ...],
    rows: list[tuple[object, ...]],
) -> None:
    with (output_dir / filename).open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(headers)
        writer.writerows(rows)


def profile_food_balances(
    input_path: str | Path,
    *,
    output_dir: str | Path,
    manifest_path: str | Path | None = None,
) -> dict[str, object]:
    """Stream a normalized FAOSTAT CSV and write JSON/CSV profile outputs."""
    source = Path(input_path)
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)

    area_rows: Counter[tuple[str, str, str]] = Counter()
    item_rows: Counter[tuple[str, str]] = Counter()
    element_rows: Counter[tuple[str, str]] = Counter()
    unit_rows: Counter[str] = Counter()
    flag_rows: Counter[tuple[str, str]] = Counter()
    year_rows: Counter[int] = Counter()
    area_year_rows: Counter[tuple[str, str, int]] = Counter()
    area_names: dict[str, set[str]] = {}
    item_names: dict[str, set[str]] = {}
    element_names: dict[str, set[str]] = {}
    unit_values_by_element: dict[tuple[str, str], set[str]] = {}
    empty_unit_rows = 0
    invalid_values = 0
    records = 0
    min_year: int | None = None
    max_year: int | None = None

    with tempfile.TemporaryDirectory(prefix="wem-faostat-profile-") as temp_dir:
        database = Path(temp_dir) / "identifiers.sqlite3"
        connection = sqlite3.connect(database)
        try:
            connection.execute(
                "CREATE TABLE identifiers (observation_id TEXT PRIMARY KEY, unit TEXT NOT NULL)"
            )
            connection.execute(
                "CREATE TABLE id_collisions (observation_id TEXT PRIMARY KEY, "
                "first_unit TEXT NOT NULL, other_unit TEXT NOT NULL, occurrences INTEGER NOT NULL)"
            )

            with source.open("r", encoding="utf-8-sig", newline="") as stream:
                reader = csv.DictReader(stream)
                available = set(reader.fieldnames or ())
                missing = REQUIRED_COLUMNS - available
                if missing:
                    raise ValueError(
                        "Normalized food-balance file is missing columns: "
                        + ", ".join(sorted(missing))
                    )

                for row_number, row in enumerate(reader, start=2):
                    observation_id = (row.get("observation_id") or "").strip()
                    region_id = (row.get("region_id") or "").strip()
                    area_code = (row.get("area_code_m49") or "").strip()
                    area = (row.get("area") or "").strip()
                    item_code = (row.get("item_code") or "").strip()
                    item = (row.get("item") or "").strip()
                    element_code = (row.get("element_code") or "").strip()
                    element = (row.get("element") or "").strip()
                    unit = (row.get("unit") or "").strip()
                    flag = (row.get("flag") or "").strip()
                    flag_description = (row.get("flag_description") or "").strip()

                    required_values = (
                        observation_id, region_id, area_code, area, item_code,
                        item, element_code, element,
                    )
                    if not all(required_values):
                        raise ValueError(
                            f"Missing identifier/metadata in normalized CSV row {row_number}"
                        )
                    try:
                        year = int(row["reference_year"])
                        value = float(row["value"])
                    except (TypeError, ValueError) as exc:
                        raise ValueError(
                            f"Invalid year/value in normalized CSV row {row_number}"
                        ) from exc
                    if not 1900 <= year <= 2200 or not math.isfinite(value):
                        invalid_values += 1
                        raise ValueError(
                            f"Out-of-range year or non-finite value in row {row_number}"
                        )

                    try:
                        connection.execute(
                            "INSERT INTO identifiers VALUES (?, ?)",
                            (observation_id, unit),
                        )
                    except sqlite3.IntegrityError:
                        previous = connection.execute(
                            "SELECT unit FROM identifiers WHERE observation_id = ?",
                            (observation_id,),
                        ).fetchone()
                        first_unit = previous[0] if previous else ""
                        collision = connection.execute(
                            "SELECT occurrences FROM id_collisions WHERE observation_id = ?",
                            (observation_id,),
                        ).fetchone()
                        if collision:
                            connection.execute(
                                "UPDATE id_collisions SET occurrences = occurrences + 1 "
                                "WHERE observation_id = ?",
                                (observation_id,),
                            )
                        else:
                            connection.execute(
                                "INSERT INTO id_collisions VALUES (?, ?, ?, 2)",
                                (observation_id, first_unit, unit),
                            )

                    records += 1
                    min_year = year if min_year is None else min(min_year, year)
                    max_year = year if max_year is None else max(max_year, year)
                    area_key = (region_id, area_code, area)
                    item_key = (item_code, item)
                    element_key = (element_code, element)
                    area_rows[area_key] += 1
                    item_rows[item_key] += 1
                    element_rows[element_key] += 1
                    unit_rows[unit or "(blank)"] += 1
                    flag_rows[(flag or "(blank)", flag_description)] += 1
                    year_rows[year] += 1
                    area_year_rows[(region_id, area, year)] += 1
                    area_names.setdefault(region_id, set()).add(area)
                    item_names.setdefault(item_code, set()).add(item)
                    element_names.setdefault(element_code, set()).add(element)
                    unit_values_by_element.setdefault(element_key, set()).add(unit or "(blank)")
                    if not unit:
                        empty_unit_rows += 1

            connection.commit()
            collision_count = connection.execute(
                "SELECT COUNT(*) FROM id_collisions"
            ).fetchone()[0]
            collision_examples = [
                {
                    "observation_id": row[0],
                    "first_unit": row[1],
                    "other_unit": row[2],
                    "occurrences": row[3],
                }
                for row in connection.execute(
                    "SELECT observation_id, first_unit, other_unit, occurrences "
                    "FROM id_collisions ORDER BY observation_id LIMIT 20"
                )
            ]
        finally:
            connection.close()

    if records == 0:
        raise ValueError("Normalized food-balance file contains no records")

    _write_counter(
        destination, SUMMARY_FILES["areas"],
        ("region_id", "area_code_m49", "area", "record_count"),
        [(*key, count) for key, count in sorted(area_rows.items())],
    )
    _write_counter(
        destination, SUMMARY_FILES["items"],
        ("item_code", "item", "record_count", "distinct_names_for_code"),
        [
            (*key, count, len(item_names[key[0]]))
            for key, count in sorted(item_rows.items())
        ],
    )
    _write_counter(
        destination, SUMMARY_FILES["elements"],
        ("element_code", "element", "record_count", "distinct_units_for_element"),
        [
            (*key, count, len(unit_values_by_element[key]))
            for key, count in sorted(element_rows.items())
        ],
    )
    _write_counter(
        destination, SUMMARY_FILES["units"], ("unit", "record_count"),
        [(key, count) for key, count in sorted(unit_rows.items())],
    )
    _write_counter(
        destination, SUMMARY_FILES["flags"],
        ("flag", "flag_description", "record_count"),
        [(*key, count) for key, count in sorted(flag_rows.items())],
    )
    _write_counter(
        destination, SUMMARY_FILES["years"], ("reference_year", "record_count"),
        [(year, count) for year, count in sorted(year_rows.items())],
    )
    _write_counter(
        destination, SUMMARY_FILES["area_years"],
        ("region_id", "area", "reference_year", "record_count"),
        [(*key, count) for key, count in sorted(area_year_rows.items())],
    )

    unit_multiplicity = {
        f"{code} | {name}": sorted(units)
        for (code, name), units in sorted(unit_values_by_element.items())
        if len(units) > 1
    }
    manifest: dict[str, object] | None = None
    if manifest_path is not None:
        manifest_file = Path(manifest_path)
        if manifest_file.exists():
            manifest = json.loads(manifest_file.read_text(encoding="utf-8"))

    report: dict[str, object] = {
        "profile_schema_version": 1,
        "profiled_at": datetime.now(UTC).isoformat(),
        "input_file": str(source),
        "input_manifest": str(manifest_path) if manifest_path else None,
        "import_manifest": manifest,
        "record_count": records,
        "reference_period": {"start_year": min_year, "end_year": max_year},
        "coverage": {
            "distinct_geographies": len(area_rows),
            "distinct_region_ids": len(area_names),
            "distinct_items": len(item_rows),
            "distinct_item_codes": len(item_names),
            "distinct_elements": len(element_rows),
            "distinct_element_codes": len(element_names),
            "distinct_source_units": len(unit_rows),
            "distinct_years": len(year_rows),
        },
        "missingness": {
            "blank_unit_records": empty_unit_rows,
            "blank_unit_share": empty_unit_rows / records,
        },
        "identifier_integrity": {
            "distinct_observation_id_collisions": collision_count,
            "collision_examples": collision_examples,
            "note": (
                "The importer deduplicates by region, item, element, year and unit, "
                "while observation_id omits unit. Multiple units for one base key "
                "therefore collide at the observation_id level."
            ),
        },
        "unit_consistency": {
            "elements_with_multiple_units": len(unit_multiplicity),
            "multiple_unit_elements": unit_multiplicity,
            "policy": (
                "Units are reported verbatim. Values with different units must not "
                "be summed or compared without an explicit conversion."
            ),
        },
        "geography_policy": (
            "All source geographies are listed by M49 code and source name. "
            "This profile does not infer country-versus-aggregate status; use an "
            "authoritative geography crosswalk before country-only aggregation."
        ),
        "interpretation_limits": [
            "Food balance accounts describe supply and utilization, not household intake.",
            "Food availability is not a measure of nutritional adequacy.",
            "Do not add aggregate geography rows to their member-country totals.",
            "Do not sum primary and derived commodity rows without a documented rule.",
            "Source units and flags are retained as reported by the normalized import.",
        ],
        "outputs": SUMMARY_FILES,
    }
    report_path = destination / "food_balance_profile.json"
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_file", help="Normalized FAOSTAT food-balance CSV")
    parser.add_argument(
        "--output-dir", default="data/derived/food_balance_profile",
        help="Directory for JSON and CSV profile outputs",
    )
    parser.add_argument(
        "--manifest", default=None,
        help="Optional import manifest JSON to embed in the profile report",
    )
    args = parser.parse_args()
    report = profile_food_balances(
        args.input_file, output_dir=args.output_dir, manifest_path=args.manifest
    )
    coverage = report["coverage"]
    print(
        f"Profiled {report['record_count']} records; "
        f"{coverage['distinct_region_ids']} geographies, "
        f"{coverage['distinct_item_codes']} item codes, "
        f"{coverage['distinct_element_codes']} element codes."
    )
    print(f"Report: {Path(args.output_dir) / 'food_balance_profile.json'}")


if __name__ == "__main__":
    main()
