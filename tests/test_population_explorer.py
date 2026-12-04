import csv

import pytest

from wem2027.population_data import load_population_dataset
from wem2027.population_explorer import build_population_frame

FIELDS = ["observation_id", "variable", "value", "unit", "region_id", "reference_year", "evidence_class", "source_id", "source_dataset", "source_url", "retrieved_at", "transformation", "uncertainty_note"]

def _observation(region_id, value, year=2027):
    return {
        "observation_id": f"population_total_{region_id}_{year}", "variable": "population_total",
        "value": value, "unit": "persons", "region_id": region_id, "reference_year": year,
        "evidence_class": "estimated", "source_id": "UN_WPP_2024",
        "source_dataset": "WPP2024_Demographic_Indicators_Medium",
        "source_url": "https://population.un.org/wpp/", "retrieved_at": "2026-12-04T16:00:00+00:00",
        "transformation": "thousands_to_persons_x1000", "uncertainty_note": "Medium-variant projection",
    }

def _population_dataset(tmp_path):
    source = tmp_path / "population.csv"
    with source.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows([_observation("UN_M49:004", "43844000"), _observation("UN_M49:768", "8971406")])
    return load_population_dataset(source)

def test_builds_population_frame_with_geography_names(tmp_path):
    geography = tmp_path / "geography.csv"
    with geography.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["region_id", "un_m49", "location", "iso3_code"])
        writer.writeheader()
        writer.writerows([
            {"region_id": "UN_M49:004", "un_m49": "004", "location": "Afghanistan", "iso3_code": "AFG"},
            {"region_id": "UN_M49:768", "un_m49": "768", "location": "Togo", "iso3_code": "TGO"},
        ])
    frame = build_population_frame(_population_dataset(tmp_path), geography)
    assert frame["Location"].tolist() == ["Afghanistan", "Togo"]
    assert frame["ISO3"].tolist() == ["AFG", "TGO"]
    assert frame["Population (persons)"].tolist() == [43_844_000, 8_971_406]

def test_population_frame_works_without_optional_crosswalk(tmp_path):
    frame = build_population_frame(_population_dataset(tmp_path))
    assert frame["Location"].tolist() == ["UN_M49:004", "UN_M49:768"]
    assert frame["ISO3"].tolist() == ["", ""]

def test_rejects_duplicate_geography_ids(tmp_path):
    geography = tmp_path / "geography.csv"
    with geography.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=["region_id", "location", "iso3_code"])
        writer.writeheader()
        row = {"region_id": "UN_M49:004", "location": "Afghanistan", "iso3_code": "AFG"}
        writer.writerows([row, row])
    with pytest.raises(ValueError, match="duplicate"):
        build_population_frame(_population_dataset(tmp_path), geography)
