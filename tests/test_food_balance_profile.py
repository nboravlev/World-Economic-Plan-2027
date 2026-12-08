import csv
import json

import pytest

from wem2027.food_balance_profile import profile_food_balances
from wem2027.food_balances import OUTPUT_COLUMNS


def _record(**overrides):
    row = {
        "observation_id": "faostat_food_UN_M49:004_15_5511_2020",
        "region_id": "UN_M49:004",
        "area_code_m49": "004",
        "area": "Afghanistan",
        "item_code": "15",
        "item": "Wheat",
        "element_code": "5511",
        "element": "Production",
        "reference_year": "2020",
        "value": "500",
        "unit": "tonnes",
        "flag": "A",
        "flag_description": "Official figure",
        "note": "",
        "evidence_class": "estimated",
        "source_id": "FAOSTAT_FOOD_BALANCES",
        "source_dataset": "Food Balances (2010-)",
        "source_url": "https://www.fao.org/faostat/en/#data/FBS",
        "retrieved_at": "2026-12-07T10:00:00+00:00",
        "transformation": "No unit conversion",
        "uncertainty_note": "Source flag retained",
    }
    row.update(overrides)
    return row


def _write(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=OUTPUT_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def test_profile_writes_json_and_csv_summaries(tmp_path):
    source = tmp_path / "normalized.csv"
    output = tmp_path / "profile"
    manifest = tmp_path / "manifest.json"
    manifest.write_text(
        json.dumps({"records_written": 2, "raw_file_sha256": "abc"}),
        encoding="utf-8",
    )
    _write(source, [
        _record(),
        _record(
            observation_id="faostat_food_UN_M49:004_15_5611_2021",
            element_code="5611",
            element="Import Quantity",
            reference_year="2021",
            value="12",
            flag="E",
            flag_description="Estimated value",
        ),
        _record(
            observation_id="faostat_food_UN_M49:008_15_5511_2020",
            region_id="UN_M49:008",
            area_code_m49="008",
            area="Albania",
            unit="",
        ),
    ])

    report = profile_food_balances(
        source, output_dir=output, manifest_path=manifest
    )

    assert report["record_count"] == 3
    assert report["reference_period"] == {"start_year": 2020, "end_year": 2021}
    assert report["coverage"]["distinct_region_ids"] == 2
    assert report["coverage"]["distinct_item_codes"] == 1
    assert report["coverage"]["distinct_element_codes"] == 2
    assert report["missingness"]["blank_unit_records"] == 1
    assert report["import_manifest"]["raw_file_sha256"] == "abc"
    assert report["identifier_integrity"]["distinct_observation_id_collisions"] == 0
    assert (output / "food_balance_profile.json").exists()
    assert (output / "food_balance_areas.csv").exists()
    assert (output / "food_balance_items.csv").exists()
    assert (output / "food_balance_elements.csv").exists()
    assert (output / "food_balance_units.csv").exists()
    assert (output / "food_balance_flags.csv").exists()
    assert (output / "food_balance_year_coverage.csv").exists()
    assert (output / "food_balance_area_year_coverage.csv").exists()


def test_profile_detects_observation_id_collision_across_units(tmp_path):
    source = tmp_path / "normalized.csv"
    output = tmp_path / "profile"
    _write(source, [
        _record(unit="tonnes"),
        _record(unit="1000 tonnes"),
    ])

    report = profile_food_balances(source, output_dir=output)

    integrity = report["identifier_integrity"]
    assert integrity["distinct_observation_id_collisions"] == 1
    assert integrity["collision_examples"][0]["first_unit"] == "tonnes"
    assert integrity["collision_examples"][0]["other_unit"] == "1000 tonnes"
    assert report["unit_consistency"]["elements_with_multiple_units"] == 1


def test_profile_rejects_missing_columns(tmp_path):
    source = tmp_path / "bad.csv"
    source.write_text("area,reference_year,value\nX,2020,1\n", encoding="utf-8")

    with pytest.raises(ValueError, match="missing columns"):
        profile_food_balances(source, output_dir=tmp_path / "profile")


def test_profile_rejects_invalid_numeric_values(tmp_path):
    source = tmp_path / "bad.csv"
    _write(source, [_record(value="NaN")])

    with pytest.raises(ValueError, match="non-finite"):
        profile_food_balances(source, output_dir=tmp_path / "profile")


def test_profile_rejects_empty_dataset(tmp_path):
    source = tmp_path / "empty.csv"
    _write(source, [])

    with pytest.raises(ValueError, match="contains no records"):
        profile_food_balances(source, output_dir=tmp_path / "profile")
