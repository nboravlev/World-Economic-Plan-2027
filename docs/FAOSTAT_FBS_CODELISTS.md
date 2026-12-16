# FAOSTAT Food Balances: item and aggregate codelists

## Why two lists

The FAOSTAT API defines separate codelist identifiers:
- `items`: item codelist;
- `itemsagg`: aggregate-item codelist.

The API documentation describes the common endpoint pattern as:

`https://faostatservices.fao.org/api/v1/{lang}/codes/{id}/{domain_code}/`

For the Food Balances domain, the corresponding production endpoints are:
- `https://faostatservices.fao.org/api/v1/en/codes/items/FBS/`
- `https://faostatservices.fao.org/api/v1/en/codes/itemsagg/FBS/`

The API requires bearer authorization. Never commit an access token or include it in command history, logs, source files, or this repository.

## Download on the project server

Run from the repository root. The token is read interactively and exported only for these requests:

```bash
read -rsp "FAOSTAT access token: " FAOSTAT_TOKEN; echo
export FAOSTAT_TOKEN

curl -fsSL \
  'https://faostatservices.fao.org/api/v1/en/codes/items/FBS/' \
  -H "Authorization: Bearer ${FAOSTAT_TOKEN}" \
  -H 'Accept: application/json' \
  -o data/raw/faostat_food_balances/faostat_fbs_items_codelist.json

curl -fsSL \
  'https://faostatservices.fao.org/api/v1/en/codes/itemsagg/FBS/' \
  -H "Authorization: Bearer ${FAOSTAT_TOKEN}" \
  -H 'Accept: application/json' \
  -o data/raw/faostat_food_balances/faostat_fbs_itemsagg_codelist.json

unset FAOSTAT_TOKEN
```

Check that both files contain JSON objects with a non-empty `data` array before using them. Preserve the raw snapshots unchanged. Do not commit credentials or assume that a successful HTTP response is a valid codelist.

## Reconciliation

The taxonomy tool accepts both snapshots:

```bash
docker compose run --rm wem2027 \
  -m wem2027.food_balance_taxonomy \
  data/derived/food_balance_profile/food_balance_items.csv \
  data/raw/faostat_food_balances/faostat_fbs_items_codelist.json \
  --aggregate-codelist \
  data/raw/faostat_food_balances/faostat_fbs_itemsagg_codelist.json \
  --output-dir data/derived/food_balance_taxonomy
```

The report keeps the codelist type and `aggregate_type` field where supplied by FAOSTAT. A code found in both lists is treated as ambiguous and requires review. A match against either official list establishes code/label identity for that list only; it does not prove that the item is a leaf or validate a parent-child edge.

## API reference

FAOSTAT API documentation: https://www.fao.org/faostat/en/docs/redoc-static.html

The API schema lists `items` and `itemsagg` as distinct codelist identifiers and documents the `aggregate_type`, `code`, and `label` fields. The returned live codelists must be pinned locally with retrieval time and SHA-256 before being used as evidence in a classification decision.

## Probe the dimension endpoint's list metadata

The API documentation also describes a distinct endpoint,
`GET /api/v1/{lang}/codes/{dimension_id}/{domain_code}`, with a
`show_lists` parameter. Its documentation says this can include information
about which lists a code belongs to. This is **not the same route** as the
`/codes/{id}/{domain_code}/` codelist endpoint used above.

For FBS, compare both responses from the project server. Use the same bearer
token handling as above; do not print or commit the token:

```bash
read -rsp "FAOSTAT access token: " FAOSTAT_TOKEN; echo
export FAOSTAT_TOKEN

curl -fsSL \
  'https://faostatservices.fao.org/api/v1/en/codes/items/FBS?show_lists=true' \
  -H "Authorization: Bearer ${FAOSTAT_TOKEN}" \
  -H 'Accept: application/json' \
  -o data/raw/faostat_food_balances/faostat_fbs_items_dimension_show_lists_true.json

curl -fsSL \
  'https://faostatservices.fao.org/api/v1/en/codes/items/FBS?show_lists=false' \
  -H "Authorization: Bearer ${FAOSTAT_TOKEN}" \
  -H 'Accept: application/json' \
  -o data/raw/faostat_food_balances/faostat_fbs_items_dimension_show_lists_false.json

unset FAOSTAT_TOKEN
```

Compare the response structures:

```bash
docker compose run --rm wem2027 \
  -m wem2027.food_balance_list_metadata_probe \
  data/raw/faostat_food_balances/faostat_fbs_items_dimension_show_lists_true.json \
  data/raw/faostat_food_balances/faostat_fbs_items_dimension_show_lists_false.json \
  --output data/derived/food_balance_list_metadata_probe.json
```

The probe inventories nested fields, compares records by code, and records
input hashes. Names resembling `lists`, `members`, `parent` or `group`
are only leads for manual interpretation. Do not treat them as confirmed
membership or hierarchy until their semantics are established from the
FAOSTAT documentation and the returned data. Preserve both raw snapshots.
