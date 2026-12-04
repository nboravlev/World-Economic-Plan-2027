# UN WPP 2024 population ingestion

## Scope

The first empirical import uses the UN World Population Prospects 2024
**Demographic Indicators — Medium** CSV release. The target variable is
`TPopulation1July` for reference year 2027.

The Medium variant is a projection scenario, not an observed 2027 population.
Imported records therefore use evidence class `estimated`.

## Source and licence

- Provider: United Nations, Department of Economic and Social Affairs,
  Population Division.
- Dataset: World Population Prospects 2024, Demographic Indicators, Medium.
- Official landing page: https://population.un.org/wpp/
- Base bulk file:
  https://population.un.org/wpp/assets/Excel%20Files/1_Indicator%20(Standard)/CSV_FILES/WPP2024_Demographic_Indicators_Medium.csv.gz
- Licence: CC BY 3.0 IGO. Retain attribution when reusing or redistributing data.

The UN's 19 January 2026 interim update corrects Togo's estimates and medium
projections using more detailed 2022 census results. The update replaces
Togo's country/area rows for 1950–2023 estimates and 2024–2100 medium
projections. Other locations and published global/regional aggregates were
not revised. The next complete WPP revision is scheduled for July 2027.
See the [official WPP downloads page](https://population.un.org/wpp/) and
[UNData's Togo profile](https://data.un.org/en/iso/tg.html).

- Interim update archive:
  https://population.un.org/wpp/assets/Excel%20Files/1_Indicator%20(Standard)/WPP2024_CSV_files_update.zip
- CSV member:
  `WPP2024_Demographic_Indicators_Medium_Update.csv`

The archive is distributed separately from the base file. Extract the CSV
member before passing it to the `--update-file` option. Do not edit the
downloaded files manually. The update file is not a second dataset to append:
matching country/area rows replace the corresponding rows from the base file.

## Geographic treatment

The import includes only rows whose `LocTypeName` is `Country/Area`.
World, regional, income-group and other aggregate rows are excluded from
observations to prevent double counting.

The source `LocID` is retained as the primary geography key in the form
`UN_M49:NNN`. The source `ISO3_code` is retained as an optional crosswalk;
it is not assumed to exist for every area. This preserves UN source identity
without silently discarding territories.

The generated `geography.csv` contains one row per country/area and
`population_2027.csv` contains the population value and its provenance.
For a row replaced by the interim update, the observation records the update
dataset and archive URL rather than attributing the revised value to the base
release alone.

## Units and transformation

WPP's `TPopulation1July` field is expressed in thousands of persons.
The importer multiplies it by 1,000 and writes an integer count in persons:

`population_persons = TPopulation1July * 1,000`

No interpolation, extrapolation or imputation is performed by this importer.
The year and Medium variant are explicit. Source values are validated as
finite and positive, and duplicate country/area identifiers are rejected.

## Reproduction

Download the official base CSV.GZ and the official interim-update ZIP from
the URLs above. Extract `WPP2024_Demographic_Indicators_Medium_Update.csv`
from the ZIP into `data/raw/`. Keep both original downloads unchanged.

Run the importer with both source files:

```bash
python -m wem2027.population data/raw/WPP2024_Demographic_Indicators_Medium.csv.gz \
  --update-file data/raw/WPP2024_Demographic_Indicators_Medium_Update.csv \
  --geography-output data/derived/geography.csv \
  --observations-output data/derived/population_2027.csv \
  --year 2027
```

The importer replaces matching country/area rows in memory. It does not append
the interim-update row as an additional geography. The base source remains the
primary input; the update is an explicit, optional overlay.

## Reconciliation and provenance manifest

Run validation against the same pair of source files:

```bash
python -m wem2027.population_validation data/raw/WPP2024_Demographic_Indicators_Medium.csv.gz \
  --update-file data/raw/WPP2024_Demographic_Indicators_Medium_Update.csv \
  --output data/derived/population_2027_validation.json \
  --year 2027
```

The JSON manifest records the base and update filenames, byte sizes, SHA-256
checksums, retrieval timestamp, country/area row count, base and updated
country/area totals, published World aggregate, signed difference and update
rows applied.

**Important reconciliation rule:** the published World aggregate in the base
WPP release was not updated alongside the Togo interim correction. When the
overlay is applied, the updated country/area sum is therefore expected to
differ from that unchanged aggregate by the Togo correction amount. The
manifest reports this residual transparently; it must not be interpreted as
proof of a software defect or silently forced to zero. Retain both the
pre-update and post-update totals.

Without `--update-file`, the importer and validator operate on the base WPP
release only. That result is reproducible but does not incorporate the official
Togo interim revision.

## Validation checklist

- [ ] Verify the downloaded base file and update archive came from the official
      UN WPP downloads page.
- [ ] Keep both downloaded files unchanged and record their SHA-256 checksums.
- [ ] Confirm the extracted update member is
      `WPP2024_Demographic_Indicators_Medium_Update.csv`.
- [ ] Run the importer with `--update-file` and inspect the row count.
- [ ] Confirm Togo is represented once, using the updated value.
- [ ] Run reconciliation and inspect base total, updated total and signed
      difference against the unchanged World aggregate.
- [ ] Investigate missing or duplicate UN M49 identifiers.
- [ ] Preserve the source files and validation manifest outside Git.
- [ ] Review and approve the reconciliation before marking the empirical
      population baseline as validated.
