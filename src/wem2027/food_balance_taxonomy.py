"""Reconcile observed Food Balances codes with official FAOSTAT item codelists.

FAOSTAT exposes item and aggregate-item codelists separately. This module
reconciles against both without assuming that either list alone is complete.
It does not infer CPC/FCL correspondences or processing relations.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

SOURCE_ID = "FAOSTAT_FOOD_BALANCES_ITEM_CODES"
API_BASE_URL = "https://faostatservices.fao.org/api/v1/en/codes"
PROFILE_REQUIRED = {"item_code", "item", "record_count"}
CODE_KEYS = ("code", "item_code", "id", "Code", "Item Code")
LABEL_KEYS = ("label", "description", "name", "item", "Item", "Description", "Label")


def _first_value(row: dict[str, Any], keys: tuple[str, ...]) -> str:
    for key in keys:
        value = row.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def _records_from_payload(
    payload: Any, *, codelist_type: str = "items"
) -> list[dict[str, str]]:
    """Normalize a FAOSTAT API codelist response while retaining source fields."""
    if codelist_type not in {"items", "itemsagg"}:
        raise ValueError("codelist_type must be 'items' or 'itemsagg'")
    if isinstance(payload, list):
        records = payload
    elif isinstance(payload, dict):
        records = None
        for key in ("data", "items", "codes", "result", "results"):
            candidate = payload.get(key)
            if isinstance(candidate, list):
                records = candidate
                break
        if records is None:
            raise ValueError("FAOSTAT codelist JSON has no recognized record list")
    else:
        raise TypeError("FAOSTAT codelist JSON must be an object or array")

    normalized: list[dict[str, str]] = []
    for index, record in enumerate(records, start=1):
        if not isinstance(record, dict):
            raise TypeError(f"Invalid codelist record at position {index}")
        code = _first_value(record, CODE_KEYS)
        label = _first_value(record, LABEL_KEYS)
        if not code or not label:
            raise ValueError(f"Codelist record {index} lacks a code or label")
        normalized.append({
            "item_code": code,
            "official_item": label,
            "official_description": _first_value(
                record, ("definition", "long_description", "Definition")
            ),
            "parent_code": _first_value(
                record, ("parent", "parent_code", "parentCode")
            ),
            "aggregate_type": _first_value(
                record, ("aggregate_type", "aggregateType", "Aggregate Type")
            ),
            "codelist_type": codelist_type,
            "source_record": json.dumps(record, ensure_ascii=False, sort_keys=True),
        })
    if not normalized:
        raise ValueError(f"FAOSTAT {codelist_type} codelist contains no records")
    return normalized


def load_official_codelist(
    path: str | Path, *, codelist_type: str = "items"
) -> list[dict[str, str]]:
    """Load a saved JSON response from one official FAOSTAT codelist endpoint."""
    payload = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    return _records_from_payload(payload, codelist_type=codelist_type)


def _sha256(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def reconcile_item_codes(
    profile_path: str | Path,
    codelist_path: str | Path,
    *,
    output_dir: str | Path,
    aggregate_codelist_path: str | Path | None = None,
) -> dict[str, Any]:
    """Reconcile each observed item against items and optionally itemsagg."""
    profile_file = Path(profile_path)
    item_codelist_file = Path(codelist_path)
    aggregate_file = (
        Path(aggregate_codelist_path) if aggregate_codelist_path else None
    )
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)

    with profile_file.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not PROFILE_REQUIRED.issubset(reader.fieldnames or set()):
            raise ValueError("Profile item CSV is missing required columns")
        observed: dict[str, dict[str, str]] = {}
        for row in reader:
            code = (row.get("item_code") or "").strip()
            label = (row.get("item") or "").strip()
            if not code or not label:
                raise ValueError("Profile contains an empty item code or label")
            if code in observed and observed[code]["item"] != label:
                raise ValueError(f"Observed item code {code!r} has multiple labels")
            observed[code] = {
                "item": label,
                "record_count": str(int(row["record_count"])),
            }

    official_records = load_official_codelist(item_codelist_file)
    if aggregate_file:
        official_records.extend(
            load_official_codelist(aggregate_file, codelist_type="itemsagg")
        )

    official_by_code: dict[str, list[dict[str, str]]] = {}
    for record in official_records:
        official_by_code.setdefault(record["item_code"], []).append(record)

    rows: list[dict[str, str]] = []
    status_counts: Counter[str] = Counter()
    for code, observed_row in sorted(observed.items()):
        candidates = official_by_code.get(code, [])
        official_label = ""
        description = ""
        parent_code = ""
        aggregate_type = ""
        codelist_types = ";".join(sorted({r["codelist_type"] for r in candidates}))
        if not candidates:
            status = "not_found_in_official_codelists"
            notes = "Retain source observation; investigate domain or release mismatch."
        elif len(candidates) > 1:
            status = "duplicate_code_in_official_codelists"
            official_label = " | ".join(
                sorted({item["official_item"] for item in candidates})
            )
            notes = (
                "Code occurs more than once across official codelists; "
                "manual review required."
            )
        else:
            candidate = candidates[0]
            official_label = candidate["official_item"]
            description = candidate["official_description"]
            parent_code = candidate["parent_code"]
            aggregate_type = candidate["aggregate_type"]
            if observed_row["item"].casefold() == official_label.casefold():
                status = "code_and_label_match"
                notes = "Exact code and case-insensitive label match."
            else:
                status = "code_match_label_differs"
                notes = (
                    "Code matches; label differs. Preserve both labels and "
                    "review release/version."
                )
        status_counts[status] += 1
        rows.append({
            "item_code": code,
            "observed_item": observed_row["item"],
            "record_count": observed_row["record_count"],
            "official_item": official_label,
            "official_description": description,
            "official_parent_code": parent_code,
            "official_aggregate_type": aggregate_type,
            "official_codelist_type": codelist_types,
            "reconciliation_status": status,
            "source_id": SOURCE_ID,
            "source_version": (
                "FAOSTAT API live codelist; retrieval timestamp recorded per run"
            ),
            "source_url": (
                f"{API_BASE_URL}/items/FBS/; "
                f"{API_BASE_URL}/itemsagg/FBS/"
                if aggregate_file
                else f"{API_BASE_URL}/items/FBS/"
            ),
            "notes": notes,
        })

    output_csv = destination / "faostat_item_code_reconciliation.csv"
    fieldnames = list(rows[0]) if rows else [
        "item_code", "observed_item", "record_count", "official_item",
        "official_description", "official_parent_code", "official_aggregate_type",
        "official_codelist_type", "reconciliation_status", "source_id",
        "source_version", "source_url", "notes",
    ]
    with output_csv.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    type_counts = Counter(record["codelist_type"] for record in official_records)
    report = {
        "schema_version": 2,
        "reconciled_at": datetime.now(UTC).isoformat(),
        "source_id": SOURCE_ID,
        "source_version": "FAOSTAT API live codelists; retrieval timestamp recorded per run",
        "profile_file": str(profile_file),
        "profile_sha256": _sha256(profile_file),
        "item_codelist_file": str(item_codelist_file),
        "item_codelist_sha256": _sha256(item_codelist_file),
        "aggregate_codelist_file": str(aggregate_file) if aggregate_file else None,
        "aggregate_codelist_sha256": _sha256(aggregate_file) if aggregate_file else None,
        "observed_item_code_count": len(observed),
        "official_codelist_record_count": len(official_records),
        "official_codelist_counts": dict(sorted(type_counts.items())),
        "status_counts": dict(sorted(status_counts.items())),
        "unmatched_item_codes": [
            row["item_code"] for row in rows
            if row["reconciliation_status"] != "code_and_label_match"
        ],
        "interpretation": [
            "The items and itemsagg codelists are reconciled as separate official lists.",
            "A code appearing in both lists is reported as ambiguous for manual review.",
            "A code and label match does not establish a product hierarchy or leaf status.",
            "This does not establish CPC, FCL, fisheries, or processing correspondences.",
            "No unmatched code is silently assigned to a product category.",
        ],
        "output_csv": str(output_csv),
    }
    (destination / "faostat_item_code_reconciliation.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile_items", help="food_balance_items.csv from the profiler")
    parser.add_argument("official_codelist", help="Saved FAOSTAT items codelist JSON")
    parser.add_argument(
        "--aggregate-codelist",
        help="Optional saved FAOSTAT itemsagg codelist JSON",
    )
    parser.add_argument("--output-dir", default="data/derived/food_balance_taxonomy")
    args = parser.parse_args()
    report = reconcile_item_codes(
        args.profile_items,
        args.official_codelist,
        aggregate_codelist_path=args.aggregate_codelist,
        output_dir=args.output_dir,
    )
    print(
        f"Reconciled {report['observed_item_code_count']} observed item codes; "
        f"statuses: {report['status_counts']}"
    )
    print(f"Official codelist records: {report['official_codelist_counts']}")
    print(f"Report: {Path(args.output_dir) / 'faostat_item_code_reconciliation.json'}")


if __name__ == "__main__":
    main()
