# FAOSTAT Food Balances item taxonomy reconciliation

## Scope

The current task reconciles the item identifiers and labels actually present in
the downloaded Food Balances data with the official, domain-specific FAOSTAT
item codelist. It is a prerequisite for, not a substitute for, a product
classification crosswalk.

The official endpoint is:

`https://faostatservices.fao.org/api/v1/en/codes/FBS/items/`

The endpoint is documented in the FAOSTAT API reference under the `items`
codelist. The endpoint is live, so each retrieval must be saved as a raw file
and hashed. The JSON response is not to be silently replaced by a later
response: preserve the downloaded snapshot alongside its checksum and
retrieval timestamp.

## Why this is not yet a CPC crosswalk

FAO's current methods page states that the legacy FAOSTAT Commodity List
(FCL) has been phased out as the central classification for new statistical
work and that the new FAOSTAT Statistical Working System uses CPC 2.1 expanded
for agriculture. FAO's Caliper service also publishes the legacy FCL and
correspondences from FCL to CPC 2.1 expanded for agriculture.

However, these facts do **not** by themselves establish that a Food Balances
item code is an FCL code or that its numeric value can be copied into an FCL
crosswalk. The source-domain item codelist must be inspected first. This
increment therefore does not assert an unverified FBS-to-FCL equivalence.
The next classification increment must identify an official, explicit
correspondence from the Food Balances domain to the relevant CPC/FCL
classification. Fisheries and aquaculture must be treated separately from
the agricultural expansion unless the official source explicitly covers them.

## Reconciliation statuses

The output `faostat_item_code_reconciliation.csv` contains one row per item
code observed by `food_balance_profile.py`:

- `code_and_label_match`: exact code and case-insensitive label match;
- `code_match_label_differs`: code exists, but the labels differ;
- `not_found_in_official_codelist`: observed code is absent from the saved
  official list;
- `duplicate_code_in_official_codelist`: the reference contains multiple
  entries for the same code and needs manual review.

No fuzzy matching is performed. No unmatched code is dropped or assigned a
category. Source labels and official labels are both retained.

## Reproducible workflow

Download the current JSON response from the endpoint above and save it as:

`data/raw/faostat_food_balances/faostat_fbs_item_codelist.json`

The project server should already have the profiler output from the imported
Food Balances archive. Run:

```bash
docker compose run --rm wem2027 \
  -m wem2027.food_balance_taxonomy \
  data/derived/food_balance_profile/food_balance_items.csv \
  data/raw/faostat_food_balances/faostat_fbs_item_codelist.json \
  --output-dir data/derived/food_balance_taxonomy
```

The command creates:

- `faostat_item_code_reconciliation.csv`: code-level comparison and source
  provenance;
- `faostat_item_code_reconciliation.json`: counts, checksums, retrieval
  inputs, unmatched codes and interpretation limits.

The raw codelist snapshot should be retained locally under `data/raw`; do not
commit a volatile API response as though it were a stable source release.

## Interpretation

This is an identifier/label reconciliation only. It does not classify
commodities as primary or derived, does not identify parent/child commodity
trees, does not establish aggregate membership, and does not provide
processing yields. Those relations require explicit versioned source
correspondences and must be recorded in the product-reference catalog.
