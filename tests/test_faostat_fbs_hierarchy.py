import csv
from pathlib import Path

from wem2027.food_balance_references import load_product_relations


def test_faostat_2025_handbook_hierarchy_is_provisional_and_provenance_bearing():
    root = Path(__file__).resolve().parents[1]
    path = root / "data/references/faostat_fbs_product_relations.csv"

    relations = load_product_relations(path)

    assert len(relations) == 23
    assert {relation.source_id for relation in relations} == {
        "FAO_FBS_RESOURCE_HANDBOOK_2025"
    }
    assert {relation.source_version for relation in relations} == {"2025"}
    assert {relation.status for relation in relations} == {"provisional"}
    assert all(
        relation.relation_type == "hierarchy_parent_child"
        and relation.source_code_system == "FAOSTAT_FBS"
        and relation.target_code_system == "FAOSTAT_FBS"
        for relation in relations
    )
    assert ("2901", "2903") in {
        (relation.source_item_code, relation.target_item_code)
        for relation in relations
    }
    assert ("2903", "2914") in {
        (relation.source_item_code, relation.target_item_code)
        for relation in relations
    }
    assert ("2941", "2961") in {
        (relation.source_item_code, relation.target_item_code)
        for relation in relations
    }
    assert not any(
        relation.target_item_code == "2920" for relation in relations
    )


def test_faostat_2025_hierarchy_reference_has_no_duplicate_edges():
    root = Path(__file__).resolve().parents[1]
    path = root / "data/references/faostat_fbs_product_relations.csv"

    with path.open(encoding="utf-8-sig", newline="") as stream:
        rows = list(csv.DictReader(stream))

    edges = [
        (row["source_item_code"], row["target_item_code"])
        for row in rows
    ]
    assert len(edges) == len(set(edges))
