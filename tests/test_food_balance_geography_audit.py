import csv
import json

from wem2027.food_balance_geography_audit import audit_food_balance_geography


CROSSWALK_FIELDS = [
    "m49_code", "official_name", "classification", "iso_alpha2", "iso_alpha3",
    "global_code", "global_name", "region_code", "region_name",
    "subregion_code", "subregion_name", "intermediate_region_code",
    "intermediate_region_name",
]
RECONCILIATION_FIELDS = [
    "area_code_m49", "faostat_area", "region_id", "record_count",
    "classification", "un_m49_name", "iso_alpha2", "iso_alpha3",
    "global_name", "region_name", "subregion_name", "intermediate_region_name",
    "name_match",
]
FOOD_FIELDS = [
    "area_code_m49", "item_code", "element_code", "reference_year", "value", "unit",
]


def _write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def _crosswalk_row(code, name, classification, **parents):
    row = dict.fromkeys(CROSSWALK_FIELDS, "")
    row.update({
        "m49_code": code,
        "official_name": name,
        "classification": classification,
    })
    row.update(parents)
    return row


def test_audit_reports_country_coverage_and_compares_aggregate_sums(tmp_path):
    reconciliation = tmp_path / "reconciliation"
    reconciliation.mkdir()
    output = tmp_path / "audit"
    crosswalk = [
        _crosswalk_row("001", "World", "global_aggregate"),
        _crosswalk_row("142", "Asia", "region_aggregate"),
        _crosswalk_row(
            "004", "Afghanistan", "country_or_area",
            global_code="001", region_code="142",
        ),
        _crosswalk_row(
            "586", "Pakistan", "country_or_area",
            global_code="001", region_code="142",
        ),
    ]
    reconciled = [
        {
            "area_code_m49": code,
            "faostat_area": name,
            "region_id": f"UN_M49:{code}",
            "record_count": str(count),
            "classification": classification,
            "un_m49_name": official_name,
            "iso_alpha2": "",
            "iso_alpha3": "",
            "global_name": "World",
            "region_name": "Asia",
            "subregion_name": "",
            "intermediate_region_name": "",
            "name_match": "true",
        }
        for code, name, count, classification, official_name in [
            ("001", "World", 1, "global_aggregate", "World"),
            ("142", "Asia", 1, "region_aggregate", "Asia"),
            ("004", "Afghanistan", 1, "country_or_area", "Afghanistan"),
            ("586", "Pakistan", 1, "country_or_area", "Pakistan"),
            ("999", "Unknown", 1, "unmatched", ""),
        ]
    ]
    _write_csv(reconciliation / "un_m49_geography_crosswalk.csv", CROSSWALK_FIELDS, crosswalk)
    _write_csv(
        reconciliation / "faostat_geography_reconciliation.csv",
        RECONCILIATION_FIELDS,
        reconciled,
    )
    _write_csv(
        tmp_path / "food.csv",
        FOOD_FIELDS,
        [
            {"area_code_m49": "004", "item_code": "15", "element_code": "5511",
             "reference_year": "2020", "value": "100", "unit": "tonnes"},
            {"area_code_m49": "586", "item_code": "15", "element_code": "5511",
             "reference_year": "2020", "value": "200", "unit": "tonnes"},
            {"area_code_m49": "142", "item_code": "15", "element_code": "5511",
             "reference_year": "2020", "value": "310", "unit": "tonnes"},
            {"area_code_m49": "001", "item_code": "15", "element_code": "5511",
             "reference_year": "2020", "value": "300", "unit": "tonnes"},
            {"area_code_m49": "999", "item_code": "15", "element_code": "5511",
             "reference_year": "2020", "value": "999", "unit": "tonnes"},
        ],
    )

    report = audit_food_balance_geography(
        tmp_path / "food.csv", reconciliation, output_dir=output
    )

    assert report["m49_country_or_area_count"] == 2
    assert report["faostat_country_or_area_count"] == 2
    assert report["country_or_area_coverage_share"] == 1.0
    assert report["unmatched_geographies"] == 1
    assert report["aggregate_observations"] == 2
    assert report["aggregate_different_observations"] == 1

    with (output / "faostat_aggregate_comparisons.csv").open(
        encoding="utf-8", newline=""
    ) as stream:
        comparisons = list(csv.DictReader(stream))
    by_code = {row["aggregate_code"]: row for row in comparisons}
    assert by_code["142"]["country_area_sum"] == "300.0"
    assert by_code["142"]["comparison_status"] == "different"
    assert by_code["001"]["comparison_status"] == "within_tolerance"

    with (output / "faostat_country_area_coverage.csv").open(
        encoding="utf-8", newline=""
    ) as stream:
        coverage = list(csv.DictReader(stream))
    assert all(row["faostat_present"] == "true" for row in coverage)
    assert all(row["observed_year_count"] == "1" for row in coverage)

    audit_json = json.loads(
        (output / "faostat_geography_audit.json").read_text(encoding="utf-8")
    )
    assert audit_json["aggregate_different_observations"] == 1
    assert (output / "faostat_unmatched_geographies.csv").exists()
    assert (output / "faostat_aggregate_summary.csv").exists()


def test_audit_rejects_source_code_missing_from_reconciliation(tmp_path):
    reconciliation = tmp_path / "reconciliation"
    reconciliation.mkdir()
    _write_csv(
        reconciliation / "un_m49_geography_crosswalk.csv",
        CROSSWALK_FIELDS,
        [_crosswalk_row("004", "Afghanistan", "country_or_area")],
    )
    _write_csv(
        reconciliation / "faostat_geography_reconciliation.csv",
        RECONCILIATION_FIELDS,
        [{
            "area_code_m49": "004", "faostat_area": "Afghanistan",
            "region_id": "UN_M49:004", "record_count": "1",
            "classification": "country_or_area",
        }],
    )
    _write_csv(
        tmp_path / "food.csv",
        FOOD_FIELDS,
        [{
            "area_code_m49": "586", "item_code": "15", "element_code": "5511",
            "reference_year": "2020", "value": "1", "unit": "tonnes",
        }],
    )

    import pytest

    with pytest.raises(ValueError, match="absent from reconciliation"):
        audit_food_balance_geography(
            tmp_path / "food.csv", reconciliation, output_dir=tmp_path / "audit"
        )
