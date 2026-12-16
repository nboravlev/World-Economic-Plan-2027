"""Classify food-energy coverage gaps without imputing FAOSTAT observations.

The module is a post-processing step for the WPP/FAOSTAT geography audit.
It enriches the 237-row coverage table, ranks geographies by WPP population,
summarizes population by evidence-backed geography category, and writes a
separate inventory of alternative official-source candidates. It never
changes FAOSTAT values or coverage statuses.
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

COVERAGE_REQUIRED_COLUMNS = {
    "region_id",
    "m49_code",
    "un_m49_official_name",
    "iso3_code",
    "population_persons",
    "population_source_dataset",
    "faostat_present",
    "faostat_value_present",
    "faostat_value_kcal_capita_day",
    "faostat_area",
    "coverage_status",
}
CLASSIFICATION_REQUIRED_COLUMNS = {
    "m49_code",
    "geography_category",
    "classification_source",
    "classification_source_url",
    "classification_reference_date",
    "classification_note",
}
INVENTORY_REQUIRED_COLUMNS = {
    "m49_code",
    "alternative_source_status",
    "alternative_source_name",
    "indicator_or_measure",
    "reference_year",
    "unit",
    "value_availability",
    "source_url",
    "retrieved_at",
    "comparability_notes",
    "search_scope",
}
COVERAGE_STATUSES = {
    "missing_faostat_row",
    "blank_faostat_value",
    "matched_value",
}
GEOGRAPHY_CATEGORIES = {
    "independent_country",
    "dependent_territory",
    "special_statistical_geography",
    "other",
}
ENRICHED_COVERAGE_COLUMNS = (
    "region_id",
    "m49_code",
    "un_m49_official_name",
    "iso3_code",
    "population_persons",
    "population_source_dataset",
    "faostat_present",
    "faostat_value_present",
    "faostat_value_kcal_capita_day",
    "faostat_area",
    "coverage_status",
    "geography_category",
    "geography_category_source",
    "geography_category_source_url",
    "geography_category_reference_date",
    "geography_category_note",
    "population_rank",
)
INVENTORY_COLUMNS = tuple(sorted(INVENTORY_REQUIRED_COLUMNS))
ALLOWED_INVENTORY_STATUSES = {
    "not_assessed",
    "candidate_found_not_comparable",
    "candidate_found_comparability_review",
    "no_suitable_source_found",
}


def _read_csv(path: Path, required: set[str], label: str) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        columns = set(reader.fieldnames or ())
        missing = required - columns
        if missing:
            raise ValueError(
                f"{label} CSV is missing required columns: "
                + ", ".join(sorted(missing))
            )
        return list(reader)


def _write_csv(
    path: Path, columns: tuple[str, ...], rows: list[dict[str, object]]
) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def classify_food_energy_coverage_gaps(
    coverage_csv: str | Path,
    classification_reference_csv: str | Path,
    alternative_source_inventory_csv: str | Path,
    *,
    output_dir: str | Path,
) -> dict[str, Any]:
    """Enrich a WPP coverage CSV and report gap populations by category."""
    coverage_path = Path(coverage_csv)
    classification_path = Path(classification_reference_csv)
    inventory_path = Path(alternative_source_inventory_csv)
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)

    coverage_rows = _read_csv(
        coverage_path, COVERAGE_REQUIRED_COLUMNS, "WPP coverage"
    )
    classification_rows = _read_csv(
        classification_path, CLASSIFICATION_REQUIRED_COLUMNS,
        "Geography classification reference",
    )
    inventory_rows = _read_csv(
        inventory_path, INVENTORY_REQUIRED_COLUMNS,
        "Alternative-source inventory",
    )

    by_code: dict[str, dict[str, str]] = {}
    for row in classification_rows:
        code = row["m49_code"].strip().zfill(3)
        if code in by_code:
            raise ValueError(f"Duplicate geography classification for M49 {code}")
        if row["geography_category"] not in GEOGRAPHY_CATEGORIES:
            raise ValueError(
                f"Invalid geography category for M49 {code}: "
                f"{row['geography_category']!r}"
            )
        for field in (
            "classification_source",
            "classification_source_url",
            "classification_reference_date",
            "classification_note",
        ):
            if not row[field].strip():
                raise ValueError(
                    f"Missing {field} in geography classification for M49 {code}"
                )
        by_code[code] = row

    inventory_by_code: dict[str, dict[str, str]] = {}
    for row in inventory_rows:
        code = row["m49_code"].strip().zfill(3)
        if code in inventory_by_code:
            raise ValueError(f"Duplicate alternative-source inventory row for M49 {code}")
        if row["alternative_source_status"] not in ALLOWED_INVENTORY_STATUSES:
            raise ValueError(
                f"Invalid alternative-source status for M49 {code}: "
                f"{row['alternative_source_status']!r}"
            )
        inventory_by_code[code] = row

    seen_codes: set[str] = set()
    normalized_rows: list[dict[str, str]] = []
    for row in coverage_rows:
        code = row["m49_code"].strip().zfill(3)
        if code in seen_codes:
            raise ValueError(f"Duplicate WPP coverage row for M49 {code}")
        seen_codes.add(code)
        if row["coverage_status"] not in COVERAGE_STATUSES:
            raise ValueError(
                f"Invalid coverage status for M49 {code}: {row['coverage_status']!r}"
            )
        try:
            population = int(row["population_persons"])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"Invalid population for M49 {code}") from exc
        if population <= 0:
            raise ValueError(f"Population must be positive for M49 {code}")
        normalized = dict(row)
        normalized["m49_code"] = code
        normalized_rows.append(normalized)

    gap_codes = {
        row["m49_code"] for row in normalized_rows
        if row["coverage_status"] in {"missing_faostat_row", "blank_faostat_value"}
    }
    missing_classifications = gap_codes - by_code.keys()
    if missing_classifications:
        raise ValueError(
            "Geography classification reference is missing gap codes: "
            + ", ".join(sorted(missing_classifications))
        )
    extra_classifications = by_code.keys() - seen_codes
    if extra_classifications:
        raise ValueError(
            "Geography classification reference contains codes absent from WPP coverage: "
            + ", ".join(sorted(extra_classifications))
        )
    missing_inventory = gap_codes - inventory_by_code.keys()
    if missing_inventory:
        raise ValueError(
            "Alternative-source inventory is missing gap codes: "
            + ", ".join(sorted(missing_inventory))
        )
    extra_inventory = inventory_by_code.keys() - gap_codes
    if extra_inventory:
        raise ValueError(
            "Alternative-source inventory contains non-gap or unknown codes: "
            + ", ".join(sorted(extra_inventory))
        )

    ranked = sorted(
        normalized_rows,
        key=lambda row: (-int(row["population_persons"]), row["m49_code"]),
    )
    rank_by_code = {
        row["m49_code"]: rank for rank, row in enumerate(ranked, start=1)
    }

    enriched_rows: list[dict[str, object]] = []
    category_population: dict[str, int] = defaultdict(int)
    category_counts: Counter[str] = Counter()
    category_status_counts: dict[str, Counter[str]] = defaultdict(Counter)
    gap_population = 0
    gap_count = 0
    for row in normalized_rows:
        code = row["m49_code"]
        classification = by_code.get(code)
        is_gap = row["coverage_status"] != "matched_value"
        category = classification["geography_category"] if is_gap else "not_applicable"
        if is_gap:
            population = int(row["population_persons"])
            gap_population += population
            gap_count += 1
            category_population[category] += population
            category_counts[category] += 1
            category_status_counts[category][row["coverage_status"]] += 1
        enriched_rows.append({
            **row,
            "geography_category": category,
            "geography_category_source": (
                classification["classification_source"] if classification else ""
            ),
            "geography_category_source_url": (
                classification["classification_source_url"] if classification else ""
            ),
            "geography_category_reference_date": (
                classification["classification_reference_date"] if classification else ""
            ),
            "geography_category_note": (
                classification["classification_note"] if classification else ""
            ),
            "population_rank": rank_by_code[code],
        })

    if len(enriched_rows) != 237:
        raise ValueError(
            f"Expected all 237 WPP country/area rows; found {len(enriched_rows)}"
        )
    if sum(category_population.values()) != gap_population:
        raise ValueError("Geography-category population totals do not reconcile")

    gap_rows = [
        row for row in normalized_rows
        if row["coverage_status"] in {"missing_faostat_row", "blank_faostat_value"}
    ]
    inventory_output = [
        inventory_by_code[row["m49_code"]] for row in sorted(
            gap_rows, key=lambda item: (-int(item["population_persons"]), item["m49_code"])
        )
    ]
    summary = {
        "schema_version": 1,
        "generated_at": datetime.now(UTC).isoformat(),
        "coverage_input": str(coverage_path),
        "coverage_row_count": len(enriched_rows),
        "coverage_status_counts": dict(sorted(Counter(
            row["coverage_status"] for row in normalized_rows
        ).items())),
        "gap_geography_count": gap_count,
        "gap_population_persons": gap_population,
        "gap_population_by_category": {
            category: {
                "geography_count": category_counts[category],
                "population_persons": category_population[category],
                "coverage_status_counts": dict(sorted(
                    category_status_counts[category].items()
                )),
            }
            for category in sorted(category_population)
        },
        "population_rank_definition": (
            "Descending WPP 2027 population among all 237 country/area rows; "
            "ties are ordered by zero-padded M49 code."
        ),
        "missing_value_policy": (
            "missing_faostat_row and blank_faostat_value remain distinct; "
            "no value is imputed, set to zero, or replaced by a mean."
        ),
        "alternative_source_policy": (
            "Inventory entries are research leads only. They are not merged into "
            "FAOSTAT observations or used in any availability calculation."
        ),
    }
    _write_csv(
        destination / "wpp_food_energy_country_area_coverage_classified.csv",
        ENRICHED_COVERAGE_COLUMNS,
        enriched_rows,
    )
    _write_csv(
        destination / "food_energy_alternative_source_inventory.csv",
        INVENTORY_COLUMNS,
        inventory_output,
    )
    (destination / "food_energy_coverage_gap_classification.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wpp_coverage_csv")
    parser.add_argument("geography_classification_reference_csv")
    parser.add_argument("alternative_source_inventory_csv")
    parser.add_argument(
        "--output-dir",
        default="data/derived/food_energy_coverage_gap_classification",
    )
    args = parser.parse_args()
    summary = classify_food_energy_coverage_gaps(
        args.wpp_coverage_csv,
        args.geography_classification_reference_csv,
        args.alternative_source_inventory_csv,
        output_dir=args.output_dir,
    )
    print(
        f"Classified {summary['gap_geography_count']} coverage gaps affecting "
        f"{summary['gap_population_persons']:,} people."
    )
    for category, values in summary["gap_population_by_category"].items():
        print(
            f"{category}: {values['geography_count']} geographies, "
            f"{values['population_persons']:,} people"
        )
    print(
        "Classified coverage: "
        f"{Path(args.output_dir) / 'wpp_food_energy_country_area_coverage_classified.csv'}"
    )
    print(
        "Alternative-source inventory: "
        f"{Path(args.output_dir) / 'food_energy_alternative_source_inventory.csv'}"
    )


if __name__ == "__main__":
    main()
