"""Reconcile FAOSTAT area codes with the official UN M49 geography hierarchy."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from collections import Counter
from datetime import UTC, datetime
from html.parser import HTMLParser
from pathlib import Path

SOURCE_URL = "https://unstats.un.org/unsd/methodology/m49/overview/"
OUTPUT_COLUMNS = (
    "area_code_m49",
    "faostat_area",
    "region_id",
    "record_count",
    "classification",
    "un_m49_name",
    "iso_alpha2",
    "iso_alpha3",
    "global_name",
    "region_name",
    "subregion_name",
    "intermediate_region_name",
    "name_match",
)
CROSSWALK_COLUMNS = (
    "m49_code",
    "official_name",
    "classification",
    "iso_alpha2",
    "iso_alpha3",
    "global_code",
    "global_name",
    "region_code",
    "region_name",
    "subregion_code",
    "subregion_name",
    "intermediate_region_code",
    "intermediate_region_name",
)


class _FirstTableParser(HTMLParser):
    """Extract table rows from the first HTML table matching the UN M49 schema."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.table_depth = 0
        self.found_table = False
        self.in_row = False
        self.in_cell = False
        self.cell_text: list[str] = []
        self.current_row: list[str] = []
        self.rows: list[list[str]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "table":
            if not self.found_table:
                self.table_depth = 1
            elif self.table_depth:
                self.table_depth += 1
            return
        if not self.table_depth:
            return
        if tag == "tr":
            self.in_row = True
            self.current_row = []
        elif tag in {"td", "th"} and self.in_row:
            self.in_cell = True
            self.cell_text = []

    def handle_data(self, data: str) -> None:
        if self.table_depth and self.in_cell:
            self.cell_text.append(data)

    def handle_endtag(self, tag: str) -> None:
        if not self.table_depth:
            return
        if tag in {"td", "th"} and self.in_cell:
            self.current_row.append(" ".join(" ".join(self.cell_text).split()))
            self.in_cell = False
        elif tag == "tr" and self.in_row:
            if self.current_row:
                self.rows.append(self.current_row)
            self.in_row = False
        elif tag == "table":
            self.table_depth -= 1
            if self.table_depth == 0:
                self.found_table = True


def _parse_m49_html(path: str | Path) -> tuple[dict[str, dict[str, str]], str]:
    """Parse the English UN M49 overview table into a code-keyed hierarchy."""
    source = Path(path)
    raw = source.read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    parser = _FirstTableParser()
    parser.feed(raw.decode("utf-8-sig"))

    header_index = next(
        (
            index
            for index, row in enumerate(parser.rows)
            if "Global Code" in row
            and "Country or Area" in row
            and "M49 Code" in row
        ),
        None,
    )
    if header_index is None:
        raise ValueError("Could not find the English UN M49 table header in HTML source")

    headers = parser.rows[header_index]
    positions = {name: headers.index(name) for name in (
        "Global Code", "Global Name", "Region Code", "Region Name",
        "Sub-region Code", "Sub-region Name", "Intermediate Region Code",
        "Intermediate Region Name", "Country or Area", "M49 Code",
        "ISO-alpha2 Code", "ISO-alpha3 Code",
    )}
    crosswalk: dict[str, dict[str, str]] = {}

    def add(code: str, name: str, classification: str, row: list[str]) -> None:
        if not code or not name:
            return
        if not code.isdigit():
            raise ValueError(f"Invalid UN M49 code in official table: {code!r}")
        entry = {
            "m49_code": f"{int(code):03d}",
            "official_name": name,
            "classification": classification,
            "iso_alpha2": "",
            "iso_alpha3": "",
            "global_code": "",
            "global_name": "",
            "region_code": "",
            "region_name": "",
            "subregion_code": "",
            "subregion_name": "",
            "intermediate_region_code": "",
            "intermediate_region_name": "",
        }
        if classification == "country_or_area":
            entry["iso_alpha2"] = row[positions["ISO-alpha2 Code"]]
            entry["iso_alpha3"] = row[positions["ISO-alpha3 Code"]]
            for key, header in (
                ("global_code", "Global Code"),
                ("global_name", "Global Name"),
                ("region_code", "Region Code"),
                ("region_name", "Region Name"),
                ("subregion_code", "Sub-region Code"),
                ("subregion_name", "Sub-region Name"),
                ("intermediate_region_code", "Intermediate Region Code"),
                ("intermediate_region_name", "Intermediate Region Name"),
            ):
                entry[key] = row[positions[header]]
        previous = crosswalk.get(entry["m49_code"])
        if previous is not None and previous != entry:
            raise ValueError(
                f"Conflicting UN M49 definitions for code {entry['m49_code']}"
            )
        crosswalk[entry["m49_code"]] = entry

    for row in parser.rows[header_index + 1:]:
        if len(row) < len(headers):
            continue
        for code_header, name_header, classification in (
            ("Global Code", "Global Name", "global_aggregate"),
            ("Region Code", "Region Name", "region_aggregate"),
            ("Sub-region Code", "Sub-region Name", "subregion_aggregate"),
            (
                "Intermediate Region Code",
                "Intermediate Region Name",
                "intermediate_region_aggregate",
            ),
            ("M49 Code", "Country or Area", "country_or_area"),
        ):
            add(
                row[positions[code_header]],
                row[positions[name_header]],
                classification,
                row,
            )

    if not crosswalk:
        raise ValueError("UN M49 HTML table contained no geography records")
    return crosswalk, digest


def reconcile_food_balance_geographies(
    food_balance_path: str | Path,
    m49_html_path: str | Path,
    *,
    output_dir: str | Path,
) -> dict[str, object]:
    """Classify FAOSTAT geographies by exact M49 code, retaining unmatched rows."""
    source = Path(food_balance_path)
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    crosswalk, source_sha256 = _parse_m49_html(m49_html_path)

    geography_counts: Counter[tuple[str, str, str]] = Counter()
    with source.open("r", encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"area_code_m49", "area", "region_id"}
        missing = required - set(reader.fieldnames or ())
        if missing:
            raise ValueError(
                "Food-balance CSV is missing columns: " + ", ".join(sorted(missing))
            )
        for row_number, row in enumerate(reader, start=2):
            code = (row.get("area_code_m49") or "").strip()
            area = (row.get("area") or "").strip()
            region_id = (row.get("region_id") or "").strip()
            if not code or not area or not region_id:
                raise ValueError(
                    f"Missing geography metadata in food-balance CSV row {row_number}"
                )
            if not code.isdigit() or len(code) != 3:
                raise ValueError(
                    f"Non-canonical M49 code in food-balance CSV row {row_number}: {code!r}"
                )
            geography_counts[(code, area, region_id)] += 1

    if not geography_counts:
        raise ValueError("Food-balance CSV contains no geography records")

    output_rows: list[dict[str, object]] = []
    unmatched_rows: list[dict[str, object]] = []
    status_counts: Counter[str] = Counter()
    for (code, area, region_id), count in sorted(geography_counts.items()):
        official = crosswalk.get(code)
        if official is None:
            classification = "unmatched"
            official_name = ""
            iso2 = ""
            iso3 = ""
            global_name = ""
            region_name = ""
            subregion_name = ""
            intermediate_name = ""
            name_match = ""
        else:
            classification = official["classification"]
            official_name = official["official_name"]
            iso2 = official["iso_alpha2"]
            iso3 = official["iso_alpha3"]
            global_name = official["global_name"]
            region_name = official["region_name"]
            subregion_name = official["subregion_name"]
            intermediate_name = official["intermediate_region_name"]
            name_match = str(" ".join(area.casefold().split()) ==
                             " ".join(official_name.casefold().split())).lower()

        record = {
            "area_code_m49": code,
            "faostat_area": area,
            "region_id": region_id,
            "record_count": count,
            "classification": classification,
            "un_m49_name": official_name,
            "iso_alpha2": iso2,
            "iso_alpha3": iso3,
            "global_name": global_name,
            "region_name": region_name,
            "subregion_name": subregion_name,
            "intermediate_region_name": intermediate_name,
            "name_match": name_match,
        }
        output_rows.append(record)
        status_counts[classification] += 1
        if classification == "unmatched":
            unmatched_rows.append(record)

    crosswalk_path = destination / "un_m49_geography_crosswalk.csv"
    with crosswalk_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=CROSSWALK_COLUMNS)
        writer.writeheader()
        writer.writerows(crosswalk[code] for code in sorted(crosswalk))

    output_path = destination / "faostat_geography_reconciliation.csv"
    with output_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=OUTPUT_COLUMNS)
        writer.writeheader()
        writer.writerows(output_rows)

    unmatched_path = destination / "faostat_geography_unmatched.csv"
    with unmatched_path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=OUTPUT_COLUMNS)
        writer.writeheader()
        writer.writerows(unmatched_rows)

    report: dict[str, object] = {
        "schema_version": 1,
        "generated_at": datetime.now(UTC).isoformat(),
        "food_balance_input": str(source),
        "un_m49_source_file": str(m49_html_path),
        "un_m49_source_url": SOURCE_URL,
        "un_m49_source_sha256": source_sha256,
        "geography_count": len(output_rows),
        "record_count": sum(geography_counts.values()),
        "classification_counts": dict(sorted(status_counts.items())),
        "unmatched_geographies": len(unmatched_rows),
        "name_mismatches": sum(
            row["name_match"] == "false" for row in output_rows
        ),
        "classification_policy": (
            "Exact three-digit M49 code matching. UN M49 hierarchy columns define "
            "global, region, subregion, intermediate-region aggregates and "
            "country/area rows. Unmatched codes remain unclassified; names are "
            "diagnostic only and never used as a fallback join key."
        ),
        "outputs": {
            "crosswalk": crosswalk_path.name,
            "reconciliation": output_path.name,
            "unmatched": unmatched_path.name,
        },
    }
    (destination / "faostat_geography_reconciliation.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("food_balance_csv")
    parser.add_argument("un_m49_html")
    parser.add_argument("--output-dir", default="data/derived/food_balance_geography")
    args = parser.parse_args()
    report = reconcile_food_balance_geographies(
        args.food_balance_csv,
        args.un_m49_html,
        output_dir=args.output_dir,
    )
    print(
        f"Reconciled {report['record_count']} records across "
        f"{report['geography_count']} geographies; "
        f"{report['unmatched_geographies']} unmatched geographies."
    )
    print(
        "Classifications: "
        + json.dumps(report["classification_counts"], ensure_ascii=False, sort_keys=True)
    )
    print(f"Report: {Path(args.output_dir) / 'faostat_geography_reconciliation.json'}")


if __name__ == "__main__":
    main()
