import csv

import pytest

from wem2027.food_energy_coverage_gaps import (
    COVERAGE_REQUIRED_COLUMNS,
    classify_food_energy_coverage_gaps,
)

CLASSIFICATION_FIELDS = [
    "m49_code",
    "geography_category",
    "classification_source",
    "classification_source_url",
    "classification_reference_date",
    "classification_note",
]
INVENTORY_FIELDS = [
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
]


def _write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def _inputs(tmp_path):
    coverage_path = tmp_path / "coverage.csv"
    classification_path = tmp_path / "classification.csv"
    inventory_path = tmp_path / "inventory.csv"
    coverage_fields = sorted(COVERAGE_REQUIRED_COLUMNS)
    coverage_rows = []
    for index in range(237):
        code = f"{index + 1:03d}"
        status = (
            "missing_faostat_row"
            if code == "001"
            else "blank_faostat_value"
            if code == "002"
            else "matched_value"
        )
        coverage_rows.append({
            "region_id": f"UN_M49:{code}",
            "m49_code": code,
            "un_m49_official_name": f"Area {code}",
            "iso3_code": "",
            "population_persons": str(1_000_000 - index),
            "population_source_dataset": "WPP2024_Demographic_Indicators_Medium",
            "faostat_present": "false" if status == "missing_faostat_row" else "true",
            "faostat_value_present": "false" if status != "matched_value" else "true",
            "faostat_value_kcal_capita_day": "2500" if status == "matched_value" else "",
            "faostat_area": "",
            "coverage_status": status,
        })
    _write_csv(coverage_path, coverage_fields, coverage_rows)

    classification_rows = [
        {
            "m49_code": "001",
            "geography_category": "independent_country",
            "classification_source": "UN Member States",
            "classification_source_url": "https://www.un.org/about-us/member-states",
            "classification_reference_date": "2026-12-16",
            "classification_note": "UN Member State.",
        },
        {
            "m49_code": "002",
            "geography_category": "other",
            "classification_source": "UNSD M49",
            "classification_source_url": "https://unstats.un.org/unsd/methodology/m49/",
            "classification_reference_date": "2026-12-16",
            "classification_note": "Conservative unresolved category.",
        },
    ]
    _write_csv(classification_path, CLASSIFICATION_FIELDS, classification_rows)
    inventory_rows = [
        {
            "m49_code": code,
            "alternative_source_status": "not_assessed",
            "alternative_source_name": "",
            "indicator_or_measure": "",
            "reference_year": "",
            "unit": "",
            "value_availability": "",
            "source_url": "",
            "retrieved_at": "",
            "comparability_notes": "Not assessed.",
            "search_scope": "Pending.",
        }
        for code in ("001", "002")
    ]
    _write_csv(inventory_path, INVENTORY_FIELDS, inventory_rows)
    return coverage_path, classification_path, inventory_path


def test_classifies_gaps_without_changing_status_or_values(tmp_path):
    coverage, classification, inventory = _inputs(tmp_path)
    output = tmp_path / "output"

    summary = classify_food_energy_coverage_gaps(
        coverage, classification, inventory, output_dir=output
    )

    assert summary["coverage_row_count"] == 237
    assert summary["gap_geography_count"] == 2
    assert summary["gap_population_persons"] == 1_999_999
    assert summary["gap_population_by_category"]["independent_country"][
        "population_persons"
    ] == 1_000_000
    assert summary["gap_population_by_category"]["other"][
        "population_persons"
    ] == 999_999

    with (output / "wpp_food_energy_country_area_coverage_classified.csv").open(
        encoding="utf-8", newline=""
    ) as stream:
        rows = list(csv.DictReader(stream))
    assert len(rows) == 237
    by_code = {row["m49_code"]: row for row in rows}
    assert by_code["001"]["coverage_status"] == "missing_faostat_row"
    assert by_code["002"]["coverage_status"] == "blank_faostat_value"
    assert by_code["001"]["faostat_value_kcal_capita_day"] == ""
    assert by_code["002"]["faostat_value_kcal_capita_day"] == ""
    assert by_code["001"]["population_rank"] == "1"
    assert by_code["002"]["population_rank"] == "2"
    assert by_code["003"]["coverage_status"] == "matched_value"
    assert by_code["003"]["faostat_value_kcal_capita_day"] == "2500"
    assert by_code["003"]["geography_category"] == "not_applicable"

    with (output / "food_energy_alternative_source_inventory.csv").open(
        encoding="utf-8", newline=""
    ) as stream:
        inventory_rows = list(csv.DictReader(stream))
    assert {row["m49_code"] for row in inventory_rows} == {"001", "002"}


def test_rejects_missing_required_coverage_column(tmp_path):
    coverage, classification, inventory = _inputs(tmp_path)
    with coverage.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    fields = [field for field in rows[0] if field != "un_m49_official_name"]
    rows = [{field: row[field] for field in fields} for row in rows]
    _write_csv(coverage, fields, rows)

    with pytest.raises(ValueError, match="un_m49_official_name"):
        classify_food_energy_coverage_gaps(
            coverage, classification, inventory, output_dir=tmp_path / "output"
        )


def test_rejects_missing_gap_classification_and_inventory(tmp_path):
    coverage, classification, inventory = _inputs(tmp_path)
    with classification.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    _write_csv(classification, CLASSIFICATION_FIELDS, rows[:1])

    with pytest.raises(ValueError, match="missing gap codes"):
        classify_food_energy_coverage_gaps(
            coverage, classification, inventory, output_dir=tmp_path / "output"
        )
