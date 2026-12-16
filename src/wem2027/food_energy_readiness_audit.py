"""Audit FAOSTAT Grand Total food-energy candidates from the raw bulk CSV.

This is a data-readiness audit, not a calorie-balance calculation. It preserves
all element codes and units found for the selected item and does not infer
which element is the food-energy indicator.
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

DEFAULT_ITEM_CODE = "2901"
DEFAULT_TARGET_YEAR = 2024

RAW_COLUMNS = {
    "area_code": "Area Code (M49)",
    "area": "Area",
    "item_code": "Item Code",
    "item": "Item",
    "element_code": "Element Code",
    "element": "Element",
    "year": "Year",
    "unit": "Unit",
    "value": "Value",
    "flag": "Flag",
    "flag_description": "Flag Description",
    "note": "Note",
}


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _normalize_m49(raw_code: str, row_number: int) -> str:
    code = raw_code.strip().removeprefix("'").strip()
    if not code.isdigit():
        raise ValueError(
            f"Invalid Area Code (M49) at CSV row {row_number}: {raw_code!r}"
        )
    return f"{int(code):03d}"


def _counter_text(counter: Counter[str]) -> str:
    return json.dumps(dict(sorted(counter.items())), ensure_ascii=False)


def audit_food_energy_candidates(
    input_path: str | Path,
    *,
    output_dir: str | Path,
    item_code: str = DEFAULT_ITEM_CODE,
    target_year: int = DEFAULT_TARGET_YEAR,
) -> dict[str, Any]:
    """Scan raw FAOSTAT rows for one item and summarize every element/unit."""
    source = Path(input_path)
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)

    if not item_code.strip():
        raise ValueError("item_code must not be empty")
    if isinstance(target_year, bool) or not isinstance(target_year, int):
        raise TypeError("target_year must be an integer")

    groups: dict[tuple[str, str, str], dict[str, Any]] = {}
    yearly: dict[tuple[str, str, str, int], dict[str, Any]] = {}
    area_names: dict[str, set[str]] = defaultdict(set)
    duplicate_keys: Counter[tuple[str, str, str, int, str]] = Counter()
    item_names: Counter[str] = Counter()
    total_item_rows = 0
    target_year_rows = 0
    target_year_blank_values = 0
    min_year: int | None = None
    max_year: int | None = None
    target_rows_path = destination / "food_energy_candidate_target_year_rows.csv"

    with source.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required_columns = set(RAW_COLUMNS.values()) - {
            RAW_COLUMNS["flag_description"]
        }
        missing_columns = required_columns - set(reader.fieldnames or ())
        if missing_columns:
            raise ValueError(
                "Raw FAOSTAT CSV is missing columns: "
                + ", ".join(sorted(missing_columns))
            )

        with target_rows_path.open("w", encoding="utf-8", newline="") as target_stream:
            target_writer = csv.DictWriter(
                target_stream,
                fieldnames=[
                    "area_code_m49", "area", "item_code", "item",
                    "element_code", "element", "reference_year", "unit",
                    "value", "flag", "flag_description", "note",
                ],
            )
            target_writer.writeheader()

            for row_number, row in enumerate(reader, start=2):
                if (row.get(RAW_COLUMNS["item_code"]) or "").strip() != item_code:
                    continue

                total_item_rows += 1
                item_name = (row.get(RAW_COLUMNS["item"]) or "").strip()
                item_names[item_name] += 1
                raw_year = (row.get(RAW_COLUMNS["year"]) or "").strip()
                try:
                    year = int(raw_year)
                except (TypeError, ValueError) as exc:
                    raise ValueError(
                        f"Invalid Year at CSV row {row_number}: {raw_year!r}"
                    ) from exc
                min_year = year if min_year is None else min(min_year, year)
                max_year = year if max_year is None else max(max_year, year)

                area_code = _normalize_m49(
                    row.get(RAW_COLUMNS["area_code"]) or "", row_number
                )
                area = (row.get(RAW_COLUMNS["area"]) or "").strip()
                element_code = (row.get(RAW_COLUMNS["element_code"]) or "").strip()
                element = (row.get(RAW_COLUMNS["element"]) or "").strip()
                unit = (row.get(RAW_COLUMNS["unit"]) or "").strip()
                value = (row.get(RAW_COLUMNS["value"]) or "").strip()
                flag = (row.get(RAW_COLUMNS["flag"]) or "").strip()
                flag_description = (
                    row.get(RAW_COLUMNS["flag_description"]) or ""
                ).strip()

                if not area or not element_code or not element:
                    raise ValueError(
                        f"Missing area/element metadata at CSV row {row_number}"
                    )

                area_names[area_code].add(area)
                duplicate_keys[
                    (area_code, element_code, str(year), year, unit)
                ] += 1

                key = (element_code, element, unit)
                group = groups.setdefault(
                    key,
                    {
                        "element_code": element_code,
                        "element": element,
                        "unit": unit,
                        "row_count": 0,
                        "nonblank_value_count": 0,
                        "blank_value_count": 0,
                        "areas": set(),
                        "years": set(),
                        "flags": Counter(),
                        "target_year_rows": 0,
                        "target_year_nonblank_values": 0,
                        "target_year_blank_values": 0,
                    },
                )
                year_key = (*key, year)
                year_group = yearly.setdefault(
                    year_key,
                    {
                        "element_code": element_code,
                        "element": element,
                        "unit": unit,
                        "reference_year": year,
                        "row_count": 0,
                        "nonblank_value_count": 0,
                        "blank_value_count": 0,
                        "areas": set(),
                        "flags": Counter(),
                    },
                )

                for summary in (group, year_group):
                    summary["row_count"] += 1
                    summary["areas"].add(area_code)
                    summary["flags"][flag or "(blank)"] += 1
                    if value:
                        summary["nonblank_value_count"] += 1
                    else:
                        summary["blank_value_count"] += 1

                group["years"].add(year)
                if year == target_year:
                    target_year_rows += 1
                    group["target_year_rows"] += 1
                    if value:
                        group["target_year_nonblank_values"] += 1
                    else:
                        target_year_blank_values += 1
                        group["target_year_blank_values"] += 1
                    target_writer.writerow(
                        {
                            "area_code_m49": area_code,
                            "area": area,
                            "item_code": item_code,
                            "item": item_name,
                            "element_code": element_code,
                            "element": element,
                            "reference_year": year,
                            "unit": unit,
                            "value": value,
                            "flag": flag,
                            "flag_description": flag_description,
                            "note": (row.get(RAW_COLUMNS["note"]) or "").strip(),
                        }
                    )

    if total_item_rows == 0:
        raise ValueError(f"No raw FAOSTAT rows found for item code {item_code}")

    candidate_rows: list[dict[str, Any]] = []
    for group in sorted(groups.values(), key=lambda value: (
        value["element_code"], value["element"], value["unit"]
    )):
        candidate_rows.append(
            {
                "element_code": group["element_code"],
                "element": group["element"],
                "unit": group["unit"],
                "row_count": group["row_count"],
                "nonblank_value_count": group["nonblank_value_count"],
                "blank_value_count": group["blank_value_count"],
                "area_count": len(group["areas"]),
                "year_count": len(group["years"]),
                "first_year": min(group["years"]),
                "last_year": max(group["years"]),
                "target_year_rows": group["target_year_rows"],
                "target_year_nonblank_values": group["target_year_nonblank_values"],
                "target_year_blank_values": group["target_year_blank_values"],
                "flag_counts": _counter_text(group["flags"]),
            }
        )

    yearly_rows: list[dict[str, Any]] = []
    for group in sorted(yearly.values(), key=lambda value: (
        value["element_code"], value["unit"], value["reference_year"]
    )):
        yearly_rows.append(
            {
                "element_code": group["element_code"],
                "element": group["element"],
                "unit": group["unit"],
                "reference_year": group["reference_year"],
                "row_count": group["row_count"],
                "nonblank_value_count": group["nonblank_value_count"],
                "blank_value_count": group["blank_value_count"],
                "area_count": len(group["areas"]),
                "flag_counts": _counter_text(group["flags"]),
            }
        )

    _write_csv(
        destination / "food_energy_candidate_elements.csv",
        candidate_rows,
    )
    _write_csv(
        destination / "food_energy_candidate_years.csv",
        yearly_rows,
    )

    duplicate_key_group_count = sum(count > 1 for count in duplicate_keys.values())
    duplicate_examples = [
        {
            "area_code_m49": key[0],
            "item_code": key[1],
            "element_code": key[2],
            "reference_year": key[3],
            "unit": key[4],
            "occurrences": count,
        }
        for key, count in sorted(duplicate_keys.items())
        if count > 1
    ][:50]

    report: dict[str, Any] = {
        "audit_schema_version": 1,
        "audited_at": datetime.now(UTC).isoformat(),
        "source_file": str(source),
        "source_file_size_bytes": source.stat().st_size,
        "source_file_sha256": _sha256(source),
        "item_code_filter": item_code,
        "item_labels": dict(sorted(item_names.items())),
        "target_year": target_year,
        "source_period": {"start_year": min_year, "end_year": max_year},
        "totals": {
            "item_rows_in_raw_source": total_item_rows,
            "distinct_area_codes": len(area_names),
            "element_unit_combinations": len(groups),
            "target_year_rows": target_year_rows,
            "target_year_blank_value_rows": target_year_blank_values,
        },
        "candidate_elements": candidate_rows,
        "duplicate_key_groups": duplicate_key_group_count,
        "duplicate_key_examples": duplicate_examples,
        "geography_note": (
            "M49 area codes are preserved as source identifiers. This audit does "
            "not classify country/area rows versus geographic aggregates; apply "
            "the project's versioned UN M49 geography crosswalk before aggregation."
        ),
        "interpretation_note": (
            "This is a discovery audit only. An element label or unit is not by "
            "itself proof of indicator semantics. Verify the selected element "
            "against the FAOSTAT FBS element definition and the source release "
            "before using it in a food-energy calculation. Blank values are "
            "counted from the raw source and are not converted to zero."
        ),
        "outputs": {
            "elements": "food_energy_candidate_elements.csv",
            "years": "food_energy_candidate_years.csv",
            "target_year_rows": target_rows_path.name,
        },
    }
    report_path = destination / "food_energy_candidate_audit.json"
    report_path.write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return report


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    if not rows:
        path.write_text("", encoding="utf-8")
        return
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_file", help="Raw FAOSTAT Food Balances CSV")
    parser.add_argument(
        "--output-dir",
        default="data/derived/food_energy_candidate_audit",
    )
    parser.add_argument("--item-code", default=DEFAULT_ITEM_CODE)
    parser.add_argument("--target-year", type=int, default=DEFAULT_TARGET_YEAR)
    args = parser.parse_args()

    report = audit_food_energy_candidates(
        args.input_file,
        output_dir=args.output_dir,
        item_code=args.item_code,
        target_year=args.target_year,
    )
    totals = report["totals"]
    print(
        f"Audited {totals['item_rows_in_raw_source']} raw rows for item "
        f"{args.item_code}; found {totals['element_unit_combinations']} "
        f"element/unit combinations and {totals['target_year_rows']} "
        f"rows for {args.target_year}."
    )
    print(f"Report: {Path(args.output_dir) / 'food_energy_candidate_audit.json'}")


if __name__ == "__main__":
    main()
