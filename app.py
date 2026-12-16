"""Streamlit entry point for WEM-2027 explorers."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

from wem2027.balance import regional_balance_residual, resource_consumption
from wem2027.demand import build_regional_demand_baseline
from wem2027.demo import DEMO_LABEL, DEMO_NOTE, build_synthetic_demo_data
from wem2027.optimize import solve
from wem2027.population_data import load_population_dataset
from wem2027.population_explorer import build_population_frame

DATA_DIR = Path("data/derived")
POPULATION_PATH = DATA_DIR / "population_2027.csv"
GEOGRAPHY_PATH = DATA_DIR / "geography.csv"
VALIDATION_PATH = DATA_DIR / "population_2027_validation.json"
FOOD_BASELINE_DIR = DATA_DIR / "food_energy_baseline"
FOOD_BASELINE_PATH = FOOD_BASELINE_DIR / "food_energy_country_area_baseline.csv"
FOOD_BASELINE_SUMMARY_PATH = FOOD_BASELINE_DIR / "food_energy_baseline_summary.json"
FOOD_REGIONAL_BASELINE_PATH = FOOD_BASELINE_DIR / "food_energy_regional_baseline.csv"

st.set_page_config(page_title="WEM-2027 | Explorers", page_icon="🌍", layout="wide")
st.title("World Economic Plan 2027")
st.subheader("Regional data and physical-balance explorers")

mode = st.radio(
    "Explorer mode",
    options=(
        "Synthetic balance demo",
        "Empirical population (UN WPP 2024)",
        "Empirical food-energy baseline (FAOSTAT 2024)",
    ),
    horizontal=True,
)

if mode == "Empirical population (UN WPP 2024)":
    st.header("Population baseline for 2027")
    st.caption(
        "UN World Population Prospects 2024, Medium variant. Country/area rows only; "
        "population values are projections (estimated), not observed counts."
    )
    if not POPULATION_PATH.is_file():
        st.error(
            f"Population dataset not found: {POPULATION_PATH}. "
            "Run the WPP importer as described in docs/RUNNING.md. "
            "The application will not silently substitute synthetic data."
        )
        st.stop()
    try:
        population = load_population_dataset(POPULATION_PATH, year=2027)
        frame = build_population_frame(population, GEOGRAPHY_PATH)
    except (OSError, ValueError) as exc:
        st.error(f"Could not load the empirical population dataset: {exc}")
        st.stop()

    total_population = sum(population.population_persons)
    metrics = st.columns(3)
    metrics[0].metric("Population (country/area sum)", f"{total_population:,.0f}")
    metrics[1].metric("Countries and areas", f"{len(population.regions):,}")
    metrics[2].metric("Reference year", str(population.reference_year))
    source_datasets = sorted({item.source_dataset for item in population.observations})
    st.write("**Source:** United Nations, World Population Prospects 2024, Medium variant.")
    st.write("**Evidence class:** estimated — demographic projection.")
    st.write("**Dataset attribution:** " + "; ".join(source_datasets))
    st.info(
        "The total above is the sum of country/area records after applying the official "
        "Togo interim update dated 2026-01-19. It is not the separately published UN "
        "World aggregate, which was not revised in that update."
    )
    if VALIDATION_PATH.is_file():
        try:
            manifest = json.loads(VALIDATION_PATH.read_text(encoding="utf-8"))
            world_total = manifest.get("world_aggregate_persons")
            difference = manifest.get("difference_persons")
            if world_total is not None:
                st.caption(
                    f"Published World aggregate: {int(world_total):,} persons. "
                    + (
                        f"Country/area sum minus World aggregate: {int(difference):,} persons."
                        if difference is not None else ""
                    )
                )
        except (OSError, ValueError, TypeError):
            st.warning("The validation manifest exists but could not be read.")

    st.header("Country and area population")
    search = st.text_input("Filter by country/area or region identifier")
    display_frame = frame
    if search.strip():
        mask = (
            display_frame["Location"].astype(str).str.contains(search, case=False, na=False)
            | display_frame["Region ID"].astype(str).str.contains(search, case=False, na=False)
            | display_frame["ISO3"].astype(str).str.contains(search, case=False, na=False)
        )
        display_frame = display_frame.loc[mask]
    st.dataframe(
        display_frame.sort_values("Population (persons)", ascending=False),
        use_container_width=True,
        hide_index=True,
    )
    st.subheader("Largest populations")
    chart_frame = frame.nlargest(15, "Population (persons)").set_index("Location")
    st.bar_chart(chart_frame["Population (persons)"], use_container_width=True)

    st.header("Scenario demand calculator")
    st.caption("Enter an explicit per-capita assumption; no default norm is supplied.")
    per_capita = st.number_input(
        "Annual requirement, tonnes per person",
        min_value=0.0, value=0.0, step=0.01, format="%.4f",
        help="Enter an explicit scenario assumption. Zero disables calculation.",
    )
    if per_capita > 0:
        baseline = build_regional_demand_baseline(
            population, product="grain", per_capita_requirement=per_capita,
            demand_unit="tonnes/year", per_capita_unit="tonnes/person/year",
        )
        demand_frame = pd.DataFrame({
            "Region ID": baseline.regions,
            "Population (persons)": population.population_persons,
            "Scenario demand (tonnes/year)": baseline.demand,
        })
        st.metric("Global scenario demand", f"{float(baseline.demand.sum()):,.0f} tonnes/year")
        st.caption(
            f"Evidence class: {baseline.evidence_class.value}. Assumed requirement: "
            f"{per_capita:g} tonnes/person/year. This is not observed food demand "
            "or a recommended norm."
        )
        st.dataframe(
            demand_frame.sort_values("Scenario demand (tonnes/year)", ascending=False),
            use_container_width=True, hide_index=True,
        )

    with st.expander("Methodology and limitations"):
        st.markdown("""
        - Geography: UN WPP country/area records, identified by UN M49.
        - Population: 1 July 2027, Medium variant; source values converted from
          thousands of persons to persons during ingestion.
        - The official 2026-01-19 interim update replaces the Togo country/area
          row. The published World aggregate was not updated; the difference is
          reported rather than silently reconciled.
        - The demand calculator multiplies population by a user-entered
          per-capita scenario assumption. Units are explicit and no conversion
          or normative recommendation is inferred.
        - This view does not estimate production, resources, trade, inventories,
          labour, prices or shortages. It does not call the optimizer.
        """)
    st.stop()

if mode == "Empirical food-energy baseline (FAOSTAT 2024)":
    st.header("Food-energy availability baseline")
    if (
        not FOOD_BASELINE_PATH.is_file()
        or not FOOD_BASELINE_SUMMARY_PATH.is_file()
        or not FOOD_REGIONAL_BASELINE_PATH.is_file()
    ):
        st.error(
            f"Empirical food-energy baseline not found in {FOOD_BASELINE_DIR}. "
            "Run wem2027.food_energy_baseline as described in docs/FOOD_BALANCE_MODEL.md. "
            "The application will not silently substitute synthetic data."
        )
        st.stop()
    try:
        food_frame = pd.read_csv(FOOD_BASELINE_PATH)
        food_summary = json.loads(FOOD_BASELINE_SUMMARY_PATH.read_text(encoding="utf-8"))
        regional_frame = pd.read_csv(FOOD_REGIONAL_BASELINE_PATH)
    except (OSError, ValueError, pd.errors.ParserError) as exc:
        st.error(f"Could not load the empirical food-energy baseline: {exc}")
        st.stop()

    coverage = food_summary["coverage"]
    metrics = st.columns(4)
    metrics[0].metric("WPP population", f"{coverage['total_population_persons']:,.0f}")
    metrics[1].metric(
        "Food-data population coverage",
        f"{float(coverage['population_coverage_share']):.2%}",
    )
    metrics[2].metric(
        "Covered population",
        f"{coverage['covered_population_persons']:,.0f}",
    )
    metrics[3].metric(
        "Weighted availability",
        (
            f"{float(food_summary['covered_population_food_energy']['population_weighted_availability_kcal_person_day']):,.1f}"
            " kcal/person/day"
        ),
    )
    st.caption(
        "FAOSTAT Food Balances, November 2026 release: Item 2901 (Grand Total), "
        "Element 664 (Food supply), reference year 2024. Population weights: "
        "UN WPP 2024 Medium variant, 2027, including the official Togo interim update."
    )
    status_counts = coverage["status_counts"]
    st.write(
        "**Coverage:** "
        + "; ".join(f"{key}: {value}" for key, value in sorted(status_counts.items()))
    )
    st.info(
        "This is a 2024 food-supply availability baseline weighted by 2027 population, "
        "not a 2027 supply forecast. FAOSTAT availability is not household intake or "
        "equal access. Missing rows and blank values are not imputed."
    )

    st.subheader("Explicit requirement scenario")
    st.caption(
        "Enter a scenario assumption to compare availability and requirement. "
        "No default nutritional norm is supplied."
    )
    requirement = st.number_input(
        "Requirement, kcal/person/day",
        min_value=0.0,
        value=0.0,
        step=50.0,
        format="%.1f",
        help="Zero disables the comparison; enter a positive value only when you have an explicit scenario assumption.",
    )
    if requirement > 0:
        scenario_name = st.text_input("Scenario name")
        scenario_rationale = st.text_input("Scenario rationale / source")
        if not scenario_name.strip() or not scenario_rationale.strip():
            st.warning("Provide a scenario name and rationale to enable the comparison.")
        else:
            matched = food_frame.loc[food_frame["coverage_status"] == "matched_value"].copy()
            matched["food_value_kcal_capita_day"] = pd.to_numeric(
                matched["food_value_kcal_capita_day"], errors="raise"
            )
            matched["population_persons"] = pd.to_numeric(
                matched["population_persons"], errors="raise"
            )
            matched["scenario_requirement_kcal_person_day"] = requirement
            matched["availability_minus_requirement_kcal_person_day"] = (
                matched["food_value_kcal_capita_day"] - requirement
            )
            matched["availability_to_requirement_ratio"] = (
                matched["food_value_kcal_capita_day"] / requirement
            )
            covered_population = int(matched["population_persons"].sum())
            weighted_availability = float(
                (matched["food_value_kcal_capita_day"] * matched["population_persons"]).sum()
                / covered_population
            )
            weighted_gap = weighted_availability - requirement
            covered_requirement = requirement * covered_population
            availability_total = float(
                (matched["food_value_kcal_capita_day"] * matched["population_persons"]).sum()
            )
            scenario_metrics = st.columns(3)
            scenario_metrics[0].metric(
                "Availability minus requirement",
                f"{weighted_gap:,.1f} kcal/person/day",
            )
            scenario_metrics[1].metric(
                "Availability / requirement",
                f"{weighted_availability / requirement:.3f}",
            )
            scenario_metrics[2].metric(
                "Net daily gap (covered population)",
                f"{availability_total - covered_requirement:,.0f} kcal/day",
            )
            st.caption(
                f"Scenario: {scenario_name}. Assumption: {requirement:,.1f} kcal/person/day. "
                f"Rationale: {scenario_rationale}. The comparison applies only to "
                f"{covered_population:,.0f} people with nonblank FAOSTAT values."
            )
            st.caption(
                f"Requirement for all 2027 WPP population: "
                f"{requirement * int(coverage['total_population_persons']):,.0f} kcal/day. "
                f"Requirement for covered population only: {covered_requirement:,.0f} kcal/day. "
                "The all-population requirement is not subtracted from covered-only availability."
            )
            st.subheader("Availability and scenario gap by country/area")
            st.dataframe(
                matched.sort_values("population_persons", ascending=False)[[
                    "geography_name", "m49_code", "population_persons",
                    "food_value_kcal_capita_day",
                    "scenario_requirement_kcal_person_day",
                    "availability_minus_requirement_kcal_person_day",
                    "availability_to_requirement_ratio",
                ]],
                use_container_width=True,
                hide_index=True,
            )

    st.subheader("Regional comparison")
    region_view = regional_frame.loc[regional_frame["aggregation_level"] == "region"].copy()
    region_view["population_coverage_share"] = pd.to_numeric(
        region_view["population_coverage_share"], errors="raise"
    )
    region_view["population_weighted_availability_kcal_person_day"] = pd.to_numeric(
        region_view["population_weighted_availability_kcal_person_day"], errors="coerce"
    )
    subregion_view = regional_frame.loc[
        regional_frame["aggregation_level"] == "subregion"
    ].copy()
    regional_columns = [
        "geography_name", "geography_code", "population_persons",
        "covered_population_persons", "population_coverage_share",
        "population_weighted_availability_kcal_person_day",
    ]
    if (
        requirement > 0
        and scenario_name.strip()
        and scenario_rationale.strip()
    ):
        for aggregation in (region_view, subregion_view):
            aggregation["scenario_requirement_kcal_person_day"] = requirement
            aggregation["availability_minus_requirement_kcal_person_day"] = (
                aggregation["population_weighted_availability_kcal_person_day"]
                - requirement
            )
            aggregation["availability_to_requirement_ratio"] = (
                aggregation["population_weighted_availability_kcal_person_day"]
                / requirement
            )
            aggregation["covered_population_net_gap_kcal_day"] = (
                aggregation["availability_minus_requirement_kcal_person_day"]
                * aggregation["covered_population_persons"]
            )
        regional_columns.extend([
            "scenario_requirement_kcal_person_day",
            "availability_minus_requirement_kcal_person_day",
            "availability_to_requirement_ratio",
            "covered_population_net_gap_kcal_day",
        ])
    st.dataframe(
        region_view.sort_values("population_persons", ascending=False)[regional_columns],
        use_container_width=True,
        hide_index=True,
    )
    with st.expander("Subregional comparison"):
        st.dataframe(
            subregion_view.sort_values("population_persons", ascending=False)[regional_columns],
            use_container_width=True,
            hide_index=True,
        )

    st.subheader("Country and area baseline")
    search = st.text_input("Filter by country/area or M49 code", key="food_energy_search")
    display_food = food_frame
    if search.strip():
        mask = (
            display_food["geography_name"].astype(str).str.contains(search, case=False, na=False)
            | display_food["m49_code"].astype(str).str.contains(search, case=False, na=False)
            | display_food["iso3_code"].astype(str).str.contains(search, case=False, na=False)
        )
        display_food = display_food.loc[mask]
    st.dataframe(
        display_food.sort_values("population_persons", ascending=False)[[
            "geography_name", "m49_code", "population_persons",
            "food_value_kcal_capita_day", "food_unit", "food_flag",
            "coverage_status", "geography_category",
        ]],
        use_container_width=True,
        hide_index=True,
    )
    with st.expander("Methodology and limitations"):
        st.markdown("""
        - FAOSTAT Item 2901, Element 664, 2024; original source flag and note retained.
        - Population: UN WPP 2024 Medium variant, 1 July 2027; country/area rows only.
        - The Togo population row uses the official 2026-01-19 interim update.
        - Published FAOSTAT World, regional, subregional and intermediate-region rows
          are excluded from country-level calculations.
        - The weighted availability denominator includes only population with a
          nonblank FAOSTAT value. Missing rows and blank values remain distinct.
        - Scenario requirement is an explicit assumption, not a recommended norm.
          Requirement for all population is reported separately from covered-only
          comparison; availability is never extrapolated to uncovered population.
        - This screen does not measure household intake, affordability, diet quality,
          production, trade, inventories, logistics or shortages.
        """ )
    st.stop()

# The synthetic model remains isolated from empirical population data.
st.warning(f"**{DEMO_LABEL}**\n\n{DEMO_NOTE}")
st.sidebar.header("Scenario parameters")
demand_scale = st.sidebar.slider("Demand multiplier", 0.50, 1.50, 1.00, 0.05)
capacity_scale = st.sidebar.slider(
    "Production and resource capacity multiplier", 0.50, 1.50, 1.00, 0.05,
)
data = build_synthetic_demo_data(demand_scale=demand_scale, capacity_scale=capacity_scale)
result = solve(data)
if not result.is_optimal:
    st.error(f"Optimization did not return an optimal solution: {result.message}")
    st.stop()
assert result.production is not None
assert result.shipments is not None
assert result.shortage is not None
inbound = result.shipments.sum(axis=0)[:, 0]
outbound = result.shipments.sum(axis=1)[:, 0]
shortage = result.shortage[:, 0]
residual = regional_balance_residual(data, result.production, result.shipments, result.shortage)[:, 0]
total_demand = float(data.demand.sum())
total_shortage = float(shortage.sum())
shortage_share = total_shortage / total_demand if total_demand else 0.0
metrics = st.columns(4)
metrics[0].metric("Demand", f"{total_demand:,.1f} t/year")
metrics[1].metric("Production", f"{float(result.production.sum()):,.1f} t/year")
metrics[2].metric("Unmet demand", f"{total_shortage:,.1f} t/year")
metrics[3].metric("Shortage share", f"{shortage_share:.1%}")
st.caption("The objective is a synthetic cost index, not currency; it checks model mechanics only.")
st.header("Regional balance")
balance = pd.DataFrame({
    "Region": data.regions, "Demand (t/year)": data.demand[:, 0],
    "Production (t/year)": result.production[:, 0], "Imports (t/year)": inbound,
    "Exports (t/year)": outbound, "Shortage (t/year)": shortage,
    "Balance residual (t/year)": residual,
})
st.dataframe(balance, use_container_width=True, hide_index=True)
st.subheader("Demand, production and shortage")
st.bar_chart(balance.set_index("Region")[["Demand (t/year)", "Production (t/year)", "Shortage (t/year)"]], use_container_width=True)
st.header("Resource constraints")
used = resource_consumption(data, result.production)
resource_units = {"land": "ha/year", "water": "m³/year", "energy": "MWh/year"}
resource_rows = []
for region_index, region in enumerate(data.regions):
    for resource_index, resource in enumerate(data.resources):
        available = float(data.resource_available[region_index, resource_index])
        consumption = float(used[region_index, resource_index])
        resource_rows.append({
            "Region": region, "Resource": resource, "Unit": resource_units[resource],
            "Used": consumption, "Available": available,
            "Utilization (%)": 100.0 * consumption / available if available > 0 else 0.0,
        })
st.dataframe(pd.DataFrame(resource_rows), use_container_width=True, hide_index=True)
st.header("Interregional shipments")
shipment_rows = []
for origin_index, origin in enumerate(data.regions):
    for destination_index, destination in enumerate(data.regions):
        quantity = float(result.shipments[origin_index, destination_index, 0])
        if quantity > 1e-8:
            shipment_rows.append({
                "Origin": origin, "Destination": destination, "Product": "grain",
                "Quantity (t/year)": quantity,
            })
if shipment_rows:
    st.dataframe(pd.DataFrame(shipment_rows), use_container_width=True, hide_index=True)
else:
    st.info("No interregional shipments in this scenario.")
with st.expander("Model interpretation and limitations"):
    st.markdown("""
    - The model covers one product, three fictional regions and one period.
    - Production, resource use, demand and transport coefficients are synthetic.
    - The optimizer minimizes a synthetic cost index plus a shortage penalty.
    - The model does not yet include inventories, route capacities, losses,
      production input-output chains, labour, household distribution or prices.
    - This demonstration must not be interpreted as an estimate of actual
      global supply, demand, costs or economic feasibility.
    """)
