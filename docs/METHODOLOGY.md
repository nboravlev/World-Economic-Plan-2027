# WEM-2027 methodology — initial specification

## 1. Objective and interpretation

WEM-2027 is an analytical planning framework, not a claim that one globally centralized allocation mechanism is institutionally or politically implementable. Its first question is narrower and testable:

> Given explicit consumption standards, production capacities, resource endowments and transport constraints, can a stated set of essential goods and services be physically supplied to every region in a target year?

The model must distinguish:
- **Physical feasibility:** whether quantities can be produced and delivered in compatible units.
- **Economic valuation:** the monetary cost of production, logistics, investment and maintenance.
- **Distribution/access:** whether households and public services can actually obtain the goods.
- **Resilience:** whether the plan remains feasible under shocks and uncertainty.

A global aggregate surplus is not sufficient evidence of regional adequacy.

## 2. Accounting dimensions

The canonical observation key is:

`period × region × product × stage × source`

Every quantity has a unit and a defined boundary. Examples include tonnes of grain per year, cubic metres of potable water per day, MWh of electricity per year, and worker-hours per year. Do not aggregate unlike physical units into one total.

The initial regional balance for product `p` in region `r` is:

`production + imports - exports + stock withdrawals - stock additions - losses + unmet_demand = demand`

The first software prototype omits inventories and losses, so its implemented identity is:

`production + imports - exports + shortage = demand`

A shortage is an explicit slack variable, not hidden demand destruction.

## 3. Priority sequence

Build the baseline around a transparent, revisable decent-living standard. Initial domains:

1. Food and nutrition.
2. Safe drinking water and sanitation.
3. Electricity, clean cooking and thermal comfort.
4. Housing, construction and basic household goods.
5. Health and education services.
6. Mobility, communications and essential public infrastructure.

The quantitative standard must be sourced and disaggregated where possible by age, climate, household composition and urban/rural conditions. Avoid treating one consumption basket as universally adequate without sensitivity analysis.

## 4. Model layers

### A. Requirements and demand
Translate population and service standards into regional product/service requirements. Record demographic year, coverage, adequacy threshold and uncertainty.

### B. Production and technology
Represent facility/sector capacity, utilization, yields, conversion efficiencies, input-output coefficients, maintenance and ramp-up limits. Capacity is not the same as actual output.

### C. Natural resources and environment
Track land, freshwater by basin, energy carriers, minerals and ecological constraints. Resource availability must account for sustainable extraction, competing uses, seasonal variation and geography.

### D. Labour and capital
Represent labour by region, occupation and skill; distinguish total population from economically available labour. Include working-time assumptions, participation, training and occupational transition. Capital constraints include existing capacity, maintenance and investment lead times.

### E. Logistics and trade
Represent transport modes, route capacities, costs, transit times, border friction, cold chains, storage, losses and chokepoints. A route is not feasible merely because two regions exist.

### F. Stocks and time
Use monthly or quarterly periods where seasonality matters. Track inventories, strategic reserves, replenishment and lead times. A single annual balance can conceal intra-year shortages.

### G. Cost and affordability
Only after physical feasibility, calculate operating costs, capital expenditure, trade/transport costs and household affordability. Keep market prices, resource costs and social opportunity costs conceptually distinct.

## 5. Optimization formulation (prototype)

Decision variables:
- `x[r,p]`: production of product `p` in region `r`.
- `f[o,d,p]`: shipment from origin `o` to destination `d`.
- `u[r,p]`: unmet demand.

Minimize:

`Σ production_cost × x + Σ transport_cost × f + Σ shortage_penalty × u`

Subject to:
- Regional product conservation.
- Production capacity.
- Regional resource availability.
- Non-negativity.

The shortage penalty is a modelling device to prefer fulfilment; it is not a welfare valuation. Penalty magnitudes can affect allocation when constraints bind, so they must be explicit and sensitivity-tested. This LP is a prototype, not yet a full social-planning objective.

## 6. Required extensions before global conclusions

- Multi-period production, stocks, losses and seasonal demand.
- Transport capacity and transit time by mode and route.
- Multi-commodity production functions and input-output networks.
- Water-basin and grid-level energy constraints.
- Labour by skills, participation and safe working-time limits.
- Capital formation, depreciation, maintenance and construction lead times.
- Household/public-service distribution and affordability.
- Emissions, biodiversity and other environmental guardrails.
- Uncertainty, stress tests and scenario comparison.
- Calibration, validation and independent review.

## 7. Regionalization

Start with internationally comparable source geographies (countries or territories), retaining source identifiers. Aggregate into macro-regions only through a documented mapping table. Avoid hard-coded macro-regions that obscure within-region scarcity or trade.

## 8. Validation protocol

For every scenario:
1. Validate units, coverage, year and source metadata.
2. Check conservation identities and resource limits.
3. Compare modelled outputs with observed production/trade/inventory statistics.
4. Report unmet demand by region and product, not only globally.
5. Run sensitivity tests on demand standards, yields, capacities and logistics.
6. Publish assumptions and limitations with every result.

No model output should be labelled a feasible 2027 global plan until all essential domains have sufficiently complete data and constraints.
