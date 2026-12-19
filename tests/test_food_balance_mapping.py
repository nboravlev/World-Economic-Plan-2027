import csv
import json

import pytest

from wem2027.food_balance_mapping import build_food_balance_mapping


def _write(path, content):
    path.write_text(content, encoding="utf-8")


def test_builds_conservative_element_item_and_unit_mappings(tmp_path):
    profile = tmp_path / "profile"
    profile.mkdir()
    _write(
        profile / "food_balance_elements.csv",
        "element_code,element,record_count,distinct_units_for_element\n"
        "5511,Production,10,1\n"
        "664,Food supply (kcal/capita/day),5,1\n"
        "9999,Unknown element,1,1\n",
    )
    _write(
        profile / "food_balance_items.csv",
        "item_code,item,record_count,distinct_names_for_code\n"
        "2901,Grand Total,10,1\n"
        "2511,Wheat,20,1\n",
    )
    _write(
        profile / "food_balance_units.csv",
        "unit,record_count\n1000 t,30\nkcal/cap/d,5\n",
    )
    reconciliation = tmp_path / "reconciliation.csv"
    _write(
        reconciliation,
        "item_code,official_item,official_description,reconciliation_status\n"
        "2901,Grand Total,,code_and_label_match\n"
        "2511,Wheat,,code_and_label_match\n",
    )
    roles = tmp_path / "roles.csv"
    _write(
        roles,
        "item_code,item_role,classification_status,evidence_basis,source_id,source_url,notes\n"
        "2901,grand_total,validated,Observed label,review,,Do not sum.\n",
    )
    elements = tmp_path / "elements.json"
    elements.write_text(
        json.dumps({
            "data": [
                {"code": "5511", "label": "Production"},
                {"code": "664", "label": "Food supply (kcal/capita/day)"},
                {"code": "9999", "label": "Unknown element"},
            ]
        }),
        encoding="utf-8",
    )
    relations = tmp_path / "relations.csv"
    _write(
        relations,
        "source_item_code,target_item_code,status\n"
        "2901,2511,provisional\n",
    )

    report = build_food_balance_mapping(
        profile, reconciliation, roles, elements, tmp_path / "out",
        product_relations_path=relations,
    )

    assert report["counts"]["observed_item_codes"] == 2
    assert report["counts"]["observed_element_codes"] == 3
    assert report["counts"]["product_relation_records"] == 1

    with (tmp_path / "out/food_balance_element_mapping.csv").open(
        encoding="utf-8", newline=""
    ) as stream:
        mapped_elements = {row["element_code"]: row for row in csv.DictReader(stream)}
    assert mapped_elements["5511"]["element_role"] == "supply_flow"
    assert mapped_elements["664"]["element_role"] == "per_capita_indicator"
    assert mapped_elements["9999"]["element_role"] == "unclassified"

    with (tmp_path / "out/food_balance_item_mapping.csv").open(
        encoding="utf-8", newline=""
    ) as stream:
        mapped_items = {row["item_code"]: row for row in csv.DictReader(stream)}
    assert mapped_items["2901"]["item_role"] == "grand_total"
    assert mapped_items["2901"]["classification_status"] == "validated"
    assert mapped_items["2511"]["item_role"] == "unclassified"
    assert mapped_items["2511"]["hierarchy_or_mapping_status"] == "provisional_relations_exist"

    with (tmp_path / "out/food_balance_unit_mapping.csv").open(
        encoding="utf-8", newline=""
    ) as stream:
        mapped_units = {row["source_unit"]: row for row in csv.DictReader(stream)}
    assert mapped_units["1000 t"]["physical_dimension_candidate"] == "mass"
    assert mapped_units["kcal/cap/d"]["physical_dimension_candidate"] == "energy_or_per_capita_energy"
    assert mapped_units["1000 t"]["conversion_policy"] == "No conversion factor supplied or applied."


def test_rejects_duplicate_observed_item_codes(tmp_path):
    profile = tmp_path / "profile"
    profile.mkdir()
    _write(profile / "food_balance_elements.csv", "element_code,element,record_count\n1,Production,1\n")
    _write(profile / "food_balance_items.csv", "item_code,item,record_count\n1,Wheat,1\n1,Rice,2\n")
    _write(profile / "food_balance_units.csv", "unit,record_count\nt,1\n")
    reconciliation = tmp_path / "reconciliation.csv"
    _write(reconciliation, "item_code,reconciliation_status\n1,code_and_label_match\n")
    roles = tmp_path / "roles.csv"
    _write(roles, "item_code,item_role,classification_status\n")
    elements = tmp_path / "elements.json"
    elements.write_text(json.dumps({"data": [{"code": "1", "label": "Production"}]}), encoding="utf-8")

    with pytest.raises(ValueError, match="Duplicate observed item code"):
        build_food_balance_mapping(profile, reconciliation, roles, elements, tmp_path / "out")
