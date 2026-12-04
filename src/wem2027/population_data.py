"""Load validated regional population observations from the empirical CSV layer."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from math import isfinite
from pathlib import Path

from wem2027.observations import EvidenceClass, Observation

REQUIRED_COLUMNS = {
    "observation_id",
    "variable",
    "value",
    "unit",
    "region_id",
    "reference_year",
    "evidence_class",
    "source_id",
    "source_dataset",
    "source_url",
    "retrieved_at",
    "transformation",
    "uncertainty_note",
}


@dataclass(frozen=True)
class PopulationDataset:
    """A single-year set of regional population observations with provenance."""

    reference_year: int
    observations: tuple[Observation, ...]

    def __post_init__(self) -> None:
        if not self.observations:
            raise ValueError("PopulationDataset must contain at least one observation")
        region_ids: set[str] = set()
        for observation in self.observations:
            if observation.variable != "population_total":
                raise ValueError("Population observations must use variable 'population_total'")
            if observation.unit != "persons":
                raise ValueError("Population observations must use unit 'persons'")
            if observation.reference_year != self.reference_year:
                raise ValueError("All population observations must match reference_year")
            if observation.region_id in region_ids:
                raise ValueError(f"Duplicate population region: {observation.region_id}")
            region_ids.add(observation.region_id)
            value = observation.value
            if not isfinite(value) or value <= 0 or not value.is_integer():
                raise ValueError(
                    f"Population for {observation.region_id} must be a positive whole number"
                )

    @property
    def regions(self) -> tuple[str, ...]:
        """Return region identifiers in deterministic order."""
        return tuple(item.region_id for item in self.observations)

    @property
    def population_persons(self) -> tuple[int, ...]:
        """Return population counts aligned with :attr:`regions`."""
        return tuple(int(item.value) for item in self.observations)


def load_population_dataset(
    path: str | Path, *, year: int = 2027
) -> PopulationDataset:
    """Load one year's population observations from the standard observations CSV.

    The loader preserves source metadata by constructing the shared Observation
    contract. It does not infer missing values, merge aggregate rows, or alter
    the imported population values.
    """
    if isinstance(year, bool) or not 1900 <= year <= 2200:
        raise ValueError("year must be between 1900 and 2200")

    source_path = Path(path)
    with source_path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        columns = set(reader.fieldnames or ())
        missing = REQUIRED_COLUMNS - columns
        if missing:
            raise ValueError(
                "Population input is missing required columns: "
                + ", ".join(sorted(missing))
            )

        observations: list[Observation] = []
        seen_regions: set[str] = set()
        for row_number, row in enumerate(reader, start=2):
            try:
                row_year = int(row["reference_year"])
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"Invalid reference_year at CSV row {row_number}"
                ) from exc
            if row_year != year:
                continue

            try:
                observation = Observation(
                    observation_id=row["observation_id"],
                    variable=row["variable"],
                    value=float(row["value"]),
                    unit=row["unit"],
                    region_id=row["region_id"],
                    reference_year=row_year,
                    evidence_class=EvidenceClass(row["evidence_class"]),
                    source_id=row["source_id"],
                    source_dataset=row["source_dataset"],
                    source_url=row["source_url"],
                    retrieved_at=row["retrieved_at"] or None,
                    transformation=row["transformation"],
                    uncertainty_note=row["uncertainty_note"] or None,
                )
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"Invalid population observation at CSV row {row_number}: {exc}"
                ) from exc

            if observation.variable != "population_total":
                raise ValueError(
                    f"Unexpected variable at CSV row {row_number}: "
                    f"{observation.variable!r}"
                )
            if observation.unit != "persons":
                raise ValueError(
                    f"Population unit must be 'persons' at CSV row {row_number}"
                )
            if observation.value <= 0 or not observation.value.is_integer():
                raise ValueError(
                    f"Population must be a positive whole number at CSV row {row_number}"
                )
            if observation.region_id in seen_regions:
                raise ValueError(
                    f"Duplicate population region at CSV row {row_number}: "
                    f"{observation.region_id}"
                )
            seen_regions.add(observation.region_id)
            observations.append(observation)

    if not observations:
        raise ValueError(f"No population observations found for {year}")

    observations.sort(key=lambda item: item.region_id)
    return PopulationDataset(reference_year=year, observations=tuple(observations))
