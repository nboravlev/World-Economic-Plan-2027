"""Audit FAOSTAT FBS aggregate totals, list headers, and provisional edges.

The audit is evidence-only: it does not promote item roles or relations.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_CODE_KEYS = ("code", "item_code", "id", "Code", "Item Code")
_LABEL_KEYS = ("label", "description", "name", "item", "Item", "Description", "Label")
_PARENT_KEYS = (
    "parent", "parent_code", "parentCode", "parent_item_code",
    "parentItemCode", "parent_item", "parentItem",
)
_AGGREGATE_TYPE_KEYS = ("aggregate_type", "aggregateType", "Aggregate Type")
_RECORD_LIST_KEYS = ("data", "items", "codes", "result", "results")


def _first_value(record: dict[str, Any], keys: tuple[str, ...]) -> str:
    for key in keys:
        value = record.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def _load_payload(path: str | Path, codelist_type: str) -> list[dict[str, Any]]:
    payload = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if isinstance(payload, list):
        records = payload
    elif isinstance(payload, dict):
        records = next(
            (payload[key] for key in _RECORD_LIST_KEYS
             if isinstance(payload.get(key), list)),
            None,
        )
        if records is None:
            raise ValueError(f"{codelist_type} codelist has no recognized record list")
    else:
        raise TypeError(f"{codelist_type} codelist must be a JSON object or array")
    if not records:
        raise ValueError(f"{codelist_type} codelist contains no records")

    normalized = []
    for index, record in enumerate(records, start=1):
        if not isinstance(record, dict):
            raise TypeError(f"Invalid {codelist_type} record at position {index}")
        code = _first_value(record, _CODE_KEYS)
        label = _first_value(record, _LABEL_KEYS)
        if not code or not label:
            raise ValueError(
                f"{codelist_type} record {index} lacks a code or label"
            )
        normalized.append({
            "code": code,
            "label": label,
            "parent_code": _first_value(record, _PARENT_KEYS),
            "aggregate_type": _first_value(record, _AGGREGATE_TYPE_KEYS),
            "raw": record,
        })
    return normalized


def _read_csv(path: str | Path) -> list[dict[str, str]]:
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def _sha256(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _record_kind(record: dict[str, str]) -> str:
    """Classify only the exact total/list label patterns seen in FBS codelist."""
    aggregate_type = record["aggregate_type"]
    label = record["label"]
    if aggregate_type == "+" and label.endswith("(Total)"):
        return "aggregate_total"
    if aggregate_type == ">" and label.endswith("(List)"):
        return "list_header"
    return "unclassified_codelist_record"


def audit_hierarchy(
    items_path: str | Path,
    itemsagg_path: str | Path,
    reconciliation_path: str | Path,
    roles_path: str | Path,
    relations_path: str | Path,
    *,
    output_dir: str | Path,
) -> dict[str, Any]:
    """Audit codelist record kinds and check provisional edge endpoints."""
    items = _load_payload(items_path, "items")
    itemsagg = _load_payload(itemsagg_path, "itemsagg")
    reconciliation = _read_csv(reconciliation_path)
    roles = _read_csv(roles_path)
    relations = _read_csv(relations_path)

    codelists = {"items": items, "itemsagg": itemsagg}
    records_by_code: dict[str, list[dict[str, Any]]] = defaultdict(list)
    field_counts: dict[str, Counter[str]] = {}
    aggregate_type_counts: Counter[str] = Counter()
    parent_metadata_counts: Counter[str] = Counter()
    kind_counts: Counter[str] = Counter()
    normalized_itemsagg: list[dict[str, str]] = []

    for list_name, records in codelists.items():
        field_counts[list_name] = Counter()
        for source_record in records:
            for field in source_record["raw"]:
                field_counts[list_name][str(field)] += 1
            if list_name == "itemsagg":
                aggregate_type_counts[
                    source_record["aggregate_type"] or "<blank>"
                ] += 1
                parent_metadata_counts[
                    "present" if source_record["parent_code"] else "blank_or_absent"
                ] += 1
            record = {
                "code": source_record["code"],
                "label": source_record["label"],
                "parent_code": source_record["parent_code"],
                "aggregate_type": source_record["aggregate_type"],
                "codelist_type": list_name,
            }
            records_by_code[record["code"]].append(record)
            if list_name == "itemsagg":
                record["record_kind"] = _record_kind(record)
                kind_counts[record["record_kind"]] += 1
                normalized_itemsagg.append(record)

    observed_list_by_code: dict[str, str] = {}
    for row in reconciliation:
        code = (row.get("item_code") or "").strip()
        list_name = (row.get("official_codelist_type") or "").strip()
        if code:
            observed_list_by_code[code] = list_name

    role_by_code = {
        (row.get("item_code") or "").strip(): row
        for row in roles
        if (row.get("item_code") or "").strip()
    }
    aggregate_role_codes = {
        code for code, row in role_by_code.items()
        if row.get("item_role") in {"aggregate", "aggregate_candidate", "grand_total"}
    }

    totals_by_code = {
        row["code"]: row for row in normalized_itemsagg
        if row["record_kind"] == "aggregate_total"
    }
    list_headers = [
        row for row in normalized_itemsagg if row["record_kind"] == "list_header"
    ]
    list_header_pairs = []
    unmatched_list_headers = []
    for header in list_headers:
        paired_code = header["code"][:-1] if header["code"].endswith(">") else ""
        paired_total = totals_by_code.get(paired_code)
        pair = {
            "list_header_code": header["code"],
            "list_header_label": header["label"],
            "paired_total_code": paired_code,
            "paired_total_found": paired_total is not None,
            "paired_total_label": paired_total["label"] if paired_total else "",
        }
        list_header_pairs.append(pair)
        if paired_total is None:
            unmatched_list_headers.append(header["code"])

    aggregate_total_codes = set(totals_by_code)
    aggregate_role_codes_missing_from_totals = sorted(
        aggregate_role_codes - aggregate_total_codes
    )
    totals_without_observed_aggregate_role = sorted(
        aggregate_total_codes - aggregate_role_codes
    )

    candidate_edge_checks = []
    candidate_edge_check_counts: Counter[str] = Counter()
    for edge in relations:
        parent = (edge.get("source_item_code") or "").strip()
        child = (edge.get("target_item_code") or "").strip()
        parent_found = parent in aggregate_total_codes
        child_found = child in aggregate_total_codes
        if not parent_found or not child_found:
            status = "candidate_endpoint_missing_from_aggregate_totals"
        else:
            status = "endpoints_present_parent_metadata_unavailable"
        candidate_edge_check_counts[status] += 1
        candidate_edge_checks.append({
            "parent_code": parent,
            "child_code": child,
            "parent_aggregate_total_found": parent_found,
            "child_aggregate_total_found": child_found,
            "official_parent_metadata_available": False,
            "check_status": status,
            "relation_status": (edge.get("status") or "").strip(),
        })

    unclassified_records = [
        {
            "code": row["code"],
            "label": row["label"],
            "aggregate_type": row["aggregate_type"],
        }
        for row in normalized_itemsagg
        if row["record_kind"] == "unclassified_codelist_record"
    ]

    duplicate_codes = {
        code: sorted({record["codelist_type"] for record in matches})
        for code, matches in records_by_code.items()
        if len(matches) > 1
    }

    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    audit_csv = output / "faostat_fbs_hierarchy_audit.csv"
    fieldnames = [
        "item_code", "official_item", "codelist_type", "aggregate_type",
        "record_kind", "paired_total_code", "observed_codelist_type",
        "observed_item_role", "classification_status", "official_parent_code",
    ]
    rows = []
    for record in normalized_itemsagg:
        paired_code = (
            record["code"][:-1]
            if record["record_kind"] == "list_header"
            and record["code"].endswith(">")
            else ""
        )
        role = role_by_code.get(record["code"], {})
        rows.append({
            "item_code": record["code"],
            "official_item": record["label"],
            "codelist_type": "itemsagg",
            "aggregate_type": record["aggregate_type"],
            "record_kind": record["record_kind"],
            "paired_total_code": paired_code,
            "observed_codelist_type": observed_list_by_code.get(record["code"], ""),
            "observed_item_role": role.get("item_role", ""),
            "classification_status": role.get("classification_status", ""),
            "official_parent_code": record["parent_code"],
        })
    with audit_csv.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(sorted(rows, key=lambda row: row["item_code"]))

    report: dict[str, Any] = {
        "schema_version": 2,
        "audited_at": datetime.now(UTC).isoformat(),
        "inputs": {
            name: {"path": str(path), "sha256": _sha256(path)}
            for name, path in (
                ("items", items_path),
                ("itemsagg", itemsagg_path),
                ("reconciliation", reconciliation_path),
                ("roles", roles_path),
                ("relations", relations_path),
            )
        },
        "codelist_record_counts": {
            "items": len(items), "itemsagg": len(itemsagg)
        },
        "codelist_field_presence": {
            name: dict(sorted(counts.items()))
            for name, counts in field_counts.items()
        },
        "itemsagg_aggregate_type_counts": dict(sorted(aggregate_type_counts.items())),
        "itemsagg_record_kind_counts": dict(sorted(kind_counts.items())),
        "itemsagg_unclassified_records": unclassified_records,
        "itemsagg_parent_metadata_counts": dict(
            sorted(parent_metadata_counts.items())
        ),
        "duplicate_codes_across_or_within_lists": duplicate_codes,
        "aggregate_role_code_count": len(aggregate_role_codes),
        "aggregate_role_codes_missing_from_aggregate_totals": (
            aggregate_role_codes_missing_from_totals
        ),
        "aggregate_total_codes_without_observed_aggregate_role": (
            totals_without_observed_aggregate_role
        ),
        "list_header_count": len(list_headers),
        "list_header_pair_count": len(list_header_pairs),
        "list_header_pairs": list_header_pairs,
        "unmatched_list_header_codes": unmatched_list_headers,
        "candidate_relation_count": len(relations),
        "candidate_parent_check_counts": dict(
            sorted(candidate_edge_check_counts.items())
        ),
        "candidate_edge_checks": candidate_edge_checks,
        "interpretation": [
            "The exact '+' plus '(Total)' and '>' plus '(List)' patterns are classified as aggregate totals and list headers respectively.",
            "List-header records are codelist metadata, not additional observed commodity items or aggregate totals.",
            "The '0' aggregate_type and any unrecognized label patterns remain unclassified.",
            "A matching list-header suffix and total code establishes a codelist pair, not the membership of the list's child items.",
            "No parent-child relation is promoted to validated by this audit.",
            "Do not use provisional edges or aggregate candidates in validated disjoint sums.",
        ],
        "output_csv": str(audit_csv),
    }
    (output / "faostat_fbs_hierarchy_audit.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("items_codelist")
    parser.add_argument("itemsagg_codelist")
    parser.add_argument("reconciliation_csv")
    parser.add_argument("item_roles_csv")
    parser.add_argument("candidate_relations_csv")
    parser.add_argument("--output-dir", default="data/derived/food_balance_hierarchy_audit")
    args = parser.parse_args()
    report = audit_hierarchy(
        args.items_codelist,
        args.itemsagg_codelist,
        args.reconciliation_csv,
        args.item_roles_csv,
        args.candidate_relations_csv,
        output_dir=args.output_dir,
    )
    print(f"Codelist records: {report['codelist_record_counts']}")
    print(f"itemsagg record kinds: {report['itemsagg_record_kind_counts']}")
    print(f"List-header pairs: {report['list_header_pair_count']}")
    print(
        "Aggregate-role codes missing from aggregate totals: "
        f"{len(report['aggregate_role_codes_missing_from_aggregate_totals'])}"
    )
    print(f"Candidate edge checks: {report['candidate_parent_check_counts']}")
    print(f"Report: {args.output_dir}/faostat_fbs_hierarchy_audit.json")


if __name__ == "__main__":
    main()
