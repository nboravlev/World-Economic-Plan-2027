"""Scenario-based regional demand calculations from population denominators."""

from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

import numpy as np
from numpy.typing import NDArray

from wem2027.observations import EvidenceClass
from wem2027.population_data import PopulationDataset


@dataclass(frozen=True)
class RegionalDemandBaseline:
    """Annual regional demand derived from population and a per-capita norm.

    The norm is an explicit scenario assumption. Population provenance remains
    available through the source :class:`PopulationDataset`; this result does
    not convert either input into an observed demand statistic.
    """

    regions: tuple[str, ...]
    product: str
    reference_year: int
    demand: NDArray[np.float64]
    demand_unit: str
    per_capita_requirement: float
    per_capita_unit: str
    evidence_class: EvidenceClass = EvidenceClass.SCENARIO_ASSUMPTION

    def __post_init__(self) -> None:
        if not self.regions or len(set(self.regions)) != len(self.regions):
            raise ValueError("regions must be non-empty and unique")
        if not self.product.strip() or not self.demand_unit.strip() or not self.per_capita_unit.strip():
            raise ValueError("product and unit labels must be non-empty")
        if isinstance(self.reference_year, bool) or not 1900 <= self.reference_year <= 2200:
            raise ValueError("reference_year must be between 1900 and 2200")
        values = np.array(self.demand, dtype=float, copy=True)
        if values.ndim != 1 or values.shape != (len(self.regions),):
            raise ValueError("demand must be a one-dimensional array aligned with regions")
        if not np.all(np.isfinite(values)) or np.any(values < 0):
            raise ValueError("demand must contain finite, non-negative values")
        values.setflags(write=False)
        object.__setattr__(self, "demand", values)


def build_regional_demand_baseline(
    population: PopulationDataset,
    *,
    product: str,
    per_capita_requirement: float,
    demand_unit: str,
    per_capita_unit: str,
) -> RegionalDemandBaseline:
    """Calculate annual demand as population × per-capita scenario requirement.

    Units are declared, not inferred or converted. For example, a requirement
    of 0.2 with per_capita_unit='tonnes/person/year' yields regional demand in
    tonnes/year when demand_unit='tonnes/year'.
    """
    if not isinstance(product, str) or not product.strip():
        raise ValueError("product must be a non-empty string")
    if not isinstance(demand_unit, str) or not demand_unit.strip():
        raise ValueError("demand_unit must be a non-empty string")
    if not isinstance(per_capita_unit, str) or not per_capita_unit.strip():
        raise ValueError("per_capita_unit must be a non-empty string")
    if isinstance(per_capita_requirement, bool):
        raise ValueError("per_capita_requirement must be numeric, not boolean")
    try:
        requirement = float(per_capita_requirement)
    except (TypeError, ValueError) as exc:
        raise ValueError("per_capita_requirement must be numeric") from exc
    if not isfinite(requirement) or requirement <= 0:
        raise ValueError("per_capita_requirement must be finite and greater than zero")

    population_values = np.asarray(population.population_persons, dtype=float)
    demand = population_values * requirement
    if not np.all(np.isfinite(demand)):
        raise ValueError("Calculated regional demand contains non-finite values")

    return RegionalDemandBaseline(
        regions=population.regions,
        product=product.strip(),
        reference_year=population.reference_year,
        demand=demand,
        demand_unit=demand_unit.strip(),
        per_capita_requirement=requirement,
        per_capita_unit=per_capita_unit.strip(),
    )
