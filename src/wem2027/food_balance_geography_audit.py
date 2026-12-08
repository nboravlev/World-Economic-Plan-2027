"""Audit FAOSTAT geography coverage and compare published aggregates to member sums.

This is a diagnostic step only: it never changes source observations or assumes
that every FAOSTAT element is additive across geography.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import sqlite3
import tempfile
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path

COVERAGE_COLUMNS = (
    "m49_code", "official_name", "iso_alpha2", "iso_alpha3",
    "faostat_present", "faostat_area", "record_count",
    "observed_year_count", "first_year", "last_year", "name_match",
)
UNMATCHED_COLUMNS = ("area_code_m49", "faostat_area", "region_id", "record_count")
COMPARISON_COLUMNS = (
    "aggregate_code", "aggregate_name", "classification",
    "item_code", "element_code", "reference_year", "unit",
    "aggregate_value", "country_area_sum", "member_geographies_with_value",
    "expected_member_geographies", "difference", "relative_difference",
    "comparison_status",
)
AGGREGATE_LEVELS = {
    "global_aggregate": "global_code",
    "region_aggregate": "region_code",
    "subregion_aggregate": "subregion_code",
    "intermediate_region_aggregate": "intermediate_region_code",
}
REQUIRED_OBSERVATION_COLUMNS = {
    "area_code_m49", "item_code", "element_code", "reference_year", "value", "unit",
}
RELATIVE_TOLERANCE = 1e-6
ABSOLUTE_TOLERANCE = 1e-9


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def _write_csv(path: Path, columns: tuple[str, ...], rows) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)


def audit_food_balance_geography(
    food_balance_path: str | Path,
    reconciliation_dir: str | Path,
    *,
    output_dir: str | Path,
) -> dict[str, object]:
    """Create country/area coverage and aggregate-vs-member diagnostic reports."""
    source = Path(food_balance_path)
    reconciliation = Path(reconciliation_dir)
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)

    crosswalk = _read_csv(reconciliation / "un_m49_geography_crosswalk.csv")
    reconciled = _read_csv(reconciliation / "faostat_geography_reconciliation.csv")
    reconciliation_report_path = reconciliation / "faostat_geography_reconciliation.json"
    reconciliation_report = (
        json.loads(reconciliation_report_path.read_text(encoding="utf-8"))
        if reconciliation_report_path.exists() else {}
    )
    if not crosswalk or not reconciled:
        raise ValueError("Geography crosswalk and reconciliation must not be empty")

    crosswalk_by_code = {row["m49_code"]: row for row in crosswalk}
    geography_by_code = {row["area_code_m49"]: row for row in reconciled}
    if len(crosswalk_by_code) != len(crosswalk):
        raise ValueError("UN M49 crosswalk contains duplicate codes")
    if len(geography_by_code) != len(reconciled):
        raise ValueError("FAOSTAT reconciliation contains duplicate geography codes")

    country_rows = [
        row for row in crosswalk if row["classification"] == "country_or_area"
    ]
    present_country_codes = {
        code for code, row in geography_by_code.items()
        if row["classification"] == "country_or_area"
        and code in crosswalk_by_code
        and crosswalk_by_code[code]["classification"] == "country_or_area"
    }
    country_coverage_rows = []
    for country in sorted(country_rows, key=lambda row: row["m49_code"]):
        observed = geography_by_code.get(country["m49_code"])
        country_coverage_rows.append({
            "m49_code": country["m49_code"],
            "official_name": country["official_name"],
            "iso_alpha2": country["iso_alpha2"],
            "iso_alpha3": country["iso_alpha3"],
            "faostat_present": str(country["m49_code"] in present_country_codes).lower(),
            "faostat_area": observed["faostat_area"] if observed else "",
            "record_count": observed["record_count"] if observed else 0,
            "observed_year_count": 0,
            "first_year": "",
            "last_year": "",
            "name_match": observed["name_match"] if observed else "",
        })

    unmatched_rows = [
        {
            "area_code_m49": row["area_code_m49"],
            "faostat_area": row["faostat_area"],
            "region_id": row["region_id"],
            "record_count": row["record_count"],
        }
        for row in reconciled if row["classification"] == "unmatched"
    ]

    expected_members: dict[str, set[str]] = defaultdict(set)
    aggregate_names: dict[str, str] = {}
    aggregate_classes: dict[str, str] = {}
    for aggregate in crosswalk:
        if aggregate["classification"] != "country_or_area":
            aggregate_names[aggregate["m49_code"]] = aggregate["official_name"]
            aggregate_classes[aggregate["m49_code"]] = aggregate["classification"]
    for country in country_rows:
        for classification, parent_field in AGGREGATE_LEVELS.items():
            parent_code = (country.get(parent_field) or "").strip()
            if (
                parent_code
                and parent_code in aggregate_classes
                and aggregate_classes[parent_code] == classification
            ):
                expected_members[parent_code].add(country["m49_code"])

    years_by_country: dict[str, set[int]] = defaultdict(set)
    with tempfile.TemporaryDirectory(prefix="wem-faostat-geography-audit-") as temp_dir:
        database = Path(temp_dir) / "geography-audit.sqlite3"
        connection = sqlite3.connect(database)
        try:
            connection.execute(
                "CREATE TABLE observations ("
                "geo_code TEXT NOT NULL, classification TEXT NOT NULL, "
                "item_code TEXT NOT NULL, element_code TEXT NOT NULL, "
                "reference_year INTEGER NOT NULL, unit TEXT NOT NULL, value REAL NOT NULL, "
                "PRIMARY KEY (geo_code, item_code, element_code, reference_year, unit))"
            )
            connection.execute(
                "CREATE TABLE memberships ("
                "aggregate_code TEXT NOT NULL, member_code TEXT NOT NULL, "
                "PRIMARY KEY (aggregate_code, member_code))"
            )
            connection.executemany(
                "INSERT INTO memberships VALUES (?, ?)",
                [
                    (aggregate_code, member_code)
                    for aggregate_code, member_codes in expected_members.items()
                    for member_code in sorted(member_codes)
                ],
            )
            with source.open("r", encoding="utf-8-sig", newline="") as stream:
                reader = csv.DictReader(stream)
                missing = REQUIRED_OBSERVATION_COLUMNS - set(reader.fieldnames or ())
                if missing:
                    raise ValueError(
                        "Food-balance CSV is missing columns: "
                        + ", ".join(sorted(missing))
                    )
                batch = []
                for row_number, row in enumerate(reader, start=2):
                    code = (row.get("area_code_m49") or "").strip()
                    geography = geography_by_code.get(code)
                    if geography is None:
                        raise ValueError(
                            f"Geography code {code!r} is absent from reconciliation "
                            f"(source row {row_number}); rerun geography reconciliation"
                        )
                    classification = geography["classification"]
                    if classification == "unmatched":
                        continue
                    try:
                        year = int(row["reference_year"])
                        value = float(row["value"])
                    except (TypeError, ValueError) as exc:
                        raise ValueError(
                            f"Invalid year/value in normalized CSV row {row_number}"
                        ) from exc
                    if not math.isfinite(value):
                        raise ValueError(
                            f"Non-finite value in normalized CSV row {row_number}"
                        )
                    item_code = (row.get("item_code") or "").strip()
                    element_code = (row.get("element_code") or "").strip()
                    unit = (row.get("unit") or "").strip()
                    if not item_code or not element_code:
                        raise ValueError(
                            f"Missing item/element code in normalized CSV row {row_number}"
                        )
                    batch.append((
                        code, classification, item_code, element_code, year, unit, value,
                    ))
                    if classification == "country_or_area":
                        years_by_country[code].add(year)
                    if len(batch) >= 20_000:
                        connection.executemany(
                            "INSERT INTO observations VALUES (?, ?, ?, ?, ?, ?, ?)", batch
                        )
                        batch.clear()
                if batch:
                    connection.executemany(
                        "INSERT INTO observations VALUES (?, ?, ?, ?, ?, ?, ?)", batch
                    )
            connection.commit()

            for row in country_coverage_rows:
                years = sorted(years_by_country.get(row["m49_code"], set()))
                row["observed_year_count"] = len(years)
                row["first_year"] = years[0] if years else ""
                row["last_year"] = years[-1] if years else ""

            connection.execute(
                "CREATE INDEX observations_class_geo_idx "
                "ON observations(classification, geo_code)"
            )
            connection.execute(
                "CREATE TABLE member_sums AS "
                "SELECT m.aggregate_code, o.item_code, o.element_code, "
                "o.reference_year, o.unit, SUM(o.value) AS member_sum, "
                "COUNT(*) AS member_geography_count "
                "FROM observations o JOIN memberships m ON o.geo_code = m.member_code "
                "WHERE o.classification = 'country_or_area' "
                "GROUP BY m.aggregate_code, o.item_code, o.element_code, "
                "o.reference_year, o.unit"
            )
            connection.execute(
                "CREATE UNIQUE INDEX member_sums_key_idx ON member_sums("
                "aggregate_code, item_code, element_code, reference_year, unit)"
            )

            comparison_path = destination / "faostat_aggregate_comparisons.csv"
            stats: dict[str, dict[str, float | int]] = {}
            with comparison_path.open("w", encoding="utf-8", newline="") as output_stream:
                writer = csv.DictWriter(output_stream, fieldnames=COMPARISON_COLUMNS)
                writer.writeheader()
                query = (
                    "SELECT a.geo_code, a.item_code, a.element_code, a.reference_year, "
                    "a.unit, a.value, s.member_sum, s.member_geography_count "
                    "FROM observations a LEFT JOIN member_sums s "
                    "ON s.aggregate_code = a.geo_code "
                    "AND s.item_code = a.item_code AND s.element_code = a.element_code "
                    "AND s.reference_year = a.reference_year AND s.unit = a.unit "
                    "WHERE a.classification != 'country_or_area' "
                    "ORDER BY a.geo_code, a.item_code, a.element_code, "
                    "a.reference_year, a.unit"
                )
                for record in connection.execute(query):
                    code, item, element, year, unit, aggregate_value, member_sum, member_count = record
                    expected_count = len(expected_members.get(code, set()))
                    if member_sum is None:
                        status = "no_member_observations"
                        difference = ""
                        relative_difference = ""
                    else:
                        difference = aggregate_value - member_sum
                        scale = max(abs(aggregate_value), abs(member_sum))
                        relative_difference = difference / scale if scale else 0.0
                        status = (
                            "within_tolerance"
                            if math.isclose(
                                aggregate_value, member_sum,
                                rel_tol=RELATIVE_TOLERANCE,
                                abs_tol=ABSOLUTE_TOLERANCE,
                            )
                            else "different"
                        )
                    writer.writerow({
                        "aggregate_code": code,
                        "aggregate_name": aggregate_names.get(code, ""),
                        "classification": aggregate_classes.get(code, ""),
                        "item_code": item,
                        "element_code": element,
                        "reference_year": year,
                        "unit": unit,
                        "aggregate_value": aggregate_value,
                        "country_area_sum": member_sum if member_sum is not None else "",
                        "member_geographies_with_value": member_count or 0,
                        "expected_member_geographies": expected_count,
                        "difference": difference,
                        "relative_difference": relative_difference,
                        "comparison_status": status,
                    })
                    current = stats.setdefault(code, {
                        "aggregate_observations": 0,
                        "comparable_observations": 0,
                        "no_member_observations": 0,
                        "within_tolerance": 0,
                        "different": 0,
                        "max_absolute_difference": 0.0,
                        "max_absolute_relative_difference": 0.0,
                    })
                    current["aggregate_observations"] += 1
                    if status == "no_member_observations":
                        current["no_member_observations"] += 1
                    else:
                        current["comparable_observations"] += 1
                        current[status] += 1
                        current["max_absolute_difference"] = max(
                            current["max_absolute_difference"], abs(difference)
                        )
                        current["max_absolute_relative_difference"] = max(
                            current["max_absolute_relative_difference"],
                            abs(relative_difference),
                        )

            member_only = dict(connection.execute(
                "SELECT s.aggregate_code, COUNT(*) FROM member_sums s "
                "LEFT JOIN observations a ON a.geo_code = s.aggregate_code "
                "AND a.item_code = s.item_code AND a.element_code = s.element_code "
                "AND a.reference_year = s.reference_year AND a.unit = s.unit "
                "WHERE a.geo_code IS NULL GROUP BY s.aggregate_code"
            ).fetchall())
        finally:
            connection.close()

    aggregate_summary_rows = []
    for code in sorted(aggregate_classes):
        current = stats.get(code, {})
        aggregate_summary_rows.append({
            "aggregate_code": code,
            "aggregate_name": aggregate_names[code],
            "classification": aggregate_classes[code],
            "expected_member_geographies": len(expected_members.get(code, set())),
            "aggregate_observations": current.get("aggregate_observations", 0),
            "comparable_observations": current.get("comparable_observations", 0),
            "no_member_observations": current.get("no_member_observations", 0),
            "member_only_observations": member_only.get(code, 0),
            "within_tolerance": current.get("within_tolerance", 0),
            "different": current.get("different", 0),
            "max_absolute_difference": current.get("max_absolute_difference", 0.0),
            "max_absolute_relative_difference": current.get(
                "max_absolute_relative_difference", 0.0
            ),
        })

    _write_csv(
        destination / "faostat_country_area_coverage.csv",
        COVERAGE_COLUMNS,
        country_coverage_rows,
    )
    _write_csv(
        destination / "faostat_unmatched_geographies.csv",
        UNMATCHED_COLUMNS,
        unmatched_rows,
    )
    _write_csv(
        destination / "faostat_aggregate_summary.csv",
        (
            "aggregate_code", "aggregate_name", "classification",
            "expected_member_geographies", "aggregate_observations",
            "comparable_observations", "no_member_observations",
            "member_only_observations", "within_tolerance", "different",
            "max_absolute_difference", "max_absolute_relative_difference",
        ),
        aggregate_summary_rows,
    )

    present_count = len(present_country_codes)
    total_country_area_count = len(country_rows)
    report: dict[str, object] = {
        "schema_version": 1,
        "generated_at": datetime.now(UTC).isoformat(),
        "food_balance_input": str(source),
        "reconciliation_dir": str(reconciliation),
        "un_m49_source_sha256": reconciliation_report.get("un_m49_source_sha256"),
        "unmatched_geography_codes": [row["area_code_m49"] for row in unmatched_rows],
        "record_count": sum(int(row["record_count"]) for row in reconciled),
        "m49_country_or_area_count": total_country_area_count,
        "faostat_country_or_area_count": present_count,
        "country_or_area_coverage_share": (
            present_count / total_country_area_count if total_country_area_count else 0.0
        ),
        "country_or_area_with_all_15_years_present": sum(
            years_by_country.get(row["m49_code"], set()) == set(range(2010, 2025))
            for row in country_coverage_rows
        ),
        "unmatched_geographies": len(unmatched_rows),
        "aggregate_geographies": len(aggregate_classes),
        "aggregate_observations": sum(
            int(row["aggregate_observations"]) for row in aggregate_summary_rows
        ),
        "aggregate_comparable_observations": sum(
            int(row["comparable_observations"]) for row in aggregate_summary_rows
        ),
        "aggregate_different_observations": sum(
            int(row["different"]) for row in aggregate_summary_rows
        ),
        "comparison_tolerance": {
            "relative": RELATIVE_TOLERANCE,
            "absolute": ABSOLUTE_TOLERANCE,
        },
        "methodology_notes": [
            ("Country/area coverage means at least one FAOSTAT record during 2010-2024; "
             "it does not imply complete item/year coverage."),
            ("The denominator is the set of country_or_area entries in the downloaded "
             "current UN M49 snapshot, not a sovereignty list."),
            ("Aggregate comparisons match item code, element code, year and exact source "
             "unit. No unit conversions are performed."),
            ("Country/area sums are diagnostics only. Differences may reflect missing "
             "country observations, estimation methods, confidentiality, or source "
             "aggregation rules; they are not automatically errors."),
            ("Only M49 country_or_area members with an explicit hierarchy code are "
             "included. Unmatched geographies are excluded from all sums."),
            ("The report does not determine whether an element is conceptually additive; "
             "interpret comparisons by element before using them in a physical balance."),
        ],
        "outputs": {
            "country_area_coverage": "faostat_country_area_coverage.csv",
            "unmatched_geographies": "faostat_unmatched_geographies.csv",
            "aggregate_summary": "faostat_aggregate_summary.csv",
            "aggregate_comparisons": "faostat_aggregate_comparisons.csv",
        },
    }
    (destination / "faostat_geography_audit.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("food_balance_csv")
    parser.add_argument("reconciliation_dir")
    parser.add_argument("--output-dir", default="data/derived/food_balance_geography_audit")
    args = parser.parse_args()
    report = audit_food_balance_geography(
        args.food_balance_csv,
        args.reconciliation_dir,
        output_dir=args.output_dir,
    )
    print(
        f"Audited {report['record_count']} records: "
        f"{report['faostat_country_or_area_count']}/"
        f"{report['m49_country_or_area_count']} M49 country/areas present; "
        f"{report['unmatched_geographies']} unmatched geographies."
    )
    print(
        f"Compared {report['aggregate_observations']} aggregate observations; "
        f"{report['aggregate_different_observations']} differ from member sums."
    )
    print(f"Report: {Path(args.output_dir) / 'faostat_geography_audit.json'}")


if __name__ == "__main__":
    main()
