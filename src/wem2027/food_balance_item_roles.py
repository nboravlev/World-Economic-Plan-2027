"""Classify observed FAOSTAT Food Balances item roles conservatively.

Only an explicitly validated leaf item may enter a disjoint commodity sum.
Unverified broad groups remain aggregate candidates; codelist membership alone
never promotes an item to a leaf.
"""
from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

ItemRole = Literal["leaf", "aggregate", "aggregate_candidate", "grand_total", "unclassified"]
RoleStatus = Literal["validated", "provisional"]

_ROLE_VALUES = {"leaf", "aggregate", "aggregate_candidate", "grand_total", "unclassified"}
_STATUS_VALUES = {"validated", "provisional"}
_REQUIRED_ROLE_COLUMNS = {
    "item_code", "observed_item", "item_role", "classification_status",
    "evidence_basis", "source_id", "source_url", "notes",
}
_REQUIRED_PROFILE_COLUMNS = {"item_code", "item", "record_count"}


@dataclass(frozen=True)
class ItemRoleRecord:
    item_code: str
    observed_item: str
    item_role: ItemRole
    classification_status: RoleStatus
    evidence_basis: str
    source_id: str
    source_url: str
    notes: str


def load_item_role_registry(path: str | Path) -> dict[str, ItemRoleRecord]:
    """Load an explicit, provenance-bearing item-role registry."""
    registry: dict[str, ItemRoleRecord] = {}
    with Path(path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        missing = _REQUIRED_ROLE_COLUMNS - set(reader.fieldnames or ())
        if missing:
            raise ValueError(
                f"Item-role registry is missing columns: {', '.join(sorted(missing))}"
            )
        for row_number, row in enumerate(reader, start=2):
            code = (row.get("item_code") or "").strip()
            label = (row.get("observed_item") or "").strip()
            role = (row.get("item_role") or "").strip()
            status = (row.get("classification_status") or "").strip()
            if not code or not label:
                raise ValueError(f"Missing item code or label in registry row {row_number}")
            if role not in _ROLE_VALUES:
                raise ValueError(f"Unsupported item_role {role!r} in row {row_number}")
            if status not in _STATUS_VALUES:
                raise ValueError(
                    f"Unsupported classification_status {status!r} in row {row_number}"
                )
            if role == "grand_total" and status != "validated":
                raise ValueError("grand_total records must be validated")
            if role == "aggregate" and status != "validated":
                raise ValueError("aggregate records must be validated")
            if role == "leaf" and status != "validated":
                raise ValueError("leaf records must be validated before use")
            if code in registry:
                raise ValueError(f"Duplicate item code {code!r} in role registry")
            registry[code] = ItemRoleRecord(
                item_code=code,
                observed_item=label,
                item_role=role,  # type: ignore[arg-type]
                classification_status=status,  # type: ignore[arg-type]
                evidence_basis=(row.get("evidence_basis") or "").strip(),
                source_id=(row.get("source_id") or "").strip(),
                source_url=(row.get("source_url") or "").strip(),
                notes=(row.get("notes") or "").strip(),
            )
    return registry


def is_eligible_for_disjoint_leaf_sum(
    item_role: str, classification_status: str
) -> bool:
    """Fail closed: only validated leaves may enter a disjoint product sum."""
    return item_role == "leaf" and classification_status == "validated"


def classify_profile(
    profile_path: str | Path,
    role_registry_path: str | Path,
    *,
    output_dir: str | Path,
) -> dict[str, object]:
    """Classify every observed profile code; unspecified codes remain unclassified."""
    registry = load_item_role_registry(role_registry_path)
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)

    classified: list[dict[str, str | bool]] = []
    seen_codes: set[str] = set()
    with Path(profile_path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        missing = _REQUIRED_PROFILE_COLUMNS - set(reader.fieldnames or ())
        if missing:
            raise ValueError(
                f"Profile is missing columns: {', '.join(sorted(missing))}"
            )
        for row_number, row in enumerate(reader, start=2):
            code = (row.get("item_code") or "").strip()
            label = (row.get("item") or "").strip()
            if not code or not label:
                raise ValueError(f"Missing item code or label in profile row {row_number}")
            if code in seen_codes:
                raise ValueError(f"Duplicate item code {code!r} in profile")
            seen_codes.add(code)
            record = registry.get(code)
            if record and record.observed_item.casefold() != label.casefold():
                raise ValueError(
                    f"Registry label mismatch for item {code}: "
                    f"{record.observed_item!r} != {label!r}"
                )
            role = record.item_role if record else "unclassified"
            status = record.classification_status if record else "provisional"
            classified.append({
                "item_code": code,
                "observed_item": label,
                "record_count": str(int(row["record_count"])),
                "item_role": role,
                "classification_status": status,
                "eligible_for_disjoint_leaf_sum": is_eligible_for_disjoint_leaf_sum(
                    role, status
                ),
                "evidence_basis": record.evidence_basis if record else "",
                "source_id": record.source_id if record else "",
                "source_url": record.source_url if record else "",
                "notes": record.notes if record else (
                    "No explicit role assignment; do not treat as a leaf by default."
                ),
            })

    observed_codes = {row["item_code"] for row in classified}
    unused_registry_codes = sorted(set(registry) - observed_codes)
    status_counts = Counter(str(row["item_role"]) for row in classified)
    output_csv = destination / "faostat_item_role_classification.csv"
    fieldnames = list(classified[0]) if classified else [
        "item_code", "observed_item", "record_count", "item_role",
        "classification_status", "eligible_for_disjoint_leaf_sum",
        "evidence_basis", "source_id", "source_url", "notes",
    ]
    with output_csv.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(classified)

    report: dict[str, object] = {
        "schema_version": 1,
        "observed_item_code_count": len(classified),
        "role_counts": dict(sorted(status_counts.items())),
        "eligible_for_disjoint_leaf_sum_count": sum(
            bool(row["eligible_for_disjoint_leaf_sum"]) for row in classified
        ),
        "unclassified_item_codes": [
            str(row["item_code"]) for row in classified
            if row["item_role"] == "unclassified"
        ],
        "unused_registry_codes": unused_registry_codes,
        "interpretation": [
            "Only validated leaf records are eligible for disjoint commodity sums.",
            "aggregate_candidate is a provisional exclusion, not a confirmed hierarchy edge.",
            "Unclassified codes remain in the inventory and are not assumed to be leaves.",
            "No parent-child membership or product-processing relation is inferred.",
        ],
        "output_csv": str(output_csv),
    }
    (destination / "faostat_item_role_classification.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile_items", help="food_balance_items.csv from the profiler")
    parser.add_argument("role_registry", help="Versioned item-role registry CSV")
    parser.add_argument("--output-dir", default="data/derived/food_balance_item_roles")
    args = parser.parse_args()
    report = classify_profile(
        args.profile_items, args.role_registry, output_dir=args.output_dir
    )
    print(
        f"Classified {report['observed_item_code_count']} observed item codes; "
        f"roles: {report['role_counts']}"
    )
    print(
        "Eligible validated leaves: "
        f"{report['eligible_for_disjoint_leaf_sum_count']}"
    )
    print(f"Report: {args.output_dir}/faostat_item_role_classification.json")


if __name__ == "__main__":
    main()
