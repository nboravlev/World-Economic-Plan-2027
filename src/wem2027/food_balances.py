"""Import and validate FAOSTAT Food Balances (2010-) bulk CSV data."""

from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

SOURCE_ID = "FAOSTAT_FOOD_BALANCES"
SOURCE_DATASET = "Food Balances (2010-), November 2026 release"
SOURCE_URL = "https://www.fao.org/faostat/en/#data/FBS"
DEFAULT_START_YEAR = 2010
DEFAULT_END_YEAR = 2024

OUTPUT_COLUMNS = [
    "observation_id", "region_id", "area_code_m49", "area", "item_code", "item",
    "element_code", "element", "reference_year", "value", "unit", "flag",
    "flag_description", "note", "evidence_class", "source_id", "source_dataset",
    "source_url", "retrieved_at", "transformation", "uncertainty_note",
]

COLUMN_ALIASES = {
    "area_code_m49": ("Area Code (M49)", "Area Code M49"),
    "area": ("Area",), "item_code": ("Item Code",), "item": ("Item",),
    "element_code": ("Element Code",), "element": ("Element",), "year": ("Year",),
    "unit": ("Unit",), "value": ("Value",), "flag": ("Flag",),
    "flag_description": ("Flag Description",), "note": ("Note",),
}


@dataclass(frozen=True)
class FoodBalanceRecord:
    """One FAOSTAT area × item × element × year observation in its source unit."""

    observation_id: str
    region_id: str
    area_code_m49: str
    area: str
    item_code: str
    item: str
    element_code: str
    element: str
    reference_year: int
    value: float
    unit: str
    flag: str = ""
    flag_description: str = ""
    note: str = ""
    evidence_class: str = "estimated"
    source_id: str = SOURCE_ID
    source_dataset: str = SOURCE_DATASET
    source_url: str = SOURCE_URL
    retrieved_at: str = ""
    transformation: str = "FAOSTAT source value retained without unit conversion"
    uncertainty_note: str = (
        "FAOSTAT food-balance account; source flag retained. "
        "Compiled series may include estimates and imputations."
    )

    def __post_init__(self) -> None:
        # FAOSTAT legitimately leaves Unit blank for some indicator elements.
        # Preserve that source value; all identifiers and source metadata remain required.
        for field_name in (
            "observation_id", "region_id", "area_code_m49", "area",
            "item_code", "item", "element_code", "element",
            "source_id", "source_dataset", "source_url",
        ):
            value = getattr(self, field_name)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f"{field_name} must be a non-empty string")
        if not isinstance(self.unit, str):
            raise ValueError("unit must be a string; empty source units are allowed")
        if not self.area_code_m49.isdigit():
            raise ValueError("area_code_m49 must contain digits only")
        if self.region_id != f"UN_M49:{int(self.area_code_m49):03d}":
            raise ValueError("region_id must match area_code_m49")
        if isinstance(self.reference_year, bool) or not 1900 <= self.reference_year <= 2200:
            raise ValueError("reference_year must be between 1900 and 2200")
        try:
            numeric_value = float(self.value)
        except (TypeError, ValueError) as exc:
            raise ValueError("value must be numeric") from exc
        if not Decimal(str(numeric_value)).is_finite():
            raise ValueError("value must be finite")
        object.__setattr__(self, "value", numeric_value)


@dataclass(frozen=True)
class FoodBalanceDataset:
    """Validated FAOSTAT food-balance records and their source-period scope."""

    records: tuple[FoodBalanceRecord, ...]
    start_year: int
    end_year: int

    def __post_init__(self) -> None:
        if not self.records:
            raise ValueError("FoodBalanceDataset must contain at least one record")
        if self.start_year > self.end_year:
            raise ValueError("start_year must not exceed end_year")
        seen: set[tuple[str, str, str, int, str]] = set()
        for record in self.records:
            if not self.start_year <= record.reference_year <= self.end_year:
                raise ValueError("Record year falls outside dataset period")
            key = (
                record.region_id, record.item_code, record.element_code,
                record.reference_year, record.unit,
            )
            if key in seen:
                raise ValueError(f"Duplicate food-balance observation: {key}")
            seen.add(key)

    @property
    def region_ids(self) -> tuple[str, ...]:
        return tuple(sorted({record.region_id for record in self.records}))

    @property
    def years(self) -> tuple[int, ...]:
        return tuple(sorted({record.reference_year for record in self.records}))


@dataclass(frozen=True)
class ImportReport:
    """Summary of a reproducible raw-to-normalized FAOSTAT import."""

    records_written: int
    rows_skipped_missing_value: int
    area_count: int
    item_count: int
    element_count: int
    flag_counts: dict[str, int]
    raw_file_size_bytes: int
    raw_file_sha256: str
    retrieved_at: str
    start_year: int
    end_year: int


def _resolve_columns(fieldnames: list[str] | None) -> dict[str, str]:
    available = {name.strip(): name for name in (fieldnames or [])}
    resolved: dict[str, str] = {}
    required = (
        "area_code_m49", "area", "item_code", "item",
        "element_code", "element", "year", "unit", "value",
    )
    for key in required:
        match = next(
            (available[name] for name in COLUMN_ALIASES[key] if name in available),
            None,
        )
        if match is None:
            raise ValueError(
                f"FAOSTAT input is missing a required column for {key!r}; "
                f"accepted names: {', '.join(COLUMN_ALIASES[key])}"
            )
        resolved[key] = match
    for key in ("flag", "flag_description", "note"):
        match = next(
            (available[name] for name in COLUMN_ALIASES[key] if name in available),
            None,
        )
        if match is not None:
            resolved[key] = match
    return resolved


def _cell(row: dict[str, str], columns: dict[str, str], key: str) -> str:
    column = columns.get(key)
    return (row.get(column, "") or "").strip() if column else ""


def _normalize_m49_code(raw_code: str) -> str:
    """Normalize FAOSTAT text-formatted M49 codes such as apostrophe-004."""
    code = raw_code.strip().removeprefix("'").strip()
    if not code.isdigit():
        raise ValueError(f"Invalid UN M49 area code: {raw_code!r}")
    return f"{int(code):03d}"


def load_faostat_food_balances(
    path: str | Path,
    *,
    start_year: int = DEFAULT_START_YEAR,
    end_year: int = DEFAULT_END_YEAR,
    retrieved_at: str | None = None,
) -> tuple[FoodBalanceDataset, ImportReport]:
    """Read FAOSTAT bulk CSV and normalize rows without unit conversion.

    Rows outside the requested period are ignored. Blank Value rows are
    counted and skipped, never converted to zero. All source area types,
    including aggregate areas, are retained.
    """
    if (
        not isinstance(start_year, int)
        or isinstance(start_year, bool)
        or not isinstance(end_year, int)
        or isinstance(end_year, bool)
    ):
        raise TypeError("year bounds must be integers")
    if not 1900 <= start_year <= end_year <= 2200:
        raise ValueError("expected 1900 <= start_year <= end_year <= 2200")

    source_path = Path(path)
    timestamp = retrieved_at or datetime.now(UTC).isoformat()
    datetime.fromisoformat(timestamp)
    raw_digest = hashlib.sha256()
    with source_path.open("rb") as raw_stream:
        for chunk in iter(lambda: raw_stream.read(1024 * 1024), b""):
            raw_digest.update(chunk)
    raw_size = source_path.stat().st_size

    records: list[FoodBalanceRecord] = []
    skipped_missing = 0
    flags: Counter[str] = Counter()
    areas: set[str] = set()
    items: set[str] = set()
    elements: set[str] = set()

    with source_path.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        columns = _resolve_columns(reader.fieldnames)
        for row_number, row in enumerate(reader, start=2):
            raw_year = _cell(row, columns, "year")
            try:
                year = int(raw_year)
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"Invalid Year at CSV row {row_number}: {raw_year!r}"
                ) from exc
            if not start_year <= year <= end_year:
                continue

            raw_value = _cell(row, columns, "value")
            if raw_value == "":
                skipped_missing += 1
                continue
            try:
                value = Decimal(raw_value.replace(",", ""))
            except InvalidOperation as exc:
                raise ValueError(
                    f"Invalid Value at CSV row {row_number}: {raw_value!r}"
                ) from exc
            if not value.is_finite():
                raise ValueError(f"Non-finite Value at CSV row {row_number}")

            raw_area_code = _cell(row, columns, "area_code_m49")
            try:
                area_code = _normalize_m49_code(raw_area_code)
            except ValueError as exc:
                raise ValueError(
                    f"Invalid Area Code (M49) at CSV row {row_number}: "
                    f"{raw_area_code!r}"
                ) from exc
            area = _cell(row, columns, "area")
            item_code = _cell(row, columns, "item_code")
            item = _cell(row, columns, "item")
            element_code = _cell(row, columns, "element_code")
            element = _cell(row, columns, "element")
            unit = _cell(row, columns, "unit")
            if not all((area, item_code, item, element_code, element)):
                raise ValueError(
                    f"Missing or invalid identifier/metadata at CSV row {row_number}"
                )

            region_id = f"UN_M49:{int(area_code):03d}"
            observation_id = (
                f"faostat_food_{region_id}_{item_code}_{element_code}_{year}"
            )
            record = FoodBalanceRecord(
                observation_id=observation_id,
                region_id=region_id,
                area_code_m49=area_code,
                area=area,
                item_code=item_code,
                item=item,
                element_code=element_code,
                element=element,
                reference_year=year,
                value=float(value),
                unit=unit,
                flag=_cell(row, columns, "flag"),
                flag_description=_cell(row, columns, "flag_description"),
                note=_cell(row, columns, "note"),
                retrieved_at=timestamp,
            )
            records.append(record)
            areas.add(region_id)
            items.add(item_code)
            elements.add(element_code)
            flags[record.flag or "(blank)"] += 1

    dataset = FoodBalanceDataset(
        records=tuple(records), start_year=start_year, end_year=end_year
    )
    report = ImportReport(
        records_written=len(records),
        rows_skipped_missing_value=skipped_missing,
        area_count=len(areas),
        item_count=len(items),
        element_count=len(elements),
        flag_counts=dict(sorted(flags.items())),
        raw_file_size_bytes=raw_size,
        raw_file_sha256=raw_digest.hexdigest(),
        retrieved_at=timestamp,
        start_year=start_year,
        end_year=end_year,
    )
    return dataset, report


def write_food_balance_outputs(
    dataset: FoodBalanceDataset,
    report: ImportReport,
    *,
    observations_path: str | Path,
    manifest_path: str | Path,
) -> None:
    """Write normalized observations and a checksum/coverage manifest."""
    observations_file = Path(observations_path)
    manifest_file = Path(manifest_path)
    observations_file.parent.mkdir(parents=True, exist_ok=True)
    manifest_file.parent.mkdir(parents=True, exist_ok=True)

    with observations_file.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=OUTPUT_COLUMNS)
        writer.writeheader()
        for record in dataset.records:
            writer.writerow(
                {
                    "observation_id": record.observation_id,
                    "region_id": record.region_id,
                    "area_code_m49": record.area_code_m49,
                    "area": record.area,
                    "item_code": record.item_code,
                    "item": record.item,
                    "element_code": record.element_code,
                    "element": record.element,
                    "reference_year": record.reference_year,
                    "value": format(record.value, ".15g"),
                    "unit": record.unit,
                    "flag": record.flag,
                    "flag_description": record.flag_description,
                    "note": record.note,
                    "evidence_class": record.evidence_class,
                    "source_id": record.source_id,
                    "source_dataset": record.source_dataset,
                    "source_url": record.source_url,
                    "retrieved_at": record.retrieved_at,
                    "transformation": record.transformation,
                    "uncertainty_note": record.uncertainty_note,
                }
            )

    manifest = {
        "source_id": SOURCE_ID,
        "source_dataset": SOURCE_DATASET,
        "source_url": SOURCE_URL,
        "reference_period": {
            "start_year": report.start_year, "end_year": report.end_year
        },
        "retrieved_at": report.retrieved_at,
        "raw_file_size_bytes": report.raw_file_size_bytes,
        "raw_file_sha256": report.raw_file_sha256,
        "records_written": report.records_written,
        "rows_skipped_missing_value": report.rows_skipped_missing_value,
        "area_count": report.area_count,
        "item_count": report.item_count,
        "element_count": report.element_count,
        "flag_counts": report.flag_counts,
        "normalized_file": str(observations_file),
        "evidence_class_policy": (
            "estimated: FAOSTAT compiled food-balance accounts may include estimates "
            "and imputations; original source flags are retained per row"
        ),
        "unit_policy": "Original FAOSTAT unit retained; no cross-unit conversion performed",
        "missing_value_policy": (
            "Blank Value rows skipped and counted; never replaced with zero"
        ),
        "scope_note": (
            "All FAOSTAT area types are retained, including country/area and aggregate rows. "
            "Filter aggregates before country-level summation to avoid double counting."
        ),
    }
    manifest_file.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def load_normalized_food_balances(
    path: str | Path,
    *,
    start_year: int = DEFAULT_START_YEAR,
    end_year: int = DEFAULT_END_YEAR,
) -> FoodBalanceDataset:
    """Load and validate the normalized CSV produced by this importer."""
    required = set(OUTPUT_COLUMNS)
    records: list[FoodBalanceRecord] = []
    with Path(path).open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        missing = required - set(reader.fieldnames or ())
        if missing:
            raise ValueError(
                "Normalized food-balance file is missing columns: "
                + ", ".join(sorted(missing))
            )
        for row_number, row in enumerate(reader, start=2):
            try:
                records.append(
                    FoodBalanceRecord(
                        observation_id=row["observation_id"],
                        region_id=row["region_id"],
                        area_code_m49=row["area_code_m49"],
                        area=row["area"],
                        item_code=row["item_code"],
                        item=row["item"],
                        element_code=row["element_code"],
                        element=row["element"],
                        reference_year=int(row["reference_year"]),
                        value=float(row["value"]),
                        unit=row["unit"],
                        flag=row["flag"],
                        flag_description=row["flag_description"],
                        note=row["note"],
                        evidence_class=row["evidence_class"],
                        source_id=row["source_id"],
                        source_dataset=row["source_dataset"],
                        source_url=row["source_url"],
                        retrieved_at=row["retrieved_at"],
                        transformation=row["transformation"],
                        uncertainty_note=row["uncertainty_note"],
                    )
                )
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    f"Invalid normalized food-balance row {row_number}: {exc}"
                ) from exc
    return FoodBalanceDataset(
        records=tuple(records), start_year=start_year, end_year=end_year
    )



def import_faostat_food_balances_streaming(
    path: str | Path,
    *,
    observations_path: str | Path,
    manifest_path: str | Path,
    start_year: int = DEFAULT_START_YEAR,
    end_year: int = DEFAULT_END_YEAR,
    retrieved_at: str | None = None,
) -> ImportReport:
    """Import a large FAOSTAT CSV in one pass with bounded Python memory.

    Duplicate keys are checked in a temporary SQLite database rather than a
    Python set. The normalized CSV is streamed to a temporary file and only
    replaces the destination after the complete source has been validated.
    """
    import sqlite3
    import tempfile
    from contextlib import closing

    if (
        not isinstance(start_year, int)
        or isinstance(start_year, bool)
        or not isinstance(end_year, int)
        or isinstance(end_year, bool)
    ):
        raise TypeError("year bounds must be integers")
    if not 1900 <= start_year <= end_year <= 2200:
        raise ValueError("expected 1900 <= start_year <= end_year <= 2200")

    source_path = Path(path)
    observations_file = Path(observations_path)
    manifest_file = Path(manifest_path)
    observations_file.parent.mkdir(parents=True, exist_ok=True)
    manifest_file.parent.mkdir(parents=True, exist_ok=True)

    timestamp = retrieved_at or datetime.now(UTC).isoformat()
    datetime.fromisoformat(timestamp)
    raw_digest = hashlib.sha256()
    with source_path.open("rb") as raw_stream:
        for chunk in iter(lambda: raw_stream.read(1024 * 1024), b""):
            raw_digest.update(chunk)
    raw_size = source_path.stat().st_size

    areas: set[str] = set()
    items: set[str] = set()
    elements: set[str] = set()
    flags: Counter[str] = Counter()
    skipped_missing = 0
    records_written = 0

    with tempfile.TemporaryDirectory(prefix="wem-faostat-") as temp_dir:
        database_path = Path(temp_dir) / "seen.sqlite3"
        temporary_output = observations_file.with_name(
            f".{observations_file.name}.tmp"
        )
        temporary_manifest = manifest_file.with_name(
            f".{manifest_file.name}.tmp"
        )
        try:
            with closing(sqlite3.connect(database_path)) as connection:
                connection.execute("PRAGMA journal_mode=OFF")
                connection.execute("PRAGMA synchronous=OFF")
                connection.execute(
                    """
                    CREATE TABLE seen (
                        region_id TEXT NOT NULL,
                        item_code TEXT NOT NULL,
                        element_code TEXT NOT NULL,
                        reference_year INTEGER NOT NULL,
                        unit TEXT NOT NULL,
                        PRIMARY KEY (
                            region_id, item_code, element_code,
                            reference_year, unit
                        )
                    ) WITHOUT ROWID
                    """
                )

                with (
                    source_path.open(
                        "r", encoding="utf-8-sig", newline=""
                    ) as source_stream,
                    temporary_output.open(
                        "w", encoding="utf-8", newline=""
                    ) as output_stream,
                ):
                    reader = csv.DictReader(source_stream)
                    columns = _resolve_columns(reader.fieldnames)
                    writer = csv.DictWriter(
                        output_stream, fieldnames=OUTPUT_COLUMNS
                    )
                    writer.writeheader()

                    for row_number, row in enumerate(reader, start=2):
                        raw_year = _cell(row, columns, "year")
                        try:
                            year = int(raw_year)
                        except (TypeError, ValueError) as exc:
                            raise ValueError(
                                f"Invalid Year at CSV row {row_number}: "
                                f"{raw_year!r}"
                            ) from exc
                        if not start_year <= year <= end_year:
                            continue

                        raw_value = _cell(row, columns, "value")
                        if raw_value == "":
                            skipped_missing += 1
                            continue
                        try:
                            value = Decimal(raw_value.replace(",", ""))
                        except InvalidOperation as exc:
                            raise ValueError(
                                f"Invalid Value at CSV row {row_number}: "
                                f"{raw_value!r}"
                            ) from exc
                        if not value.is_finite():
                            raise ValueError(
                                f"Non-finite Value at CSV row {row_number}"
                            )

                        raw_area_code = _cell(row, columns, "area_code_m49")
                        try:
                            area_code = _normalize_m49_code(raw_area_code)
                        except ValueError as exc:
                            raise ValueError(
                                f"Invalid Area Code (M49) at CSV row "
                                f"{row_number}: {raw_area_code!r}"
                            ) from exc
                        area = _cell(row, columns, "area")
                        item_code = _cell(row, columns, "item_code")
                        item = _cell(row, columns, "item")
                        element_code = _cell(row, columns, "element_code")
                        element = _cell(row, columns, "element")
                        unit = _cell(row, columns, "unit")
                        if not all((area, item_code, item, element_code, element)):
                            raise ValueError(
                                "Missing or invalid identifier/metadata at "
                                f"CSV row {row_number}"
                            )

                        region_id = f"UN_M49:{int(area_code):03d}"
                        record = FoodBalanceRecord(
                            observation_id=(
                                f"faostat_food_{region_id}_{item_code}_"
                                f"{element_code}_{year}"
                            ),
                            region_id=region_id,
                            area_code_m49=area_code,
                            area=area,
                            item_code=item_code,
                            item=item,
                            element_code=element_code,
                            element=element,
                            reference_year=year,
                            value=float(value),
                            unit=unit,
                            flag=_cell(row, columns, "flag"),
                            flag_description=_cell(
                                row, columns, "flag_description"
                            ),
                            note=_cell(row, columns, "note"),
                            retrieved_at=timestamp,
                        )
                        try:
                            connection.execute(
                                """
                                INSERT INTO seen VALUES (?, ?, ?, ?, ?)
                                """,
                                (
                                    record.region_id,
                                    record.item_code,
                                    record.element_code,
                                    record.reference_year,
                                    record.unit,
                                ),
                            )
                        except sqlite3.IntegrityError as exc:
                            raise ValueError(
                                "Duplicate food-balance observation at "
                                f"CSV row {row_number}"
                            ) from exc

                        writer.writerow(
                            {
                                "observation_id": record.observation_id,
                                "region_id": record.region_id,
                                "area_code_m49": record.area_code_m49,
                                "area": record.area,
                                "item_code": record.item_code,
                                "item": record.item,
                                "element_code": record.element_code,
                                "element": record.element,
                                "reference_year": record.reference_year,
                                "value": format(record.value, ".15g"),
                                "unit": record.unit,
                                "flag": record.flag,
                                "flag_description": record.flag_description,
                                "note": record.note,
                                "evidence_class": record.evidence_class,
                                "source_id": record.source_id,
                                "source_dataset": record.source_dataset,
                                "source_url": record.source_url,
                                "retrieved_at": record.retrieved_at,
                                "transformation": record.transformation,
                                "uncertainty_note": record.uncertainty_note,
                            }
                        )
                        records_written += 1
                        areas.add(region_id)
                        items.add(item_code)
                        elements.add(element_code)
                        flags[record.flag or "(blank)"] += 1

                connection.commit()
                if records_written == 0:
                    raise ValueError(
                        "No FAOSTAT records found in the requested year range"
                    )

            report = ImportReport(
                records_written=records_written,
                rows_skipped_missing_value=skipped_missing,
                area_count=len(areas),
                item_count=len(items),
                element_count=len(elements),
                flag_counts=dict(sorted(flags.items())),
                raw_file_size_bytes=raw_size,
                raw_file_sha256=raw_digest.hexdigest(),
                retrieved_at=timestamp,
                start_year=start_year,
                end_year=end_year,
            )
            manifest = {
                "source_id": SOURCE_ID,
                "source_dataset": SOURCE_DATASET,
                "source_url": SOURCE_URL,
                "reference_period": {
                    "start_year": start_year,
                    "end_year": end_year,
                },
                "retrieved_at": timestamp,
                "raw_file_size_bytes": raw_size,
                "raw_file_sha256": report.raw_file_sha256,
                "records_written": records_written,
                "rows_skipped_missing_value": skipped_missing,
                "area_count": report.area_count,
                "item_count": report.item_count,
                "element_count": report.element_count,
                "flag_counts": report.flag_counts,
                "normalized_file": str(observations_file),
                "evidence_class_policy": (
                    "estimated: FAOSTAT compiled food-balance accounts may "
                    "include estimates and imputations; original source "
                    "flags are retained per row"
                ),
                "unit_policy": (
                    "Original FAOSTAT unit retained; no cross-unit "
                    "conversion performed"
                ),
                "missing_value_policy": (
                    "Blank Value rows skipped and counted; never replaced "
                    "with zero"
                ),
                "scope_note": (
                    "All FAOSTAT area types are retained, including "
                    "country/area and aggregate rows. Filter aggregates "
                    "before country-level summation to avoid double counting."
                ),
            }
            temporary_manifest.write_text(
                json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
                encoding="utf-8",
            )
            temporary_output.replace(observations_file)
            temporary_manifest.replace(manifest_file)
            return report
        finally:
            temporary_output.unlink(missing_ok=True)
            temporary_manifest.unlink(missing_ok=True)


def main() -> None:
    """CLI entry point: python -m wem2027.food_balances INPUT.csv."""
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_file", help="FAOSTAT Food Balances bulk CSV")
    parser.add_argument("--start-year", type=int, default=DEFAULT_START_YEAR)
    parser.add_argument("--end-year", type=int, default=DEFAULT_END_YEAR)
    parser.add_argument(
        "--observations-output", default="data/derived/food_balances_2010_2024.csv"
    )
    parser.add_argument(
        "--manifest-output", default="data/derived/food_balances_2010_2024_manifest.json"
    )
    args = parser.parse_args()

    report = import_faostat_food_balances_streaming(
        args.input_file,
        start_year=args.start_year,
        end_year=args.end_year,
        observations_path=args.observations_output,
        manifest_path=args.manifest_output,
    )
    print(
        f"Imported {report.records_written} FAOSTAT food-balance records "
        f"for {args.start_year}-{args.end_year}; "
        f"{report.rows_skipped_missing_value} blank-value rows skipped."
    )


if __name__ == "__main__":
    main()
