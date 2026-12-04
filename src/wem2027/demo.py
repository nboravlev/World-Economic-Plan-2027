"""Explicitly synthetic dataset for demonstrating the regional balance explorer."""

from __future__ import annotations

import math

import numpy as np

from wem2027.schema import ModelData

DEMO_LABEL = "SYNTHETIC DEMO — NOT OBSERVED DATA"
DEMO_NOTE = (
    "All regions, quantities, capacities, resource coefficients and cost indices "
    "in this example are invented for software demonstration and testing. "
    "They do not describe any real country or the world economy."
)


def build_synthetic_demo_data(
    *, demand_scale: float = 1.0, capacity_scale: float = 1.0
) -> ModelData:
    """Build a small, internally consistent one-product demonstration model.

    The product is grain measured in tonnes/year. Resource coefficients and
    availability are illustrative only; the objective uses a synthetic cost
    index and is not denominated in any currency.
    """
    for name, value in (
        ("demand_scale", demand_scale),
        ("capacity_scale", capacity_scale),
    ):
        if not math.isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be finite and greater than zero")

    regions = ("Region A", "Region B", "Region C")
    products = ("grain",)
    resources = ("land", "water", "energy")

    demand = np.array([[100.0], [120.0], [80.0]]) * demand_scale
    production_capacity = (
        np.array([[160.0], [100.0], [100.0]]) * capacity_scale
    )
    production_cost = np.array([[1.0], [1.1], [1.2]])

    transport_cost = np.array(
        [
            [[0.0], [0.15], [0.25]],
            [[0.20], [0.0], [0.20]],
            [[0.25], [0.20], [0.0]],
        ]
    )

    # Illustrative resource use per tonne: hectares, cubic metres and MWh.
    resource_use = np.array(
        [
            [[0.010, 1.50, 0.40]],
            [[0.012, 1.30, 0.45]],
            [[0.011, 1.60, 0.42]],
        ]
    )
    resource_available = (
        np.array(
            [
                [1.50, 225.0, 60.0],
                [1.20, 91.0, 45.0],
                [1.10, 160.0, 42.0],
            ]
        )
        * capacity_scale
    )

    allowed_routes = np.ones((len(regions), len(regions), len(products)), dtype=bool)

    return ModelData(
        regions=regions,
        products=products,
        resources=resources,
        demand=demand,
        production_capacity=production_capacity,
        production_cost=production_cost,
        transport_cost=transport_cost,
        resource_use=resource_use,
        resource_available=resource_available,
        shortage_penalty=np.array([100.0]),
        allowed_routes=allowed_routes,
    )
