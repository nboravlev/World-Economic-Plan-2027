# FAOSTAT item and element classification

## Scope and evidence

This layer adds conservative semantic metadata to source-native FAOSTAT item
and element codes. It does not modify observations, infer missing values,
convert units, or assert that all source account components reconcile exactly.

The current profile contains 27 element codes and the item-code inventory
provided for the November 2026 Food Balances release. Unknown codes remain
unclassified. Broad item code bands are screening categories, not an official
FAO hierarchy or a substitute for product conversion tables.

## Element roles

- Supply flows: production and imports.
- Supply adjustment: stock variation (signed; preserve negative values).
- Utilization flows: exports, feed, seed, processing, food, losses, non-food
  uses and tourist consumption.
- Subtotals: domestic supply quantity. Do not add this subtotal to its
  constituent supply components.
- Balancing item: residuals. Retain for diagnostics; do not treat as measured
  physical flow.
- Population and per-capita indicators: contextual or derived measures, not
  additive commodity flows.
- Ratios and sourcing indicators: diagnostics; never sum or take unweighted
  averages.

The classification distinguishes account role from model use. Food is a
utilization entry and a food-availability measure in the account, but is not
direct household intake.

## Item roles

The classifier separates demographic indicators, commodity rows (including
mixed primary/derived labels), commodity aggregates, and unclassified rows.
Commodity groups are broad code-band screening categories. Labels such as
"Wheat and products" are marked mixed and must not be treated as pure primary
products. Exact processing relations and raw-equivalent conversion factors
are not inferred here.

## Aggregation safeguards

The helper can_aggregate_observations is a conservative pre-check, not an
aggregation engine. It requires exact source-unit agreement, rejects mixed
country/aggregate geography levels, and applies element additivity rules.
It does not perform unit conversion, item hierarchy expansion, nutritional
conversion, ratio weighting, or account reconciliation.

Even where aggregation across geographies is allowed, aggregate only at a
consistent item code, element code, year and source unit, using country/area
geographies only. Never add published aggregates to their member countries.

Cross-item aggregation remains disabled by default. It requires an explicit
commodity hierarchy and a policy preventing primary/derived double counting.
Per-capita indicators and ratios cannot be summed across geographies.

## Units

The profile reports one distinct unit per element code, but the supplied
element summary does not contain literal unit strings. Therefore this layer
does not hard-code expected units. The original unit field remains
authoritative; blank units are preserved and are not compatible with known
units.

## Limitations and next work

This first version is a semantic guardrail, not a complete FAO account
equation. Before calculating balances, retrieve and version official FAOSTAT
item and element code lists and detailed metadata, then validate labels,
units, item hierarchy, food conversion factors and element definitions.


## Generate classification catalogs

After running the profiler, generate versioned derived catalogs with:

```bash
docker compose run --rm wem2027 \
  -m wem2027.food_balance_classification \
  data/derived/food_balance_profile/food_balance_items.csv \
  data/derived/food_balance_profile/food_balance_elements.csv \
  --output-dir data/derived/food_balance_classification
```

Outputs:

- `faostat_item_classification.csv` — source item code/name, broad class,
  aggregation level, confidence and caveat;
- `faostat_element_classification.csv` — source element code/name, account
  role, balance side, basic additivity flags and caveat;
- `faostat_classification_summary.json` — code counts and review backlog.

The command validates all known element labels against the profile and leaves
unknown item/element codes visible for review. It does not change the normalized
observations.
