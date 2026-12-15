import csv
import json

from wem2027.food_balance_hierarchy_audit import audit_hierarchy


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def test_audit_distinguishes_aggregate_totals_from_list_headers(tmp_path):
    items = tmp_path / "items.json"
    items.write_text(json.dumps({
        "data": [{"code": "1001", "label": "Wheat"}]
    }), encoding="utf-8")
    itemsagg = tmp_path / "itemsagg.json"
    itemsagg.write_text(json.dumps({
        "data": [
            {"code": "2901", "label": "Grand Total + (Total)", "aggregate_type": "+"},
            {"code": "2901>", "label": "Grand Total > (List)", "aggregate_type": ">"},
            {
                "code": "2903", "label": "Vegetal Products + (Total)",
                "aggregate_type": "+",
            },
            {
                "code": "2903>", "label": "Vegetal Products > (List)",
                "aggregate_type": ">",
            },
            {"code": "2920", "label": "Fruits and Vegetables - Excluding Wine", "aggregate_type": "0"},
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

    assert report["itemsagg_record_kind_counts"] == {
        "aggregate_total": 2,
        "list_header": 2,
        "unclassified_codelist_record": 1,
    }
    assert report["list_header_count"] == 2
    assert report["list_header_pair_count"] == 2
    assert report["unmatched_list_header_codes"] == []
    assert report["aggregate_role_codes_missing_from_aggregate_totals"] == []
    assert report["aggregate_total_codes_without_observed_aggregate_role"] == []
    assert report["candidate_parent_check_counts"] == {
        "endpoints_present_parent_metadata_unavailable": 1,
    }

    rows = list(csv.DictReader(
        (tmp_path / "out/faostat_fbs_hierarchy_audit.csv").open(
            encoding="utf-8", newline=""
        )
    ))
    header = next(row for row in rows if row["item_code"] == "2903>")
    assert header["record_kind"] == "list_header"
    assert header["paired_total_code"] == "2903"
    special = next(row for row in rows if row["item_code"] == "2920")
    assert special["record_kind"] == "unclassified_codelist_record"
    assert report["itemsagg_unclassified_records"] == [{
        "code": "2920",
        "label": "Fruits and Vegetables - Excluding Wine",
        "aggregate_type": "0",
    }]


def test_candidate_edges_report_missing_aggregate_endpoints(tmp_path):
    items = tmp_path / "items.json"
    items.write_text(json.dumps({"data": [{"code": "1", "label": "Item"}]}))
    itemsagg = tmp_path / "itemsagg.json"
    itemsagg.write_text(json.dumps({
        "data": [{"code": "2903", "label": "Group + (Total)", "aggregate_type": "+"}]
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
        "candidate_endpoint_missing_from_aggregate_totals": 1,
    }
    assert report["candidate_edge_checks"][0]["parent_aggregate_total_found"] is False
    assert report["candidate_edge_checks"][0]["child_aggregate_total_found"] is True
