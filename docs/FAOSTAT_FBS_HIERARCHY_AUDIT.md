# FAOSTAT Food Balances: hierarchy metadata audit

## Purpose

The official `itemsagg` snapshot contains two different record patterns:
aggregate totals and list headers. The audit separates these records before
comparing the 23 provisional hierarchy edges from the FAO 2025 FBS handbook.

The observed FBS snapshot has demonstrated these patterns:

- `aggregate_type = "+"` with a label ending in `(Total)`: aggregate total.
- `aggregate_type = ">"` with a label ending in `(List)`: list header.
- Other values or label patterns remain unclassified until their semantics are
  established from an authoritative source.

A list header paired with a total code (for example `2903>` and `2903`)
identifies a corresponding list in the codelist. It does **not** expose the
members of that list. Therefore it does not establish a parent-child edge or
prove that the total is an additive sum of its listed members.

## Run on the project server

Run from the repository root:

```bash
docker compose run --rm wem2027 \
  -m wem2027.food_balance_hierarchy_audit \
  data/raw/faostat_food_balances/faostat_fbs_items_codelist.json \
  data/raw/faostat_food_balances/faostat_fbs_itemsagg_codelist.json \
  data/derived/food_balance_taxonomy/faostat_item_code_reconciliation.csv \
  data/references/faostat_fbs_item_roles.csv \
  data/references/faostat_fbs_product_relations.csv \
  --output-dir data/derived/food_balance_hierarchy_audit
```

Outputs:

- `faostat_fbs_hierarchy_audit.json`: codelist counts, record-kind counts,
  paired list-header/total codes, role coverage, candidate-edge endpoint
  checks, and SHA-256 hashes for all inputs.
- `faostat_fbs_hierarchy_audit.csv`: one row per `itemsagg` record, with its
  record kind and paired total code where applicable.

## Interpretation rules

- List-header records are codelist metadata, not additional observed
  commodity items or aggregate totals. They must not be counted as separate
  products or as missing aggregate roles.
- The observed `aggregate_type = "0"` entry is code `2920`, `Fruits and
  Vegetables - Excluding Wine`. It is reported in
  `itemsagg_unclassified_records` and left unclassified. Do not infer its
  meaning or aggregation behavior from the numeric value or label alone.
- Candidate-edge checks are performed once per relation, not once per every
  codelist row. The absence of a parent-code field means the codelist cannot
  independently confirm or refute those candidate edges.
- Presence of both a total and its list header confirms a codelist pair only.
  It does not reveal the list's member codes.
- No item role or parent-child relation is promoted to `validated`, and no
  commodity sums are calculated.
- Keep provisional relationships excluded from validated disjoint sums.

## Next decision

Use a code-bearing official FBS item-to-list membership source to identify the
actual members of each list. Only after matching those members to observed
FBS item codes can the provisional hierarchy be assessed for completeness,
overlap, and safe aggregation.
