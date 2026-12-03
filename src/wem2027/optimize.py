"""Linear-programming prototype for a one-period regional allocation model."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.optimize import linprog

from wem2027.balance import regional_balance_residual, resource_consumption
from wem2027.schema import ModelData


@dataclass(frozen=True)
class ModelResult:
    status: str
    objective_value: float | None
    production: np.ndarray | None
    shipments: np.ndarray | None
    shortage: np.ndarray | None
    message: str

    @property
    def is_optimal(self) -> bool:
        return self.status == "optimal"


def solve(data: ModelData) -> ModelResult:
    """Minimize production + transport + shortage costs subject to physical limits.

    The prototype is single-period. Shipments are modelled as directed flows;
    route capacity, inventories, production lead times and inter-period carryover
    are intentionally not yet represented.
    """
    nr, npd, nk = data.n_regions, data.n_products, data.n_resources
    n_prod = nr * npd
    routes = [
        (origin, destination, product)
        for origin in range(nr)
        for destination in range(nr)
        for product in range(npd)
        if data.allowed_routes[origin, destination, product]
        and origin != destination
    ]
    n_ship = len(routes)
    n_short = nr * npd
    n_vars = n_prod + n_ship + n_short

    def prod_idx(region: int, product: int) -> int:
        return region * npd + product

    def short_idx(region: int, product: int) -> int:
        return n_prod + n_ship + region * npd + product

    c = np.zeros(n_vars)
    c[:n_prod] = data.production_cost.ravel()
    for j, (origin, destination, product) in enumerate(routes):
        c[n_prod + j] = data.transport_cost[origin, destination, product]
    c[n_prod + n_ship :] = np.tile(data.shortage_penalty, nr)

    # Resource availability: sum_p(resource_use * production) <= availability.
    a_ub = np.zeros((nr * nk, n_vars))
    b_ub = data.resource_available.ravel().copy()
    for region in range(nr):
        for resource in range(nk):
            row = region * nk + resource
            for product in range(npd):
                a_ub[row, prod_idx(region, product)] = data.resource_use[
                    region, product, resource
                ]

    # Regional conservation: local production + imports - exports + shortage = demand.
    a_eq = np.zeros((nr * npd, n_vars))
    b_eq = data.demand.ravel().copy()
    for region in range(nr):
        for product in range(npd):
            row = prod_idx(region, product)
            a_eq[row, prod_idx(region, product)] = 1.0
            a_eq[row, short_idx(region, product)] = 1.0
    for j, (origin, destination, product) in enumerate(routes):
        col = n_prod + j
        a_eq[prod_idx(destination, product), col] += 1.0
        a_eq[prod_idx(origin, product), col] -= 1.0

    bounds: list[tuple[float, float | None]] = []
    for value in data.production_capacity.ravel():
        bounds.append((0.0, float(value)))
    bounds.extend([(0.0, None)] * n_ship)
    bounds.extend([(0.0, None)] * n_short)

    result = linprog(
        c,
        A_ub=a_ub if nk else None,
        b_ub=b_ub if nk else None,
        A_eq=a_eq,
        b_eq=b_eq,
        bounds=bounds,
        method="highs",
    )
    if not result.success:
        return ModelResult(
            status="infeasible" if result.status == 2 else "error",
            objective_value=None,
            production=None,
            shipments=None,
            shortage=None,
            message=result.message,
        )

    production = result.x[:n_prod].reshape(nr, npd)
    shipments = np.zeros((nr, nr, npd))
    for j, (origin, destination, product) in enumerate(routes):
        shipments[origin, destination, product] = result.x[n_prod + j]
    shortage = result.x[n_prod + n_ship :].reshape(nr, npd)

    residual = regional_balance_residual(data, production, shipments, shortage)
    if not np.allclose(residual, 0.0, atol=1e-7):
        raise RuntimeError("Solver returned a solution that violates regional balances")
    used = resource_consumption(data, production)
    if np.any(used - data.resource_available > 1e-7):
        raise RuntimeError("Solver returned a solution that violates resource limits")

    return ModelResult(
        status="optimal",
        objective_value=float(result.fun),
        production=production,
        shipments=shipments,
        shortage=shortage,
        message=result.message,
    )
