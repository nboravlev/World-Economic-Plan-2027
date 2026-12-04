"""Import country/area population projections from UN WPP 2024."""

from __future__ import annotations

import csv
import gzip
from dataclasses import dataclass, replace
from datetime import UTC, datetime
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
UPDATE_SOURCE_DATASET = "WPP2024_Demographic_Indicators_Medium_Update_2026-01-19"
UPDATE_SOURCE_URL = (
    "https://population.un.org/wpp/assets/Excel%20Files/1_Indicator%20(Standard)/"
    "WPP2024_CSV_files_update.zip"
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
    is_interim_update: bool = False


def _open_csv(path: Path) -> TextIO:
    if path.suffix.lower() == ".gz":
        return gzip.open(path, mode="rt", encoding="utf-8-sig", newline="")
    return path.open(mode="r", encoding="utf-8-sig", newline="")


def load_wpp_population(
    path: str | Path,
    *,
    year: int = 2027,
    update_file: str | Path | None = None,
) -> list[PopulationRecord]:
    """Load WPP medium-variant country/area population, optionally applying an update.

    WPP's TPopulation1July field is expressed in thousands of persons. An
    interim update replaces matching country/area records for the selected
    year; it never adds a second geography row.
    """
    if isinstance(year, bool) or not 1900 <= year <= 2200:
        raise ValueError("year must be between 1900 and 2200")

    def read_records(input_path: str | Path) -> list[PopulationRecord]:
        source_path = Path(input_path)
        with _open_csv(source_path) as stream:
            reader = csv.DictReader(stream)
            columns = set(reader.fieldnames or ())
            missing = REQUIRED_COLUMNS - columns
            if missing:
                raise ValueError(
                    "WPP input is missing required columns: "
                    + ", ".join(sorted(missing))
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
                    raise ValueError(
                        f"Population rounds to zero at CSV row {row_number}"
                    )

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
        return records

    base_records = read_records(path)
    if update_file is None:
        return sorted(base_records, key=lambda item: item.region_id)

    update_records = read_records(update_file)
    base_by_id = {record.region_id: record for record in base_records}
    updated_ids = {record.region_id for record in update_records}
    unknown_ids = updated_ids - base_by_id.keys()
    if unknown_ids:
        raise ValueError(
            "Interim update contains country/area identifiers absent from the base file: "
            + ", ".join(sorted(unknown_ids))
        )

    merged = dict(base_by_id)
    for record in update_records:
        base_record = base_by_id[record.region_id]
        if (
            base_record.iso3_code
            and record.iso3_code
            and base_record.iso3_code != record.iso3_code
        ):
            raise ValueError(
                f"ISO3 mismatch for interim update {record.region_id}: "
                f"{base_record.iso3_code} != {record.iso3_code}"
            )
        merged[record.region_id] = replace(record, is_interim_update=True)

    return sorted(merged.values(), key=lambda item: item.region_id)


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
    timestamp = retrieved_at or datetime.now(UTC).isoformat()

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
            if record.is_interim_update:
                source_dataset = UPDATE_SOURCE_DATASET
                source_url = UPDATE_SOURCE_URL
                transformation = (
                    "Togo interim update 2026-01-19; "
                    "TPopulation1July_thousands_to_persons_x1000"
                )
                uncertainty_note = (
                    "UN WPP 2024 medium-variant projection using the official "
                    "2026-01-19 interim update; World and regional aggregates "
                    "were not updated."
                )
            else:
                source_dataset = SOURCE_DATASET
                source_url = SOURCE_URL
                transformation = "TPopulation1July_thousands_to_persons_x1000"
                uncertainty_note = (
                    "UN WPP 2024 medium-variant projection; not an observed value."
                )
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
                    source_dataset,
                    source_url,
                    timestamp,
                    transformation,
                    uncertainty_note,
                ]
            )


def main() -> None:
    """Command-line entry point for the WPP population importer."""
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "input_file", help="Official WPP demographic-indicators CSV or CSV.GZ"
    )
    parser.add_argument(
        "--update-file",
        help="Optional extracted WPP interim-update CSV; replaces matching country/area rows",
    )
    parser.add_argument("--year", type=int, default=2027)
    parser.add_argument("--geography-output", default="data/derived/geography.csv")
    parser.add_argument("--observations-output", default="data/derived/population_2027.csv")
    args = parser.parse_args()

    records = load_wpp_population(
        args.input_file,
        year=args.year,
        update_file=args.update_file,
    )
    write_population_outputs(
        records,
        geography_path=args.geography_output,
        observations_path=args.observations_output,
    )
    updated_count = sum(record.is_interim_update for record in records)
    print(
        f"Imported {len(records)} country/area records for {args.year}; "
        f"applied {updated_count} interim-update rows."
    )


if __name__ == "__main__":
    main()
