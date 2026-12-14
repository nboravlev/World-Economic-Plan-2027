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
        "not_found_in_official_codelist": 1,
    }
    assert report["unmatched_item_codes"] == ["2512", "9999"]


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

    assert report["status_counts"]["duplicate_code_in_official_codelist"] == 1
