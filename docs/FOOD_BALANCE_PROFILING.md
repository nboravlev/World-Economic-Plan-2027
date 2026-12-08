# FAOSTAT Food Balances: profiling and quality checks

## Purpose

The profiler creates a descriptive inventory of the normalized FAOSTAT Food Balances CSV. It is designed for large files and reads observations incrementally; it does not load the complete dataset into Python memory.

It writes:
- `food_balance_profile.json` — overall coverage, integrity checks, unit diagnostics, caveats and optional import-manifest metadata;
- CSV summaries for geographies, items, elements, source units, flags, years and geography-by-year coverage.

The source CSV is read-only. Profile outputs are written to a separate directory.

## Run

After importing the FAOSTAT bulk CSV, run:

```bash
docker compose run --rm wem2027 -m wem2027.food_balance_profile \
  data/derived/food_balances_2010_2024.csv \
  --manifest data/derived/food_balances_2010_2024_manifest.json \
  --output-dir data/derived/food_balance_profile
```

The main report is:

```text
data/derived/food_balance_profile/food_balance_profile.json
```

All generated files remain under `data/derived/` and are excluded from Git.

## How to interpret the outputs

### Geography

The report lists each `region_id`, M49 code and source area name, with record counts. It deliberately does not infer whether an area is a country, territory or aggregate. That classification requires an authoritative, versioned geography crosswalk. Until that is available, do not calculate a country-only world total from the full geography list.

Aggregate geography rows must not be added to their member-country records.

### Items and elements

Codes and source names are retained as separate dimensions. The item summary exposes multiple source names associated with one item code. The element summary shows how many source units occur for each element.

Do not sum primary and derived commodity rows indiscriminately. Element labels are source-native and are not mapped to model concepts by this profiler.

### Units

Units are reported verbatim, including blank units. A blank source unit is counted as missing metadata, not treated as a zero or assigned an inferred unit. Elements reported in multiple units are highlighted.

Values with different units must not be summed or compared until a documented conversion is applied. This profiler does not convert values.

### Identifier integrity

The importer deduplicates using geography, item, element, year and unit. Its current `observation_id` string does not include unit. Therefore two otherwise identical observations with different units can be distinct under the importer key while sharing the same `observation_id`.

The profiler detects repeated `observation_id` values and reports up to 20 examples, including the first and subsequent units. Any collision must be resolved before treating `observation_id` as a globally unique record key.

### Limits

FAOSTAT Food Balances are supply-and-utilization accounts. They are not direct measurements of household food intake, individual diets or nutritional adequacy. Source flags and evidence metadata should be retained when later constructing model inputs.

The profile is a data-quality inventory, not a reconciliation to national statistical accounts and not a validated physical balance.
