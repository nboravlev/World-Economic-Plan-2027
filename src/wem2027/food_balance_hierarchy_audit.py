"""Audit FAOSTAT FBS aggregate codelist metadata against provisional hierarchy.

This is an evidence audit only: it never promotes provisional relations or item
roles to validated status.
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


def audit_hierarchy(
    items_path: str | Path,
    itemsagg_path: str | Path,
    reconciliation_path: str | Path,
    roles_path: str | Path,
    relations_path: str | Path,
    *,
    output_dir: str | Path,
) -> dict[str, Any]:
    """Compare official codelist metadata with observed roles and candidate edges."""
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

    for list_name, records in codelists.items():
        field_counts[list_name] = Counter()
        for record in records:
            for field in record["raw"]:
                field_counts[list_name][str(field)] += 1
            if list_name == "itemsagg":
                aggregate_type_counts[record["aggregate_type"] or "<blank>"] += 1
                parent_metadata_counts[
                    "present" if record["parent_code"] else "blank_or_absent"
                ] += 1
            records_by_code[record["code"]].append({
                **record,
                "codelist_type": list_name,
            })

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
    candidate_parents_by_child: dict[str, set[str]] = defaultdict(set)
    for edge in relations:
        parent = (edge.get("source_item_code") or "").strip()
        child = (edge.get("target_item_code") or "").strip()
        if parent and child:
            candidate_parents_by_child[child].add(parent)

    audit_rows: list[dict[str, str]] = []
    parent_check_counts: Counter[str] = Counter()
    for list_name, records in codelists.items():
        for record in records:
            code = record["code"]
            role = role_by_code.get(code, {})
            candidate_parents = sorted(candidate_parents_by_child.get(code, set()))
            if not candidate_parents:
                parent_check = "no_candidate_edge"
            elif not record["parent_code"]:
                parent_check = "official_parent_metadata_unavailable"
            elif record["parent_code"] in candidate_parents:
                parent_check = "official_parent_matches_candidate"
            else:
                parent_check = "official_parent_conflicts_with_candidate"
            parent_check_counts[parent_check] += 1
            audit_rows.append({
                "item_code": code,
                "official_item": record["label"],
                "codelist_type": list_name,
                "aggregate_type": record["aggregate_type"],
                "official_parent_code": record["parent_code"],
                "observed_codelist_type": observed_list_by_code.get(code, ""),
                "observed_item_role": role.get("item_role", ""),
                "classification_status": role.get("classification_status", ""),
                "candidate_parent_codes": ";".join(candidate_parents),
                "parent_check": parent_check,
            })

    duplicate_codes = {
        code: sorted({record["codelist_type"] for record in matches})
        for code, matches in records_by_code.items()
        if len(matches) > 1
    }
    aggregate_role_codes = {
        code for code, row in role_by_code.items()
        if row.get("item_role") in {"aggregate", "aggregate_candidate", "grand_total"}
    }
    itemsagg_codes = {record["code"] for record in itemsagg}
    aggregate_role_missing_from_itemsagg = sorted(aggregate_role_codes - itemsagg_codes)
    itemsagg_without_aggregate_role = sorted(itemsagg_codes - aggregate_role_codes)

    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    audit_csv = output / "faostat_fbs_hierarchy_audit.csv"
    fieldnames = [
        "item_code", "official_item", "codelist_type", "aggregate_type",
        "official_parent_code", "observed_codelist_type", "observed_item_role",
        "classification_status", "candidate_parent_codes", "parent_check",
    ]
    with audit_csv.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(sorted(audit_rows, key=lambda row: (
            row["codelist_type"], row["item_code"]
        )))

    report: dict[str, Any] = {
        "schema_version": 1,
        "audited_at": datetime.now(UTC).isoformat(),
        "inputs": {
            "items": {"path": str(items_path), "sha256": _sha256(items_path)},
            "itemsagg": {"path": str(itemsagg_path), "sha256": _sha256(itemsagg_path)},
            "reconciliation": {
                "path": str(reconciliation_path),
                "sha256": _sha256(reconciliation_path),
            },
            "roles": {"path": str(roles_path), "sha256": _sha256(roles_path)},
            "relations": {
                "path": str(relations_path), "sha256": _sha256(relations_path)
            },
        },
        "codelist_record_counts": {
            "items": len(items), "itemsagg": len(itemsagg)
        },
        "codelist_field_presence": {
            name: dict(sorted(counts.items()))
            for name, counts in field_counts.items()
        },
        "itemsagg_aggregate_type_counts": dict(sorted(aggregate_type_counts.items())),
        "itemsagg_parent_metadata_counts": dict(
            sorted(parent_metadata_counts.items())
        ),
        "duplicate_codes_across_or_within_lists": duplicate_codes,
        "aggregate_role_code_count": len(aggregate_role_codes),
        "aggregate_role_codes_missing_from_itemsagg": (
            aggregate_role_missing_from_itemsagg
        ),
        "itemsagg_codes_without_aggregate_role": itemsagg_without_aggregate_role,
        "candidate_relation_count": len(relations),
        "candidate_parent_check_counts": dict(sorted(parent_check_counts.items())),
        "interpretation": [
            "This report is diagnostic and does not change item roles or relation statuses.",
            "aggregate_type values are reported verbatim; no undocumented meaning is assigned.",
            "A parent-code match is evidence for an edge only if FAOSTAT documents that field's semantics and release scope.",
            "Missing parent metadata does not disprove a candidate relation.",
            "Codelist membership alone does not establish a leaf, disjoint membership, or additive compatibility.",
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
    print(
        "itemsagg aggregate_type values: "
        f"{report['itemsagg_aggregate_type_counts']}"
    )
    print(
        "itemsagg parent metadata: "
        f"{report['itemsagg_parent_metadata_counts']}"
    )
    print(
        "Aggregate-role codes missing from itemsagg: "
        f"{len(report['aggregate_role_codes_missing_from_itemsagg'])}"
    )
    print(f"Candidate parent checks: {report['candidate_parent_check_counts']}")
    print(f"Report: {args.output_dir}/faostat_fbs_hierarchy_audit.json")


if __name__ == "__main__":
    main()
