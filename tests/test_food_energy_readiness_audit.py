import csv
import json

import pytest

from wem2027.food_energy_readiness_audit import audit_food_energy_candidates

FIELDS = [
    "Area Code (M49)", "Area", "Item Code", "Item", "Element Code",
    "Element", "Year", "Unit", "Value", "Flag", "Flag Description", "Note",
]


def _row(
    *, area_code="4", area="Afghanistan", item_code="2901",
    item="Grand Total", element_code="664",
    element="Food supply (kcal/capita/day)", year="2024",
    unit="kcal/capita/day", value="2500", flag="E",
):
    return {
        "Area Code (M49)": area_code,
        "Area": area,
        "Item Code": item_code,
        "Item": item,
        "Element Code": element_code,
        "Element": element,
        "Year": year,
        "Unit": unit,
        "Value": value,
        "Flag": flag,
        "Flag Description": "Estimated value",
        "Note": "",
    }


def _write(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def test_audits_all_elements_units_years_and_blank_values(tmp_path):
    source = tmp_path / "raw.csv"
    _write(
        source,
        [
            _row(),
            _row(area_code="'004", value="", flag=""),
            _row(
                area_code="8", area="Albania", element_code="674",
                element="Protein supply quantity (g/capita/day)",
                year="2023", unit="g/capita/day", value="95", flag="A",
            ),
            _row(year="2023", value="2400"),
            _row(item_code="15", item="Wheat"),
        ],
    )

    output_dir = tmp_path / "audit"
    report = audit_food_energy_candidates(source, output_dir=output_dir)

    assert report["totals"]["item_rows_in_raw_source"] == 4
    assert report["totals"]["distinct_area_codes"] == 2
    assert report["totals"]["target_year_rows"] == 2
    assert report["totals"]["target_year_blank_value_rows"] == 1
    assert len(report["candidate_elements"]) == 2

    energy = next(
        row for row in report["candidate_elements"]
        if row["element_code"] == "664"
    )
    assert energy["row_count"] == 3
    assert energy["nonblank_value_count"] == 2
    assert energy["blank_value_count"] == 1
    assert energy["target_year_nonblank_values"] == 1
    assert energy["target_year_blank_values"] == 1

    with (output_dir / "food_energy_candidate_target_year_rows.csv").open(
        encoding="utf-8", newline=""
    ) as stream:
        target_rows = list(csv.DictReader(stream))
    assert len(target_rows) == 2
    assert target_rows[1]["area_code_m49"] == "004"
    assert target_rows[1]["value"] == ""

    saved_report = json.loads(
        (output_dir / "food_energy_candidate_audit.json").read_text(
            encoding="utf-8"
        )
    )
    assert saved_report["source_file_sha256"] == report["source_file_sha256"]


def test_allows_missing_flag_description_column(tmp_path):
    source = tmp_path / "raw_without_flag_description.csv"
    fields = [field for field in FIELDS if field != "Flag Description"]
    row = _row()
    row.pop("Flag Description")
    with source.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerow(row)

    report = audit_food_energy_candidates(source, output_dir=tmp_path / "audit")

    assert report["totals"]["item_rows_in_raw_source"] == 1
    with (tmp_path / "audit" / "food_energy_candidate_target_year_rows.csv").open(
        encoding="utf-8", newline=""
    ) as stream:
        target_rows = list(csv.DictReader(stream))
    assert target_rows[0]["flag_description"] == ""


def test_rejects_missing_raw_columns(tmp_path):
    source = tmp_path / "raw.csv"
    source.write_text("Area,Year,Value\nA,2024,1\n", encoding="utf-8")

    with pytest.raises(ValueError, match="missing columns"):
        audit_food_energy_candidates(source, output_dir=tmp_path / "audit")


def test_rejects_invalid_m49_for_target_item(tmp_path):
    source = tmp_path / "raw.csv"
    _write(source, [_row(area_code="not-m49")])

    with pytest.raises(ValueError, match="Invalid Area Code"):
        audit_food_energy_candidates(source, output_dir=tmp_path / "audit")


def test_rejects_missing_target_item(tmp_path):
    source = tmp_path / "raw.csv"
    _write(source, [_row(item_code="15", item="Wheat")])

    with pytest.raises(ValueError, match="No raw FAOSTAT rows"):
        audit_food_energy_candidates(source, output_dir=tmp_path / "audit")
