# Development roadmap

## Phase 0 — reproducible foundation
- [x] Repository bootstrap and methodology.
- [x] Input schema and one-period regional LP prototype.
- [x] Unit tests for balances and shortages.
- [x] CI workflow and reproducible environment.
- [x] Synthetic demo dataset, visibly labelled.

## Phase 1 — empirical baseline
- [x] Initial source registry for population, food, water and energy.
- [x] Provenance-aware observation record contract and CSV template.
- [x] Define baseline year, 2027 projection treatment, geography and unit conventions.
- [x] Define UN M49-based country/area identifier convention and population import contract.
- [x] Implement UN WPP population importer and reconciliation-manifest tooling.
- [x] Implement explicit overlay for the official 2026-01-19 Togo interim update.
- [x] Run and reconcile the UN WPP 2024 population import for 2027 using the selected release files.
- [x] Add validated population observation loader and regional per-capita demand baseline.
- [x] Add empirical population explorer to Streamlit, isolated from synthetic optimization data.
- [x] Implement FAOSTAT Food Balances (2010-) importer, normalized output and source manifest.
- [x] Add streaming import and disk-backed duplicate validation for the full FAOSTAT bulk file.
- [x] Download and import the FAOSTAT 2010–2024 release on the project server; profile and reconcile its observed item codes.
- [x] Add a provenance-aware reconciliation tool for observed FAOSTAT Food Balances item codes against the official domain item codelist.
- [x] Extend reconciliation to the separate official FAOSTAT itemsagg codelist.
- [x] Run the item-code reconciliation against the server's 124 observed item codes and retain the output report.
- [ ] Establish an explicit official correspondence from Food Balances item codes to CPC/FCL; do not infer it from numeric code equality.
- [x] Add a conservative FAOSTAT Food Balances item-role registry; unresolved codes default to unclassified and only validated leaves can enter disjoint commodity sums.
- [x] Transcribe the FAO 2025 FBS aggregation structure as provisional parent-child candidates; exact item-code correspondence remains pending.
- [x] Add an audit tool for official FAOSTAT FBS aggregate metadata and candidate parent-child edges.
- [ ] Run the hierarchy metadata audit on the project server and review its evidence report.
- [x] Add a structural probe for the documented FAOSTAT FBS dimension-codelist `show_lists` parameter.
- [x] Run the `show_lists=true/false` probe on the project server; the 99-record responses had no changed fields or candidate membership metadata.
- [ ] Resolve provisional aggregate candidates against a code-bearing, versioned official Food Balances classification reference.
- [x] Define the global food-balance objective, accounting layers, initial energy comparison, result contract and first web-screen specification.
- [x] Implement a raw-source audit for Grand Total item 2901, preserving all observed element/unit candidates, flags, years and blank-value rows.
- [x] Run the Grand Total food-energy candidate audit on the project server; identify Element 664 as the food-energy availability candidate and inspect 2024 rows, units and flags.
- [x] Implement a food-energy geography audit against the existing WPP2024 country/area baseline and UN M49 crosswalk.
- [x] Run the WPP2024 food-energy geography audit on the project server and review country/area and population coverage.
- [x] Add an evidence-bearing geography classification reference for food-energy coverage gaps.
- [x] Add a post-processing audit for gap categories, population totals, population ranking and required CSV schema validation.
- [x] Add a separate official alternative-source inventory; do not merge candidates into FAOSTAT.
- [x] Run the coverage-gap classification tool on the project server and review category population totals and alternative-source inventory.
- [x] Implement and validate population-weighted food-energy availability and scenario-requirement comparisons with explicit coverage.
- [x] Expose the empirical food-energy baseline in a dedicated Streamlit view, separate from synthetic optimization.
- [x] Add a reproducible mapping audit for observed FAOSTAT FBS elements, items and source units, preserving official codelist reconciliation and reviewed item roles.
- [x] Run the FAOSTAT element/item/unit mapping audit on the project server; review element roles, systematic aggregate-label suffixes and unit semantics, retaining blank units as unresolved.
- [ ] Map FAOSTAT elements and products into validated physical balance categories.
- [ ] Build an evidence-based nutrition and food commodity basket; do not treat a single calorie threshold as a complete diet standard.
- [ ] Import AQUASTAT water resources and withdrawals; identify basin-level gaps.
- [ ] Select a licence-cleared energy dataset and import energy balances.
- [ ] Source registry and data ingestion pipeline with reproducible versioning and checksums.

## Phase 2 — production system
- [ ] Sector/product taxonomy and input-output coefficients.
- [ ] Capacity, yields, utilization and maintenance.
- [ ] Labour by occupation and skills.
- [ ] Capital stock and investment lead times.

## Phase 3 — logistics and time
- [ ] Trade flows and transport network.
- [ ] Route capacities, costs and transit times.
- [ ] Inventories, seasonality and losses.
- [ ] Multi-period optimization.

## Phase 4 — distribution, cost and resilience
- [ ] Household access and affordability.
- [ ] Health, education, housing and public infrastructure.
- [ ] Environmental constraints.
- [ ] Stress tests and uncertainty scenarios.
- [ ] Cost and investment assessment.

## Phase 5 — exploration interface
- [x] Regional balance explorer (synthetic demonstration model).
- [x] Empirical population explorer (UN WPP 2024).
- [ ] Empirical food and nutrition baseline explorer.
- [ ] Shortage and bottleneck maps.
- [ ] Scenario comparison with saved, named scenarios.
- [ ] Downloadable, provenance-preserving outputs.
