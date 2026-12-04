"""Presentation helpers for the empirical population explorer."""
from __future__ import annotations

import csv
from pathlib import Path

import pandas as pd

from wem2027.population_data import PopulationDataset


def build_population_frame(population: PopulationDataset, geography_path: str | Path | None = None) -> pd.DataFrame:
    """Build a display table, optionally enriching UN M49 IDs with names and ISO3.

    Population observations remain authoritative. The crosswalk is descriptive
    only and never changes population counts.
    """
    locations: dict[str, tuple[str, str]] = {}
    if geography_path is not None and Path(geography_path).is_file():
        with Path(geography_path).open("r", encoding="utf-8-sig", newline="") as stream:
            reader = csv.DictReader(stream)
            required = {"region_id", "location", "iso3_code"}
            missing = required - set(reader.fieldnames or ())
            if missing:
                raise ValueError("Geography crosswalk is missing required columns: " + ", ".join(sorted(missing)))
            for row_number, row in enumerate(reader, start=2):
                region_id = row["region_id"]
                if not region_id or region_id in locations:
                    raise ValueError(f"Invalid or duplicate geography region at CSV row {row_number}")
                locations[region_id] = (row["location"], row["iso3_code"])
    rows = []
    for observation in population.observations:
        location, iso3 = locations.get(observation.region_id, ("", ""))
        rows.append({
            "Location": location or observation.region_id,
            "Region ID": observation.region_id,
            "ISO3": iso3,
            "Population (persons)": int(observation.value),
            "Evidence class": observation.evidence_class.value,
            "Source dataset": observation.source_dataset,
        })
    return pd.DataFrame(rows)
