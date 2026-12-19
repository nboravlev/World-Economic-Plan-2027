# Global food-balance model — scope and first release contract

## 1. Purpose

The food block answers a practical question within WEM-2027:

> Under an explicit and revisable decent-consumption standard, does the available food supply appear sufficient for the population in 2027, where are the gaps, and what physical changes would be required to close them?

The block is a planning model, not a food-statistics catalogue. FAOSTAT, UN WPP and later nutrition and production sources are inputs. The user-facing result is a traceable comparison of requirements, availability and regional gaps.

The first release is deliberately narrower than a complete food-system optimization model. It establishes a defensible baseline and makes its limitations visible. It must not claim that a calorie comparison proves dietary adequacy, household access or operational feasibility.

## 2. Questions and outputs

The block is developed toward five answers:

1. **Requirement:** how much food energy and, later, which nutrients and food groups are required by the 2027 population under the selected consumption standard?
2. **Availability:** what food supply is recorded in the source accounts, by country/area, year and commodity?
3. **Gap:** how does recorded availability compare with the scenario requirement, globally and regionally?
4. **Rebalancing:** which regional surpluses and deficits could in principle be connected through trade, storage and transport?
5. **Production implications:** what additional production, land, water, energy, labour and logistics might be required?

The first model increment covers questions 1–3 at an explicitly limited level. Questions 4–5 require later trade, stocks, logistics, production-capacity and resource models.

## 3. Accounting layers — keep them separate

### 3.1 Population denominator

Use the project's UN WPP 2024 Medium-variant 1 July 2027 country/area population observations, including the documented Togo interim update. Use country/area records identified by UN M49. Do not add published regional or World aggregates to country/area records.

Population is an estimated projection, not an observed 2027 count.

### 3.2 Observed food availability

Use FAOSTAT Food Balance Sheets (November 2026 release, reference years 2010–2024) as the initial empirical source.

The normalized source grain remains:

`area × item × element × year × source unit`

Keep FAOSTAT's item code, element code, original label, unit, flag, note and provenance. Do not reinterpret every element as production or consumption. In particular:

- production, imports, exports, stock variation, feed, seed, processing, food, losses and other uses are distinct account entries;
- a subtotal must not be added to its constituent flows;
- blank values remain missing, never zero;
- country/area records and published geographic aggregates must not be summed together;
- FAOSTAT food availability is not household intake, individual dietary intake or equitable access.

### 3.3 Scenario requirement

Requirement is a normative scenario input, not a FAOSTAT observation.

For the first comparable baseline, allow an explicitly supplied daily food-energy requirement in kcal/person/day. Calculate regional and global requirement using the 2027 population denominator:

`requirement_kcal_per_day = population_persons × requirement_kcal_per_person_day`

Annual totals, if displayed, must state the 365-day convention. Keep daily and annual quantities distinct.

No default normative value is embedded in the model. The user-selected value, its source or rationale, target population, effective year and evidence class must be visible. A single per-capita value is a screening assumption, not a complete nutrition standard.

A later nutrition basket must replace the single scalar with evidence-based requirements that can account for age, sex, pregnancy/lactation where appropriate, activity and other relevant population characteristics. It must cover dietary energy and relevant nutrients, and distinguish nutrient requirements from food commodities.

### 3.4 Comparison

The initial comparison is between:
- FAOSTAT's validated total food-supply energy indicator, expressed in kcal/person/day, for the matching country/area and reference year; and
- the scenario requirement in the same unit and time basis.

The exact FAOSTAT item and element codes, labels, units and availability must be resolved from the downloaded source metadata and the imported data. Do not hard-code an assumed element code or infer it from a label fragment.

The existing item-role registry identifies item code `2901` as `grand_total / validated`. It is a candidate for the total-food comparison, subject to confirming that the selected element is defined for that item and that the row is not a geographic aggregate. This is a targeted use of the grand total; it does not make the other provisional hierarchy edges safe for cross-item summation.

For a region or the world, calculate a population-weighted per-capita availability from covered country/area records:

`weighted_availability = Σ(availability_r × population_r) / Σ(population_r)`

Use only records with compatible year, unit, element and geography. Report the population share covered by valid food-availability observations. Do not silently treat missing country observations as zero or extrapolate them without a separately labelled method.

The gap is:

`gap_kcal_per_person_day = availability - requirement`

A negative value indicates a shortfall against the selected scenario assumption; a positive value indicates availability above that benchmark. It is not proof of household-level food security or a feasible distribution plan.

## 4. Product taxonomy and aggregation policy

The source-native FAOSTAT item code remains the primary product identifier. External classifications (CPC, FCL, HS) are separate code systems and require explicit, versioned correspondence tables. Numeric-code equality is not a mapping rule.

The current state is intentionally conservative:

- official `items` and `itemsagg` codelists reconcile the observed codes and labels, but code/label identity does not establish a leaf or additive role;
- the FAO 2025 FBS handbook supplies aggregation levels and group names, but the project's 23 code-linked candidate edges remain provisional;
- the API `show_lists=true/false` probe returned 99 records in each response, no code changes, no changed fields and no candidate membership fields;
- no cross-item disjoint sum is currently authorized by the validated-leaf registry.

Consequences for the first release:

1. Use the validated Grand Total item only for the total-energy comparison, if its element definition and coverage pass validation.
2. Keep detailed commodity observations at their native item codes and units.
3. Display provisional categories only as labelled classifications or research groupings; do not calculate their totals.
4. Never add a parent aggregate to its children, or primary and derived products, without a validated disjoint membership and accounting-basis rule.
5. Keep mass, energy, protein, fat and monetary values in separate measures. Conversions require versioned, applicable factors and explicit transformations.

The first release does not need a fully resolved commodity tree to compare total food-energy availability with a scenario energy requirement. The commodity tree is required for defensible product-group breakdowns, commodity-basket calculations and production planning.

## 5. Geographic and temporal rules

- Canonical country/area key: `UN_M49:<zero-padded code>`.
- First release geography: source country/area records only.
- Macro-regions: derive from an explicit, versioned UN M49 crosswalk; never infer membership from display names.
- Reference year: 2027 population requirement compared initially with the latest available FAOSTAT year, 2024. The UI must label this as a historical availability baseline, not a 2027 forecast.
- Historical trend: retain 2010–2024 where coverage and definitions are comparable. Do not interpolate or forecast to 2027 without a separately specified model.
- A country/area with missing data is uncovered, not food-deficient by default.

## 6. First-release data contract

### Scenario inputs

A named scenario must retain at least:

- scenario identifier and version;
- target year (2027);
- population source and population release;
- requirement value and unit (`kcal/person/day`);
- requirement source/rationale and evidence class (`scenario_assumption` unless a sourced standard is encoded);
- comparison food-balance reference year (initially 2024);
- geographic aggregation method and crosswalk version;
- creation timestamp and model version.

### Comparable country/area observations

The calculation layer must resolve and retain:

- UN M49 country/area identifier;
- population persons for 2027;
- FAOSTAT area identifier and source area label;
- FAOSTAT item code and label;
- FAOSTAT element code and label;
- source year, value and exact unit;
- source flag and evidence/provenance metadata;
- inclusion/exclusion status and a machine-readable reason.

### Regional/global result

For every region and scenario, expose:

- population denominator;
- population covered by valid availability data and coverage percentage;
- population-weighted food-energy availability (kcal/person/day);
- scenario requirement (kcal/person/day);
- difference (kcal/person/day);
- availability-to-requirement ratio, only when requirement is positive;
- total daily and annual energy requirement, with explicit time basis;
- source year, source release, input hashes and transformation/version identifiers;
- quality warnings and exclusions.

A result with insufficient coverage or unresolved item/element semantics must be marked unavailable or provisional, not converted into a numeric headline.

## 7. First web screen

The first empirical food screen should be a **Food and nutrition baseline**, separate from both the synthetic optimizer demo and the empirical population explorer.

### Header and controls

Show:
- scenario name and target year;
- comparison baseline year (2024 initially);
- geographic scope (World, macro-region, country/area);
- selected daily energy requirement and its source/rationale;
- evidence and data-coverage status.

Do not provide an unlabelled default consumption norm.

### Headline indicators

Show four primary indicators:

1. Population in scope.
2. Population coverage of the food-availability source.
3. Food-energy availability (kcal/person/day).
4. Difference from the selected requirement (kcal/person/day and percentage).

If the calculation is not validated, show a clear unavailable/provisional state and the reason instead of fabricated or synthetic values.

### Analytical views

- **Availability vs requirement:** comparable kcal/person/day values by selected region.
- **Regional comparison:** table or map of availability, requirement, gap and population coverage.
- **Historical context:** 2010–2024 availability trend where source definitions and coverage permit.
- **Commodity explorer:** source-native item observations with element, unit and evidence metadata. Cross-item totals remain disabled unless aggregation is validated.
- **Methodology and data quality:** source release, reference years, missing coverage, exclusions, flags, transformations and known limitations.

The first screen must not display invented tonnes, food-group coverage percentages, shortage counts or production recommendations. Those become available only after the relevant mappings and calculations exist.

## 8. Validation and acceptance criteria

The first empirical baseline is acceptable only when:

1. Population and food records are restricted to compatible country/area geography.
2. The selected FAOSTAT total-energy item and element are identified by exact source codes and validated definitions.
3. The selected indicator is present with the expected unit and a documented reference year.
4. Population-weighted aggregation is tested against a hand-calculated fixture.
5. Missing observations reduce coverage and never become zero.
6. Duplicate or incompatible area/year/item/element observations are rejected or explicitly resolved.
7. Global and regional outputs preserve coverage denominators and provenance.
8. The requirement is an explicit scenario input, not an undocumented constant.
9. UI labels the 2024 availability vs 2027 requirement comparison as a baseline comparison, not a 2027 supply forecast.
10. No provisional commodity hierarchy is used to create additive cross-item totals.

## 9. Delivery sequence

### Increment A — model specification
This document fixes the objective, accounting layers, initial comparison, taxonomy safeguards, result contract and first-screen requirements.

### Increment B — data readiness audit
The raw-source audit tool is `wem2027.food_energy_readiness_audit`. Run it against the original FAOSTAT bulk CSV, not only the normalized file, because the normalized importer intentionally omits blank-value rows.

```bash
docker compose run --rm wem2027 \
  -m wem2027.food_energy_readiness_audit \
  'data/raw/faostat_food_balances/FoodBalanceSheets_E_All_Data_(Normalized).csv' \
  --output-dir data/derived/food_energy_candidate_audit
```

The audit filters item code `2901` by default and produces:
- `food_energy_candidate_audit.json`: source checksum, row counts, item labels, period, geography count and audit caveats;
- `food_energy_candidate_elements.csv`: every observed element-code/label/unit combination, with year span, flags, area coverage and blank/nonblank counts;
- `food_energy_candidate_years.csv`: the same coverage split by reference year;
- `food_energy_candidate_target_year_rows.csv`: all Grand Total rows for 2024, including blank values.

This is discovery, not semantic validation. It does not assume an element code, infer country-versus-aggregate geography, or select a candidate automatically. Review the 2024 rows against the official FAOSTAT FBS element definition and the source release. The FAOSTAT API documents an `elements` dimension codelist for domain `FBS`; preserve its raw response and retrieval metadata. Treat API query/filter codes and bulk-file display codes as potentially distinct until their correspondence is demonstrated. Then review flags, units, duplicates and the project's UN M49 geography crosswalk before any calculation.

### Increment B2 — WPP2024 geography alignment

The geography audit tool is `wem2027.food_energy_wpp_geography_audit`. It reuses the existing 2027 population observations (237 WPP2024 country/area records, including the official 2026-01-19 Togo interim update) and the existing UN M49 crosswalk. It does not create a second country list or modify the population baseline.

WPP2024 includes statistical geography code `158` (location metadata: `China, Taiwan Province of China`, ISO alpha-3 `TWN`). The current UNSD M49 list does not show this as a separate country/area: UNSD explains that it is considered part of China (code `156`) for M49 purposes, while code `158` may be used for strictly statistical purposes.

WPP2024 also includes location code `412`, named `Kosovo (under UNSC res. 1244)` in the WPP Data Portal, with ISO alpha-2 `XK` and alpha-3 `XKX`. This is a WPP location identifier, not a current country/area row in the canonical UNSD M49 list. The audit therefore applies explicit, source-labelled WPP statistical-geography supplements for `158` and `412` when they are absent from the canonical M49 crosswalk. These supplements are not inserted into or represented as rows from the official M49 crosswalk, and they do not merge or replace WPP population records.

References: [UNSD M49 FAQ](https://unstats.un.org/unsd/methodology/m49/), [UN WPP Data Portal location metadata for code 158](https://population.un.org/dataportal/data/indicators/19/locations/158/start/1980/end/2026/metadata/metadatalocations) and [WPP location metadata for code 412](https://population.un.org/dataportal/data/indicators/1/locations/412/start/2026/end/2030/metadata/metadatalocations).

Run it after the raw-source candidate audit and after the UN M49 crosswalk has been generated:

```bash
docker compose run --rm wem2027 \
  -m wem2027.food_energy_wpp_geography_audit \
  data/derived/food_energy_candidate_audit/food_energy_candidate_target_year_rows.csv \
  data/derived/population_2027.csv \
  data/derived/food_balance_geography/un_m49_geography_crosswalk.csv \
  --population-validation data/derived/population_2027_validation.json \
  --output-dir data/derived/food_energy_wpp_geography_audit
```

The audit is intentionally pinned to FAOSTAT item `2901`, element `664`, reference year `2024`, and unit `kcal/cap/d`. It checks that the population input contains the expected 237 country/area rows and that the Togo record is attributed to `WPP2024_Demographic_Indicators_Medium_Update_2026-01-19`.

Outputs:
- `food_energy_wpp_geography_audit.json`: source hashes, WPP population total, optional published-World residual, FAOSTAT geography classifications, coverage counts, population coverage and a population-weighted diagnostic.
- `faostat_food_energy_geographies.csv`: every selected FAOSTAT geography, its UN M49 classification, match status and original value/flag.
- `wpp_food_energy_country_area_coverage.csv`: all 237 WPP country/area records, including missing FAOSTAT rows and blank values as distinct statuses.

FAOSTAT global, regional, subregional and intermediate-region aggregates are retained as separate records and excluded from country/area coverage calculations. Codes absent from the UN M49 crosswalk remain unmatched unless covered by an explicitly documented source-specific statistical-geography supplement such as WPP codes `158` and `412`; country/area codes absent from WPP2024 are not silently reclassified as aggregates. The report distinguishes the canonical crosswalk from any applied supplement. The published FAOSTAT World value is reported separately and is never added to country observations.

The population-weighted Element 664 value is a coverage diagnostic using the 2027 WPP population weights. It is not a 2027 food-supply forecast, requirement comparison or complete nutrition assessment. Missing rows and blank values are never converted to zero. If the optional WPP validation manifest is present, its published World aggregate and post-Togo-update residual are reported separately from the country/area population sum.

### Increment B3 — classify WPP2024 food-energy coverage gaps

The post-processing tool is `wem2027.food_energy_coverage_gaps`. It consumes the 237-row coverage CSV produced by Increment B2 and does not change the original FAOSTAT or WPP inputs.

Versioned references:
- `data/reference/food_energy_geography_classification.csv`: one evidence-bearing classification row for each geography with `missing_faostat_row` or `blank_faostat_value`. Categories are `independent_country`, `dependent_territory`, `special_statistical_geography` and `other`. UN Member State membership is used as the conservative positive test for `independent_country`; the UN Non-Self-Governing Territories list and official territorial-status references are used for `dependent_territory`; WPP-specific statistical geographies are explicitly identified; unresolved or constitutionally distinct cases remain `other`. The latter is not a claim that those places are independent or dependent.
- `data/reference/food_energy_alternative_source_inventory.csv`: one row for every coverage gap. `not_assessed` means no geography-specific search was completed; it must not be interpreted as evidence that no source exists. Candidate sources are research leads only.

Run after Increment B2:

```bash
docker compose run --rm wem2027 \
  -m wem2027.food_energy_coverage_gaps \
  data/derived/food_energy_wpp_geography_audit/wpp_food_energy_country_area_coverage.csv \
  data/reference/food_energy_geography_classification.csv \
  data/reference/food_energy_alternative_source_inventory.csv \
  --output-dir data/derived/food_energy_coverage_gap_classification
```

Outputs:
- `wpp_food_energy_country_area_coverage_classified.csv`: all 237 WPP rows, retaining the original columns and coverage statuses, with geography category and source fields plus population rank.
- `food_energy_alternative_source_inventory.csv`: gap-only alternative-source inventory, sorted by WPP population.
- `food_energy_coverage_gap_classification.json`: counts and population totals by category and original coverage status.

Population rank is descending across all 237 WPP country/area rows, with M49 code as a deterministic tie-breaker. Category totals are calculated only for gap rows and must reconcile to the total population affected by gaps. The original `missing_faostat_row`, `blank_faostat_value` and `matched_value` statuses are preserved. No missing value is imputed, set to zero or replaced by a mean.

A discovered alternative indicator is not necessarily comparable to FAOSTAT Element 664. For example, a household food-security calorie-consumption measure is not equivalent to national food-supply availability. Alternative sources remain separate until a later methodology review establishes geography, year, unit, population basis, indicator definition and source provenance. This increment does not fill FAOSTAT gaps or feed alternative values into the baseline.

### Increment C — baseline calculation
Implemented by `wem2027.food_energy_baseline`: tested country/area alignment, population-weighted availability, explicit scenario requirement and coverage-aware country/global results. Region and subregion grouping uses the versioned UN M49 crosswalk and the documented WPP-specific geography supplements for codes 158 and 412. No optimizer is used.

### Increment D — empirical Streamlit screen
Implemented as a separate empirical food-energy mode. It reads only the derived baseline outputs, keeps synthetic optimization visibly separate, and exposes source/methodology disclosure and country/area coverage.

### Increment E — commodity basket and physical production model
Develop a versioned food-group basket and validated item mappings, nutrient/edible-portion conversions, commodity production and utilization accounts, trade, stocks and losses. Then connect land, water, energy, labour, capacity and logistics constraints.

## 10. Explicit non-goals of the first release

- A complete diet-quality or public-health assessment.
- A claim about actual household intake, affordability or equal access.
- A 2027 production forecast from 2024 availability data.
- A full FAOSTAT commodity hierarchy or CPC/FCL crosswalk.
- Commodity conversion, processing or primary-equivalent calculations without validated factors.
- Trade optimization, production expansion, resource allocation or monetary cost optimization.
- A declaration that the world can or cannot provide a decent standard of living.

These remain later model layers and must not be implied by the first baseline.


### Increment B4 — empirical food-energy baseline

The calculation tool is `wem2027.food_energy_baseline`. It consumes:
- the 237-row classified WPP coverage file from Increment B3;
- the FAOSTAT geography output from Increment B2;
- the canonical UN M49 geography crosswalk from the existing geography audit.

Run the baseline without a requirement scenario first:

```bash
docker compose run --rm wem2027 \
  -m wem2027.food_energy_baseline \
  data/derived/food_energy_coverage_gap_classification/wpp_food_energy_country_area_coverage_classified.csv \
  data/derived/food_energy_wpp_geography_audit/faostat_food_energy_geographies.csv \
  data/derived/food_balance_geography/un_m49_geography_crosswalk.csv \
  --output-dir data/derived/food_energy_baseline
```

A requirement comparison is optional, but when supplied it must be fully explicit. Add all three options to the command above:

- `--scenario-name`: a meaningful, versioned scenario name;
- `--requirement-kcal-person-day`: a positive value selected for that scenario;
- `--scenario-rationale`: the documented source, rationale and scope of the assumption.

The tool has no default requirement and rejects incomplete or non-positive scenarios. The value is a scenario assumption, not a recommendation or a complete nutrition standard.

Outputs:
- `food_energy_country_area_baseline.csv`: one row for each of the 237 WPP country/area records, including original FAOSTAT flags and notes, coverage status, population source attribution and optional scenario comparison.
- `food_energy_regional_baseline.csv`: UN M49 region and subregion aggregates, including population denominators, covered population, coverage shares, weighted availability and optional scenario comparison.
- `food_energy_baseline_summary.json`: source identifiers, input checksums, coverage counts and population totals, weighted availability, optional scenario results and methodological caveats.

Regional and subregional membership is derived from the supplied UN M49 crosswalk, with explicit WPP statistical-geography supplements for codes 158 and 412. Regional and subregional weighted availability is calculated from country/area observations with nonblank FAOSTAT values only; published FAOSTAT geographic aggregates are never added. The global weighted availability is calculated only over country/area observations with nonblank FAOSTAT values. The scenario's requirement for the full WPP population is reported separately from requirement for the covered population. Only the latter is compared with covered-population availability. No availability is extrapolated to missing or blank geographies. The published FAOSTAT geographic aggregates are not used in country-level calculations.

The Streamlit option **Empirical food-energy baseline (FAOSTAT 2024)** reads these derived outputs and permits an interactive, explicitly named and justified scenario assumption. It remains separate from the synthetic optimizer. The comparison is a 2024 availability baseline weighted by 2027 projected population, not a 2027 supply forecast or a complete nutrition assessment.


### Increment F — observed FAOSTAT element, item and unit mapping

The mapping audit is implemented by `wem2027.food_balance_mapping`. It combines the profiler outputs for observed items, elements and units with an official FAOSTAT elements codelist, the existing item-code reconciliation and the reviewed item-role register.

The official elements input may be either:
- the `FoodBalanceSheets_E_Elements.csv` file distributed with the FAOSTAT Food Balance Sheets bulk archive (columns `Element Code` and `Element`);
- a saved JSON response from the FAOSTAT API elements codelist for domain FBS.

The tool reads the source format directly and records the input checksum. For the bulk CSV, the report identifies the bulk archive and the source member filename. Do not rename another codelist (for example, an item codelist) to make it look like an elements file.

Run after the profiler and item taxonomy reconciliation have completed. With the bulk Elements CSV already extracted on the server:

```bash
docker compose run --rm wem2027 \
  -m wem2027.food_balance_mapping \
  data/derived/food_balance_profile \
  data/derived/food_balance_taxonomy/faostat_item_code_reconciliation.csv \
  data/derived/food_balance_item_roles/faostat_item_role_classification.csv \
  data/raw/faostat_food_balances/FoodBalanceSheets_E_Elements.csv \
  --output-dir data/derived/food_balance_mapping
```

The optional `--product-relations` argument should be supplied only when a reviewed/provisional relation CSV exists with the documented columns `source_item_code,target_item_code,status`. It is not required for the initial mapping run.

Outputs:
- food_balance_element_mapping.csv: observed element codes, official code/label/definition where matched, codelist match status, conservative semantic role and review status.
- food_balance_item_mapping.csv: all observed item codes, official reconciliation, existing reviewed item role, evidence and whether a provisional relation exists.
- food_balance_unit_mapping.csv: source units, candidate physical dimension and canonical-unit label where recognized; no conversion is applied.
- food_balance_mapping_summary.json: input checksums, row counts, mapping statuses, unresolved classifications and explicit safety boundaries.

Element roles are assigned only by exact normalized official labels from an explicit rule registry. The registry distinguishes supply/utilization flows, balance subtotals, stock changes, balancing items, per-capita indicators, ratio indicators, sourcing-flexibility indicators, demographic indicators, total energy supply and total nutrient supply. In particular, Element 661 (Food supply (kcal)) is not the per-capita/day indicator Element 664. Tourist consumption is retained as a distinct utilization component. Unrecognized or changed labels remain unclassified; suggested roles are marked provisional and are not accounting identities.

Item roles are reused from the reviewed register; codes absent from that register remain unclassified. For item labels whose only difference is the official suffix ` + (Total)`, the output preserves both source labels and the original reconciliation status while setting `label_difference_type=official_aggregate_total_suffix`. Other label differences are explicitly marked `other_label_difference`; the observed label is never overwritten. The existence of a provisional product relation is reported but never promotes it to validated.

Unit recognition is descriptive only: the original unit string is retained, no scale is silently changed, and no conversion factor is created or applied. `1000 No` is provisionally classified as a count expressed in thousands of units; the blank unit remains unresolved. Neither classification authorizes a conversion or makes records comparable without checking their element-specific denominator and meaning.

This increment does not infer CPC/FCL correspondences, authorize disjoint commodity sums, reconcile supply and utilization totals, or calculate a physical food balance. Its purpose is to create an auditable map of what the source contains and where further authoritative classification work is required.
