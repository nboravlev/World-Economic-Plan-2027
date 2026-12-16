"""Audit FAOSTAT food-energy geography against the project's WPP2024 baseline.

This is a geography and coverage audit only. It does not calculate a food
requirement, infer missing availability, or treat published FAOSTAT aggregates
as additive country observations.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from wem2027.population import (
    SOURCE_DATASET,
    SOURCE_ID,
    UPDATE_SOURCE_DATASET,
)
from wem2027.population_data import load_population_dataset

ITEM_CODE = "2901"
ELEMENT_CODE = "664"
ELEMENT_LABEL = "Food supply (kcal/capita/day)"
ELEMENT_UNIT = "kcal/cap/d"
FOOD_REFERENCE_YEAR = 2024
POPULATION_YEAR = 2027

# WPP2024 contains a separate statistical geography for code 158. The
# current UNSD M49 list does not show it as a separate country/area; UNSD says
# it is considered part of China (156), while code 158 may be used for
# statistical purposes. Keep this as a source-labelled WPP supplement rather
# than inserting it into the canonical M49 crosswalk.
WPP_STATISTICAL_GEOGRAPHY_OVERRIDES = {
    "158": {
        "m49_code": "158",
        "official_name": "China, Taiwan Province of China",
        "classification": "country_or_area",
        "iso_alpha2": "TW",
        "iso_alpha3": "TWN",
        "global_code": "001",
        "global_name": "World",
        "region_code": "142",
        "region_name": "Asia",
        "subregion_code": "030",
        "subregion_name": "Eastern Asia",
        "intermediate_region_code": "",
        "intermediate_region_name": "",
    },
    "412": {
        "m49_code": "412",
        "official_name": "Kosovo (under UNSC res. 1244)",
        "classification": "country_or_area",
        "iso_alpha2": "XK",
        "iso_alpha3": "XKX",
        "global_code": "001",
        "global_name": "World",
        "region_code": "150",
        "region_name": "Europe",
        "subregion_code": "039",
        "subregion_name": "Southern Europe",
        "intermediate_region_code": "",
        "intermediate_region_name": "",
    },
}
WPP_STATISTICAL_GEOGRAPHY_SOURCE = (
    "UN WPP 2024 Data Portal location metadata; source-specific statistical "
    "geography supplements, not rows in the current UNSD M49 list."
)
WPP_STATISTICAL_GEOGRAPHY_SOURCE_URL = (
    "https://population.un.org/dataportal/data/indicators/19/locations/158/"
    "start/1980/end/2026/metadata/metadatalocations"
)
WPP_STATISTICAL_GEOGRAPHY_SOURCE_URLS = {
    "158": WPP_STATISTICAL_GEOGRAPHY_SOURCE_URL,
    "412": (
        "https://population.un.org/dataportal/data/indicators/1/locations/412/"
        "start/2026/end/2030/metadata/metadatalocations"
    ),
}
WPP_STATISTICAL_GEOGRAPHY_NOTE = (
    "WPP2024 location codes are retained as source-specific statistical "
    "geographies and are not represented as rows in the canonical UNSD M49 "
    "crosswalk. Code 158 is described by UNSD as part of China (156) for "
    "M49 purposes, with separate use permitted for statistical purposes. "
    "Code 412 identifies Kosovo (under UNSC res. 1244) in WPP location "
    "metadata (ISO alpha-2 XK, alpha-3 XKX); it is not a current UNSD M49 "
    "country/area row."
)

CROSSWALK_COLUMNS = {
    "m49_code",
    "official_name",
    "classification",
}
FOOD_COLUMNS = {
    "area_code_m49",
    "area",
    "item_code",
    "item",
    "element_code",
    "element",
    "reference_year",
    "unit",
    "value",
    "flag",
    "flag_description",
    "note",
}
AGGREGATE_CLASSIFICATIONS = {
    "global_aggregate",
    "region_aggregate",
    "subregion_aggregate",
    "intermediate_region_aggregate",
}
FOOD_GEOGRAPHY_COLUMNS = (
    "area_code_m49",
    "faostat_area",
    "official_name",
    "classification",
    "population_match",
    "name_match",
    "reference_year",
    "value_kcal_capita_day",
    "unit",
    "flag",
    "flag_description",
    "note",
)
WPP_COVERAGE_COLUMNS = (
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
)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _read_csv(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames:
            raise ValueError(f"CSV has no header: {path}")
        return list(reader.fieldnames), list(reader)


def _write_csv(
    path: Path,
    columns: tuple[str, ...],
    rows: list[dict[str, object]],
) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def _normalize_m49(raw_code: str, *, source: str, row_number: int) -> str:
    code = raw_code.strip().removeprefix("'").strip()
    if not code.isdigit() or len(code) > 3:
        raise ValueError(
            f"Invalid M49 code in {source} row {row_number}: {raw_code!r}"
        )
    return f"{int(code):03d}"


def _normalized_name(value: str) -> str:
    return " ".join(value.casefold().split())


def _load_crosswalk(path: Path) -> dict[str, dict[str, str]]:
    columns, rows = _read_csv(path)
    missing = CROSSWALK_COLUMNS - set(columns)
    if missing:
        raise ValueError(
            "UN M49 crosswalk is missing columns: " + ", ".join(sorted(missing))
        )

    crosswalk: dict[str, dict[str, str]] = {}
    for row_number, row in enumerate(rows, start=2):
        code = _normalize_m49(
            row["m49_code"], source="UN M49 crosswalk", row_number=row_number
        )
        if code in crosswalk:
            raise ValueError(f"Duplicate M49 code in UN M49 crosswalk: {code}")
        if not row["official_name"].strip() or not row["classification"].strip():
            raise ValueError(f"Missing M49 metadata at crosswalk row {row_number}")
        crosswalk[code] = row
    if not crosswalk:
        raise ValueError("UN M49 crosswalk contains no rows")
    return crosswalk


def _apply_wpp_statistical_geography_supplement(
    crosswalk: dict[str, dict[str, str]],
) -> tuple[dict[str, dict[str, str]], list[str]]:
    """Add explicitly sourced WPP statistical geographies missing from M49."""
    applied: list[str] = []
    for code, metadata in WPP_STATISTICAL_GEOGRAPHY_OVERRIDES.items():
        if code not in crosswalk:
            crosswalk[code] = dict(metadata)
            applied.append(code)
    return crosswalk, applied


def _load_food_energy_rows(path: Path) -> dict[str, dict[str, str]]:
    columns, rows = _read_csv(path)
    missing = FOOD_COLUMNS - set(columns)
    if missing:
        raise ValueError(
            "FAOSTAT target-year rows are missing columns: "
            + ", ".join(sorted(missing))
        )

    selected: dict[str, dict[str, str]] = {}
    for row_number, row in enumerate(rows, start=2):
        if row["item_code"].strip() != ITEM_CODE:
            continue
        if row["element_code"].strip() != ELEMENT_CODE:
            continue
        try:
            year = int(row["reference_year"])
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"Invalid reference_year in FAOSTAT row {row_number}"
            ) from exc
        if year != FOOD_REFERENCE_YEAR:
            continue

        code = _normalize_m49(
            row["area_code_m49"], source="FAOSTAT target-year rows",
            row_number=row_number,
        )
        if code in selected:
            raise ValueError(f"Duplicate FAOSTAT item/element/year geography: {code}")
        if row["element"].strip() != ELEMENT_LABEL:
            raise ValueError(
                f"Unexpected Element 664 label for M49 {code}: {row['element']!r}"
            )
        if row["unit"].strip() != ELEMENT_UNIT:
            raise ValueError(
                f"Unexpected Element 664 unit for M49 {code}: {row['unit']!r}"
            )
        value = row["value"].strip()
        if value:
            try:
                numeric_value = Decimal(value)
            except InvalidOperation as exc:
                raise ValueError(
                    f"Non-numeric food-energy value for M49 {code}: {value!r}"
                ) from exc
            if not numeric_value.is_finite() or numeric_value < 0:
                raise ValueError(
                    f"Invalid food-energy value for M49 {code}: {value!r}"
                )
        selected[code] = row

    if not selected:
        raise ValueError(
            "No FAOSTAT rows found for item 2901, element 664 and year 2024"
        )
    return selected


def _load_population(path: Path) -> dict[str, Any]:
    dataset = load_population_dataset(path, year=POPULATION_YEAR)
    observations = {item.region_id: item for item in dataset.observations}
    if len(observations) != 237:
        raise ValueError(
            "Expected 237 WPP2024 country/area observations after the Togo "
            f"interim update; found {len(observations)}"
        )

    source_counts: Counter[str] = Counter()
    for region_id, observation in observations.items():
        if observation.source_id != SOURCE_ID:
            raise ValueError(
                f"Unexpected population source for {region_id}: {observation.source_id}"
            )
        source_counts[observation.source_dataset] += 1
        if observation.source_dataset not in {SOURCE_DATASET, UPDATE_SOURCE_DATASET}:
            raise ValueError(
                f"Unexpected WPP dataset attribution for {region_id}: "
                f"{observation.source_dataset}"
            )

    togo = observations.get("UN_M49:768")
    if togo is None or togo.source_dataset != UPDATE_SOURCE_DATASET:
        raise ValueError(
            "WPP population input must include the official 2026-01-19 Togo "
            "interim update on UN_M49:768"
        )
    if source_counts[UPDATE_SOURCE_DATASET] != 1:
        raise ValueError(
            "Expected exactly one interim-update population record (Togo); "
            f"found {source_counts[UPDATE_SOURCE_DATASET]}"
        )
    return observations


def _load_population_validation(path: Path | None) -> dict[str, Any] | None:
    if path is None or not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    required = {
        "country_area_count",
        "country_area_total_persons",
        "world_aggregate_persons",
        "difference_persons",
        "source_dataset",
        "interim_update_dataset",
    }
    missing = required - set(data)
    if missing:
        raise ValueError(
            "Population validation manifest is missing fields: "
            + ", ".join(sorted(missing))
        )
    if data["source_dataset"] != SOURCE_DATASET:
        raise ValueError("Population validation manifest has unexpected WPP dataset")
    if data["interim_update_dataset"] != UPDATE_SOURCE_DATASET:
        raise ValueError("Population validation manifest has unexpected interim update")
    return data


def audit_food_energy_wpp_geography(
    food_rows_path: str | Path,
    population_path: str | Path,
    m49_crosswalk_path: str | Path,
    *,
    output_dir: str | Path,
    population_validation_path: str | Path | None = None,
) -> dict[str, Any]:
    """Compare FAOSTAT Element 664 geographies with the WPP2024 country/area set."""
    food_path = Path(food_rows_path)
    population_file = Path(population_path)
    crosswalk_file = Path(m49_crosswalk_path)
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)

    official_crosswalk = _load_crosswalk(crosswalk_file)
    official_crosswalk_codes = set(official_crosswalk)
    crosswalk, applied_geography_supplements = (
        _apply_wpp_statistical_geography_supplement(dict(official_crosswalk))
    )
    food_by_code = _load_food_energy_rows(food_path)
    population_by_region = _load_population(population_file)
    validation_path = (
        Path(population_validation_path) if population_validation_path else None
    )
    population_validation = _load_population_validation(validation_path)

    population_by_code: dict[str, Any] = {}
    for region_id, observation in population_by_region.items():
        code = region_id.removeprefix("UN_M49:")
        if code not in crosswalk:
            raise ValueError(
                f"WPP country/area {region_id} is absent from the UN M49 crosswalk"
            )
        if crosswalk[code]["classification"] != "country_or_area":
            raise ValueError(
                f"WPP country/area {region_id} is classified as "
                f"{crosswalk[code]['classification']} in the UN M49 crosswalk"
            )
        population_by_code[code] = observation

    food_geography_rows: list[dict[str, object]] = []
    wpp_coverage_rows: list[dict[str, object]] = []
    classification_counts: Counter[str] = Counter()
    population_status_counts: Counter[str] = Counter()
    country_area_food_codes: set[str] = set()
    matched_population = 0
    matched_population_persons = 0
    weighted_value_numerator = Decimal(0)
    world_aggregate: dict[str, str] | None = None

    for code, food_row in sorted(food_by_code.items()):
        geography = crosswalk.get(code)
        if geography is None:
            classification = "unmatched_m49"
            official_name = ""
        else:
            classification = geography["classification"]
            official_name = geography["official_name"]
        population = population_by_code.get(code)
        if classification == "country_or_area":
            country_area_food_codes.add(code)
            population_match = "matched" if population is not None else "not_in_wpp2024"
        elif classification in AGGREGATE_CLASSIFICATIONS:
            population_match = "not_applicable_aggregate"
        else:
            population_match = "unclassified"

        value = food_row["value"].strip()
        food_geography_rows.append({
            "area_code_m49": code,
            "faostat_area": food_row["area"],
            "official_name": official_name,
            "classification": classification,
            "population_match": population_match,
            "name_match": (
                str(_normalized_name(food_row["area"]) == _normalized_name(official_name)).lower()
                if official_name else ""
            ),
            "reference_year": FOOD_REFERENCE_YEAR,
            "value_kcal_capita_day": value,
            "unit": food_row["unit"],
            "flag": food_row["flag"],
            "flag_description": food_row["flag_description"],
            "note": food_row["note"],
        })
        classification_counts[classification] += 1

        if classification == "global_aggregate" and code == "001":
            world_aggregate = food_row

    total_population = sum(
        int(observation.value) for observation in population_by_region.values()
    )
    for code, observation in sorted(population_by_code.items()):
        food_row = food_by_code.get(code)
        faostat_present = food_row is not None
        value_present = bool(food_row and food_row["value"].strip())
        if not faostat_present:
            status = "missing_faostat_row"
        elif not value_present:
            status = "blank_faostat_value"
        else:
            status = "matched_value"
            population = int(observation.value)
            matched_population += 1
            matched_population_persons += population
            weighted_value_numerator += (
                Decimal(food_row["value"].strip()) * Decimal(population)
            )

        population_status_counts[status] += 1
        wpp_coverage_rows.append({
            "region_id": observation.region_id,
            "m49_code": code,
            "un_m49_official_name": crosswalk[code]["official_name"],
            "iso3_code": crosswalk[code].get("iso_alpha3", ""),
            "population_persons": int(observation.value),
            "population_source_dataset": observation.source_dataset,
            "faostat_present": str(faostat_present).lower(),
            "faostat_value_present": str(value_present).lower(),
            "faostat_value_kcal_capita_day": (
                food_row["value"].strip() if value_present and food_row else ""
            ),
            "faostat_area": food_row["area"] if food_row else "",
            "coverage_status": status,
        })

    weighted_availability = (
        weighted_value_numerator / Decimal(matched_population_persons)
        if matched_population_persons
        else None
    )
    coverage_share = Decimal(matched_population_persons) / Decimal(total_population)
    population_validation_summary = None
    if population_validation is not None:
        if population_validation["country_area_count"] != len(population_by_region):
            raise ValueError(
                "Population validation manifest country/area count does not match "
                "the population observations"
            )
        if population_validation["country_area_total_persons"] != total_population:
            raise ValueError(
                "Population validation manifest total does not match "
                "the population observations"
            )
        population_validation_summary = {
            "country_area_count": population_validation["country_area_count"],
            "country_area_total_persons": population_validation["country_area_total_persons"],
            "published_world_aggregate_persons": population_validation["world_aggregate_persons"],
            "country_area_sum_minus_world_aggregate_persons": (
                population_validation["difference_persons"]
            ),
            "reconciliation_status": population_validation.get("reconciliation_status"),
            "note": population_validation.get("note", ""),
        }

    report: dict[str, Any] = {
        "audit_schema_version": 1,
        "audited_at": datetime.now(UTC).isoformat(),
        "food_source": {
            "item_code": ITEM_CODE,
            "element_code": ELEMENT_CODE,
            "element_label": ELEMENT_LABEL,
            "reference_year": FOOD_REFERENCE_YEAR,
            "unit": ELEMENT_UNIT,
            "input_file": str(food_path),
            "input_sha256": _sha256(food_path),
            "faostat_geography_count": len(food_by_code),
        },
        "population_source": {
            "source_id": SOURCE_ID,
            "source_dataset": SOURCE_DATASET,
            "interim_update_dataset": UPDATE_SOURCE_DATASET,
            "reference_year": POPULATION_YEAR,
            "input_file": str(population_file),
            "input_sha256": _sha256(population_file),
            "country_area_count": len(population_by_region),
            "country_area_population_persons": total_population,
            "source_dataset_counts": dict(sorted(Counter(
                item.source_dataset for item in population_by_region.values()
            ).items())),
            "published_world_aggregate": (
                population_validation_summary
            ),
        },
        "geography": {
            "crosswalk_file": str(crosswalk_file),
            "crosswalk_sha256": _sha256(crosswalk_file),
            "crosswalk_record_count": len(official_crosswalk),
            "effective_crosswalk_record_count": len(crosswalk),
            "wpp_statistical_geography_supplements_applied": (
                applied_geography_supplements
            ),
            "wpp_statistical_geography_supplement_source": (
                WPP_STATISTICAL_GEOGRAPHY_SOURCE
            ),
            "wpp_statistical_geography_supplement_source_url": (
                WPP_STATISTICAL_GEOGRAPHY_SOURCE_URL
            ),
            "wpp_statistical_geography_supplement_note": WPP_STATISTICAL_GEOGRAPHY_NOTE,
            "wpp_statistical_geography_supplement_source_urls": WPP_STATISTICAL_GEOGRAPHY_SOURCE_URLS,
            "faostat_classification_counts": dict(sorted(classification_counts.items())),
            "faostat_country_area_count": len(country_area_food_codes),
            "faostat_country_areas_not_in_wpp2024": sorted(
                country_area_food_codes - set(population_by_code)
            ),
            "faostat_codes_unmatched_to_m49": sorted(
                code for code in food_by_code if code not in official_crosswalk_codes
            ),
            "faostat_codes_matched_by_wpp_statistical_supplement": sorted(
                code for code in food_by_code if code in applied_geography_supplements
            ),
            "faostat_world_aggregate_value_kcal_capita_day": (
                world_aggregate["value"].strip() if world_aggregate else None
            ),
            "faostat_world_aggregate_flag": (
                world_aggregate["flag"].strip() if world_aggregate else None
            ),
            "world_aggregate_policy": (
                "FAOSTAT M49 001 World is retained as a published reference and "
                "excluded from country/area population-weighted calculations."
            ),
        },
        "population_coverage": {
            "wpp_country_area_count": len(population_by_region),
            "wpp_population_persons": total_population,
            "matched_country_area_count_with_value": matched_population,
            "population_persons_with_value": matched_population_persons,
            "population_coverage_share": float(coverage_share),
            "population_coverage_percent": float(coverage_share * Decimal(100)),
            "coverage_status_counts": dict(sorted(population_status_counts.items())),
            "population_weighted_food_supply_kcal_capita_day": (
                str(weighted_availability) if weighted_availability is not None else None
            ),
            "weighted_average_denominator": (
                "Population of WPP2024 country/area records with a nonblank "
                "FAOSTAT Element 664 value for 2024 only."
            ),
        },
        "caveats": [
            (
                "The 2024 FAOSTAT availability observation is compared with 2027 WPP "
                "population only for coverage weighting; this is not a 2027 food-supply forecast."
            ),
            (
                "The population-weighted value is a coverage diagnostic, not a normative "
                "requirement comparison or a complete nutrition assessment."
            ),
            (
                "Missing FAOSTAT rows and blank values remain distinct and are never "
                "converted to zero."
            ),
            (
                "FAOSTAT regional and World aggregates are classified and retained "
                "separately; they are not added to country/area records."
            ),
            (
                "M49 country/area records absent from WPP2024 are not silently treated "
                "as aggregates or matched by name."
            ),
            (
                "WPP statistical geography codes 158 and 412 are supplemented from "
                "WPP2024 location metadata when absent from the canonical UNSD M49 "
                "crosswalk. Code 158 is considered part of China (156) for M49 "
                "purposes, with separate statistical use permitted. Code 412 identifies "
                "Kosovo (under UNSC res. 1244) in WPP metadata and is not a current "
                "UNSD M49 country/area row. Neither supplement is represented as an "
                "official row in the canonical M49 crosswalk."
            ),
        ],
        "outputs": {
            "faostat_geographies": "faostat_food_energy_geographies.csv",
            "wpp_country_area_coverage": "wpp_food_energy_country_area_coverage.csv",
        },
    }

    _write_csv(
        destination / "faostat_food_energy_geographies.csv",
        FOOD_GEOGRAPHY_COLUMNS,
        food_geography_rows,
    )
    _write_csv(
        destination / "wpp_food_energy_country_area_coverage.csv",
        WPP_COVERAGE_COLUMNS,
        wpp_coverage_rows,
    )
    (destination / "food_energy_wpp_geography_audit.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("food_energy_target_year_rows_csv")
    parser.add_argument("population_observations_csv")
    parser.add_argument("un_m49_crosswalk_csv")
    parser.add_argument(
        "--population-validation",
        default="data/derived/population_2027_validation.json",
        help="Optional WPP reconciliation manifest; used to report the published World residual",
    )
    parser.add_argument(
        "--output-dir",
        default="data/derived/food_energy_wpp_geography_audit",
    )
    args = parser.parse_args()
    validation_path = Path(args.population_validation)
    report = audit_food_energy_wpp_geography(
        args.food_energy_target_year_rows_csv,
        args.population_observations_csv,
        args.un_m49_crosswalk_csv,
        output_dir=args.output_dir,
        population_validation_path=(
            validation_path if validation_path.exists() else None
        ),
    )
    coverage = report["population_coverage"]
    geography = report["geography"]
    print(
        f"Audited {geography['faostat_classification_counts']} FAOSTAT geographies "
        f"against {coverage['wpp_country_area_count']} WPP2024 country/area records."
    )
    print(
        f"Population with nonblank food-energy data: "
        f"{coverage['matched_country_area_count_with_value']}/"
        f"{coverage['wpp_country_area_count']} country/area records "
        f"({coverage['population_coverage_percent']:.2f}% of WPP population)."
    )
    print(
        "Population-weighted FAOSTAT Element 664: "
        f"{coverage['population_weighted_food_supply_kcal_capita_day']} kcal/capita/day."
    )
    print(
        "Report: "
        f"{Path(args.output_dir) / 'food_energy_wpp_geography_audit.json'}"
    )


if __name__ == "__main__":
    main()
