import csv
import json

from wem2027.food_balance_hierarchy_audit import audit_hierarchy


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def test_audit_reports_aggregate_metadata_and_candidate_parent_checks(tmp_path):
    items = tmp_path / "items.json"
    items.write_text(json.dumps({
        "data": [{"code": "1001", "label": "Wheat"}]
    }), encoding="utf-8")
    itemsagg = tmp_path / "itemsagg.json"
    itemsagg.write_text(json.dumps({
        "data": [
            {"code": "2901", "label": "Grand Total", "aggregate_type": "total"},
            {
                "code": "2903", "label": "Vegetal Products",
                "aggregate_type": "group", "parent_code": "2901",
            },
        ]
    }), encoding="utf-8")

    reconciliation = tmp_path / "reconciliation.csv"
    write_csv(
        reconciliation,
        ["item_code", "official_codelist_type"],
        [
            {"item_code": "1001", "official_codelist_type": "items"},
            {"item_code": "2901", "official_codelist_type": "itemsagg"},
            {"item_code": "2903", "official_codelist_type": "itemsagg"},
        ],
    )
    roles = tmp_path / "roles.csv"
    write_csv(
        roles,
        ["item_code", "item_role", "classification_status"],
        [
            {"item_code": "2901", "item_role": "grand_total",
             "classification_status": "validated"},
            {"item_code": "2903", "item_role": "aggregate_candidate",
             "classification_status": "provisional"},
        ],
    )
    relations = tmp_path / "relations.csv"
    write_csv(
        relations,
        ["source_item_code", "target_item_code", "status"],
        [{"source_item_code": "2901", "target_item_code": "2903",
          "status": "provisional"}],
    )

    report = audit_hierarchy(
        items, itemsagg, reconciliation, roles, relations,
        output_dir=tmp_path / "out",
    )

    assert report["codelist_record_counts"] == {"items": 1, "itemsagg": 2}
    assert report["itemsagg_aggregate_type_counts"] == {
        "group": 1, "total": 1
    }
    assert report["itemsagg_parent_metadata_counts"] == {"blank_or_absent": 1,
                                                          "present": 1}
    assert report["candidate_parent_check_counts"] == {
        "no_candidate_edge": 2,
        "official_parent_matches_candidate": 1,
    }
    assert report["aggregate_role_codes_missing_from_itemsagg"] == []
    rows = list(csv.DictReader(
        (tmp_path / "out/faostat_fbs_hierarchy_audit.csv").open(
            encoding="utf-8", newline=""
        )
    ))
    vegetal = next(row for row in rows if row["item_code"] == "2903")
    assert vegetal["parent_check"] == "official_parent_matches_candidate"


def test_audit_does_not_infer_parent_from_aggregate_type(tmp_path):
    items = tmp_path / "items.json"
    items.write_text(json.dumps({"data": [{"code": "1", "label": "Item"}]}))
    itemsagg = tmp_path / "itemsagg.json"
    itemsagg.write_text(json.dumps({
        "data": [{"code": "2903", "label": "Group", "aggregate_type": "1"}]
    }))
    reconciliation = tmp_path / "reconciliation.csv"
    write_csv(reconciliation, ["item_code", "official_codelist_type"], [])
    roles = tmp_path / "roles.csv"
    write_csv(roles, ["item_code", "item_role", "classification_status"], [])
    relations = tmp_path / "relations.csv"
    write_csv(
        relations, ["source_item_code", "target_item_code"],
        [{"source_item_code": "2901", "target_item_code": "2903"}],
    )

    report = audit_hierarchy(
        items, itemsagg, reconciliation, roles, relations,
        output_dir=tmp_path / "out",
    )

    assert report["candidate_parent_check_counts"] == {
        "official_parent_metadata_unavailable": 1,
        "no_candidate_edge": 1,
    }
    assert report["aggregate_role_codes_missing_from_itemsagg"] == []
