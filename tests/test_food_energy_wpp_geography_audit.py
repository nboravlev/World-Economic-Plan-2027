import csv
import json

import pytest

from wem2027.food_energy_wpp_geography_audit import audit_food_energy_wpp_geography
from wem2027.population import SOURCE_DATASET, UPDATE_SOURCE_DATASET

POPULATION_FIELDS = [
    "observation_id", "variable", "value", "unit", "region_id",
    "reference_year", "evidence_class", "source_id", "source_dataset",
    "source_url", "retrieved_at", "transformation", "uncertainty_note",
]
CROSSWALK_FIELDS = [
    "m49_code", "official_name", "classification", "iso_alpha2", "iso_alpha3",
    "global_code", "global_name", "region_code", "region_name",
    "subregion_code", "subregion_name", "intermediate_region_code",
    "intermediate_region_name",
]
FOOD_FIELDS = [
    "area_code_m49", "area", "item_code", "item", "element_code", "element",
    "reference_year", "unit", "value", "flag", "flag_description", "note",
]


def _write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def _inputs(tmp_path):
    population_path = tmp_path / "population_2027.csv"
    crosswalk_path = tmp_path / "un_m49_geography_crosswalk.csv"
    food_path = tmp_path / "food_energy_target_year_rows.csv"

    country_codes = ["004", "158", "412", "768"] + [
        f"{code:03d}" for code in range(100, 335) if code not in {158, 412}
    ]
    assert len(country_codes) == 237
    population_rows = []
    crosswalk_rows = [
        {
            "m49_code": "001", "official_name": "World",
            "classification": "global_aggregate", "iso_alpha2": "",
            "iso_alpha3": "", "global_code": "", "global_name": "",
            "region_code": "", "region_name": "", "subregion_code": "",
            "subregion_name": "", "intermediate_region_code": "",
            "intermediate_region_name": "",
        },
        {
            "m49_code": "002", "official_name": "Africa",
            "classification": "region_aggregate", "iso_alpha2": "",
            "iso_alpha3": "", "global_code": "001", "global_name": "World",
            "region_code": "", "region_name": "", "subregion_code": "",
            "subregion_name": "", "intermediate_region_code": "",
            "intermediate_region_name": "",
        },
    ]
    for code in country_codes:
        name = (
            "Afghanistan" if code == "004"
            else "China, Taiwan Province of China" if code == "158"
            else "Kosovo (under UNSC res. 1244)" if code == "412"
            else "Togo" if code == "768"
            else f"Area {code}"
        )
        population = 10_000 if code == "004" else 9_000 if code == "768" else 1_000
        source_dataset = UPDATE_SOURCE_DATASET if code == "768" else SOURCE_DATASET
        population_rows.append({
            "observation_id": f"population_total_UN_M49:{code}_2027",
            "variable": "population_total",
            "value": str(population),
            "unit": "persons",
            "region_id": f"UN_M49:{code}",
            "reference_year": "2027",
            "evidence_class": "estimated",
            "source_id": "UN_WPP_2024",
            "source_dataset": source_dataset,
            "source_url": "https://population.un.org/wpp/",
            "retrieved_at": "2026-12-04T16:00:00+00:00",
            "transformation": "TPopulation1July_thousands_to_persons_x1000",
            "uncertainty_note": "WPP2024 Medium variant",
        })
        if code in {"158", "412"}:
            # WPP-specific statistical geographies are deliberately absent
            # from the canonical M49 crosswalk and must be supplemented.
            continue
        crosswalk_rows.append({
            "m49_code": code, "official_name": name,
            "classification": "country_or_area", "iso_alpha2": "",
            "iso_alpha3": "AFG" if code == "004" else "TGO" if code == "768" else "",
            "global_code": "001", "global_name": "World",
            "region_code": "002", "region_name": "Africa",
            "subregion_code": "", "subregion_name": "",
            "intermediate_region_code": "", "intermediate_region_name": "",
        })

    crosswalk_rows.append({
        "m49_code": "998", "official_name": "Legacy Territory",
        "classification": "country_or_area", "iso_alpha2": "",
        "iso_alpha3": "", "global_code": "001", "global_name": "World",
        "region_code": "002", "region_name": "Africa", "subregion_code": "",
        "subregion_name": "", "intermediate_region_code": "",
        "intermediate_region_name": "",
    })

    food_rows = [
        {
            "area_code_m49": code, "area": name, "item_code": "2901",
            "item": "Grand Total", "element_code": "664",
            "element": "Food supply (kcal/capita/day)", "reference_year": "2024",
            "unit": "kcal/cap/d", "value": value, "flag": "E",
            "flag_description": "Estimated", "note": "",
        }
        for code, name, value in [
            ("004", "Afghanistan", "2500"),
            ("768", "Togo", ""),
            ("001", "World", "3024.16"),
            ("002", "Africa", "2700"),
            ("998", "Legacy Territory", "1900"),
            ("999", "Unknown", "1800"),
        ]
    ]
    _write_csv(population_path, POPULATION_FIELDS, population_rows)
    _write_csv(crosswalk_path, CROSSWALK_FIELDS, crosswalk_rows)
    _write_csv(food_path, FOOD_FIELDS, food_rows)
    return food_path, population_path, crosswalk_path


def test_audits_faostat_geographies_against_wpp_and_excludes_aggregates(tmp_path):
    food, population, crosswalk = _inputs(tmp_path)
    output = tmp_path / "audit"

    report = audit_food_energy_wpp_geography(
        food, population, crosswalk, output_dir=output
    )

    assert report["food_source"]["faostat_geography_count"] == 6
    assert report["population_source"]["country_area_count"] == 237
    assert report["geography"]["wpp_statistical_geography_supplements_applied"] == ["158", "412"]
    assert report["geography"]["faostat_classification_counts"] == {
        "country_or_area": 3,
        "global_aggregate": 1,
        "region_aggregate": 1,
        "unmatched_m49": 1,
    }
    assert report["geography"]["faostat_world_aggregate_value_kcal_capita_day"] == "3024.16"
    assert report["geography"]["faostat_country_areas_not_in_wpp2024"] == ["998"]
    assert report["population_coverage"]["coverage_status_counts"] == {
        "blank_faostat_value": 1,
        "matched_value": 1,
        "missing_faostat_row": 236,
    }
    assert report["population_coverage"]["matched_country_area_count_with_value"] == 1
    assert report["population_coverage"]["population_persons_with_value"] == 10_000
    assert report["population_coverage"]["population_coverage_share"] == pytest.approx(
        10_000 / 254_000
    )
    assert report["population_coverage"][
        "population_weighted_food_supply_kcal_capita_day"
    ] == "2500"

    with (output / "wpp_food_energy_country_area_coverage.csv").open(
        encoding="utf-8", newline=""
    ) as stream:
        coverage = list(csv.DictReader(stream))
    assert len(coverage) == 237
    taiwan = next(row for row in coverage if row["m49_code"] == "158")
    assert taiwan["un_m49_official_name"] == "China, Taiwan Province of China"
    assert taiwan["iso3_code"] == "TWN"
    assert taiwan["coverage_status"] == "missing_faostat_row"
    kosovo = next(row for row in coverage if row["m49_code"] == "412")
    assert kosovo["un_m49_official_name"] == "Kosovo (under UNSC res. 1244)"
    assert kosovo["iso3_code"] == "XKX"
    assert kosovo["coverage_status"] == "missing_faostat_row"
    togo = next(row for row in coverage if row["m49_code"] == "768")
    assert togo["population_source_dataset"] == UPDATE_SOURCE_DATASET
    assert togo["coverage_status"] == "blank_faostat_value"

    with (output / "faostat_food_energy_geographies.csv").open(
        encoding="utf-8", newline=""
    ) as stream:
        geographies = list(csv.DictReader(stream))
    world = next(row for row in geographies if row["area_code_m49"] == "001")
    assert world["classification"] == "global_aggregate"
    assert world["population_match"] == "not_applicable_aggregate"
    legacy = next(row for row in geographies if row["area_code_m49"] == "998")
    assert legacy["population_match"] == "not_in_wpp2024"
    assert (output / "food_energy_wpp_geography_audit.json").exists()


def test_reports_population_world_residual_without_using_world_as_denominator(tmp_path):
    food, population, crosswalk = _inputs(tmp_path)
    validation = tmp_path / "population_validation.json"
    validation.write_text(json.dumps({
        "source_dataset": SOURCE_DATASET,
        "interim_update_dataset": UPDATE_SOURCE_DATASET,
        "country_area_count": 237,
        "country_area_total_persons": 254_000,
        "world_aggregate_persons": 255_000,
        "difference_persons": -1_000,
        "reconciliation_status": "difference_reported",
        "note": "The published World aggregate was not updated.",
    }), encoding="utf-8")

    report = audit_food_energy_wpp_geography(
        food, population, crosswalk, output_dir=tmp_path / "audit",
        population_validation_path=validation,
    )

    world = report["population_source"]["published_world_aggregate"]
    assert world["published_world_aggregate_persons"] == 255_000
    assert world["country_area_sum_minus_world_aggregate_persons"] == -1_000
    assert report["population_coverage"]["wpp_population_persons"] == 254_000


def test_rejects_population_without_togo_interim_update(tmp_path):
    food, population, crosswalk = _inputs(tmp_path)
    rows = []
    with population.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    for row in rows:
        if row["region_id"] == "UN_M49:768":
            row["source_dataset"] = SOURCE_DATASET
    _write_csv(population, POPULATION_FIELDS, rows)

    with pytest.raises(ValueError, match="Togo interim update"):
        audit_food_energy_wpp_geography(
            food, population, crosswalk, output_dir=tmp_path / "audit"
        )


def test_rejects_duplicate_food_geography(tmp_path):
    food, population, crosswalk = _inputs(tmp_path)
    with food.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    _write_csv(food, FOOD_FIELDS, rows + [rows[0]])

    with pytest.raises(ValueError, match="Duplicate FAOSTAT"):
        audit_food_energy_wpp_geography(
            food, population, crosswalk, output_dir=tmp_path / "audit"
        )


def test_rejects_wpp_country_missing_from_crosswalk(tmp_path):
    food, population, crosswalk = _inputs(tmp_path)
    with crosswalk.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    rows = [row for row in rows if row["m49_code"] != "004"]
    _write_csv(crosswalk, CROSSWALK_FIELDS, rows)

    with pytest.raises(ValueError, match="absent from the UN M49 crosswalk"):
        audit_food_energy_wpp_geography(
            food, population, crosswalk, output_dir=tmp_path / "audit"
        )
