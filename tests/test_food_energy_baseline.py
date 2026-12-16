import csv
import json
from decimal import Decimal

import pytest

from wem2027.food_energy_baseline import build_food_energy_baseline
from wem2027.population import UPDATE_SOURCE_DATASET

COVERAGE_FIELDS = [
    "region_id", "m49_code", "un_m49_official_name", "iso3_code",
    "population_persons", "population_source_dataset", "coverage_status",
    "geography_category",
]
FOOD_FIELDS = [
    "area_code_m49", "faostat_area", "classification", "population_match",
    "reference_year", "value_kcal_capita_day", "unit", "flag",
    "flag_description", "note", "item_code", "item", "element_code", "element",
]


def _write(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def _inputs(tmp_path):
    coverage_path = tmp_path / "coverage.csv"
    food_path = tmp_path / "food_geographies.csv"
    coverage = []
    food = []
    codes = [f"{index + 1:03d}" for index in range(236)] + ["768"]
    for code in codes:
        dataset = UPDATE_SOURCE_DATASET if code == "768" else "WPP2024_Demographic_Indicators_Medium"
        status = "matched_value" if code in {"001", "002"} else (
            "blank_faostat_value" if code == "003" else "missing_faostat_row"
        )
        coverage.append({
            "region_id": f"UN_M49:{code}",
            "m49_code": code,
            "un_m49_official_name": f"Area {code}",
            "iso3_code": "",
            "population_persons": "1000",
            "population_source_dataset": dataset,
            "coverage_status": status,
            "geography_category": "independent_country" if status != "matched_value" else "not_applicable",
        })
        if status in {"matched_value", "blank_faostat_value"}:
            food.append({
                "area_code_m49": code,
                "faostat_area": f"Area {code}",
                "classification": "country_or_area",
                "population_match": "matched",
                "reference_year": "2024",
                "value_kcal_capita_day": "2500" if code == "001" else "3000" if code == "002" else "",
                "unit": "kcal/cap/d",
                "flag": "E",
                "flag_description": "Estimated",
                "note": "",
                "item_code": "2901",
                "item": "Grand Total",
                "element_code": "664",
                "element": "Food supply (kcal/capita/day)",
            })
    _write(coverage_path, COVERAGE_FIELDS, coverage)
    _write(food_path, FOOD_FIELDS, food)
    return coverage_path, food_path


def test_builds_country_baseline_and_population_weighted_scenario(tmp_path):
    coverage, food = _inputs(tmp_path)
    output = tmp_path / "out"
    summary = build_food_energy_baseline(
        coverage,
        food,
        output_dir=output,
        scenario_name="Test scenario",
        requirement_kcal_person_day="2600",
        scenario_rationale="Explicit test assumption.",
    )

    assert summary["coverage"]["country_area_count"] == 237
    assert summary["coverage"]["status_counts"] == {
        "blank_faostat_value": 1,
        "matched_value": 2,
        "missing_faostat_row": 234,
    }
    assert summary["coverage"]["total_population_persons"] == 237_000
    assert summary["coverage"]["covered_population_persons"] == 2_000
    assert Decimal(summary["covered_population_food_energy"][
        "population_weighted_availability_kcal_person_day"
    ]) == Decimal("2750")
    assert Decimal(summary["scenario"][
        "covered_population_availability_minus_requirement_kcal_person_day"
    ]) == Decimal("150")
    assert Decimal(summary["scenario"]["population_requirement_kcal_day_all_2027_population"]) == Decimal("616200000")
    assert Decimal(summary["scenario"]["population_requirement_kcal_day_covered_population_only"]) == Decimal("5200000")

    with (output / "food_energy_country_area_baseline.csv").open(
        encoding="utf-8", newline=""
    ) as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 237
    missing = next(row for row in rows if row["m49_code"] == "004")
    assert missing["food_value_kcal_capita_day"] == ""
    assert missing["availability_minus_requirement_kcal_person_day"] == ""
    assert missing["coverage_status"] == "missing_faostat_row"
    assert rows[0]["food_flag"] == "E"

    saved = json.loads((output / "food_energy_baseline_summary.json").read_text())
    assert saved["scenario"]["evidence_class"] == "scenario_assumption"


def test_builds_baseline_without_a_normative_default(tmp_path):
    coverage, food = _inputs(tmp_path)
    summary = build_food_energy_baseline(coverage, food, output_dir=tmp_path / "out")

    assert summary["scenario"] is None
    with (tmp_path / "out" / "food_energy_country_area_baseline.csv").open(
        encoding="utf-8", newline=""
    ) as stream:
        rows = list(csv.DictReader(stream))
    assert all(row["scenario_requirement_kcal_person_day"] == "" for row in rows)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"scenario_name": "Only a name"},
        {"requirement_kcal_person_day": "2500"},
        {"scenario_rationale": "Only a rationale"},
        {
            "scenario_name": "Bad zero",
            "requirement_kcal_person_day": "0",
            "scenario_rationale": "Not a valid positive requirement.",
        },
    ],
)
def test_rejects_incomplete_or_nonpositive_scenario(tmp_path, kwargs):
    coverage, food = _inputs(tmp_path)
    with pytest.raises(ValueError):
        build_food_energy_baseline(coverage, food, output_dir=tmp_path / "out", **kwargs)


def test_rejects_duplicate_food_geography(tmp_path):
    coverage, food = _inputs(tmp_path)
    with food.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    _write(food, FOOD_FIELDS, rows + [rows[0]])

    with pytest.raises(ValueError, match="Duplicate FAOSTAT"):
        build_food_energy_baseline(coverage, food, output_dir=tmp_path / "out")


def test_rejects_inconsistent_coverage_status(tmp_path):
    coverage, food = _inputs(tmp_path)
    with coverage.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    rows[0]["coverage_status"] = "missing_faostat_row"
    _write(coverage, COVERAGE_FIELDS, rows)

    with pytest.raises(ValueError, match="missing_faostat_row but FAOSTAT row exists"):
        build_food_energy_baseline(coverage, food, output_dir=tmp_path / "out")
