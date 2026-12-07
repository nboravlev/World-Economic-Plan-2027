# FAOSTAT Food Balances ingestion

## Purpose and source

The importer ingests the FAOSTAT **Food Balances (2010-)** bulk CSV dataset.
The November 2026 release covers the 2010–2024 reference period. FAO describes
these accounts as supply and utilization statistics compiled from supply
utilization accounts (SUAs), covering countries and a broad range of primary
and derived products.

Official source: https://www.fao.org/faostat/en/#data/FBS

Official bulk catalogue: https://bulks-faostat.fao.org/production/datasets_E.json

The 23 November 2026 catalogue entry identifies the normalized archive
`FoodBalanceSheets_E_All_Data_(Normalized).zip`, updated on 2026-11-23.
The catalogue reports 5,399,213 source rows and a compressed size of 63,304 KB.
The archive contains the normalized long-format CSV and supporting code lists.

The import is intentionally separate from population demand, the synthetic
demonstration and the optimization model. It does not claim that food balance
availability is household intake or proof of nutritional adequacy.

## Download and run

Download the official normalized archive and extract it outside Git:

    mkdir -p data/raw/faostat_food_balances
    curl -fL --retry 3 -o 'data/raw/faostat_food_balances/FoodBalanceSheets_E_All_Data_(Normalized).zip' \
      'https://bulks-faostat.fao.org/production/FoodBalanceSheets_E_All_Data_(Normalized).zip'
    unzip -o 'data/raw/faostat_food_balances/FoodBalanceSheets_E_All_Data_(Normalized).zip' \
      -d data/raw/faostat_food_balances

Run the importer against the extracted normalized CSV (the archive's main CSV
has the same basename as the ZIP):

    python -m wem2027.food_balances \
      'data/raw/faostat_food_balances/FoodBalanceSheets_E_All_Data_(Normalized).csv'

The command-line importer streams records to disk. Duplicate-key validation is
performed in a temporary SQLite database, avoiding a large in-memory record list.

The default period is 2010–2024. To import a narrower period:

    python -m wem2027.food_balances data/raw/FAOSTAT_Food_Balances.csv \
      --start-year 2020 --end-year 2024

Outputs are written under data/derived/:

- food_balances_2010_2024.csv — normalized records.
- food_balances_2010_2024_manifest.json — source checksum, retrieval time,
  coverage counts, source flags and import policy.

Raw and derived data remain outside Git according to .gitignore.

## Record structure

Each record represents one FAOSTAT area × item × element × year combination.
The normalized file retains:

- FAOSTAT area code (M49), area label and UN_M49:<code> region identifier;
- item and element codes and labels;
- reference year, numeric value and the original source unit;
- original FAOSTAT flag, flag description and note;
- source ID, dataset release, URL, retrieval timestamp and transformation note;
- evidence class and uncertainty note.

The importer retains all area types supplied by FAOSTAT, including country/area
records and aggregate rows. **Do not sum all rows together.** Filter to the
required geographic level before regional or world totals to avoid double
counting. The country-level population crosswalk can be joined using matching
UN M49 identifiers, after aggregate areas have been excluded.

## Units, missing values and evidence

- Source units are preserved verbatim. No automatic conversion between tonnes,
  kilocalories, grams, or other units is performed.
- Negative values are allowed because some accounting elements, such as stock
  variation, can legitimately be negative.
- Rows with a blank Value are skipped and counted in the manifest. They are
  never replaced by zero.
- Non-numeric or non-finite values, missing identifiers, invalid years and
  duplicate area/item/element/year/unit keys fail the import.
- Records are classified as estimated conservatively: the harmonized FAOSTAT
  account can include estimates and imputations. Original flags remain
  available for later, more granular evidence classification.

The source file's SHA-256, byte size and retrieval timestamp make each import
reproducible. The manifest also records area, item, element and flag coverage.

## Accounting interpretation and limitations

Food balances describe national food supply and utilization by commodity.
Production, imports, exports, stock variation, feed, seed, processing, losses
and food supply are distinct accounting elements. They must not be collapsed
into one generic food-production variable.

This ingestion step preserves FAOSTAT's element codes and labels rather than
hard-coding assumptions about the balance equation. Later modelling must map
elements explicitly, respect each item's unit and processing/raw-equivalent
basis, and avoid summing primary and derived products as if they were
independent supplies.

Food supply available for human consumption is not the same as actual
household consumption, individual dietary intake, equitable access or
nutritional adequacy. A defensible consumption basket requires separate
nutritional standards, edible-portion and conversion factors, losses, and
distribution assumptions.

## Validation

The importer checks required source columns, numeric finite values, M49 area
codes, non-empty item/element identifiers and units, year bounds, duplicate
keys, and empty output. Unit values are not converted or compared across
different dimensions. The importer does not assert that the source accounts
close exactly under a simplified equation; FAO's compiled methodology includes
estimations and imputations, so reconciliation must be based on the official
element definitions and product-specific rules.
