"""Import country/area population projections from UN WPP 2024."""

from __future__ import annotations

import csv
import gzip
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import TextIO

SOURCE_ID = "UN_WPP_2024"
SOURCE_DATASET = "WPP2024_Demographic_Indicators_Medium"
SOURCE_URL = (
    "https://population.un.org/wpp/assets/Excel%20Files/"
    "1_Indicator%20(Standard)/CSV_FILES/"
    "WPP2024_Demographic_Indicators_Medium.csv.gz"
)
REQUIRED_COLUMNS = {
    "LocID",
    "Location",
    "ISO3_code",
    "LocTypeName",
    "Time",
    "TPopulation1July",
}


@dataclass(frozen=True)
class PopulationRecord:
    """One country/area population projection, normalized to persons."""

    region_id: str
    location: str
    iso3_code: str
    year: int
    population_persons: int


def _open_csv(path: Path) -> TextIO:
    if path.suffix.lower() == ".gz":
        return gzip.open(path, mode="rt", encoding="utf-8-sig", newline="")
    return path.open(mode="r", encoding="utf-8-sig", newline="")


def load_wpp_population(
    path: str | Path,
    *,
    year: int = 2027,
) -> list[PopulationRecord]:
    """Load WPP medium-variant population for country/area rows only.

    WPP's TPopulation1July field is expressed in thousands of persons.
    The WPP LocID is retained as an UN M49 geography key; ISO3 is an
    optional crosswalk attribute and is not used as the primary key.
    """
    if isinstance(year, bool) or not 1900 <= year <= 2200:
        raise ValueError("year must be between 1900 and 2200")

    source_path = Path(path)
    with _open_csv(source_path) as stream:
        reader = csv.DictReader(stream)
        columns = set(reader.fieldnames or ())
        missing = REQUIRED_COLUMNS - columns
        if missing:
            raise ValueError(
                "WPP input is missing required columns: " + ", ".join(sorted(missing))
            )

        records: list[PopulationRecord] = []
        seen_ids: set[str] = set()
        for row_number, row in enumerate(reader, start=2):
            try:
                row_year = int(row["Time"])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Invalid Time at CSV row {row_number}") from exc
            if row_year != year or row["LocTypeName"].strip() != "Country/Area":
                continue

            raw_loc_id = (row["LocID"] or "").strip()
            location = (row["Location"] or "").strip()
            if not raw_loc_id.isdigit() or not location:
                raise ValueError(f"Invalid geography fields at CSV row {row_number}")

            region_id = f"UN_M49:{int(raw_loc_id):03d}"
            if region_id in seen_ids:
                raise ValueError(f"Duplicate country/area identifier: {region_id}")
            seen_ids.add(region_id)

            try:
                population_thousands = Decimal(row["TPopulation1July"])
            except (InvalidOperation, TypeError) as exc:
                raise ValueError(
                    f"Invalid TPopulation1July at CSV row {row_number}"
                ) from exc
            if not population_thousands.is_finite() or population_thousands <= 0:
                raise ValueError(
                    f"Population must be finite and positive at CSV row {row_number}"
                )

            population_persons = int(population_thousands * Decimal(1000))
            if population_persons <= 0:
                raise ValueError(f"Population rounds to zero at CSV row {row_number}")

            records.append(
                PopulationRecord(
                    region_id=region_id,
                    location=location,
                    iso3_code=(row["ISO3_code"] or "").strip(),
                    year=year,
                    population_persons=population_persons,
                )
            )

    if not records:
        raise ValueError(
            f"No country/area population records found for {year}; "
            "check the WPP file, year and LocTypeName values"
        )
    return sorted(records, key=lambda item: item.region_id)


def write_population_outputs(
    records: list[PopulationRecord],
    *,
    geography_path: str | Path,
    observations_path: str | Path,
    retrieved_at: str | None = None,
) -> None:
    """Write geography crosswalk and provenance-preserving observations."""
    if not records:
        raise ValueError("records cannot be empty")
    timestamp = retrieved_at or datetime.now(timezone.utc).isoformat()

    geography_file = Path(geography_path)
    observations_file = Path(observations_path)
    geography_file.parent.mkdir(parents=True, exist_ok=True)
    observations_file.parent.mkdir(parents=True, exist_ok=True)

    with geography_file.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["region_id", "un_m49", "location", "iso3_code"])
        for record in records:
            writer.writerow(
                [
                    record.region_id,
                    record.region_id.removeprefix("UN_M49:"),
                    record.location,
                    record.iso3_code,
                ]
            )

    with observations_file.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            [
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
            ]
        )
        for record in records:
            writer.writerow(
                [
                    f"population_total_{record.region_id}_{record.year}",
                    "population_total",
                    record.population_persons,
                    "persons",
                    record.region_id,
                    record.year,
                    "estimated",
                    SOURCE_ID,
                    SOURCE_DATASET,
                    SOURCE_URL,
                    timestamp,
                    "TPopulation1July_thousands_to_persons_x1000",
                    "UN WPP 2024 medium-variant projection; not an observed value.",
                ]
            )


def main() -> None:
    """Command-line entry point for the WPP population importer."""
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_file", help="Official WPP demographic-indicators CSV or CSV.GZ")
    parser.add_argument("--year", type=int, default=2027)
    parser.add_argument("--geography-output", default="data/derived/geography.csv")
    parser.add_argument("--observations-output", default="data/derived/population_2027.csv")
    args = parser.parse_args()

    records = load_wpp_population(args.input_file, year=args.year)
    write_population_outputs(
        records,
        geography_path=args.geography_output,
        observations_path=args.observations_output,
    )
    print(f"Imported {len(records)} country/area records for {args.year}.")


if __name__ == "__main__":
    main()
