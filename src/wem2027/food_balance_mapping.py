"""Build conservative FAOSTAT Food Balance element, item and unit mappings.

The tool combines observed profile outputs with saved official codelists and the
project's reviewed item-role register. It does not infer numeric code mappings,
product hierarchy, additive membership or unit conversions.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ELEMENT_KEYS = ("code", "element_code", "id", "Code", "Element Code")
LABEL_KEYS = ("label", "description", "name", "element", "Element", "Description", "Label")
ELEMENT_PROFILE_COLUMNS = {"element_code", "element", "record_count"}
ITEM_PROFILE_COLUMNS = {"item_code", "item", "record_count"}
UNIT_PROFILE_COLUMNS = {"unit", "record_count"}

# Exact normalized official labels only. Unknown labels remain unresolved.
ELEMENT_ROLES: dict[str, tuple[str, str]] = {
    "production": ("supply_flow", "Domestic production"),
    "production quantity": ("supply_flow", "Domestic production"),
    "import quantity": ("supply_flow", "Imports"),
    "imports": ("supply_flow", "Imports"),
    "stock variation": ("stock_flow", "Stock change; sign convention must be checked"),
    "export quantity": ("utilization_flow", "Exports"),
    "exports": ("utilization_flow", "Exports"),
    "domestic supply quantity": ("balance_total", "Domestic supply subtotal"),
    "feed": ("utilization_flow", "Animal feed"),
    "seed": ("utilization_flow", "Seed and reproductive use"),
    "processing": ("utilization_flow", "Processing input"),
    "losses": ("utilization_flow", "Losses"),
    "other uses (non-food)": ("utilization_flow", "Other non-food uses"),
    "other uses": ("utilization_flow", "Other uses; inspect source definition"),
    "residuals": ("balancing_item", "Residual/balancing item"),
    "food": ("utilization_flow", "Food available for human consumption"),
    "food supply quantity": ("per_capita_indicator", "Food supply quantity per person"),
    "food supply": ("per_capita_indicator", "Dietary energy supply per person"),
    "protein supply quantity": ("per_capita_indicator", "Protein supply per person"),
    "fat supply quantity": ("per_capita_indicator", "Fat supply per person"),
    "food supply quantity (kg/capita/yr)": ("per_capita_indicator", "Food supply quantity per person"),
    "food supply (kcal/capita/day)": ("per_capita_indicator", "Dietary energy supply per person"),
    "protein supply quantity (g/capita/day)": ("per_capita_indicator", "Protein supply per person"),
    "fat supply quantity (g/capita/day)": ("per_capita_indicator", "Fat supply per person"),
    "import dependency ratio": ("ratio_indicator", "Import dependency ratio; retain as a ratio indicator"),
    "exports to supply ratio": ("ratio_indicator", "Exports-to-supply ratio; retain as a ratio indicator"),
    "sourcing flexibility indicator (quantity)": (
        "sourcing_flexibility_indicator", "Sourcing flexibility indicator based on quantity"
    ),
    "sourcing flexibility indicator (calories)": (
        "sourcing_flexibility_indicator", "Sourcing flexibility indicator based on calories"
    ),
    "sourcing flexibility indicator (proteins)": (
        "sourcing_flexibility_indicator", "Sourcing flexibility indicator based on proteins"
    ),
    "sourcing flexibility indicator (fats)": (
        "sourcing_flexibility_indicator", "Sourcing flexibility indicator based on fats"
    ),
    "total population - both sexes": (
        "demographic_indicator", "Population indicator; not a food-balance flow"
    ),
    "tourist consumption": (
        "utilization_flow", "Food consumption attributed to tourists; separate utilization component"
    ),
    "food supply (kcal)": (
        "energy_supply_total", "Total dietary energy supply; not a per-capita/day indicator"
    ),
    "protein supply quantity (t)": (
        "nutrient_supply_total", "Total protein supply quantity; retain mass unit"
    ),
    "fat supply quantity (t)": (
        "nutrient_supply_total", "Total fat supply quantity; retain mass unit"
    ),
}

UNIT_RULES = (
    (re.compile(r"^(1000\s*)?t(onnes?)?$", re.IGNORECASE), "mass", "tonne_scale_requires_review"),
    (re.compile(r"^(1000\s*)?tonnes?$", re.IGNORECASE), "mass", "tonne_scale_requires_review"),
    (re.compile(r"^kg(/cap(ita)?(/year|/yr)?)?$", re.IGNORECASE), "mass_or_per_capita_mass", "kilogram"),
    (re.compile(r"^g(/cap(ita)?(/day|/d)?)?$", re.IGNORECASE), "mass_or_per_capita_mass", "gram"),
    (re.compile(r"^kcal(/cap(ita)?(/day|/d)?)?$", re.IGNORECASE), "energy_or_per_capita_energy", "kilocalorie"),
    (re.compile(r"^million\s*kcal$", re.IGNORECASE), "energy", "million_kilocalorie"),
    (re.compile(r"^1000\s*head$", re.IGNORECASE), "count", "thousand_head"),
    (re.compile(r"^head$", re.IGNORECASE), "count", "head"),
    (re.compile(r"^1000\s*no$", re.IGNORECASE), "count", "thousand_count"),
    (re.compile(r"^%$", re.IGNORECASE), "ratio", "percent"),
)

def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()

def _read_csv(path: Path, required: set[str]) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        missing = required - set(reader.fieldnames or ())
        if missing:
            raise ValueError(f"{path} is missing columns: {', '.join(sorted(missing))}")
        return list(reader)

def _write_csv(path: Path, rows: list[dict[str, str]], columns: tuple[str, ...]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)

def _first(record: dict[str, Any], keys: tuple[str, ...]) -> str:
    for key in keys:
        value = record.get(key)
        if value is not None and str(value).strip():
            return str(value).strip()
    return ""

def _codelist_records(path: Path) -> list[dict[str, str]]:
    if path.suffix.casefold() == ".csv":
        records = _read_csv(path, {"Element Code", "Element"})
        source_records = [
            {
                "Element Code": row["Element Code"],
                "Element": row["Element"],
            }
            for row in records
        ]
    else:
        payload = json.loads(path.read_text(encoding="utf-8-sig"))
        if isinstance(payload, list):
            source_records = payload
        elif isinstance(payload, dict):
            source_records = next(
                (payload[key] for key in ("data", "elements", "codes", "result", "results")
                 if isinstance(payload.get(key), list)),
                None,
            )
            if source_records is None:
                raise ValueError("Official elements JSON has no recognized record list")
        else:
            raise TypeError("Official elements JSON must contain an object or array")

    normalized = []
    for index, record in enumerate(source_records, start=1):
        if not isinstance(record, dict):
            raise TypeError(f"Invalid official element record {index}")
        code = _first(record, ELEMENT_KEYS)
        label = _first(record, LABEL_KEYS)
        if not code or not label:
            raise ValueError(f"Official element record {index} lacks code or label")
        normalized.append({
            "element_code": code,
            "official_element": label,
            "official_description": _first(
                record, ("definition", "long_description", "Definition", "description")
            ),
            "source_record": json.dumps(record, ensure_ascii=False, sort_keys=True),
        })
    if not normalized:
        raise ValueError("Official elements codelist is empty")
    return normalized

def _label_key(value: str) -> str:
    return " ".join(value.casefold().strip().split())

def _load_unique_registry(path: Path, key: str) -> dict[str, dict[str, str]]:
    rows = _read_csv(path, {key})
    result: dict[str, dict[str, str]] = {}
    for row in rows:
        value = (row.get(key) or "").strip()
        if not value:
            raise ValueError(f"Empty {key} in {path}")
        if value in result:
            raise ValueError(f"Duplicate {key} {value!r} in {path}")
        result[value] = row
    return result

def _item_label_difference_type(
    observed_label: str, official_label: str, reconciliation_status: str
) -> str:
    if reconciliation_status != "code_match_label_differs":
        return "not_applicable"
    total_suffix = re.compile(r"\s+\+\s+\(Total\)$", re.IGNORECASE)
    stripped_official = total_suffix.sub("", official_label).strip()
    if stripped_official != official_label and _label_key(observed_label) == _label_key(
        stripped_official
    ):
        return "official_aggregate_total_suffix"
    return "other_label_difference"


def _unit_classification(unit: str) -> tuple[str, str, str]:
    for pattern, dimension, canonical in UNIT_RULES:
        if pattern.fullmatch(unit.strip()):
            status = "provisional_unit_semantics"
            return dimension, canonical, status
    return "unclassified", "", "unclassified_requires_review"

def build_food_balance_mapping(
    profile_dir: str | Path,
    item_reconciliation_path: str | Path,
    item_roles_path: str | Path,
    official_elements_path: str | Path,
    output_dir: str | Path,
    *,
    product_relations_path: str | Path | None = None,
) -> dict[str, Any]:
    profile = Path(profile_dir)
    reconciliation_file = Path(item_reconciliation_path)
    roles_file = Path(item_roles_path)
    elements_file = Path(official_elements_path)
    relations_file = Path(product_relations_path) if product_relations_path else None
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)

    observed_elements = _read_csv(profile / "food_balance_elements.csv", ELEMENT_PROFILE_COLUMNS)
    observed_items = _read_csv(profile / "food_balance_items.csv", ITEM_PROFILE_COLUMNS)
    observed_units = _read_csv(profile / "food_balance_units.csv", UNIT_PROFILE_COLUMNS)
    reconciled_items = _load_unique_registry(reconciliation_file, "item_code")
    roles = _load_unique_registry(roles_file, "item_code")
    official_elements = _codelist_records(elements_file)
    is_bulk_csv = elements_file.suffix.casefold() == ".csv"
    elements_source_id = "FAOSTAT_FBS_ELEMENTS_BULK" if is_bulk_csv else "FAOSTAT_FBS_ELEMENTS_API"
    elements_source_url = (
        "https://bulks-faostat.fao.org/production/FoodBalanceSheets_E_All_Data_(Normalized).zip"
        if is_bulk_csv
        else "https://faostatservices.fao.org/api/v1/en/codes/elements/FBS/"
    )
    elements_source_version = (
        "FAOSTAT Food Balance Sheets bulk archive; source file FoodBalanceSheets_E_Elements.csv"
        if is_bulk_csv
        else "Saved official FAOSTAT elements API codelist; see input checksum"
    )

    official_by_code: dict[str, list[dict[str, str]]] = {}
    official_by_label: dict[str, list[dict[str, str]]] = {}
    for row in official_elements:
        official_by_code.setdefault(row["element_code"], []).append(row)
        official_by_label.setdefault(_label_key(row["official_element"]), []).append(row)

    element_rows: list[dict[str, str]] = []
    element_statuses: Counter[str] = Counter()
    seen_element_codes: set[str] = set()
    for row in sorted(observed_elements, key=lambda item: item["element_code"]):
        code = row["element_code"].strip()
        label = row["element"].strip()
        if not code or not label:
            raise ValueError("Observed element profile contains an empty code or label")
        if code in seen_element_codes:
            raise ValueError(f"Duplicate observed element code {code!r}")
        seen_element_codes.add(code)
        candidates = official_by_code.get(code, [])
        if len(candidates) == 1:
            official = candidates[0]
            status = (
                "official_code_and_label_match"
                if _label_key(label) == _label_key(official["official_element"])
                else "official_code_label_differs"
            )
        elif len(candidates) > 1:
            official = {}
            status = "duplicate_official_code"
        else:
            label_candidates = official_by_label.get(_label_key(label), [])
            if len(label_candidates) == 1:
                official = label_candidates[0]
                status = "label_match_code_differs"
            elif len(label_candidates) > 1:
                official = {}
                status = "ambiguous_official_label"
            else:
                official = {}
                status = "not_found_in_official_codelist"
        semantic_label = official.get("official_element", label)
        role, interpretation = ELEMENT_ROLES.get(
            _label_key(semantic_label), ("unclassified", "Official element semantics require review")
        )
        if role == "unclassified":
            classification_status = "unclassified_requires_review"
        elif status == "official_code_and_label_match":
            classification_status = "provisional_exact_label_rule"
        else:
            classification_status = "provisional_semantics_or_code_review"
        element_statuses[status] += 1
        element_rows.append({
            "element_code": code,
            "observed_element": label,
            "record_count": row["record_count"],
            "official_element_code": official.get("element_code", ""),
            "official_element": official.get("official_element", ""),
            "official_description": official.get("official_description", ""),
            "element_role": role,
            "interpretation": interpretation,
            "codelist_match_status": status,
            "classification_status": classification_status,
            "source_id": elements_source_id,
            "source_version": elements_source_version,
            "source_url": elements_source_url,
            "notes": "Classification is a review aid; no accounting identity or balance is calculated.",
        })

    relation_codes: set[str] = set()
    relation_count = 0
    if relations_file and relations_file.exists():
        relation_rows = _read_csv(relations_file, {"source_item_code", "target_item_code", "status"})
        relation_count = len(relation_rows)
        relation_codes = {
            code for relation in relation_rows
            for code in (relation["source_item_code"], relation["target_item_code"])
        }

    item_rows: list[dict[str, str]] = []
    item_statuses: Counter[str] = Counter()
    seen_item_codes: set[str] = set()
    for row in sorted(observed_items, key=lambda item: item["item_code"]):
        code = row["item_code"].strip()
        label = row["item"].strip()
        if not code or not label:
            raise ValueError("Observed item profile contains an empty code or label")
        if code in seen_item_codes:
            raise ValueError(f"Duplicate observed item code {code!r}")
        seen_item_codes.add(code)
        reconciliation = reconciled_items.get(code, {})
        role_row = roles.get(code, {})
        role = role_row.get("item_role", "unclassified") or "unclassified"
        role_status = role_row.get("classification_status", "unclassified") or "unclassified"
        reconciliation_status = reconciliation.get(
            "reconciliation_status", "missing_reconciliation_record"
        )
        item_statuses[reconciliation_status] += 1
        item_rows.append({
            "item_code": code,
            "observed_item": label,
            "record_count": row["record_count"],
            "official_item": reconciliation.get("official_item", ""),
            "official_description": reconciliation.get("official_description", ""),
            "reconciliation_status": reconciliation_status,
            "label_difference_type": _item_label_difference_type(
                label, reconciliation.get("official_item", ""), reconciliation_status
            ),
            "item_role": role,
            "classification_status": role_status,
            "evidence_basis": role_row.get("evidence_basis", ""),
            "hierarchy_or_mapping_status": (
                "provisional_relations_exist" if relations_file and relations_file.exists()
                and code in relation_codes else "no_validated_correspondence"
            ),
            "source_id": role_row.get("source_id", "FAOSTAT_FBS_ITEM_REVIEW"),
            "source_url": role_row.get("source_url", ""),
            "notes": role_row.get("notes", "No reviewed item-role entry; retained as unclassified."),
        })

    unit_rows: list[dict[str, str]] = []
    unit_statuses: Counter[str] = Counter()
    seen_units: set[str] = set()
    for row in sorted(observed_units, key=lambda item: item["unit"]):
        unit = row["unit"].strip()
        if not unit:
            unit = "(blank)"
        if unit in seen_units:
            raise ValueError(f"Duplicate observed unit {unit!r}")
        seen_units.add(unit)
        dimension, canonical, status = _unit_classification(unit)
        unit_statuses[status] += 1
        unit_rows.append({
            "source_unit": unit,
            "record_count": row["record_count"],
            "physical_dimension_candidate": dimension,
            "canonical_unit_candidate": canonical,
            "classification_status": status,
            "conversion_policy": "No conversion factor supplied or applied.",
            "notes": "Candidate classification only; verify exact source-unit scale and denominator.",
        })

    _write_csv(destination / "food_balance_element_mapping.csv", element_rows, tuple(element_rows[0]) if element_rows else (
        "element_code", "observed_element", "record_count", "official_element_code",
        "official_element", "official_description", "element_role", "interpretation",
        "codelist_match_status", "classification_status", "source_id", "source_version",
        "source_url", "notes",
    ))
    _write_csv(destination / "food_balance_item_mapping.csv", item_rows, tuple(item_rows[0]) if item_rows else (
        "item_code", "observed_item", "record_count", "official_item", "official_description",
        "reconciliation_status", "label_difference_type", "item_role",
        "classification_status", "evidence_basis",
        "hierarchy_or_mapping_status", "source_id", "source_url", "notes",
    ))
    _write_csv(destination / "food_balance_unit_mapping.csv", unit_rows, tuple(unit_rows[0]) if unit_rows else (
        "source_unit", "record_count", "physical_dimension_candidate", "canonical_unit_candidate",
        "classification_status", "conversion_policy", "notes",
    ))

    report = {
        "schema_version": 1,
        "generated_at": datetime.now(UTC).isoformat(),
        "inputs": {
            "profile_dir": str(profile),
            "item_reconciliation": str(reconciliation_file),
            "item_reconciliation_sha256": _sha256(reconciliation_file),
            "item_roles": str(roles_file),
            "item_roles_sha256": _sha256(roles_file),
            "official_elements": str(elements_file),
            "official_elements_sha256": _sha256(elements_file),
            "product_relations": str(relations_file) if relations_file else None,
            "product_relations_sha256": _sha256(relations_file) if relations_file and relations_file.exists() else None,
        },
        "counts": {
            "observed_item_codes": len(item_rows),
            "observed_element_codes": len(element_rows),
            "observed_units": len(unit_rows),
            "official_element_codelist_records": len(official_elements),
            "product_relation_records": relation_count,
        },
        "item_reconciliation_status_counts": dict(sorted(item_statuses.items())),
        "element_codelist_match_status_counts": dict(sorted(element_statuses.items())),
        "element_role_counts": dict(sorted(Counter(row["element_role"] for row in element_rows).items())),
        "unit_classification_status_counts": dict(sorted(unit_statuses.items())),
        "safety_rules": [
            "Unmapped item codes remain unclassified; numeric code ranges are not interpreted.",
            "Official code/label reconciliation does not establish CPC/FCL correspondence.",
            "Existing provisional hierarchy relations remain provisional and do not authorize sums.",
            "Unit labels are preserved verbatim; candidate dimensions do not authorize conversions.",
            "No accounting identity, commodity total or physical balance is calculated.",
        ],
        "outputs": [
            "food_balance_element_mapping.csv",
            "food_balance_item_mapping.csv",
            "food_balance_unit_mapping.csv",
        ],
    }
    (destination / "food_balance_mapping_summary.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return report

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile_dir", help="Directory with food_balance_items/elements/units.csv")
    parser.add_argument("item_reconciliation", help="faostat_item_code_reconciliation.csv")
    parser.add_argument("item_roles", help="Reviewed FAOSTAT FBS item-role registry CSV")
    parser.add_argument("official_elements", help="FAOSTAT elements/FBS JSON codelist or bulk Elements CSV")
    parser.add_argument("--product-relations", default=None, help="Optional reviewed/provisional product relations CSV")
    parser.add_argument("--output-dir", default="data/derived/food_balance_mapping")
    args = parser.parse_args()
    report = build_food_balance_mapping(
        args.profile_dir, args.item_reconciliation, args.item_roles,
        args.official_elements, args.output_dir,
        product_relations_path=args.product_relations,
    )
    print(
        f"Mapped {report['counts']['observed_item_codes']} item codes, "
        f"{report['counts']['observed_element_codes']} elements and "
        f"{report['counts']['observed_units']} units."
    )
    print(f"Summary: {Path(args.output_dir) / 'food_balance_mapping_summary.json'}")

if __name__ == "__main__":
    main()
