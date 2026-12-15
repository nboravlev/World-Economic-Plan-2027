"""Inspect FAOSTAT FBS list metadata without inferring hierarchy semantics.

The FAOSTAT dimension-codelist endpoint documents a show_lists parameter.
This probe compares its true/false responses and reports structural differences.
It deliberately does not interpret list membership or promote product relations.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_CODE_KEYS = ("code", "item_code", "id", "Code", "Item Code")
_MEMBERSHIP_HINTS = ("list", "member", "parent", "group", "class")


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _load_records(path: Path) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    payload = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise ValueError(f"{path} must contain a JSON object with a data array")
    records = payload["data"]
    if not records or any(not isinstance(record, dict) for record in records):
        raise ValueError(f"{path} data must be a non-empty array of objects")
    metadata = payload.get("metadata")
    return records, metadata if isinstance(metadata, dict) else {}


def _flatten_fields(value: Any, prefix: str = "") -> dict[str, Any]:
    flattened: dict[str, Any] = {}
    if isinstance(value, dict):
        for key, child in value.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            flattened[path] = child
            if isinstance(child, dict):
                flattened.update(_flatten_fields(child, path))
            elif isinstance(child, list):
                for item in child:
                    if isinstance(item, dict):
                        flattened.update(_flatten_fields(item, f"{path}[]"))
    return flattened


def _field_inventory(records: list[dict[str, Any]]) -> dict[str, Any]:
    presence: Counter[str] = Counter()
    types: dict[str, Counter[str]] = {}
    examples: dict[str, list[Any]] = {}
    for record in records:
        for field, value in _flatten_fields(record).items():
            presence[field] += 1
            types.setdefault(field, Counter())[type(value).__name__] += 1
            if field not in examples and value is not None:
                examples[field] = []
            if value is not None and len(examples.get(field, [])) < 3:
                serialized = json.loads(json.dumps(value, ensure_ascii=False))
                if serialized not in examples[field]:
                    examples[field].append(serialized)
    return {
        field: {
            "present_count": presence[field],
            "types": dict(sorted(types[field].items())),
            "examples": examples.get(field, []),
        }
        for field in sorted(presence)
    }


def _code_index(records: list[dict[str, Any]]) -> tuple[dict[str, dict[str, Any]], list[str]]:
    index: dict[str, dict[str, Any]] = {}
    duplicates: list[str] = []
    for record in records:
        code = next(
            (
                str(record[key]).strip()
                for key in _CODE_KEYS
                if record.get(key) is not None and str(record[key]).strip()
            ),
            "",
        )
        if not code:
            continue
        if code in index:
            duplicates.append(code)
        else:
            index[code] = record
    return index, sorted(set(duplicates))


def compare_list_metadata(
    with_lists_path: str | Path,
    without_lists_path: str | Path,
) -> dict[str, Any]:
    """Compare two saved responses from the FAOSTAT dimension-codelist endpoint."""
    with_path = Path(with_lists_path)
    without_path = Path(without_lists_path)
    with_records, with_metadata = _load_records(with_path)
    without_records, without_metadata = _load_records(without_path)

    with_index, with_duplicates = _code_index(with_records)
    without_index, without_duplicates = _code_index(without_records)
    common_codes = sorted(set(with_index) & set(without_index))
    added_codes = sorted(set(with_index) - set(without_index))
    removed_codes = sorted(set(without_index) - set(with_index))

    changed_fields: Counter[str] = Counter()
    changed_examples = []
    for code in common_codes:
        left = _flatten_fields(with_index[code])
        right = _flatten_fields(without_index[code])
        missing = object()
        differences = sorted(
            field for field in set(left) | set(right)
            if left.get(field, missing) != right.get(field, missing)
        )
        if differences:
            changed_fields.update(differences)
            if len(changed_examples) < 20:
                changed_examples.append({"code": code, "changed_fields": differences})

    with_inventory = _field_inventory(with_records)
    without_inventory = _field_inventory(without_records)
    candidate_fields = sorted(
        field
        for field in set(with_inventory) | set(without_inventory)
        if any(hint in field.casefold() for hint in _MEMBERSHIP_HINTS)
    )

    return {
        "schema_version": 1,
        "compared_at": datetime.now(UTC).isoformat(),
        "endpoint": "GET /api/v1/en/codes/items/FBS?show_lists={true|false}",
        "with_lists": {
            "path": str(with_path),
            "sha256": _sha256(with_path),
            "record_count": len(with_records),
            "metadata": with_metadata,
            "field_inventory": with_inventory,
            "duplicate_codes": with_duplicates,
        },
        "without_lists": {
            "path": str(without_path),
            "sha256": _sha256(without_path),
            "record_count": len(without_records),
            "metadata": without_metadata,
            "field_inventory": without_inventory,
            "duplicate_codes": without_duplicates,
        },
        "comparison": {
            "unique_code_count_with_lists": len(with_index),
            "unique_code_count_without_lists": len(without_index),
            "common_code_count": len(common_codes),
            "codes_added_when_lists_enabled": added_codes,
            "codes_removed_when_lists_enabled": removed_codes,
            "changed_field_counts": dict(sorted(changed_fields.items())),
            "changed_record_examples": changed_examples,
            "candidate_membership_field_names": candidate_fields,
        },
        "interpretation": [
            "Field names and value examples are structural diagnostics only.",
            "A field name containing list, member, parent, group or class is not proof of hierarchy semantics.",
            "Differences between show_lists responses must be interpreted against FAOSTAT documentation before use.",
            "No parent-child relation, list membership or additive aggregation is validated by this probe.",
        ],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("with_lists_json", help="Response saved with show_lists=true")
    parser.add_argument("without_lists_json", help="Response saved with show_lists=false")
    parser.add_argument(
        "--output",
        default="data/derived/food_balance_list_metadata_probe.json",
    )
    args = parser.parse_args()
    report = compare_list_metadata(args.with_lists_json, args.without_lists_json)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    comparison = report["comparison"]
    print(
        "Records (show_lists=true/false): "
        f"{report['with_lists']['record_count']}/"
        f"{report['without_lists']['record_count']}"
    )
    print(f"Common unique codes: {comparison['common_code_count']}")
    print(
        "Codes added/removed: "
        f"{len(comparison['codes_added_when_lists_enabled'])}/"
        f"{len(comparison['codes_removed_when_lists_enabled'])}"
    )
    print(f"Changed fields: {comparison['changed_field_counts']}")
    print(
        "Candidate field names (unverified): "
        f"{comparison['candidate_membership_field_names']}"
    )
    print(f"Report: {output}")


if __name__ == "__main__":
    main()
