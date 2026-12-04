# Population data loader and regional demand baseline

## Purpose

This layer reads the normalized population observations produced by
`wem2027.population` and makes the population denominator available for
regional calculations. It is deliberately separate from the optimizer and
does not modify the synthetic Streamlit demonstration.

## Load the empirical population layer

After running the WPP importer, load the generated observations file:

```python
from wem2027.population_data import load_population_dataset

population = load_population_dataset(
    "data/derived/population_2027.csv",
    year=2027,
)
print(len(population.regions))
print(population.population_persons[:5])
```

The loader validates the shared observation schema, the requested reference
year, the `population_total` variable, the `persons` unit, positive whole
population counts, unique region identifiers and source provenance. It
preserves the original `Observation` records, including the separate Togo
interim-update dataset attribution. Rows for other years are ignored; missing
or empty coverage for the requested year is an error.

The loader does not add World or regional aggregate rows, estimate missing
countries, or modify the imported population values.

## Calculate a regional demand baseline

A demand requirement is a separate model assumption. For a product with an
annual per-capita requirement, regional demand is:

```text
D[r, product] = population[r] * requirement_per_person
```

Example only — the value below is illustrative and is **not** a nutrition
standard or an empirical estimate:

```python
from wem2027.demand import build_regional_demand_baseline

grain_demand = build_regional_demand_baseline(
    population,
    product="grain",
    per_capita_requirement=0.2,
    demand_unit="tonnes/year",
    per_capita_unit="tonnes/person/year",
)
```

The result carries region identifiers, reference year, product, total-demand
unit and per-capita unit. Units are explicit labels; the function does not
perform dimensional conversion. The returned demand is classified as a
scenario assumption because it combines an estimated population projection
with an assumed per-capita requirement.

Do not reuse the illustrative value above as a real planning norm. A defensible
food basket requires a separately sourced and documented nutritional
methodology, commodity conversion factors and loss assumptions.

## Scope boundary

This module does not connect to `ModelData`, invoke the optimizer, infer
production capacity, or alter the Streamlit interface. It establishes a
validated regional denominator and a transparent first demand calculation.
