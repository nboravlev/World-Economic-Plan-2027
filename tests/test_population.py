import csv

import pytest

from wem2027.population import load_wpp_population, write_population_outputs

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


def test_loads_country_area_and_converts_thousands_to_persons(tmp_path):
    source = tmp_path / "wpp.csv"
    _write_source(
        source,
        [
            _row("4", "Afghanistan", "AFG", "Country/Area", "2027", "43844.000"),
            _row("900", "World", "", "World", "2027", "8500000.000"),
            _row("4", "Afghanistan", "AFG", "Country/Area", "2026", "43000.000"),
        ],
    )

    records = load_wpp_population(source)

    assert len(records) == 1
    assert records[0].region_id == "UN_M49:004"
    assert records[0].iso3_code == "AFG"
    assert records[0].population_persons == 43_844_000


def test_rejects_duplicate_country_area_ids(tmp_path):
    source = tmp_path / "wpp.csv"
    row = _row("4", "Afghanistan", "AFG", "Country/Area", "2027", "43844.000")
    _write_source(source, [row, row])

    with pytest.raises(ValueError, match="Duplicate"):
        load_wpp_population(source)


def test_rejects_missing_required_columns(tmp_path):
    source = tmp_path / "wpp.csv"
    source.write_text("LocID,Location\n4,Afghanistan\n", encoding="utf-8")

    with pytest.raises(ValueError, match="missing required columns"):
        load_wpp_population(source)


def test_rejects_non_positive_population(tmp_path):
    source = tmp_path / "wpp.csv"
    _write_source(
        source,
        [_row("4", "Afghanistan", "AFG", "Country/Area", "2027", "0")],
    )

    with pytest.raises(ValueError, match="positive"):
        load_wpp_population(source)


def test_interim_update_replaces_existing_region_without_duplicate(tmp_path):
    source = tmp_path / "wpp.csv"
    update = tmp_path / "update.csv"
    _write_source(
        source,
        [
            _row("768", "Togo", "TGO", "Country/Area", "2027", "9500.000"),
            _row("4", "Afghanistan", "AFG", "Country/Area", "2027", "43844.000"),
        ],
    )
    _write_source(
        update,
        [_row("768", "Togo", "TGO", "Country/Area", "2027", "9100.000")],
    )

    records = load_wpp_population(source, update_file=update)

    assert len(records) == 2
    togo = next(record for record in records if record.region_id == "UN_M49:768")
    assert togo.population_persons == 9_100_000
    assert togo.is_interim_update is True
    assert sum(record.is_interim_update for record in records) == 1


def test_interim_update_rejects_unknown_geography(tmp_path):
    source = tmp_path / "wpp.csv"
    update = tmp_path / "update.csv"
    _write_source(
        source,
        [_row("4", "Afghanistan", "AFG", "Country/Area", "2027", "43844.000")],
    )
    _write_source(
        update,
        [_row("768", "Togo", "TGO", "Country/Area", "2027", "9100.000")],
    )

    with pytest.raises(ValueError, match="absent from the base file"):
        load_wpp_population(source, update_file=update)


def test_writes_geography_and_provenance_outputs(tmp_path):
    source = tmp_path / "wpp.csv"
    _write_source(
        source,
        [_row("4", "Afghanistan", "AFG", "Country/Area", "2027", "43844.000")],
    )
    records = load_wpp_population(source)
    geography = tmp_path / "derived" / "geography.csv"
    observations = tmp_path / "derived" / "observations.csv"

    write_population_outputs(
        records,
        geography_path=geography,
        observations_path=observations,
        retrieved_at="2026-12-03T12:00:00+00:00",
    )

    with geography.open(encoding="utf-8", newline="") as stream:
        geography_rows = list(csv.DictReader(stream))
    with observations.open(encoding="utf-8", newline="") as stream:
        observation_rows = list(csv.DictReader(stream))

    assert geography_rows[0]["region_id"] == "UN_M49:004"
    assert geography_rows[0]["location"] == "Afghanistan"
    assert observation_rows[0]["value"] == "43844000"
    assert observation_rows[0]["unit"] == "persons"
    assert observation_rows[0]["evidence_class"] == "estimated"
    assert observation_rows[0]["reference_year"] == "2027"


def test_interim_updated_observation_has_update_provenance(tmp_path):
    source = tmp_path / "wpp.csv"
    update = tmp_path / "update.csv"
    _write_source(
        source,
        [_row("768", "Togo", "TGO", "Country/Area", "2027", "9500.000")],
    )
    _write_source(
        update,
        [_row("768", "Togo", "TGO", "Country/Area", "2027", "9100.000")],
    )
    observations = tmp_path / "observations.csv"

    write_population_outputs(
        load_wpp_population(source, update_file=update),
        geography_path=tmp_path / "geography.csv",
        observations_path=observations,
    )

    with observations.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert rows[0]["source_dataset"] == "WPP2024_Demographic_Indicators_Medium_Update_2026-01-19"
    assert "interim update" in rows[0]["uncertainty_note"].lower()
