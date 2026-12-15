import json

import pytest

from wem2027.food_balance_taxonomy import (
    load_official_codelist,
    reconcile_item_codes,
)


def test_loads_faostat_api_codelist_records(tmp_path):
    source = tmp_path / "items.json"
    source.write_text(
        json.dumps({"data": [{"code": "2511", "label": "Wheat and products"}]}),
        encoding="utf-8",
    )

    records = load_official_codelist(source)

    assert records[0]["item_code"] == "2511"
    assert records[0]["official_item"] == "Wheat and products"
    assert records[0]["codelist_type"] == "items"


def test_reconciles_exact_match_label_difference_and_unknown(tmp_path):
    profile = tmp_path / "food_balance_items.csv"
    profile.write_text(
        "item_code,item,record_count,distinct_names_for_code\n"
        '2511,"Wheat and products",100,1\n'
        '2512,"Rice, paddy",80,1\n'
        '9999,"Unmapped source item",2,1\n',
        encoding="utf-8",
    )
    codelist = tmp_path / "items.json"
    codelist.write_text(
        json.dumps({
            "data": [
                {"code": "2511", "label": "Wheat and products"},
                {"code": "2512", "label": "Rice"},
            ]
        }),
        encoding="utf-8",
    )

    report = reconcile_item_codes(profile, codelist, output_dir=tmp_path / "out")

    assert report["observed_item_code_count"] == 3
    assert report["status_counts"] == {
        "code_and_label_match": 1,
        "code_match_label_differs": 1,
        "not_found_in_official_codelists": 1,
    }
    assert report["unmatched_item_codes"] == ["2512", "9999"]


def test_reconciles_item_and_aggregate_codelists_together(tmp_path):
    profile = tmp_path / "food_balance_items.csv"
    profile.write_text(
        "item_code,item,record_count\n"
        "2511,Wheat,100\n"
        "2905,Cereals,200\n",
        encoding="utf-8",
    )
    items = tmp_path / "items.json"
    items.write_text(json.dumps({
        "data": [{"code": "2511", "label": "Wheat"}]
    }), encoding="utf-8")
    aggregates = tmp_path / "itemsagg.json"
    aggregates.write_text(json.dumps({
        "data": [{
            "code": "2905",
            "label": "Cereals",
            "aggregate_type": "1",
        }]
    }), encoding="utf-8")

    report = reconcile_item_codes(
        profile,
        items,
        aggregate_codelist_path=aggregates,
        output_dir=tmp_path / "out",
    )

    assert report["official_codelist_counts"] == {"items": 1, "itemsagg": 1}
    assert report["status_counts"] == {"code_and_label_match": 2}
    assert report["unmatched_item_codes"] == []

    import csv
    with (tmp_path / "out/faostat_item_code_reconciliation.csv").open(
        encoding="utf-8", newline=""
    ) as stream:
        rows = {row["item_code"]: row for row in csv.DictReader(stream)}
    assert rows["2905"]["official_codelist_type"] == "itemsagg"
    assert rows["2905"]["official_aggregate_type"] == "1"


def test_reports_cross_codelist_code_collision_as_ambiguous(tmp_path):
    profile = tmp_path / "items.csv"
    profile.write_text(
        "item_code,item,record_count\n2905,Cereals,20\n",
        encoding="utf-8",
    )
    items = tmp_path / "items.json"
    items.write_text(json.dumps({
        "data": [{"code": "2905", "label": "Cereals"}]
    }), encoding="utf-8")
    aggregates = tmp_path / "itemsagg.json"
    aggregates.write_text(json.dumps({
        "data": [{"code": "2905", "label": "Cereals group"}]
    }), encoding="utf-8")

    report = reconcile_item_codes(
        profile,
        items,
        aggregate_codelist_path=aggregates,
        output_dir=tmp_path / "out",
    )

    assert report["status_counts"] == {"duplicate_code_in_official_codelists": 1}
    assert report["unmatched_item_codes"] == ["2905"]


def test_rejects_multiple_labels_for_same_observed_code(tmp_path):
    profile = tmp_path / "items.csv"
    profile.write_text(
        "item_code,item,record_count\n2511,Wheat,2\n2511,Rice,1\n",
        encoding="utf-8",
    )
    codelist = tmp_path / "items.json"
    codelist.write_text(json.dumps({"data": [{"code": "2511", "label": "Wheat"}]}))

    with pytest.raises(ValueError, match="multiple labels"):
        reconcile_item_codes(profile, codelist, output_dir=tmp_path / "out")


def test_rejects_duplicate_official_codes_as_ambiguous(tmp_path):
    profile = tmp_path / "items.csv"
    profile.write_text(
        "item_code,item,record_count\n2511,Wheat,2\n", encoding="utf-8"
    )
    codelist = tmp_path / "items.json"
    codelist.write_text(json.dumps({
        "data": [
            {"code": "2511", "label": "Wheat"},
            {"code": "2511", "label": "Wheat products"},
        ]
    }), encoding="utf-8")

    report = reconcile_item_codes(profile, codelist, output_dir=tmp_path / "out")

    assert report["status_counts"]["duplicate_code_in_official_codelists"] == 1
