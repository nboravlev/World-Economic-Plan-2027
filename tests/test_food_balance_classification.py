import pytest

from wem2027.food_balance_classification import (
    ELEMENT_CLASSIFICATIONS,
    can_aggregate_observations,
    classify_element,
    classify_item,
)


def test_all_profiled_elements_are_classified():
    assert len(ELEMENT_CLASSIFICATIONS) == 27
    assert classify_element("5511").role == "supply_flow"
    assert classify_element("5911").role == "utilization_flow"
    assert classify_element("5301").role == "subtotal"


@pytest.mark.parametrize("code", ["501", "502", "503", "504", "505", "506"])
def test_ratio_and_sourcing_indicators_are_not_additive(code):
    assert not classify_element(code).additive_across_geographies


def test_per_capita_elements_are_not_additive_across_geographies():
    for code in ("645", "664", "674", "684"):
        assert classify_element(code).role == "per_capita_indicator"
        assert not classify_element(code).additive_across_geographies


def test_stock_variation_is_signed_additive_flow_adjustment():
    element = classify_element("5072")
    assert element.role == "stock_adjustment"
    assert element.additive_across_geographies


def test_population_is_not_a_commodity_flow():
    item = classify_item("2501", "Population")
    assert item.item_type == "demographic_indicator"
    assert not item.aggregation_allowed


def test_item_aggregates_are_not_commodity_rows():
    item = classify_item("2905", "Cereals - Excluding Beer")
    assert item.item_type == "commodity_aggregate"
    assert not item.aggregation_allowed


def test_unknown_item_is_not_silently_classified():
    item = classify_item("999999", "Future item")
    assert item.item_type == "unclassified"
    assert not item.aggregation_allowed


def test_units_must_match_before_aggregation():
    allowed, reason = can_aggregate_observations(
        element_code="5511", item_codes={"15"},
        units={"tonnes", "1000 tonnes"}, geography_level="single",
    )
    assert not allowed
    assert "units differ" in reason


def test_domestic_supply_subtotal_is_not_cross_item_additive():
    allowed, _ = can_aggregate_observations(
        element_code="5301", item_codes={"15", "16"},
        units={"tonnes"}, geography_level="single",
    )
    assert not allowed


def test_country_and_aggregate_geographies_cannot_be_mixed():
    allowed, _ = can_aggregate_observations(
        element_code="5511", item_codes={"15"},
        units={"tonnes"}, geography_level="mixed",
    )
    assert not allowed
