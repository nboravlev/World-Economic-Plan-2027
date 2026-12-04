# World Economic Plan 2027 (WEM-2027)

A transparent, data-driven framework for assessing whether the world economy can provide a decent baseline of goods and services to the global population in 2027.

## Status

Research and prototype stage. No results are a validated global economic plan until calibrated against traceable statistical sources and independently reviewed.

## Principles

1. **Physical feasibility before monetary valuation.** Balance food, water, energy, materials, labour and transport in their own units; assess monetary costs separately.
2. **Regional accounting.** Represent demand, production, resources, stocks and trade by region, product and period.
3. **Traceability.** Every empirical input records its source, reference year, unit, geographic scope, transformation and quality note.
4. **Explicit uncertainty.** Estimates, missing values and synthetic demonstration data are never presented as observations.
5. **Distribution matters.** Global sufficiency does not guarantee access for every region or household.

## Scope

- Essential consumption and service requirements.
- Production capacity and input requirements.
- Food, water, energy, land and material constraints.
- Labour availability and skills.
- Transport, trade, inventories and losses.
- Regional physical balances, shortages and resilience reserves.
- Monetary valuation, affordability and investment needs.
- Scenarios and sensitivity analysis.

## Initial technical direction

Python 3.11+, pandas, NumPy, SciPy/HiGHS for constrained optimization, Streamlit for an exploratory interface, and pytest for validation. The first computational prototype will be small and auditable, not a complete global input-output model.

## Data policy

Synthetic data may test software and demonstrate the interface. It must be labelled **synthetic** in data files, UI and documentation. Empirical inputs will be introduced only with source metadata and documented transformations.

## Running the project

See [docs/RUNNING.md](docs/RUNNING.md) for server setup, Docker build, test commands, and data-ingestion examples. The current Docker configuration runs one-off commands; there is not yet a persistent web service.

## Development workflow

Changes are developed on feature branches and submitted as pull requests to `main`.

The methodology, data policy and model specification are documented under `docs/`.
