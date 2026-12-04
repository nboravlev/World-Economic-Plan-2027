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
- Bulk file:
  https://population.un.org/wpp/assets/Excel%20Files/1_Indicator%20(Standard)/CSV_FILES/WPP2024_Demographic_Indicators_Medium.csv.gz
- Licence: CC BY 3.0 IGO. Retain attribution when reusing or redistributing data.

Download the bulk CSV from the official WPP downloads page. The importer accepts
the source CSV directly, including its gzip-compressed form. The source file is
not committed to this repository; it is several megabytes and is reproducible
from the official provider.

**Interim revision note:** on 19 January 2026, the UN published an interim
update correcting Togo's estimates and medium projections. The update includes
a replacement Demographic Indicators file. Its release note states that
aggregates were not updated. Do not silently combine corrected country values
with the unchanged World aggregate and then interpret a non-zero reconciliation
difference as an importer defect. Record which exact release files were used;
the country-level update overlay is a separate ingestion decision.

## Geographic treatment

The import includes only rows whose `LocTypeName` is `Country/Area`.
World, regional, income-group and other aggregate rows are excluded from
the observations to prevent double counting.

The source `LocID` is retained as the primary geography key in the form
`UN_M49:NNN`. The source `ISO3_code` is retained as an optional crosswalk;
it is not assumed to exist for every area. This preserves UN source identity
without silently discarding territories.

The generated `geography.csv` contains one row per country/area and
`population_2027.csv` contains the population value and its provenance.

## Units and transformation

WPP's `TPopulation1July` field is expressed in thousands of persons.
The importer multiplies it by 1,000 and writes an integer count in persons:

`population_persons = TPopulation1July * 1,000`

No interpolation, extrapolation or imputation is performed by this importer.
The year and Medium variant are explicit. Source values are validated as
finite and positive, and duplicate country/area identifiers are rejected.

## Reproduction

After downloading the official CSV (or CSV.GZ), run:

```bash
python -m wem2027.population INPUT_FILE \
  --geography-output data/derived/geography.csv \
  --observations-output data/derived/population_2027.csv \
  --year 2027
```

The importer writes country/area observations and a geography crosswalk.
The original source file should remain outside Git.

## Reconciliation and provenance manifest

Run the validation command against the same source file:

```bash
python -m wem2027.population_validation INPUT_FILE \
  --output data/derived/population_2027_validation.json \
  --year 2027
```

The JSON manifest records the source filename, byte size, SHA-256 checksum,
retrieval timestamp, country/area row count, sum in persons, published World
aggregate, and signed absolute/percentage difference. The World row is used
only as a comparison reference and is never imported as a geography.

A non-zero difference is reported, not automatically concealed or rounded
away. Investigate it against the exact release and any interim update. Once
the data owner has established an acceptable tolerance for the selected
release, CI or a local run can enforce it explicitly with
`--max-difference-percent`.

## Validation checklist

- [ ] Verify the downloaded file name, release and source URL.
- [ ] Run the importer and inspect country/area row count.
- [ ] Run the reconciliation command and inspect the signed difference.
- [ ] Confirm whether the 19 January 2026 Togo interim update is included.
- [ ] Investigate missing or duplicate UN M49 identifiers.
- [ ] Record the downloaded source file checksum in the validation manifest.
- [ ] Preserve the source file outside Git or in an approved data store.
- [ ] Review and approve the reconciliation before marking the empirical
      population baseline as validated.
