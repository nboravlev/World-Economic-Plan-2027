import csv

import pytest

from wem2027.population_data import load_population_dataset

FIELDS = [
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


def _row(region_id, value, year=2027, unit="persons"):
    return {
        "observation_id": f"population_total_{region_id}_{year}",
        "variable": "population_total",
        "value": value,
        "unit": unit,
        "region_id": region_id,
        "reference_year": year,
        "evidence_class": "estimated",
        "source_id": "UN_WPP_2024",
        "source_dataset": "WPP2024_Demographic_Indicators_Medium",
        "source_url": "https://population.un.org/wpp/",
        "retrieved_at": "2026-12-04T16:00:00+00:00",
        "transformation": "thousands_to_persons_x1000",
        "uncertainty_note": "Medium-variant projection",
    }


def _write(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(rows)


def test_loads_population_and_preserves_provenance(tmp_path):
    source = tmp_path / "population.csv"
    _write(
        source,
        [
            _row("UN_M49:004", "43844000"),
            _row("UN_M49:768", "8971406"),
            _row("UN_M49:004", "43000000", year=2026),
        ],
    )

    dataset = load_population_dataset(source)

    assert dataset.reference_year == 2027
    assert dataset.regions == ("UN_M49:004", "UN_M49:768")
    assert dataset.population_persons == (43_844_000, 8_971_406)
    assert dataset.observations[1].source_dataset == (
        "WPP2024_Demographic_Indicators_Medium"
    )
    assert dataset.observations[1].evidence_class.value == "estimated"


@pytest.mark.parametrize("value", ["0", "-1", "12.5", "nan", "inf"])
def test_rejects_invalid_population_values(tmp_path, value):
    source = tmp_path / "population.csv"
    _write(source, [_row("UN_M49:004", value)])

    with pytest.raises(ValueError):
        load_population_dataset(source)


def test_rejects_duplicate_regions(tmp_path):
    source = tmp_path / "population.csv"
    row = _row("UN_M49:004", "43844000")
    _write(source, [row, row])

    with pytest.raises(ValueError, match="Duplicate"):
        load_population_dataset(source)


def test_rejects_wrong_unit(tmp_path):
    source = tmp_path / "population.csv"
    _write(source, [_row("UN_M49:004", "43844000", unit="thousand persons")])

    with pytest.raises(ValueError, match="unit"):
        load_population_dataset(source)


def test_rejects_empty_year_selection(tmp_path):
    source = tmp_path / "population.csv"
    _write(source, [_row("UN_M49:004", "43844000", year=2026)])

    with pytest.raises(ValueError, match="No population observations"):
        load_population_dataset(source)
