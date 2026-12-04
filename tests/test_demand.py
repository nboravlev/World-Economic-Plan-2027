import csv

import pytest

from wem2027.demand import build_regional_demand_baseline
from wem2027.observations import EvidenceClass
from wem2027.population_data import load_population_dataset


def _population_dataset(tmp_path):
    source = tmp_path / "population.csv"
    fields = [
        "observation_id", "variable", "value", "unit", "region_id",
        "reference_year", "evidence_class", "source_id", "source_dataset",
        "source_url", "retrieved_at", "transformation", "uncertainty_note",
    ]
    rows = []
    for region_id, population in (
        ("UN_M49:004", "1000"),
        ("UN_M49:008", "2000"),
    ):
        rows.append({
            "observation_id": f"population_total_{region_id}_2027",
            "variable": "population_total",
            "value": population,
            "unit": "persons",
            "region_id": region_id,
            "reference_year": "2027",
            "evidence_class": "estimated",
            "source_id": "UN_WPP_2024",
            "source_dataset": "WPP2024_Demographic_Indicators_Medium",
            "source_url": "https://population.un.org/wpp/",
            "retrieved_at": "2026-12-04T16:00:00+00:00",
            "transformation": "thousands_to_persons_x1000",
            "uncertainty_note": "Medium-variant projection",
        })
    with source.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)
    return load_population_dataset(source)


def test_builds_annual_regional_demand_from_population(tmp_path):
    population = _population_dataset(tmp_path)

    baseline = build_regional_demand_baseline(
        population,
        product="grain",
        per_capita_requirement=0.2,
        demand_unit="tonnes/year",
        per_capita_unit="tonnes/person/year",
    )

    assert baseline.regions == ("UN_M49:004", "UN_M49:008")
    assert baseline.reference_year == 2027
    assert baseline.demand.tolist() == pytest.approx([200.0, 400.0])
    assert baseline.demand_unit == "tonnes/year"
    assert baseline.per_capita_unit == "tonnes/person/year"
    assert baseline.evidence_class is EvidenceClass.SCENARIO_ASSUMPTION
    assert not baseline.demand.flags.writeable


@pytest.mark.parametrize("requirement", [0, -1, float("nan"), float("inf")])
def test_rejects_invalid_per_capita_requirement(tmp_path, requirement):
    with pytest.raises(ValueError):
        build_regional_demand_baseline(
            _population_dataset(tmp_path),
            product="grain",
            per_capita_requirement=requirement,
            demand_unit="tonnes/year",
            per_capita_unit="tonnes/person/year",
        )


def test_rejects_boolean_per_capita_requirement(tmp_path):
    with pytest.raises(TypeError, match="not boolean"):
        build_regional_demand_baseline(
            _population_dataset(tmp_path),
            product="grain",
            per_capita_requirement=True,
            demand_unit="tonnes/year",
            per_capita_unit="tonnes/person/year",
        )


def test_rejects_missing_product_or_units(tmp_path):
    population = _population_dataset(tmp_path)
    for kwargs in (
        {"product": "", "demand_unit": "tonnes/year", "per_capita_unit": "tonnes/person/year"},
        {"product": "grain", "demand_unit": "", "per_capita_unit": "tonnes/person/year"},
        {"product": "grain", "demand_unit": "tonnes/year", "per_capita_unit": ""},
    ):
        with pytest.raises(ValueError):
            build_regional_demand_baseline(
                population,
                per_capita_requirement=0.2,
                **kwargs,
            )
