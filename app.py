"""Streamlit entry point for the WEM-2027 regional balance explorer."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from wem2027.balance import regional_balance_residual, resource_consumption
from wem2027.demo import DEMO_LABEL, DEMO_NOTE, build_synthetic_demo_data
from wem2027.optimize import solve

st.set_page_config(
    page_title="WEM-2027 | Regional balance explorer",
    page_icon="🌍",
    layout="wide",
)

st.title("World Economic Plan 2027")
st.subheader("Regional physical-balance explorer")
st.warning(f"**{DEMO_LABEL}**\n\n{DEMO_NOTE}")

st.sidebar.header("Scenario parameters")
demand_scale = st.sidebar.slider(
    "Demand multiplier",
    min_value=0.50,
    max_value=1.50,
    value=1.00,
    step=0.05,
    help="Scales the illustrative demand in every region.",
)
capacity_scale = st.sidebar.slider(
    "Production and resource capacity multiplier",
    min_value=0.50,
    max_value=1.50,
    value=1.00,
    step=0.05,
    help="Scales illustrative production capacity and resource availability.",
)

data = build_synthetic_demo_data(
    demand_scale=demand_scale,
    capacity_scale=capacity_scale,
)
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
residual = regional_balance_residual(
    data, result.production, result.shipments, result.shortage
)[:, 0]

total_demand = float(data.demand.sum())
total_shortage = float(shortage.sum())
shortage_share = total_shortage / total_demand if total_demand else 0.0

metric_columns = st.columns(4)
metric_columns[0].metric("Demand", f"{total_demand:,.1f} t/year")
metric_columns[1].metric(
    "Production", f"{float(result.production.sum()):,.1f} t/year"
)
metric_columns[2].metric("Unmet demand", f"{total_shortage:,.1f} t/year")
metric_columns[3].metric("Shortage share", f"{shortage_share:.1%}")

st.caption(
    "The objective is expressed in a synthetic cost index, not in currency. "
    "It is useful only for checking model mechanics."
)

st.header("Regional balance")
balance = pd.DataFrame(
    {
        "Region": data.regions,
        "Demand (t/year)": data.demand[:, 0],
        "Production (t/year)": result.production[:, 0],
        "Imports (t/year)": inbound,
        "Exports (t/year)": outbound,
        "Shortage (t/year)": shortage,
        "Balance residual (t/year)": residual,
    }
)
st.dataframe(balance, use_container_width=True, hide_index=True)

st.subheader("Demand, production and shortage")
chart_data = balance.set_index("Region")[
    ["Demand (t/year)", "Production (t/year)", "Shortage (t/year)"]
]
st.bar_chart(chart_data, use_container_width=True)

st.header("Resource constraints")
used = resource_consumption(data, result.production)
resource_units = {"land": "ha/year", "water": "m³/year", "energy": "MWh/year"}
resource_rows = []
for region_index, region in enumerate(data.regions):
    for resource_index, resource in enumerate(data.resources):
        available = float(data.resource_available[region_index, resource_index])
        consumption = float(used[region_index, resource_index])
        resource_rows.append(
            {
                "Region": region,
                "Resource": resource,
                "Unit": resource_units[resource],
                "Used": consumption,
                "Available": available,
                "Utilization (%)": (
                    100.0 * consumption / available if available > 0 else 0.0
                ),
            }
        )
st.dataframe(
    pd.DataFrame(resource_rows),
    use_container_width=True,
    hide_index=True,
)

st.header("Interregional shipments")
shipment_rows = []
for origin_index, origin in enumerate(data.regions):
    for destination_index, destination in enumerate(data.regions):
        quantity = float(result.shipments[origin_index, destination_index, 0])
        if quantity > 1e-8:
            shipment_rows.append(
                {
                    "Origin": origin,
                    "Destination": destination,
                    "Product": "grain",
                    "Quantity (t/year)": quantity,
                }
            )
if shipment_rows:
    st.dataframe(
        pd.DataFrame(shipment_rows), use_container_width=True, hide_index=True
    )
else:
    st.info("No interregional shipments in this scenario.")

with st.expander("Model interpretation and limitations"):
    st.markdown(
        """
        - The model covers one product, three fictional regions and one period.
        - Production, resource use, demand and transport coefficients are synthetic.
        - The optimizer minimizes a synthetic cost index plus a shortage penalty.
        - The model does not yet include inventories, route capacities, losses,
          production input-output chains, labour, household distribution or prices.
        - This demonstration must not be interpreted as an estimate of actual
          global supply, demand, costs or economic feasibility.
        """
    )
