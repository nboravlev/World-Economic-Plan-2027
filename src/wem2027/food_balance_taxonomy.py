"""Reconcile observed Food Balances item codes with the official FAOSTAT codelist.

The FAOSTAT codelist is authoritative for the domain's own identifiers and labels.
This module does not infer CPC/FCL correspondences or product-processing relations.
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
SOURCE_VERSION = "FAOSTAT API live codelist; retrieval timestamp recorded per run"
SOURCE_URL = "https://faostatservices.fao.org/api/v1/en/codes/FBS/items/"
PROFILE_REQUIRED = {"item_code", "item", "record_count"}
CODE_KEYS = ("code", "item_code", "id", "Code", "Item Code")
LABEL_KEYS = ("label", "description", "name", "item", "Item", "Description", "Label")


def _first_value(row: dict[str, Any], keys: tuple[str, ...]) -> str:
    for key in keys:
        value = row.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""


def _records_from_payload(payload: Any) -> list[dict[str, Any]]:
    """Accept the FAOSTAT API's list payload and common wrapped list responses."""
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
        raise ValueError("FAOSTAT codelist JSON must be an object or array")
    normalized = []
    for index, record in enumerate(records, start=1):
        if not isinstance(record, dict):
            raise ValueError(f"Invalid codelist record at position {index}")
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
            "parent_code": _first_value(record, ("parent", "parent_code", "parentCode")),
            "source_record": json.dumps(record, ensure_ascii=False, sort_keys=True),
        })
    if not normalized:
        raise ValueError("FAOSTAT codelist contains no records")
    return normalized


def load_official_codelist(path: str | Path) -> list[dict[str, str]]:
    """Load a saved JSON response from the official FAOSTAT item codelist endpoint."""
    payload = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    return _records_from_payload(payload)


def reconcile_item_codes(
    profile_path: str | Path,
    codelist_path: str | Path,
    *,
    output_dir: str | Path,
) -> dict[str, Any]:
    """Create a one-row-per-observed-code reconciliation and provenance report."""
    profile_file = Path(profile_path)
    codelist_file = Path(codelist_path)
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

    official_records = load_official_codelist(codelist_file)
    official_by_code: dict[str, list[dict[str, str]]] = {}
    for record in official_records:
        official_by_code.setdefault(record["item_code"], []).append(record)

    rows: list[dict[str, str]] = []
    status_counts: Counter[str] = Counter()
    for code, observed_row in sorted(observed.items()):
        candidates = official_by_code.get(code, [])
        if not candidates:
            status = "not_found_in_official_codelist"
            official_label = ""
            description = ""
            parent_code = ""
            notes = "Retain source observation; investigate domain/version mismatch."
        elif len(candidates) > 1:
            status = "duplicate_code_in_official_codelist"
            official_label = " | ".join(sorted({item["official_item"] for item in candidates}))
            description = ""
            parent_code = ""
            notes = "Official codelist contains multiple records for this code; manual review required."
        else:
            candidate = candidates[0]
            official_label = candidate["official_item"]
            description = candidate["official_description"]
            parent_code = candidate["parent_code"]
            if observed_row["item"].casefold() == official_label.casefold():
                status = "code_and_label_match"
                notes = "Exact code and case-insensitive label match."
            else:
                status = "code_match_label_differs"
                notes = "Code matches; label differs. Preserve both labels and review release/version."
        status_counts[status] += 1
        rows.append({
            "item_code": code,
            "observed_item": observed_row["item"],
            "record_count": observed_row["record_count"],
            "official_item": official_label,
            "official_description": description,
            "official_parent_code": parent_code,
            "reconciliation_status": status,
            "source_id": SOURCE_ID,
            "source_version": SOURCE_VERSION,
            "source_url": SOURCE_URL,
            "notes": notes,
        })

    output_csv = destination / "faostat_item_code_reconciliation.csv"
    fieldnames = list(rows[0])
    with output_csv.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    def digest(path: Path) -> str:
        hasher = hashlib.sha256()
        with path.open("rb") as stream:
            for chunk in iter(lambda: stream.read(1024 * 1024), b""):
                hasher.update(chunk)
        return hasher.hexdigest()

    report = {
        "schema_version": 1,
        "reconciled_at": datetime.now(UTC).isoformat(),
        "source_id": SOURCE_ID,
        "source_version": SOURCE_VERSION,
        "source_url": SOURCE_URL,
        "profile_file": str(profile_file),
        "profile_sha256": digest(profile_file),
        "official_codelist_file": str(codelist_file),
        "official_codelist_sha256": digest(codelist_file),
        "observed_item_code_count": len(observed),
        "official_codelist_record_count": len(official_records),
        "status_counts": dict(sorted(status_counts.items())),
        "unmatched_item_codes": [
            row["item_code"] for row in rows
            if row["reconciliation_status"] != "code_and_label_match"
        ],
        "interpretation": [
            "This reconciles FAOSTAT Food Balances item identifiers and labels only.",
            "It does not establish CPC, FCL, fisheries, hierarchy, aggregate-membership, or processing correspondences.",
            "A code match is not proof that two classification systems are equivalent.",
            "No unmatched code is silently assigned to a product category.",
        ],
        "output_csv": str(output_csv),
    }
    report_path = destination / "faostat_item_code_reconciliation.json"
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile_items", help="food_balance_items.csv from the profiler")
    parser.add_argument("official_codelist", help="Saved JSON response from FAOSTAT API")
    parser.add_argument("--output-dir", default="data/derived/food_balance_taxonomy")
    args = parser.parse_args()
    report = reconcile_item_codes(
        args.profile_items, args.official_codelist, output_dir=args.output_dir
    )
    print(
        f"Reconciled {report['observed_item_code_count']} observed item codes; "
        f"statuses: {report['status_counts']}"
    )
    print(f"Report: {Path(args.output_dir) / 'faostat_item_code_reconciliation.json'}")


if __name__ == "__main__":
    main()
