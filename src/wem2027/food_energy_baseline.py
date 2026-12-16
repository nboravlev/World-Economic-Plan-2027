"""Build an empirical FAOSTAT food-energy baseline against WPP2024 population.

The module is deliberately limited to country/area observations. It preserves
coverage gaps, excludes published geographic aggregates, and compares 2024
food-supply availability with 2027 population only under an explicit scenario
requirement supplied by the caller.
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

from wem2027.food_energy_wpp_geography_audit import WPP_STATISTICAL_GEOGRAPHY_OVERRIDES

ITEM_CODE = "2901"
ITEM_LABEL = "Grand Total"
ELEMENT_CODE = "664"
ELEMENT_LABEL = "Food supply (kcal/capita/day)"
FOOD_REFERENCE_YEAR = 2024
POPULATION_YEAR = 2027
FOOD_UNIT = "kcal/cap/d"
POPULATION_SOURCE_ID = "UN_WPP_2024"
POPULATION_SOURCE_DATASET = "WPP2024_Demographic_Indicators_Medium"
POPULATION_UPDATE_DATASET = "WPP2024_Demographic_Indicators_Medium_Update_2026-01-19"
FOOD_SOURCE_ID = "FAOSTAT_FOOD_BALANCES"
FOOD_SOURCE_DATASET = "Food Balances (2010-), November 2026 release"
FOOD_SOURCE_URL = "https://www.fao.org/faostat/en/#data/FBS"

COVERAGE_REQUIRED_COLUMNS = {
    "region_id", "m49_code", "un_m49_official_name", "iso3_code",
    "population_persons", "population_source_dataset", "coverage_status",
}
GEOGRAPHY_REQUIRED_COLUMNS = {
    "m49_code", "classification", "region_code", "region_name",
    "subregion_code", "subregion_name",
}
FOOD_REQUIRED_COLUMNS = {
    "area_code_m49", "faostat_area", "classification", "population_match",
    "reference_year",
    "value_kcal_capita_day", "unit", "flag", "flag_description", "note",
}
COVERAGE_STATUSES = {
    "matched_value", "blank_faostat_value", "missing_faostat_row",
}
OUTPUT_COLUMNS = (
    "region_id",
    "m49_code",
    "geography_name",
    "iso3_code",
    "geography_category",
    "coverage_status",
    "population_persons",
    "population_source_dataset",
    "faostat_area",
    "item_code",
    "item",
    "element_code",
    "element",
    "food_reference_year",
    "food_value_kcal_capita_day",
    "food_unit",
    "food_flag",
    "food_flag_description",
    "food_note",
    "region_code",
    "region_name",
    "subregion_code",
    "subregion_name",
    "scenario_name",
    "scenario_requirement_kcal_person_day",
    "scenario_requirement_kcal_day",
    "availability_minus_requirement_kcal_person_day",
    "availability_to_requirement_ratio",
    "covered_population_availability_kcal_day",
    "covered_population_requirement_kcal_day",
    "covered_population_gap_kcal_day",
)
REGIONAL_OUTPUT_COLUMNS = (
    "aggregation_level",
    "geography_code",
    "geography_name",
    "population_persons",
    "covered_population_persons",
    "population_coverage_share",
    "population_weighted_availability_kcal_person_day",
    "scenario_name",
    "scenario_requirement_kcal_person_day",
    "availability_minus_requirement_kcal_person_day",
    "availability_to_requirement_ratio",
    "population_requirement_kcal_day",
    "covered_population_requirement_kcal_day",
    "covered_population_availability_kcal_day",
    "covered_population_net_gap_kcal_day",
)


def _read_csv(path: Path, required: set[str], label: str) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        missing = required - set(reader.fieldnames or ())
        if missing:
            raise ValueError(
                f"{label} CSV is missing required columns: "
                + ", ".join(sorted(missing))
            )
        return list(reader)


def _write_csv(path: Path, columns: tuple[str, ...], rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _decimal(value: str, *, label: str, allow_zero: bool = True) -> Decimal:
    try:
        number = Decimal(value)
    except (InvalidOperation, TypeError) as exc:
        raise ValueError(f"Invalid numeric {label}: {value!r}") from exc
    if not number.is_finite() or (number < 0 if allow_zero else number <= 0):
        qualifier = "non-negative" if allow_zero else "positive"
        raise ValueError(f"{label} must be finite and {qualifier}: {value!r}")
    return number


def _format_decimal(value: Decimal | None) -> str:
    if value is None:
        return ""
    return format(value, "f")


def build_food_energy_baseline(
    coverage_csv: str | Path,
    food_geographies_csv: str | Path,
    geography_crosswalk_csv: str | Path,
    *,
    output_dir: str | Path,
    scenario_name: str | None = None,
    requirement_kcal_person_day: Decimal | str | None = None,
    scenario_rationale: str | None = None,
) -> dict[str, Any]:
    """Build per-geography and covered-population food-energy results.

    A scenario is either absent or fully specified by name, a positive
    kcal/person/day requirement, and a rationale. No normative default exists.
    """
    coverage_path = Path(coverage_csv)
    food_path = Path(food_geographies_csv)
    geography_path = Path(geography_crosswalk_csv)
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)

    scenario_values = (scenario_name, requirement_kcal_person_day, scenario_rationale)
    if any(value is not None for value in scenario_values) and not all(
        value is not None and str(value).strip() for value in scenario_values
    ):
        raise ValueError(
            "A scenario requires --scenario-name, a positive "
            "--requirement-kcal-person-day, and --scenario-rationale"
        )
    requirement = (
        _decimal(str(requirement_kcal_person_day), label="scenario requirement", allow_zero=False)
        if requirement_kcal_person_day is not None
        else None
    )

    coverage_rows = _read_csv(coverage_path, COVERAGE_REQUIRED_COLUMNS, "WPP coverage")
    food_rows = _read_csv(food_path, FOOD_REQUIRED_COLUMNS, "FAOSTAT food geography")
    geography_rows = _read_csv(
        geography_path, GEOGRAPHY_REQUIRED_COLUMNS, "UN M49 geography crosswalk"
    )

    if len(coverage_rows) != 237:
        raise ValueError(f"Expected 237 WPP country/area rows; found {len(coverage_rows)}")

    coverage_by_code: dict[str, dict[str, str]] = {}
    for row_number, row in enumerate(coverage_rows, start=2):
        code = row["m49_code"].strip().zfill(3)
        if not code.isdigit() or len(code) != 3:
            raise ValueError(f"Invalid M49 code in WPP coverage row {row_number}")
        if code in coverage_by_code:
            raise ValueError(f"Duplicate WPP coverage row for M49 {code}")
        if row["coverage_status"] not in COVERAGE_STATUSES:
            raise ValueError(
                f"Invalid coverage status for M49 {code}: {row['coverage_status']!r}"
            )
        if row["region_id"] != f"UN_M49:{code}":
            raise ValueError(f"Region identifier does not match M49 code {code}")
        if not row["un_m49_official_name"].strip():
            raise ValueError(f"Missing geography name for M49 {code}")
        population = _decimal(
            row["population_persons"], label=f"population for M49 {code}", allow_zero=False
        )
        if population != population.to_integral_value():
            raise ValueError(f"Population must be a whole number for M49 {code}")
        if row["population_source_dataset"] not in {
            POPULATION_SOURCE_DATASET, POPULATION_UPDATE_DATASET,
        }:
            raise ValueError(
                f"Unexpected WPP source dataset for M49 {code}: "
                f"{row['population_source_dataset']!r}"
            )
        coverage_by_code[code] = row

    togo = coverage_by_code.get("768")
    if togo is None or togo["population_source_dataset"] != POPULATION_UPDATE_DATASET:
        raise ValueError("WPP coverage must attribute M49 768 (Togo) to the official interim update")
    if sum(
        row["population_source_dataset"] == POPULATION_UPDATE_DATASET
        for row in coverage_by_code.values()
    ) != 1:
        raise ValueError("Expected exactly one WPP interim-update row (Togo)")

    geography_by_code: dict[str, dict[str, str]] = {}
    for row_number, row in enumerate(geography_rows, start=2):
        if row["classification"] != "country_or_area":
            continue
        code = row["m49_code"].strip().zfill(3)
        # The crosswalk can contain country/area records outside the WPP
        # population universe (for example, M49 010). Only metadata required
        # for this baseline's 237 WPP geographies must be complete.
        if code not in coverage_by_code:
            continue
        if code in geography_by_code:
            raise ValueError(f"Duplicate country/area in UN M49 crosswalk: {code}")
        if not row["region_code"].strip() or not row["region_name"].strip():
            raise ValueError(f"Missing UN M49 region metadata for WPP M49 {code}")
        geography_by_code[code] = row

    for code, metadata in WPP_STATISTICAL_GEOGRAPHY_OVERRIDES.items():
        if code not in geography_by_code:
            geography_by_code[code] = {
                "m49_code": code,
                "classification": "country_or_area",
                "region_code": metadata["region_code"],
                "region_name": metadata["region_name"],
                "subregion_code": metadata["subregion_code"],
                "subregion_name": metadata["subregion_name"],
            }

    missing_geographies = coverage_by_code.keys() - geography_by_code.keys()
    if missing_geographies:
        raise ValueError(
            "WPP country/area records are missing UN M49 regional metadata: "
            + ", ".join(sorted(missing_geographies))
        )

    food_by_code: dict[str, dict[str, str]] = {}
    for row_number, row in enumerate(food_rows, start=2):
        if row["classification"] != "country_or_area":
            continue
        if row["population_match"] != "matched":
            continue
        code = row["area_code_m49"].strip().zfill(3)
        if code in food_by_code:
            raise ValueError(f"Duplicate FAOSTAT country/area row for M49 {code}")
        # The upstream geography audit filters and validates Item 2901 /
        # Element 664 before emitting this compact geography CSV. Those
        # metadata columns are intentionally not part of its output schema.
        if row["reference_year"].strip() != str(FOOD_REFERENCE_YEAR):
            raise ValueError(f"Unexpected FAOSTAT reference year for M49 {code}")
        if row["unit"].strip() != FOOD_UNIT:
            raise ValueError(f"Unexpected FAOSTAT unit for M49 {code}: {row['unit']!r}")
        value = row["value_kcal_capita_day"].strip()
        if value:
            _decimal(value, label=f"FAOSTAT value for M49 {code}")
        food_by_code[code] = row

    unknown_food_codes = food_by_code.keys() - coverage_by_code.keys()
    if unknown_food_codes:
        raise ValueError(
            "FAOSTAT matched country/area rows absent from WPP coverage: "
            + ", ".join(sorted(unknown_food_codes))
        )

    output_rows: list[dict[str, Any]] = []
    coverage_counts: Counter[str] = Counter()
    total_population = 0
    covered_population = 0
    weighted_availability_numerator = Decimal(0)
    covered_availability_total = Decimal(0)
    covered_requirement_total = Decimal(0)
    total_requirement = Decimal(0) if requirement is not None else None

    for code, coverage in sorted(coverage_by_code.items()):
        population = int(coverage["population_persons"])
        total_population += population
        status = coverage["coverage_status"]
        coverage_counts[status] += 1
        food = food_by_code.get(code)

        if status == "matched_value":
            if food is None or not food["value_kcal_capita_day"].strip():
                raise ValueError(
                    f"WPP coverage says matched_value but no numeric FAOSTAT value exists for M49 {code}"
                )
            availability = _decimal(
                food["value_kcal_capita_day"], label=f"FAOSTAT value for M49 {code}"
            )
            covered_population += population
            weighted_availability_numerator += availability * population
            covered_availability_total += availability * population
        else:
            availability = None
            if status == "blank_faostat_value" and (
                food is None or food["value_kcal_capita_day"].strip()
            ):
                raise ValueError(
                    f"WPP coverage says blank_faostat_value but FAOSTAT row is absent/nonblank for M49 {code}"
                )
            if status == "missing_faostat_row" and food is not None:
                raise ValueError(
                    f"WPP coverage says missing_faostat_row but FAOSTAT row exists for M49 {code}"
                )

        scenario_requirement_total = (
            requirement * population if requirement is not None else None
        )
        if total_requirement is not None and scenario_requirement_total is not None:
            total_requirement += scenario_requirement_total

        covered_requirement = (
            requirement * population
            if requirement is not None and availability is not None
            else None
        )
        if covered_requirement is not None:
            covered_requirement_total += covered_requirement

        difference = (
            availability - requirement
            if availability is not None and requirement is not None
            else None
        )
        ratio = (
            availability / requirement
            if availability is not None and requirement is not None
            else None
        )
        gap_total = (
            availability * population - covered_requirement
            if availability is not None and covered_requirement is not None
            else None
        )

        output_rows.append({
            "region_id": coverage["region_id"],
            "m49_code": code,
            "geography_name": coverage["un_m49_official_name"],
            "iso3_code": coverage["iso3_code"],
            "geography_category": coverage.get("geography_category", ""),
            "coverage_status": status,
            "population_persons": population,
            "population_source_dataset": coverage["population_source_dataset"],
            "faostat_area": food["faostat_area"] if food else "",
            "region_code": geography_by_code[code]["region_code"],
            "region_name": geography_by_code[code]["region_name"],
            "subregion_code": geography_by_code[code]["subregion_code"],
            "subregion_name": geography_by_code[code]["subregion_name"],
            "item_code": ITEM_CODE,
            "item": ITEM_LABEL,
            "element_code": ELEMENT_CODE,
            "element": ELEMENT_LABEL,
            "food_reference_year": FOOD_REFERENCE_YEAR,
            "food_value_kcal_capita_day": _format_decimal(availability),
            "food_unit": FOOD_UNIT,
            "food_flag": food["flag"] if food else "",
            "food_flag_description": food["flag_description"] if food else "",
            "food_note": food["note"] if food else "",
            "scenario_name": scenario_name or "",
            "scenario_requirement_kcal_person_day": _format_decimal(requirement),
            "scenario_requirement_kcal_day": _format_decimal(scenario_requirement_total),
            "availability_minus_requirement_kcal_person_day": _format_decimal(difference),
            "availability_to_requirement_ratio": _format_decimal(ratio),
            "covered_population_availability_kcal_day": _format_decimal(
                availability * population if availability is not None else None
            ),
            "covered_population_requirement_kcal_day": _format_decimal(covered_requirement),
            "covered_population_gap_kcal_day": _format_decimal(gap_total),
        })

    if coverage_counts["matched_value"] + coverage_counts["blank_faostat_value"] + coverage_counts[
        "missing_faostat_row"
    ] != 237:
        raise ValueError("WPP coverage statuses do not reconcile to 237 rows")
    coverage_share = Decimal(covered_population) / Decimal(total_population)
    weighted_availability = (
        weighted_availability_numerator / Decimal(covered_population)
        if covered_population else None
    )
    covered_weighted_gap = (
        weighted_availability - requirement
        if weighted_availability is not None and requirement is not None
        else None
    )
    covered_ratio = (
        weighted_availability / requirement
        if weighted_availability is not None and requirement is not None
        else None
    )
    covered_gap_total = (
        covered_availability_total - covered_requirement_total
        if requirement is not None else None
    )

    _write_csv(destination / "food_energy_country_area_baseline.csv", OUTPUT_COLUMNS, output_rows)

    regional_groups: dict[tuple[str, str, str], dict[str, Any]] = {}
    for row in output_rows:
        for level, code_field, name_field in (
            ("region", "region_code", "region_name"),
            ("subregion", "subregion_code", "subregion_name"),
        ):
            geography_code = str(row[code_field]).strip()
            geography_name = str(row[name_field]).strip()
            if not geography_code or not geography_name:
                continue
            key = (level, geography_code, geography_name)
            group = regional_groups.setdefault(
                key,
                {
                    "population_persons": 0,
                    "covered_population_persons": 0,
                    "availability_numerator": Decimal(0),
                    "availability_total": Decimal(0),
                },
            )
            population = int(row["population_persons"])
            group["population_persons"] += population
            if row["coverage_status"] == "matched_value":
                availability = Decimal(str(row["food_value_kcal_capita_day"]))
                group["covered_population_persons"] += population
                group["availability_numerator"] += availability * population
                group["availability_total"] += availability * population

    regional_output_rows: list[dict[str, Any]] = []
    for (level, geography_code, geography_name), group in sorted(regional_groups.items()):
        population = group["population_persons"]
        covered = group["covered_population_persons"]
        weighted = (
            group["availability_numerator"] / Decimal(covered) if covered else None
        )
        regional_coverage_share = Decimal(covered) / Decimal(population)
        difference = (
            weighted - requirement
            if weighted is not None and requirement is not None
            else None
        )
        ratio = (
            weighted / requirement
            if weighted is not None and requirement is not None
            else None
        )
        population_requirement = (
            requirement * population if requirement is not None else None
        )
        covered_requirement = (
            requirement * covered if requirement is not None else None
        )
        net_gap = (
            group["availability_total"] - covered_requirement
            if covered_requirement is not None else None
        )
        regional_output_rows.append({
            "aggregation_level": level,
            "geography_code": geography_code,
            "geography_name": geography_name,
            "population_persons": population,
            "covered_population_persons": covered,
            "population_coverage_share": _format_decimal(regional_coverage_share),
            "population_weighted_availability_kcal_person_day": _format_decimal(weighted),
            "scenario_name": scenario_name or "",
            "scenario_requirement_kcal_person_day": _format_decimal(requirement),
            "availability_minus_requirement_kcal_person_day": _format_decimal(difference),
            "availability_to_requirement_ratio": _format_decimal(ratio),
            "population_requirement_kcal_day": _format_decimal(population_requirement),
            "covered_population_requirement_kcal_day": _format_decimal(covered_requirement),
            "covered_population_availability_kcal_day": _format_decimal(
                group["availability_total"]
            ),
            "covered_population_net_gap_kcal_day": _format_decimal(net_gap),
        })
    _write_csv(
        destination / "food_energy_regional_baseline.csv",
        REGIONAL_OUTPUT_COLUMNS,
        regional_output_rows,
    )

    scenario_summary = None
    if requirement is not None:
        scenario_summary = {
            "name": scenario_name,
            "rationale": scenario_rationale,
            "evidence_class": "scenario_assumption",
            "target_year": POPULATION_YEAR,
            "requirement_kcal_person_day": _format_decimal(requirement),
            "population_requirement_kcal_day_all_2027_population": _format_decimal(
                total_requirement
            ),
            "population_requirement_kcal_day_covered_population_only": _format_decimal(
                covered_requirement_total
            ),
            "covered_population_weighted_availability_kcal_person_day": _format_decimal(
                weighted_availability
            ),
            "covered_population_availability_minus_requirement_kcal_person_day": (
                _format_decimal(covered_weighted_gap)
            ),
            "covered_population_availability_to_requirement_ratio": _format_decimal(
                covered_ratio
            ),
            "covered_population_net_gap_kcal_day": _format_decimal(covered_gap_total),
            "annualization_days": 365,
            "annualization_note": (
                "Daily values only in this increment; annual totals are not emitted."
            ),
        }

    summary: dict[str, Any] = {
        "schema_version": 1,
        "generated_at": datetime.now(UTC).isoformat(),
        "food_source": {
            "source_id": FOOD_SOURCE_ID,
            "source_dataset": FOOD_SOURCE_DATASET,
            "source_url": FOOD_SOURCE_URL,
            "item_code": ITEM_CODE,
            "item_label": ITEM_LABEL,
            "element_code": ELEMENT_CODE,
            "element_label": ELEMENT_LABEL,
            "reference_year": FOOD_REFERENCE_YEAR,
            "unit": FOOD_UNIT,
            "input_file": str(food_path),
            "input_sha256": _sha256(food_path),
        },
        "population_source": {
            "source_id": POPULATION_SOURCE_ID,
            "source_dataset": POPULATION_SOURCE_DATASET,
            "interim_update_dataset": POPULATION_UPDATE_DATASET,
            "reference_year": POPULATION_YEAR,
            "input_file": str(coverage_path),
            "input_sha256": _sha256(coverage_path),
            "geography_crosswalk_file": str(geography_path),
            "geography_crosswalk_sha256": _sha256(geography_path),
            "country_area_count": len(coverage_by_code),
            "country_area_population_persons": total_population,
            "source_dataset_counts": dict(sorted(Counter(
                row["population_source_dataset"] for row in coverage_by_code.values()
            ).items())),
        },
        "coverage": {
            "country_area_count": len(coverage_by_code),
            "status_counts": dict(sorted(coverage_counts.items())),
            "total_population_persons": total_population,
            "covered_population_persons": covered_population,
            "population_coverage_share": _format_decimal(coverage_share),
            "uncovered_population_persons": total_population - covered_population,
        },
        "covered_population_food_energy": {
            "population_weighted_availability_kcal_person_day": (
                _format_decimal(weighted_availability)
            ),
            "availability_kcal_day": _format_decimal(covered_availability_total),
            "denominator_population_persons": covered_population,
            "interpretation": (
                "Population-weighted 2024 food-supply availability using 2027 WPP "
                "population weights for matched country/area rows only. It is not "
                "a 2027 supply forecast or a measure of household intake."
            ),
        },
        "scenario": scenario_summary,
        "methodology": {
            "geography": (
                "WPP country/area rows only, joined by zero-padded UN M49 code. "
                "FAOSTAT global, regional, subregional, intermediate-region and "
                "unmatched geographies are excluded from country-level calculations."
            ),
            "missing_value_policy": (
                "missing_faostat_row and blank_faostat_value remain distinct; "
                "neither is converted to zero or imputed."
            ),
            "comparison_policy": (
                "Scenario requirement is compared with availability only for "
                "geographies with a nonblank FAOSTAT value. Whole-population "
                "requirement is reported separately from covered-population "
                "requirement; no availability is extrapolated to uncovered people."
            ),
            "time_basis": (
                "Historical availability reference year 2024 compared with "
                "projected population year 2027; this is a baseline comparison, "
                "not a 2027 food-supply forecast."
            ),
            "source_flags": "Original FAOSTAT flag, flag description and note are retained.",
            "alternative_sources": (
                "Alternative-source inventory candidates are not merged into this baseline."
            ),
        },
        "regional_baseline": {
            "region_count": sum(row["aggregation_level"] == "region" for row in regional_output_rows),
            "subregion_count": sum(row["aggregation_level"] == "subregion" for row in regional_output_rows),
            "aggregation_method": (
                "Population-weighted availability over matched country/area rows only; "
                "UN M49 region and subregion membership from the supplied crosswalk, "
                "with WPP-specific geography supplements for codes 158 and 412."
            ),
        },
        "outputs": {
            "country_area_baseline": "food_energy_country_area_baseline.csv",
            "regional_baseline": "food_energy_regional_baseline.csv",
        },
    }
    (destination / "food_energy_baseline_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wpp_coverage_csv")
    parser.add_argument("faostat_geographies_csv")
    parser.add_argument("geography_crosswalk_csv")
    parser.add_argument(
        "--output-dir", default="data/derived/food_energy_baseline",
    )
    parser.add_argument("--scenario-name")
    parser.add_argument("--requirement-kcal-person-day")
    parser.add_argument("--scenario-rationale")
    args = parser.parse_args()
    summary = build_food_energy_baseline(
        args.wpp_coverage_csv,
        args.faostat_geographies_csv,
        args.geography_crosswalk_csv,
        output_dir=args.output_dir,
        scenario_name=args.scenario_name,
        requirement_kcal_person_day=args.requirement_kcal_person_day,
        scenario_rationale=args.scenario_rationale,
    )
    coverage = summary["coverage"]
    print(
        f"Built food-energy baseline for {coverage['country_area_count']} WPP "
        f"country/area records; food-energy population coverage "
        f"{Decimal(coverage['population_coverage_share']):.2%}."
    )
    print(
        "Population-weighted availability (covered population): "
        f"{summary['covered_population_food_energy']['population_weighted_availability_kcal_person_day']} "
        f"kcal/person/day."
    )
    if summary["scenario"] is not None:
        print(
            "Scenario comparison (covered population): "
            f"{summary['scenario']['covered_population_availability_minus_requirement_kcal_person_day']} "
            "kcal/person/day."
        )
    print(f"Outputs: {args.output_dir}")


if __name__ == "__main__":
    main()
