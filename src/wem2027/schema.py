"""Validated input structures for the first physical-balance model."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

import numpy as np
from numpy.typing import NDArray

FloatArray = NDArray[np.float64]


def _array(value: object, name: str, ndim: int) -> FloatArray:
    result = np.asarray(value, dtype=float)
    if result.ndim != ndim:
        raise ValueError(f"{name} must be a {ndim}-dimensional array")
    if not np.all(np.isfinite(result)):
        raise ValueError(f"{name} must contain only finite values")
    return result


@dataclass(frozen=True)
class ModelData:
    """Single-period, multi-region physical supply and demand dataset.

    Units must be consistent within each product (for example, tonnes/year).
    Monetary cost coefficients are kept separate from physical quantities.
    """

    regions: tuple[str, ...]
    products: tuple[str, ...]
    resources: tuple[str, ...]
    demand: FloatArray
    production_capacity: FloatArray
    production_cost: FloatArray
    transport_cost: FloatArray
    resource_use: FloatArray
    resource_available: FloatArray
    shortage_penalty: FloatArray
    allowed_routes: NDArray[np.bool_]

    def __post_init__(self) -> None:
        r, p, k = len(self.regions), len(self.products), len(self.resources)
        if not r or not p:
            raise ValueError("At least one region and one product are required")
        if len(set(self.regions)) != r or len(set(self.products)) != p:
            raise ValueError("Region and product identifiers must be unique")

        expected = {
            "demand": (r, p),
            "production_capacity": (r, p),
            "production_cost": (r, p),
            "transport_cost": (r, r, p),
            "resource_use": (r, p, k),
            "resource_available": (r, k),
            "shortage_penalty": (p,),
            "allowed_routes": (r, r, p),
        }
        for name, shape in expected.items():
            raw = getattr(self, name)
            if name == "allowed_routes":
                value = np.asarray(raw, dtype=bool)
            else:
                value = _array(raw, name, len(shape))
                if value.shape != shape:
                    raise ValueError(f"{name} must have shape {shape}, got {value.shape}")
                if np.any(value < 0):
                    raise ValueError(f"{name} cannot contain negative values")
            if name == "allowed_routes" and value.shape != shape:
                raise ValueError(f"{name} must have shape {shape}, got {value.shape}")
            object.__setattr__(self, name, value)

        if np.any(self.resource_use < 0):
            raise ValueError("resource_use cannot contain negative values")
        if np.any(self.transport_cost < 0) or np.any(self.production_cost < 0):
            raise ValueError("Costs must be non-negative")
        if np.any(self.shortage_penalty <= 0):
            raise ValueError("shortage_penalty must be strictly positive")

    @property
    def n_regions(self) -> int:
        return len(self.regions)

    @property
    def n_products(self) -> int:
        return len(self.products)

    @property
    def n_resources(self) -> int:
        return len(self.resources)
