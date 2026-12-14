import csv

import pytest

from wem2027.food_balance_item_roles import (
    classify_profile,
    is_eligible_for_disjoint_leaf_sum,
    load_item_role_registry,
)


def test_only_validated_leaf_can_enter_disjoint_sum():
    assert is_eligible_for_disjoint_leaf_sum("leaf", "validated")
    assert not is_eligible_for_disjoint_leaf_sum("aggregate", "validated")
    assert not is_eligible_for_disjoint_leaf_sum("aggregate_candidate", "provisional")
    assert not is_eligible_for_disjoint_leaf_sum("grand_total", "validated")
    assert not is_eligible_for_disjoint_leaf_sum("unclassified", "provisional")


def test_registry_rejects_provisional_leaf(tmp_path):
    path = tmp_path / "roles.csv"
    path.write_text(
        "item_code,observed_item,item_role,classification_status,evidence_basis,"
        "source_id,source_url,notes\n"
        "2511,Wheat,leaf,provisional,test,TEST,https://example.org,\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="leaf records must be validated"):
        load_item_role_registry(path)


def test_classification_defaults_unknown_codes_to_unclassified(tmp_path):
    profile = tmp_path / "profile.csv"
    profile.write_text(
        "item_code,item,record_count\n"
        "2901,Grand Total,10\n"
        "2511,Wheat and products,20\n",
        encoding="utf-8",
    )
    roles = tmp_path / "roles.csv"
    roles.write_text(
        "item_code,observed_item,item_role,classification_status,evidence_basis,"
        "source_id,source_url,notes\n"
        "2901,Grand Total,grand_total,validated,Observed total label,TEST,"
        "https://example.org,\n",
        encoding="utf-8",
    )

    report = classify_profile(profile, roles, output_dir=tmp_path / "out")

    assert report["role_counts"] == {"grand_total": 1, "unclassified": 1}
    assert report["eligible_for_disjoint_leaf_sum_count"] == 0
    with (tmp_path / "out/faostat_item_role_classification.csv").open(
        encoding="utf-8", newline=""
    ) as stream:
        rows = list(csv.DictReader(stream))
    assert rows[0]["eligible_for_disjoint_leaf_sum"] == "False"
    assert rows[1]["item_role"] == "unclassified"


def test_registry_label_mismatch_fails_closed(tmp_path):
    profile = tmp_path / "profile.csv"
    profile.write_text(
        "item_code,item,record_count\n2901,Grand Total,10\n",
        encoding="utf-8",
    )
    roles = tmp_path / "roles.csv"
    roles.write_text(
        "item_code,observed_item,item_role,classification_status,evidence_basis,"
        "source_id,source_url,notes\n"
        "2901,Other total,grand_total,validated,Observed label,TEST,"
        "https://example.org,\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="Registry label mismatch"):
        classify_profile(profile, roles, output_dir=tmp_path / "out")
