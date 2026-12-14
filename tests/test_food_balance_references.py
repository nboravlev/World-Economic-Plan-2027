import csv

import pytest

from wem2027.food_balance_references import (
    convert_quantity,
    load_conversion_factors,
    load_product_relations,
    select_conversion_factor,
)


RELATION_FIELDS = [
    "source_item_code", "source_code_system", "target_item_code",
    "target_code_system", "relation_type", "source_id", "source_version",
    "source_url", "valid_from_year", "valid_to_year", "geography_code",
    "status", "notes",
]
FACTOR_FIELDS = [
    "input_item_code", "input_code_system", "output_item_code",
    "output_code_system", "input_quantity", "input_unit", "output_quantity",
    "output_unit", "factor_type", "source_id", "source_version", "source_url",
    "valid_from_year", "valid_to_year", "geography_code", "status", "notes",
]


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def factor_row(**overrides):
    row = {
        "input_item_code": "WHEAT_FLOUR",
        "input_code_system": "FAOSTAT_FBS",
        "output_item_code": "WHEAT",
        "output_code_system": "FAOSTAT_FBS",
        "input_quantity": "85",
        "input_unit": "tonnes flour",
        "output_quantity": "100",
        "output_unit": "tonnes wheat",
        "factor_type": "primary_equivalent",
        "source_id": "TEST_SOURCE",
        "source_version": "2026-01",
        "source_url": "https://example.org/reference",
        "valid_from_year": "2020",
        "valid_to_year": "2030",
        "geography_code": "036",
        "status": "validated",
        "notes": "Test fixture only; not an empirical coefficient.",
    }
    row.update(overrides)
    return row


def test_empty_reference_templates_load_as_empty_catalogs(tmp_path):
    relations = tmp_path / "relations.csv"
    factors = tmp_path / "factors.csv"
    write_csv(relations, RELATION_FIELDS, [])
    write_csv(factors, FACTOR_FIELDS, [])

    assert load_product_relations(relations) == ()
    assert load_conversion_factors(factors) == ()


def test_product_relations_require_official_provenance_and_known_relation_type(tmp_path):
    path = tmp_path / "relations.csv"
    row = {
        "source_item_code": "1001",
        "source_code_system": "FAOSTAT_FBS",
        "target_item_code": "01110.01",
        "target_code_system": "CPC_EXPANDED_AG",
        "relation_type": "classification_correspondence",
        "source_id": "FAO_CPC_EXPANDED",
        "source_version": "2.1",
        "source_url": "https://www.fao.org/statistics/caliper/en",
        "valid_from_year": "",
        "valid_to_year": "",
        "geography_code": "*",
        "status": "provisional",
        "notes": "",
    }
    write_csv(path, RELATION_FIELDS, [row])

    relations = load_product_relations(path)

    assert len(relations) == 1
    assert relations[0].relation_type == "classification_correspondence"
    assert relations[0].status == "provisional"


def test_product_relation_rejects_self_reference(tmp_path):
    path = tmp_path / "relations.csv"
    row = {
        "source_item_code": "1001",
        "source_code_system": "FAOSTAT_FBS",
        "target_item_code": "1001",
        "target_code_system": "FAOSTAT_FBS",
        "relation_type": "hierarchy_parent_child",
        "source_id": "FAO",
        "source_version": "1",
        "source_url": "https://example.org",
        "valid_from_year": "",
        "valid_to_year": "",
        "geography_code": "*",
        "status": "validated",
        "notes": "",
    }
    write_csv(path, RELATION_FIELDS, [row])

    with pytest.raises(ValueError, match="Self-referential"):
        load_product_relations(path)


def test_conversion_factor_is_output_quantity_per_input_quantity(tmp_path):
    path = tmp_path / "factors.csv"
    write_csv(path, FACTOR_FIELDS, [factor_row()])
    factors = load_conversion_factors(path)

    assert factors[0].factor == pytest.approx(100 / 85)


def test_conversion_factor_selection_obeys_geography_and_year_scope(tmp_path):
    path = tmp_path / "factors.csv"
    global_factor = factor_row(
        geography_code="*", source_id="GLOBAL_REFERENCE",
        output_quantity="90", output_unit="tonnes wheat",
    )
    country_factor = factor_row()
    write_csv(path, FACTOR_FIELDS, [global_factor, country_factor])
    factors = load_conversion_factors(path)

    selected = select_conversion_factor(
        factors,
        input_item_code="WHEAT_FLOUR",
        input_code_system="FAOSTAT_FBS",
        output_item_code="WHEAT",
        output_code_system="FAOSTAT_FBS",
        factor_type="primary_equivalent",
        input_unit="tonnes flour",
        output_unit="tonnes wheat",
        reference_year=2025,
        geography_code="036",
    )

    assert selected.geography_code == "036"
    assert convert_quantity(8.5, selected) == pytest.approx(10)


def test_global_factor_is_used_only_when_no_exact_geography_factor_exists(tmp_path):
    path = tmp_path / "factors.csv"
    write_csv(path, FACTOR_FIELDS, [factor_row(geography_code="*")])
    factors = load_conversion_factors(path)

    selected = select_conversion_factor(
        factors,
        input_item_code="WHEAT_FLOUR",
        input_code_system="FAOSTAT_FBS",
        output_item_code="WHEAT",
        output_code_system="FAOSTAT_FBS",
        factor_type="primary_equivalent",
        input_unit="tonnes flour",
        output_unit="tonnes wheat",
        reference_year=2025,
        geography_code="840",
    )

    assert selected.geography_code == "*"


@pytest.mark.parametrize("status", ["provisional", "historical_reference", "scenario_assumption"])
def test_nonvalidated_factors_are_never_selected(tmp_path, status):
    path = tmp_path / "factors.csv"
    write_csv(path, FACTOR_FIELDS, [factor_row(status=status)])
    factors = load_conversion_factors(path)

    with pytest.raises(LookupError, match="No validated"):
        select_conversion_factor(
            factors,
            input_item_code="WHEAT_FLOUR",
            input_code_system="FAOSTAT_FBS",
            output_item_code="WHEAT",
            output_code_system="FAOSTAT_FBS",
            factor_type="primary_equivalent",
            input_unit="tonnes flour",
            output_unit="tonnes wheat",
            reference_year=2025,
            geography_code="036",
        )


def test_conversion_factor_rejects_nonpositive_or_nonfinite_quantities(tmp_path):
    path = tmp_path / "factors.csv"
    write_csv(path, FACTOR_FIELDS, [factor_row(input_quantity="0")])

    with pytest.raises(ValueError, match="finite and positive"):
        load_conversion_factors(path)


def test_conversion_factor_rejects_reversed_validity_period(tmp_path):
    path = tmp_path / "factors.csv"
    write_csv(path, FACTOR_FIELDS, [factor_row(valid_from_year="2030", valid_to_year="2020")])

    with pytest.raises(ValueError, match="valid_from_year exceeds"):
        load_conversion_factors(path)


def test_overlapping_validated_factors_at_same_scope_are_ambiguous(tmp_path):
    path = tmp_path / "factors.csv"
    write_csv(
        path, FACTOR_FIELDS,
        [factor_row(source_id="SOURCE_A"), factor_row(source_id="SOURCE_B")],
    )
    factors = load_conversion_factors(path)

    with pytest.raises(LookupError, match="Multiple validated"):
        select_conversion_factor(
            factors,
            input_item_code="WHEAT_FLOUR",
            input_code_system="FAOSTAT_FBS",
            output_item_code="WHEAT",
            output_code_system="FAOSTAT_FBS",
            factor_type="primary_equivalent",
            input_unit="tonnes flour",
            output_unit="tonnes wheat",
            reference_year=2025,
            geography_code="036",
        )


@pytest.mark.parametrize(
    "scope_override",
    [
        {"input_unit": "kg flour"},
        {"output_unit": "kg wheat"},
        {"factor_type": "extraction_rate"},
    ],
)
def test_factor_selection_rejects_unit_or_factor_type_mismatch(
    tmp_path, scope_override
):
    path = tmp_path / "factors.csv"
    write_csv(path, FACTOR_FIELDS, [factor_row()])
    factors = load_conversion_factors(path)
    scope = {
        "input_item_code": "WHEAT_FLOUR",
        "input_code_system": "FAOSTAT_FBS",
        "output_item_code": "WHEAT",
        "output_code_system": "FAOSTAT_FBS",
        "factor_type": "primary_equivalent",
        "input_unit": "tonnes flour",
        "output_unit": "tonnes wheat",
        "reference_year": 2025,
        "geography_code": "036",
    }
    scope.update(scope_override)

    with pytest.raises(LookupError, match="No validated"):
        select_conversion_factor(factors, **scope)
