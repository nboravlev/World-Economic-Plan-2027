import csv
import json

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
    "flag_description", "note",
]
GEOGRAPHY_FIELDS = [
    "m49_code", "classification", "region_code", "region_name",
    "subregion_code", "subregion_name",
]


def _write(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def _inputs(tmp_path):
    coverage_path = tmp_path / "coverage.csv"
    food_path = tmp_path / "food_geographies.csv"
    geography_path = tmp_path / "geography.csv"
    coverage = []
    food = []
    geography = []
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
        geography.append({
            "m49_code": code,
            "classification": "country_or_area",
            "region_code": "002",
            "region_name": "Africa",
            "subregion_code": "015",
            "subregion_name": "Western Africa",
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
            })
    _write(coverage_path, COVERAGE_FIELDS, coverage)
    _write(food_path, FOOD_FIELDS, food)
    _write(geography_path, GEOGRAPHY_FIELDS, geography)
    return coverage_path, food_path, geography_path


def test_builds_country_and_regional_baseline_with_scenario(tmp_path):
    coverage, food, geography = _inputs(tmp_path)
    output = tmp_path / "out"
    summary = build_food_energy_baseline(
        coverage,
        food,
        geography,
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
    assert summary["covered_population_food_energy"][
        "population_weighted_availability_kcal_person_day"
    ] == "2750"
    assert summary["scenario"][
        "covered_population_availability_minus_requirement_kcal_person_day"
    ] == "150"
    assert summary["scenario"]["population_requirement_kcal_day_all_2027_population"] == "616200000"
    assert summary["scenario"]["population_requirement_kcal_day_covered_population_only"] == "5200000"
    assert summary["regional_baseline"]["region_count"] == 1
    assert summary["regional_baseline"]["subregion_count"] == 1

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
    assert rows[0]["region_name"] == "Africa"

    with (output / "food_energy_regional_baseline.csv").open(
        encoding="utf-8", newline=""
    ) as stream:
        regional_rows = list(csv.DictReader(stream))
    region = next(row for row in regional_rows if row["aggregation_level"] == "region")
    assert region["population_persons"] == "237000"
    assert region["covered_population_persons"] == "2000"
    assert region["population_weighted_availability_kcal_person_day"] == "2750"
    assert region["availability_minus_requirement_kcal_person_day"] == "150"

    saved = json.loads((output / "food_energy_baseline_summary.json").read_text())
    assert saved["scenario"]["evidence_class"] == "scenario_assumption"


def test_global_coverage_share_is_not_overwritten_by_regional_share(tmp_path):
    coverage, food, geography = _inputs(tmp_path)
    with geography.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    # Make the final regional group fully covered while global coverage is low.
    rows[1]["region_code"] = "999"
    rows[1]["region_name"] = "Test Region"
    rows[1]["subregion_code"] = "999"
    rows[1]["subregion_name"] = "Test Subregion"
    _write(geography, GEOGRAPHY_FIELDS, rows)

    summary = build_food_energy_baseline(
        coverage, food, geography, output_dir=tmp_path / "out"
    )

    assert float(summary["coverage"]["population_coverage_share"]) == pytest.approx(2000 / 237000)
    assert summary["coverage"]["population_coverage_share"] != "1"
    with (tmp_path / "out" / "food_energy_regional_baseline.csv").open(
        encoding="utf-8", newline=""
    ) as stream:
        regional_rows = list(csv.DictReader(stream))
    test_region = next(
        row for row in regional_rows
        if row["aggregation_level"] == "region" and row["geography_code"] == "999"
    )
    assert test_region["population_coverage_share"] == "1"


def test_ignores_crosswalk_geographies_outside_wpp_universe(tmp_path):
    coverage, food, geography = _inputs(tmp_path)
    with geography.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    rows.append({
        "m49_code": "999",
        "classification": "country_or_area",
        "region_code": "",
        "region_name": "",
        "subregion_code": "",
        "subregion_name": "",
    })
    _write(geography, GEOGRAPHY_FIELDS, rows)

    summary = build_food_energy_baseline(
        coverage, food, geography, output_dir=tmp_path / "out"
    )

    assert summary["coverage"]["country_area_count"] == 237


def test_builds_baseline_without_a_normative_default(tmp_path):
    coverage, food, geography = _inputs(tmp_path)
    summary = build_food_energy_baseline(
        coverage, food, geography, output_dir=tmp_path / "out"
    )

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
    coverage, food, geography = _inputs(tmp_path)
    with pytest.raises(ValueError):
        build_food_energy_baseline(
            coverage, food, geography, output_dir=tmp_path / "out", **kwargs
        )


def test_rejects_duplicate_food_geography(tmp_path):
    coverage, food, geography = _inputs(tmp_path)
    with food.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    _write(food, FOOD_FIELDS, rows + [rows[0]])

    with pytest.raises(ValueError, match="Duplicate FAOSTAT"):
        build_food_energy_baseline(coverage, food, geography, output_dir=tmp_path / "out")


def test_rejects_inconsistent_coverage_status(tmp_path):
    coverage, food, geography = _inputs(tmp_path)
    with coverage.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    rows[0]["coverage_status"] = "missing_faostat_row"
    _write(coverage, COVERAGE_FIELDS, rows)

    with pytest.raises(ValueError, match="missing_faostat_row but FAOSTAT row exists"):
        build_food_energy_baseline(coverage, food, geography, output_dir=tmp_path / "out")
