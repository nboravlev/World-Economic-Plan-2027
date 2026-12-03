import csv

import pytest

from wem2027.population_validation import build_population_validation


FIELDS = [
    "LocID",
    "Location",
    "ISO3_code",
    "LocTypeName",
    "Time",
    "TPopulation1July",
]


def _write_source(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def _row(loc_id, name, iso3, loc_type, year, population):
    return {
        "LocID": loc_id,
        "Location": name,
        "ISO3_code": iso3,
        "LocTypeName": loc_type,
        "Time": year,
        "TPopulation1July": population,
    }


def test_reconciles_country_area_sum_with_world_aggregate(tmp_path):
    source = tmp_path / "wpp.csv"
    _write_source(
        source,
        [
            _row("4", "Afghanistan", "AFG", "Country/Area", "2027", "10.000"),
            _row("8", "Albania", "ALB", "Country/Area", "2027", "20.000"),
            _row("900", "World", "", "World", "2027", "30.000"),
            _row("4", "Afghanistan", "AFG", "Country/Area", "2026", "9.000"),
        ],
    )

    manifest = build_population_validation(
        source,
        retrieved_at="2026-12-03T12:00:00+00:00",
    )

    assert manifest["country_area_count"] == 2
    assert manifest["country_area_total_persons"] == 30_000
    assert manifest["world_aggregate_persons"] == 30_000
    assert manifest["difference_persons"] == 0
    assert manifest["difference_percent"] == 0
    assert manifest["reconciliation_status"] == "exact"
    assert len(manifest["source_sha256"]) == 64
    assert manifest["retrieved_at"] == "2026-12-03T12:00:00+00:00"


def test_reports_non_zero_difference_without_hiding_it(tmp_path):
    source = tmp_path / "wpp.csv"
    _write_source(
        source,
        [
            _row("4", "Afghanistan", "AFG", "Country/Area", "2027", "10.000"),
            _row("900", "World", "", "World", "2027", "11.000"),
        ],
    )

    manifest = build_population_validation(source)

    assert manifest["difference_persons"] == -1_000
    assert manifest["difference_percent"] == pytest.approx(-100 / 11)
    assert manifest["reconciliation_status"] == "difference_reported"


def test_requires_exactly_one_world_aggregate(tmp_path):
    source = tmp_path / "wpp.csv"
    _write_source(
        source,
        [_row("4", "Afghanistan", "AFG", "Country/Area", "2027", "10.000")],
    )

    with pytest.raises(ValueError, match="exactly one World aggregate"):
        build_population_validation(source)
