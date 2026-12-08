# FAOSTAT geography reconciliation

## Purpose

FAOSTAT Food Balances contains country/area observations and regional aggregates. Adding both levels in a single world total would double count values. This step joins each normalized FAOSTAT geography to the official UN Statistics Division M49 hierarchy by its exact three-digit M49 code.

The reconciliation distinguishes:
- `country_or_area` — an M49 country or area row;
- `global_aggregate`, `region_aggregate`, `subregion_aggregate`, `intermediate_region_aggregate` — hierarchy-level aggregates;
- `unmatched` — a code absent from the downloaded M49 snapshot.

The FAOSTAT area name is used only for a diagnostic name comparison. It is never used as a fallback join key. Unmatched codes remain unclassified; they are not automatically assumed to be aggregates.

## Download the official reference snapshot

From the repository root:

```bash
mkdir -p data/raw
curl -L \
  'https://unstats.un.org/unsd/methodology/m49/overview/' \
  -o data/raw/un_m49_overview.html
```

The raw HTML snapshot stays in `data/raw/` and is not committed. The reconciliation report records its SHA-256 digest and retrieval timestamp.

## Run

```bash
docker compose run --rm wem2027 \
  -m wem2027.food_balance_geography \
  data/derived/food_balances_2010_2024.csv \
  data/raw/un_m49_overview.html \
  --output-dir data/derived/food_balance_geography
```

## Outputs

- `un_m49_geography_crosswalk.csv` — parsed M49 hierarchy with official names, ISO codes and parent-region fields;
- `faostat_geography_reconciliation.csv` — one row per FAOSTAT geography, record count, classification and name-match diagnostic;
- `faostat_geography_unmatched.csv` — all codes not present in the M49 snapshot;
- `faostat_geography_reconciliation.json` — summary counts, source URL, snapshot checksum and classification policy.

## Interpretation

Use `country_or_area` rows for country/area-level analyses. Keep aggregate rows separate for validation against FAOSTAT published aggregates; never add them to country/area rows.

A country/area classification is not the same as sovereign-state status: M49 includes territories and other areas. The model should retain the source's country-or-area concept instead of relabelling every row as an independent country.

M49 nomenclature changes over time. This parser uses the downloaded current snapshot, not a historical code list for every year in the FAOSTAT series. Codes that do not match remain visible for explicit review. For longitudinal analysis, version and retain each M49 snapshot used.

## Coverage and aggregate consistency audit

After the geography reconciliation, run the diagnostic audit:

```bash
docker compose run --rm wem2027 \
  -m wem2027.food_balance_geography_audit \
  data/derived/food_balances_2010_2024.csv \
  data/derived/food_balance_geography \
  --output-dir data/derived/food_balance_geography_audit
```

The audit creates:

- `faostat_country_area_coverage.csv` — every country/area in the downloaded M49 snapshot, whether it appears in FAOSTAT, source record count and years represented;
- `faostat_unmatched_geographies.csv` — the eight (or current release-specific number of) unmatched FAOSTAT codes, retained for manual review;
- `faostat_aggregate_summary.csv` — comparison coverage and discrepancy counts for each published aggregate;
- `faostat_aggregate_comparisons.csv` — row-level comparisons keyed by item code, element code, year and exact source unit;
- `faostat_geography_audit.json` — overall coverage and comparison summary, tolerances and methodological caveats.

The country/area coverage denominator is the complete country/area list in the current M49 snapshot. A geography is considered present if it has at least one FAOSTAT observation during 2010–2024; this does not imply that every item is available in every year. The annual coverage fields show the number and span of years with any observation.

For each M49 aggregate, the audit sums country/area records assigned to that parent in the M49 hierarchy and compares the sum with the published aggregate for matching item, element, year and unit. It also reports how many member geographies contribute to each comparison and how many member-only keys have no corresponding aggregate record. Unmatched codes are excluded from all sums.

These comparisons are diagnostics, not automatic error flags. Differences may be caused by missing country observations, source estimation methods, confidentiality or FAOSTAT aggregation rules. Some elements may not be conceptually additive at all. Review results by element and unit before using them in a physical balance. The audit never overwrites or adjusts FAOSTAT source values.
