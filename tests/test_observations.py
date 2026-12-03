import pytest

from wem2027.observations import EvidenceClass, Observation


def make_observation(**overrides: object) -> Observation:
    values: dict[str, object] = {
        "observation_id": "food-wheat-usa-2024",
        "variable": "food_supply",
        "value": 125.5,
        "unit": "kg/person/year",
        "region_id": "840",
        "reference_year": 2024,
        "evidence_class": EvidenceClass.OBSERVED,
        "source_id": "FAOSTAT",
        "source_dataset": "Food Balances (2010-)",
        "source_url": "https://www.fao.org/faostat/",
        "retrieved_at": "2026-12-03T12:00:00Z",
        "transformation": "source value converted from tonnes to kilograms per person",
        "uncertainty_note": None,
    }
    values.update(overrides)
    return Observation(**values)  # type: ignore[arg-type]


def test_observation_normalizes_evidence_class_and_value() -> None:
    observation = make_observation(
        evidence_class="observed",
        value="125.5",
    )
    assert observation.evidence_class is EvidenceClass.OBSERVED
    assert observation.value == pytest.approx(125.5)


def test_negative_values_are_allowed_for_signed_indicators() -> None:
    observation = make_observation(variable="net_trade", value=-12.0)
    assert observation.value == pytest.approx(-12.0)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("value", float("nan")),
        ("value", float("inf")),
        ("reference_year", 1800),
        ("evidence_class", "guess"),
        ("source_url", "http://example.org/data"),
        ("retrieved_at", "not-a-date"),
        ("unit", ""),
    ],
)
def test_invalid_observation_metadata_is_rejected(field: str, value: object) -> None:
    with pytest.raises(ValueError):
        make_observation(**{field: value})
