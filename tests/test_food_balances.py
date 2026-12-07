import csv
import json

import pytest

from wem2027.food_balances import (
    import_faostat_food_balances_streaming,
    load_faostat_food_balances,
    load_normalized_food_balances,
    write_food_balance_outputs,
)

RAW_FIELDS = [
    "Area Code (M49)", "Area", "Item Code", "Item", "Element Code",
    "Element", "Year", "Unit", "Value", "Flag", "Flag Description", "Note",
]


def _row(
    *, area_code="4", area="Afghanistan", item_code="15", item="Wheat",
    element_code="5511", element="Production", year="2020", unit="tonnes",
    value="500", flag="A",
):
    return {
        "Area Code (M49)": area_code, "Area": area, "Item Code": item_code,
        "Item": item, "Element Code": element_code, "Element": element,
        "Year": year, "Unit": unit, "Value": value, "Flag": flag,
        "Flag Description": "Official figure", "Note": "",
    }


def _write(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=RAW_FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def test_imports_normalizes_and_preserves_source_metadata(tmp_path):
    source = tmp_path / "faostat.csv"
    _write(source, [
        _row(),
        _row(element_code="5611", element="Import Quantity", value="12.5", flag="E"),
        _row(year="2009", value="999"),
        _row(year="2025", value="999"),
        _row(value=""),
    ])
    dataset, report = load_faostat_food_balances(
        source, start_year=2010, end_year=2024,
        retrieved_at="2026-12-07T10:00:00+00:00",
    )
    assert len(dataset.records) == 2
    assert dataset.region_ids == ("UN_M49:004",)
    assert dataset.years == (2020,)
    assert dataset.records[0].value == 500
    assert dataset.records[0].unit == "tonnes"
    assert dataset.records[0].flag == "A"
    assert dataset.records[0].source_id == "FAOSTAT_FOOD_BALANCES"
    assert report.rows_skipped_missing_value == 1
    assert report.area_count == 1
    assert report.item_count == 1
    assert report.element_count == 2
    assert report.raw_file_sha256


def test_import_preserves_negative_values_and_native_units(tmp_path):
    source = tmp_path / "faostat.csv"
    _write(source, [_row(element="Stock Variation", value="-3.25", unit="tonnes")])
    dataset, _ = load_faostat_food_balances(source)
    assert dataset.records[0].value == -3.25
    assert dataset.records[0].unit == "tonnes"


@pytest.mark.parametrize(
    ("start_year", "end_year"),
    [(True, 2024), (2010, False), (2010.5, 2024), ("2010", 2024)],
)
def test_rejects_non_integer_year_bounds(tmp_path, start_year, end_year):
    source = tmp_path / "faostat.csv"
    _write(source, [_row()])
    with pytest.raises(TypeError, match="year bounds must be integers"):
        load_faostat_food_balances(
            source, start_year=start_year, end_year=end_year
        )


def test_rejects_missing_required_column(tmp_path):
    source = tmp_path / "faostat.csv"
    source.write_text("Area,Year,Value\nAfghanistan,2020,1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="missing a required column"):
        load_faostat_food_balances(source)


@pytest.mark.parametrize(
    "changes",
    [
        {"area_code": "not-a-code"},
        {"value": "not-numeric"},
        {"value": "NaN"},
    ],
)
def test_rejects_invalid_source_rows(tmp_path, changes):
    source = tmp_path / "faostat.csv"
    _write(source, [_row(**changes)])
    with pytest.raises(ValueError):
        load_faostat_food_balances(source)


def test_preserves_records_with_unspecified_source_unit(tmp_path):
    source = tmp_path / "faostat.csv"
    row = _row(
        item_code="2901",
        item="Grand Total",
        element_code="504",
        element="Sourcing Flexibility Indicator (calories)",
        year="2019",
        unit="",
        value="0.920000",
    )
    _write(source, [row])

    dataset, _ = load_faostat_food_balances(source)
    assert len(dataset.records) == 1
    assert dataset.records[0].unit == ""

    output = tmp_path / "derived" / "food_balances.csv"
    manifest = tmp_path / "derived" / "manifest.json"
    report = import_faostat_food_balances_streaming(
        source, observations_path=output, manifest_path=manifest
    )
    loaded = load_normalized_food_balances(output)
    assert report.records_written == 1
    assert loaded.records[0].unit == ""


def test_rejects_duplicate_observations(tmp_path):
    source = tmp_path / "faostat.csv"
    row = _row()
    _write(source, [row, row])
    with pytest.raises(ValueError, match="Duplicate"):
        load_faostat_food_balances(source)


def test_writes_manifest_and_round_trips_normalized_data(tmp_path):
    source = tmp_path / "faostat.csv"
    _write(source, [
        _row(), _row(element_code="5611", element="Import Quantity")
    ])
    dataset, report = load_faostat_food_balances(source)
    output = tmp_path / "derived" / "food_balances.csv"
    manifest = tmp_path / "derived" / "manifest.json"
    write_food_balance_outputs(
        dataset, report, observations_path=output, manifest_path=manifest
    )
    loaded = load_normalized_food_balances(output)
    manifest_data = json.loads(manifest.read_text(encoding="utf-8"))
    assert len(loaded.records) == 2
    assert loaded.records[0].region_id == "UN_M49:004"
    assert manifest_data["raw_file_sha256"] == report.raw_file_sha256
    assert manifest_data["records_written"] == 2
    assert manifest_data["unit_policy"].startswith("Original FAOSTAT unit")


def test_normalized_loader_rejects_empty_file(tmp_path):
    from wem2027.food_balances import OUTPUT_COLUMNS

    output = tmp_path / "empty.csv"
    output.write_text(",".join(OUTPUT_COLUMNS) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="at least one record"):
        load_normalized_food_balances(output)


def test_streaming_import_writes_normalized_data_and_manifest(tmp_path):
    source = tmp_path / "faostat.csv"
    _write(source, [
        _row(),
        _row(element_code="5611", element="Import Quantity", value="12.5", flag="E"),
        _row(year="2009", value="999"),
        _row(value=""),
    ])
    output = tmp_path / "derived" / "food_balances.csv"
    manifest = tmp_path / "derived" / "manifest.json"

    report = import_faostat_food_balances_streaming(
        source,
        observations_path=output,
        manifest_path=manifest,
        retrieved_at="2026-12-07T10:00:00+00:00",
    )

    loaded = load_normalized_food_balances(output)
    manifest_data = json.loads(manifest.read_text(encoding="utf-8"))
    assert report.records_written == 2
    assert report.rows_skipped_missing_value == 1
    assert report.area_count == 1
    assert len(loaded.records) == 2
    assert manifest_data["records_written"] == 2
    assert manifest_data["raw_file_sha256"] == report.raw_file_sha256


def test_streaming_import_rejects_duplicate_and_does_not_leave_output(tmp_path):
    source = tmp_path / "faostat.csv"
    row = _row()
    _write(source, [row, row])
    output = tmp_path / "derived" / "food_balances.csv"
    manifest = tmp_path / "derived" / "manifest.json"

    with pytest.raises(ValueError, match="Duplicate"):
        import_faostat_food_balances_streaming(
            source,
            observations_path=output,
            manifest_path=manifest,
        )

    assert not output.exists()
    assert not manifest.exists()


def test_normalizes_apostrophe_prefixed_m49_codes_and_preserves_leading_zeros(
    tmp_path,
):
    source = tmp_path / "faostat.csv"
    _write(source, [_row(area_code="'004")])

    dataset, _ = load_faostat_food_balances(source)
    record = dataset.records[0]

    assert record.area_code_m49 == "004"
    assert record.region_id == "UN_M49:004"


def test_streaming_import_normalizes_apostrophe_prefixed_m49_codes(tmp_path):
    source = tmp_path / "faostat.csv"
    _write(source, [_row(area_code="'004")])
    output = tmp_path / "derived" / "food_balances.csv"
    manifest = tmp_path / "derived" / "manifest.json"

    import_faostat_food_balances_streaming(
        source,
        observations_path=output,
        manifest_path=manifest,
    )

    record = load_normalized_food_balances(output).records[0]
    assert record.area_code_m49 == "004"
    assert record.region_id == "UN_M49:004"
