"""Physical accounting identities and post-solve balance checks."""

from __future__ import annotations

import numpy as np
from numpy.typing import NDArray

from wem2027.schema import ModelData


def regional_balance_residual(
    data: ModelData,
    production: NDArray[np.float64],
    shipments: NDArray[np.float64],
    shortage: NDArray[np.float64],
) -> NDArray[np.float64]:
    """Return supply + imports - exports + shortage - demand, by region/product."""
    inbound = shipments.sum(axis=0)
    outbound = shipments.sum(axis=1)
    return production + inbound - outbound + shortage - data.demand


def resource_consumption(
    data: ModelData, production: NDArray[np.float64]
) -> NDArray[np.float64]:
    """Calculate resource use by region and resource."""
    return np.einsum("rp,rpk->rk", production, data.resource_use)
