import pytest

from wem2027.food_balance_classification import (
    ELEMENT_CLASSIFICATIONS,
    can_aggregate_observations,
    classify_element,
    classify_item,
    classify_profile,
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



def test_profile_classification_writes_item_and_element_catalogs(tmp_path):
    item_input = tmp_path / "items.csv"
    item_input.write_text(
        "item_code,item,record_count,distinct_names_for_code\\n"
        '2501,Population,12,1\\n'
        '2511,"Wheat and products",20,1\\n'
        '2905,"Cereals - Excluding Beer",30,1\\n'
        '999999,Unknown,1,1\\n',
        encoding="utf-8",
    )
    element_input = tmp_path / "elements.csv"
    element_input.write_text(
        "element_code,element,record_count,distinct_units_for_element\\n"
        "5511,Production,10,1\\n"
        "5301,Domestic supply quantity,10,1\\n",
        encoding="utf-8",
    )

    output = tmp_path / "classification"
    summary = classify_profile(item_input, element_input, output_dir=output)

    assert summary["item_count"] == 4
    assert summary["unclassified_item_count"] == 1
    assert summary["element_count"] == 2
    assert (output / "faostat_item_classification.csv").exists()
    assert (output / "faostat_element_classification.csv").exists()
    assert (output / "faostat_classification_summary.json").exists()
