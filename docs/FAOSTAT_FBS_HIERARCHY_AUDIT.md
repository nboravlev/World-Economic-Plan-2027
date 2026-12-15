# FAOSTAT Food Balances: hierarchy metadata audit

## Purpose

The item and aggregate codelists have now been reconciled against the 124
observed Food Balances item codes. This audit examines what the official
codelists actually expose about aggregate classification and parentage, and
compares that evidence with the 23 provisional edges transcribed from Table 5
of the FAO 2025 FBS handbook.

The audit is deliberately conservative. It does not promote item roles or
candidate relations to `validated`, and it does not calculate commodity sums.

## Run on the project server

Run from the repository root after downloading both codelist snapshots and
generating the reconciliation CSV:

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

- `faostat_fbs_hierarchy_audit.json`: counts, field coverage, aggregate-type
  distribution, parent metadata coverage, role/codelist reconciliation,
  candidate-edge diagnostics, and SHA-256 hashes of all inputs.
- `faostat_fbs_hierarchy_audit.csv`: one row per official codelist record,
  with the codelist, observed role, candidate parent codes, and parent check.

## Interpretation rules

- `aggregate_type` values are preserved verbatim. The tool does not assign
  meanings to undocumented numeric or textual values.
- A parent-code field is compared with the provisional edge list when present.
  A match is diagnostic evidence, not automatic validation: the field's
  semantics, domain, release, and direction must first be documented by FAO.
- A missing parent-code field does not disprove a handbook hierarchy edge.
- Membership in `itemsagg` confirms that FAOSTAT publishes the code in its
  aggregate-item codelist; it does not prove that the item is a parent, that
  its children are exhaustive, or that its values can be added.
- An item appearing in both codelists is reported as a duplicate/ambiguous
  code and requires review.
- No role or relation CSV is modified by this audit.

## Next decision

Review the JSON and CSV outputs alongside the official API schema and the
2025 handbook. Promote only relations for which the source explicitly
establishes the parent-child semantics and code mapping. Keep unresolved
relationships provisional and exclude them from disjoint sums.
