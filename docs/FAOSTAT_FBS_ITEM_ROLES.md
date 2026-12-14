# FAOSTAT Food Balances item roles

## Purpose

This increment creates a conservative role registry for the 124 item codes
observed in the project's Food Balances profile. It prevents broad totals and
unresolved categories from being silently treated as disjoint commodity leaves.

## Initial role decisions

- `2901 — Grand Total` is registered as `grand_total / validated`, based on
  the exact observed label.
- The other 24 codes absent from the 99-record `/codes/FBS/items/` response
  are registered as `aggregate_candidate / provisional`. Their labels are
  broad commodity-group or residual-group labels, but absence from that API
  codelist alone does not prove a complete aggregate hierarchy.
- The 99 codes present in the domain codelist remain `unclassified` for role
  purposes. A code/label match establishes identity, not leaf status.
- No item is currently marked `leaf` or `aggregate / validated`.

This distinction is intentional. A candidate is excluded from a disjoint leaf
sum, but it is not assigned parent-child membership or an exact set of members.

## Safety rule for physical sums

`is_eligible_for_disjoint_leaf_sum` returns true only for
`item_role == "leaf"` and `classification_status == "validated"`.
The initial registry therefore yields zero eligible leaf items. This is a
fail-closed taxonomy stage, not a production-ready food basket.

## Evidence and limitations

FAO's Food Balance Sheets handbook describes major commodity groups and the
detailed commodities classified within them. It also distinguishes primary
commodities from processed commodities and explains standardization through
primary-commodity equivalents. See:

- FAO, *Food Balance Sheets — A Handbook*, commodity coverage:
  https://www.fao.org/4/x9892e/X9892e02.htm
- FAO, *Food Balance Sheets — A Handbook*, standardization:
  https://www.fao.org/4/x9892e/X9892e04.htm
- FAO, *Food Wastage Footprint: Impacts on Natural Resources*, Table 2 and
  Annex IV, which explicitly identify several FBS category codes and their
  component items:
  https://www.fao.org/4/ar429e/ar429e.pdf

The last report is a historical FAO working document (2013), not a current
2026 classification release. It supports selected category examples, not
every current code or current membership edge. Fisheries/aquatic groups need
separate review. Some category labels such as `Eggs` or `Offals` may be
reported as categories while also being close to product-level concepts; they
remain candidates until a current authoritative reference resolves their role.

## Reproducible workflow

The role registry is stored at
`data/references/faostat_fbs_item_roles.csv`. After the PR is merged, run:

```bash
docker compose run --rm wem2027 \
  -m wem2027.food_balance_item_roles \
  data/derived/food_balance_profile/food_balance_items.csv \
  data/references/faostat_fbs_item_roles.csv \
  --output-dir data/derived/food_balance_item_roles
```

The command creates:

- `faostat_item_role_classification.csv`: one row per observed item code;
- `faostat_item_role_classification.json`: role counts, unclassified codes,
  unused registry codes, and interpretation constraints.

Do not convert provisional candidates into validated aggregates or add
parent-child relations without a versioned source and an explicit review.
