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

## Geographic treatment

The import includes only rows whose `LocTypeName` is `Country/Area`.
World, regional, income-group and other aggregate rows are excluded to prevent
double counting in global totals.

The source `LocID` is retained as the primary geography key in the form
`UN_M49:NNN`. The source `ISO3_code` is retained as an optional crosswalk;
it is not assumed to exist for every area. This preserves UN source identity
without silently discarding territories.

The generated `geography.csv` contains one row per country/area and
`observations.csv` contains the population value and its provenance.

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

The module API is currently the supported entry point; the command-line
interface will be added with the next implementation increment.

## Validation checklist

- [ ] Verify the downloaded file name, release and source URL.
- [ ] Run the importer and inspect country/area row count.
- [ ] Confirm the global sum against the WPP-published World aggregate for 2027.
      The aggregate row is a validation reference only and is never imported as
      a country/area.
- [ ] Investigate any missing or duplicate UN M49 identifiers.
- [ ] Record the downloaded source file checksum in the ingestion manifest.
- [ ] Preserve the source file outside Git or in an approved data store.
