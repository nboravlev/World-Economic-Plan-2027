"""Conservative semantic classification for FAOSTAT Food Balances.

Source identifiers and labels remain authoritative. This module adds model-facing
roles and aggregation safeguards; it does not convert units or rewrite observations.
"""
from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from dataclasses import dataclass
from typing import Literal

ElementRole = Literal["supply_flow", "utilization_flow", "stock_adjustment", "subtotal", "balancing_item", "population", "per_capita_indicator", "ratio_indicator", "sourcing_indicator", "nutrient_indicator"]

@dataclass(frozen=True)
class ElementClassification:
    code: str
    source_name: str
    role: ElementRole
    balance_side: str
    additive_across_geographies: bool
    additive_across_items: bool
    requires_unit_match: bool
    model_use: str
    caveat: str

ELEMENT_CLASSIFICATIONS = {
    "501": ElementClassification("501", "Import dependency ratio", "ratio_indicator", "indicator", False, False, True, "diagnostic", "Ratio; never sum or average without a documented weighting method."),
    "502": ElementClassification("502", "Exports to supply ratio", "ratio_indicator", "indicator", False, False, True, "diagnostic", "Ratio; never sum or average without a documented weighting method."),
    "503": ElementClassification("503", "Sourcing Flexibility Indicator (quantity)", "sourcing_indicator", "indicator", False, False, True, "diagnostic", "Indicator, not a physical supply flow."),
    "504": ElementClassification("504", "Sourcing Flexibility Indicator (calories)", "sourcing_indicator", "indicator", False, False, True, "diagnostic", "Indicator, not a physical supply flow; source unit may be blank."),
    "505": ElementClassification("505", "Sourcing Flexibility Indicator (proteins)", "sourcing_indicator", "indicator", False, False, True, "diagnostic", "Indicator, not a physical supply flow; source unit may be blank."),
    "506": ElementClassification("506", "Sourcing Flexibility Indicator (fats)", "sourcing_indicator", "indicator", False, False, True, "diagnostic", "Indicator, not a physical supply flow; source unit may be blank."),
    "5072": ElementClassification("5072", "Stock Variation", "stock_adjustment", "supply_adjustment", True, False, True, "balance_component", "Signed stock change; preserve negative values and the FAOSTAT sign convention."),
    "511": ElementClassification("511", "Total Population - Both sexes", "population", "denominator", True, False, True, "population_context", "Population is not a food flow; keep separate from commodity balances."),
    "5123": ElementClassification("5123", "Losses", "utilization_flow", "utilization", True, False, True, "balance_component", "Losses are a utilization component; do not reinterpret as household food waste."),
    "5131": ElementClassification("5131", "Processing", "utilization_flow", "utilization", True, False, True, "balance_component", "Processing is an intermediate use; do not add it to final food availability."),
    "5142": ElementClassification("5142", "Food", "utilization_flow", "utilization", True, False, True, "food_availability", "Food supply in the account is not observed household intake or nutritional adequacy."),
    "5154": ElementClassification("5154", "Other uses (non-food)", "utilization_flow", "utilization", True, False, True, "balance_component", "Non-food utilization; keep separate from food availability."),
    "5170": ElementClassification("5170", "Residuals", "balancing_item", "balancing", False, False, True, "diagnostic_only", "Residual/balancing item; do not treat as a measured physical flow."),
    "5171": ElementClassification("5171", "Tourist consumption", "utilization_flow", "utilization", True, False, True, "balance_component", "Tourist consumption is a distinct utilization item; avoid double counting with other food-use measures."),
    "5301": ElementClassification("5301", "Domestic supply quantity", "subtotal", "supply_subtotal", True, False, True, "balance_subtotal", "Supply subtotal; do not add to production, imports or stock variation."),
    "5511": ElementClassification("5511", "Production", "supply_flow", "supply", True, False, True, "balance_component", "Production quantity; preserve commodity and source unit."),
    "5521": ElementClassification("5521", "Feed", "utilization_flow", "utilization", True, False, True, "balance_component", "Feed use is not direct human food availability."),
    "5527": ElementClassification("5527", "Seed", "utilization_flow", "utilization", True, False, True, "balance_component", "Seed use is a production input, not human food availability."),
    "5611": ElementClassification("5611", "Import quantity", "supply_flow", "supply", True, False, True, "balance_component", "Imports are an inflow; do not add aggregate geography rows to country observations."),
    "5911": ElementClassification("5911", "Export quantity", "utilization_flow", "utilization", True, False, True, "balance_component", "Exports are an outflow from the reporting area."),
    "645": ElementClassification("645", "Food supply quantity (kg/capita/yr)", "per_capita_indicator", "food_availability_indicator", False, False, True, "food_availability_indicator", "Per-capita quantity; not additive across areas or products."),
    "661": ElementClassification("661", "Food supply (kcal)", "nutrient_indicator", "nutrient_availability", True, False, True, "nutrition_context", "Nutrient-energy measure; verify source unit and commodity hierarchy before aggregation."),
    "664": ElementClassification("664", "Food supply (kcal/capita/day)", "per_capita_indicator", "nutrient_availability_indicator", False, False, True, "nutrition_context", "Per-capita daily energy indicator; not additive across areas."),
    "671": ElementClassification("671", "Protein supply quantity (t)", "nutrient_indicator", "nutrient_availability", True, False, True, "nutrition_context", "Protein quantity; verify unit and commodity hierarchy before aggregation."),
    "674": ElementClassification("674", "Protein supply quantity (g/capita/day)", "per_capita_indicator", "nutrient_availability_indicator", False, False, True, "nutrition_context", "Per-capita daily protein indicator; not additive across areas."),
    "681": ElementClassification("681", "Fat supply quantity (t)", "nutrient_indicator", "nutrient_availability", True, False, True, "nutrition_context", "Fat quantity; verify unit and commodity hierarchy before aggregation."),
    "684": ElementClassification("684", "Fat supply quantity (g/capita/day)", "per_capita_indicator", "nutrient_availability_indicator", False, False, True, "nutrition_context", "Per-capita daily fat indicator; not additive across areas."),
}

@dataclass(frozen=True)
class ItemClassification:
    code: str
    source_name: str
    item_type: str
    commodity_group: str
    aggregation_level: str
    aggregation_allowed: bool
    confidence: str
    caveat: str

_ITEM_GROUPS = (
    (2511, 2520, "cereals"), (2531, 2535, "starchy_roots"),
    (2536, 2543, "sugar_crops_and_sweeteners"), (2546, 2549, "pulses"),
    (2551, 2570, "oilcrops"), (2571, 2586, "vegetable_oils"),
    (2601, 2605, "vegetables"), (2611, 2625, "fruits"),
    (2630, 2635, "stimulants"), (2640, 2645, "spices"),
    (2655, 2659, "beverages_and_alcohol"), (2731, 2745, "livestock_products"),
    (2761, 2782, "aquatic_products"), (2807, 2807, "cereals"),
    (2848, 2848, "dairy"),
)
_ITEM_AGGREGATES = {
    "2901": "all_commodities", "2903": "vegetal_products",
    "2905": "cereals", "2907": "starchy_roots", "2908": "sugar_crops",
    "2909": "sugar_and_sweeteners", "2911": "pulses", "2912": "treenuts",
    "2913": "oilcrops", "2914": "vegetable_oils", "2918": "vegetables",
    "2919": "fruits", "2920": "fruits_and_vegetables", "2922": "stimulants",
    "2923": "spices", "2924": "alcoholic_beverages", "2928": "miscellaneous",
    "2941": "animal_products", "2943": "meat", "2945": "offals",
    "2946": "animal_fats", "2948": "dairy", "2949": "eggs",
    "2960": "aquatic_animals", "2961": "other_aquatic_products",
}

def classify_element(element_code: str) -> ElementClassification | None:
    """Return a conservative semantic classification for a known element code."""
    return ELEMENT_CLASSIFICATIONS.get(str(element_code).strip())

def classify_item(item_code: str, item_name: str = "") -> ItemClassification:
    """Classify an item code at broad level; unknowns remain explicitly unclassified."""
    code = str(item_code).strip()
    if code == "2501":
        return ItemClassification(code, item_name, "demographic_indicator", "population", "indicator", False, "high", "Population is not a commodity flow.")
    if code in _ITEM_AGGREGATES:
        return ItemClassification(code, item_name, "commodity_aggregate", _ITEM_AGGREGATES[code], "aggregate", False, "high", "Aggregate/group row; exclude from commodity-level sums to prevent double counting.")
    if code == "2680":
        return ItemClassification(code, item_name, "processed_food_item", "prepared_foods", "commodity", True, "medium", "Prepared food; product composition and conversion require separate metadata.")
    if code == "2899":
        return ItemClassification(code, item_name, "miscellaneous_item", "miscellaneous", "commodity", True, "low", "Miscellaneous item; inspect composition before detailed modelling.")
    number = int(code) if code.isdigit() else -1
    for start, end, group in _ITEM_GROUPS:
        if start <= number <= end:
            mixed = "products" in item_name.lower()
            return ItemClassification(code, item_name, "mixed_primary_and_derived" if mixed else "commodity_item", group, "commodity", True, "medium", "Broad code-band screening only; inspect official item hierarchy and processing relations before cross-item aggregation.")
    return ItemClassification(code, item_name, "unclassified", "unclassified", "unknown", False, "none", "No rule is defined; retain source record and review before model use.")

def can_aggregate_observations(*, element_code: str, item_codes: set[str], units: set[str], geography_level: str) -> tuple[bool, str]:
    """Check basic semantic safeguards; this function never performs aggregation."""
    element = classify_element(element_code)
    if element is None:
        return False, "Unknown element code."
    if len(units) != 1 or "" in units:
        return False, "Source units differ or are missing; explicit conversion is required."
    if not element.additive_across_geographies and geography_level == "multiple":
        return False, "Element is not additive across geographies."
    if len(item_codes) > 1 and not element.additive_across_items:
        return False, "Element classification does not authorize cross-item aggregation."
    if geography_level == "mixed":
        return False, "Country/area and aggregate geographies must not be mixed."
    return True, "Basic classification checks passed; item hierarchy and source methodology still require review."



def classify_profile(item_summary_path: str | Path, element_summary_path: str | Path, *, output_dir: str | Path) -> dict[str, object]:
    """Classify profiler item/element inventories and write auditable CSV catalogs."""
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)

    item_rows: list[dict[str, object]] = []
    with Path(item_summary_path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"item_code", "item", "record_count"}
        if not required.issubset(reader.fieldnames or set()):
            raise ValueError("Item summary is missing required columns.")
        for row in reader:
            classification = classify_item(row["item_code"], row["item"])
            item_rows.append({
                "item_code": classification.code,
                "source_item": classification.source_name,
                "record_count": row["record_count"],
                "item_type": classification.item_type,
                "commodity_group": classification.commodity_group,
                "aggregation_level": classification.aggregation_level,
                "aggregation_allowed": classification.aggregation_allowed,
                "confidence": classification.confidence,
                "caveat": classification.caveat,
            })

    element_rows: list[dict[str, object]] = []
    with Path(element_summary_path).open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"element_code", "element", "record_count", "distinct_units_for_element"}
        if not required.issubset(reader.fieldnames or set()):
            raise ValueError("Element summary is missing required columns.")
        for row in reader:
            classification = classify_element(row["element_code"])
            if classification is None:
                element_rows.append({
                    "element_code": row["element_code"],
                    "source_element": row["element"],
                    "record_count": row["record_count"],
                    "distinct_units_for_element": row["distinct_units_for_element"],
                    "role": "unclassified",
                    "balance_side": "unknown",
                    "additive_across_geographies": False,
                    "additive_across_items": False,
                    "requires_unit_match": True,
                    "model_use": "review_required",
                    "caveat": "Unknown element code; retain source record and review.",
                })
                continue
            if classification.source_name != row["element"]:
                raise ValueError(
                    f"Element label mismatch for code {row['element_code']}: "
                    f"{row['element']!r} != {classification.source_name!r}"
                )
            element_rows.append({
                "element_code": classification.code,
                "source_element": classification.source_name,
                "record_count": row["record_count"],
                "distinct_units_for_element": row["distinct_units_for_element"],
                "role": classification.role,
                "balance_side": classification.balance_side,
                "additive_across_geographies": classification.additive_across_geographies,
                "additive_across_items": classification.additive_across_items,
                "requires_unit_match": classification.requires_unit_match,
                "model_use": classification.model_use,
                "caveat": classification.caveat,
            })

    def write_rows(filename: str, rows: list[dict[str, object]]) -> None:
        if not rows:
            raise ValueError(f"No classification rows generated for {filename}.")
        with (destination / filename).open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)

    write_rows("faostat_item_classification.csv", item_rows)
    write_rows("faostat_element_classification.csv", element_rows)
    summary = {
        "classification_schema_version": 1,
        "item_count": len(item_rows),
        "item_type_counts": _count_values(item_rows, "item_type"),
        "unclassified_item_count": sum(row["item_type"] == "unclassified" for row in item_rows),
        "element_count": len(element_rows),
        "element_role_counts": _count_values(element_rows, "role"),
        "unclassified_element_count": sum(row["role"] == "unclassified" for row in element_rows),
        "policy": "Conservative semantic screening; source observations and source units are unchanged.",
    }
    (destination / "faostat_classification_summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\\n",
        encoding="utf-8",
    )
    return summary


def _count_values(rows: list[dict[str, object]], field: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in rows:
        key = str(row[field])
        counts[key] = counts.get(key, 0) + 1
    return dict(sorted(counts.items()))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("item_summary", help="food_balance_items.csv from the profiler")
    parser.add_argument("element_summary", help="food_balance_elements.csv from the profiler")
    parser.add_argument("--output-dir", default="data/derived/food_balance_classification")
    args = parser.parse_args()
    summary = classify_profile(
        args.item_summary, args.element_summary, output_dir=args.output_dir
    )
    print(
        f"Classified {summary['item_count']} item codes and "
        f"{summary['element_count']} element codes; "
        f"{summary['unclassified_item_count']} item codes require review."
    )
    print(f"Output: {args.output_dir}")


if __name__ == "__main__":
    main()
