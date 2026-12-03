# Empirical baseline: data architecture and first collection plan

## 1. Purpose

This document defines how WEM-2027 will turn international statistics into auditable model inputs. It does **not** claim that a complete 2027 global balance has already been calculated. No empirical observations have yet been imported into the repository.

The first objective is to establish a consistent baseline from the latest sufficiently complete observed year, then construct an explicitly labelled 2027 scenario. Observed 2024 values must not be silently relabelled as 2027 values.

## 2. Temporal design

Use three distinct time concepts:

- **Observed baseline:** latest year with sufficiently broad and internally consistent coverage for a domain. The current initial target is 2024 for food and energy, subject to source-specific country coverage.
- **Bridge period:** 2025–2026. Use observations where available; otherwise use documented estimates or scenario assumptions.
- **Plan year:** 2027. Store projections and normative requirements as estimates or scenario assumptions, never as observed facts.

The model must retain the source reference year even when a value is transformed or projected to 2027. Every projection must identify its method and inputs.

## 3. Initial source registry

The machine-readable registry is `data/sources.yml`. It records the preferred dataset, geographic coverage, temporal coverage, access route and unresolved limitations.

| Domain | Preferred source | Intended use | Initial caution |
|---|---|---|---|
| Population | UN World Population Prospects 2024 | 2027 population by country/area and age | Select a projection variant and retain age/sex dimensions |
| Food | FAOSTAT Food Balances / Supply Utilization Accounts | Food supply, utilization, imports, exports and commodity-level context | Food balance sheets are not the same as actual household intake |
| Water | FAO AQUASTAT | Renewable resources, withdrawals, irrigation and water stress context | Country-level values do not resolve river-basin scarcity |
| Energy | IEA energy statistics/balances; assess open alternatives | Energy supply, transformation and final consumption by carrier | Confirm dataset-level licence before ingestion or redistribution |

### Source facts checked for this baseline

- FAOSTAT describes coverage across more than 245 countries and territories. FAO's 23 November 2026 release reports food balance sheet estimates for 2010–2024, covering 181 countries and around 400 primary and derived products.
- FAO describes AQUASTAT as a country-level information system with more than 180 water-resource and agricultural-water variables and indicators, with series beginning in 1960.
- UN World Population Prospects 2024 provides estimates and projections for 237 countries or areas through 2100, including annual age detail.
- IEA's July 2026 World Energy Balances product describes energy balances for 156 countries and 34 regional aggregates, with data generally through 2024. The IEA product page contains specific licensing conditions, including restrictions for some modelling and redistribution use cases. Treat this source as **licence review required**, not as automatically open data.

These are descriptions of source products, not proof that their underlying records have been downloaded, checked or harmonized for WEM-2027.

## 4. Geography

Use country/territory-level source identifiers as the initial atomic geography. Do not start with broad macro-regions: they can conceal local shortages, basin constraints and unequal access.

The canonical geography layer will include:

- stable source identifier (preferably UN M49 where applicable);
- ISO alpha-3 code where available;
- official short name and source name;
- validity period for the identifier;
- documented crosswalks for source-specific territories and aggregates.

Do not treat a source's own regional aggregates as countries. Store aggregates separately and avoid adding them to their member countries in global totals.

Water will require a second geography layer based on river basins and aquifers. Energy will eventually require grid and balancing-area boundaries. Country is the first common denominator, not the final physical geography.

## 5. Observation contract

The `Observation` data class in `wem2027.observations` defines the initial record contract. A record contains:

- unique observation identifier;
- variable name and numeric value;
- explicit unit;
- geographic identifier;
- reference year;
- evidence class;
- source identifier, dataset name and HTTPS URL;
- retrieval timestamp;
- transformation description;
- uncertainty or quality note.

Evidence classes:

- `observed`: directly reported by a source;
- `estimated`: derived from observations using a documented method;
- `scenario_assumption`: chosen explicitly for a scenario or normative standard;
- `synthetic_demo`: invented only for tests or interface demonstrations.

Negative numeric values are allowed because some valid indicators (for example, net trade) are signed. Domain-specific rules must validate whether a particular variable can be negative.

Missing values are not zero. Do not fill gaps without an explicit method, uncertainty note and retained evidence class.

## 6. Units and normalization

Keep raw source values and normalized model values as separate fields or linked records. Every normalized value must record its conversion and denominator.

Initial unit conventions:

- population: persons;
- food commodities: tonnes/year for mass balances; kcal/person/day or g/person/day for dietary adequacy indicators;
- water: m³/year or m³/day, with withdrawal, consumption and renewable availability kept distinct;
- energy: TJ/year or MWh/year for energy quantities, with electricity and fuels not conflated;
- land: hectares;
- labour: worker-hours/year, disaggregated by occupation/skill where possible.

Do not add energy carriers by mass or volume. Convert to energy only with source-specific calorific values and documented conventions. Do not equate water withdrawal with consumptive use.

## 7. First collection sequence

1. **Population denominator:** obtain WPP 2024 country/area population projections for 2027, including age and sex where possible. Record the selected scenario variant.
2. **Food supply and trade:** collect FAOSTAT food balances and supply-utilization accounts, starting with 2024 and the 2010–2024 series. Separate domestic production, imports, exports, stock variation, feed, seed, processing, losses and food available for human consumption where the source provides them.
3. **Nutrition standard:** define a transparent requirement basket separately from observed availability. Start with energy and major nutrient adequacy; do not infer a healthy diet from calorie availability alone.
4. **Water:** collect AQUASTAT renewable freshwater resources, withdrawals by sector, irrigation and stress indicators. Flag countries where basin-level data are necessary before declaring feasibility.
5. **Energy:** establish a licence-cleared dataset for supply and final consumption by carrier. Keep electricity generation, transformation losses and final consumption distinct.
6. **Reconciliation:** compare country sums with source-published regional/world aggregates, investigate coverage differences, and document non-additivity or residuals.

## 8. Quality gates before optimization

A domain is ready for model ingestion only when:

- the source and dataset version are recorded;
- geography and year coverage are explicit;
- units and denominators are defined;
- missingness and imputation are visible;
- evidence classes are preserved;
- source totals and regional sums have been reconciled;
- licensing permits the intended use;
- the transformation can be reproduced.

Until then, values may be explored in research notes but must not be represented as validated optimization inputs.

## 9. Next deliverable

The next data-focused increment should add a country/territory geography table and a first reproducible population extraction from UN WPP 2024. Then build the food-balance import and reconciliation pipeline. Water and energy follow as separate domain modules because their physical boundaries and accounting conventions differ.
