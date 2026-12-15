import json

import pytest

from wem2027.food_balance_list_metadata_probe import compare_list_metadata


def write_payload(path, records):
    path.write_text(
        json.dumps({"data": records, "metadata": {"source": "fixture"}}),
        encoding="utf-8",
    )


def test_probe_reports_fields_and_differences_without_validating_semantics(tmp_path):
    with_lists = tmp_path / "with_lists.json"
    without_lists = tmp_path / "without_lists.json"
    write_payload(
        with_lists,
        [
            {
                "code": "1001",
                "label": "Wheat",
                "lists": [{"code": "2905", "label": "Cereals"}],
            },
            {"code": "1002", "label": "Barley", "lists": []},
            {"code": "2905", "label": "Cereals"},
        ],
    )
    write_payload(
        without_lists,
        [
            {"code": "1001", "label": "Wheat"},
            {"code": "1002", "label": "Barley"},
        ],
    )

    report = compare_list_metadata(with_lists, without_lists)

    assert report["with_lists"]["record_count"] == 3
    assert report["without_lists"]["record_count"] == 2
    assert report["comparison"]["codes_added_when_lists_enabled"] == ["2905"]
    assert report["comparison"]["codes_removed_when_lists_enabled"] == []
    assert report["comparison"]["candidate_membership_field_names"] == [
        "lists",
        "lists[].code",
        "lists[].label",
    ]
    assert report["comparison"]["changed_field_counts"] == {
        "lists": 2,
        "lists[].code": 1,
        "lists[].label": 1,
    }
    assert any("not proof" in item for item in report["interpretation"])


def test_probe_rejects_non_codelist_payload(tmp_path):
    invalid = tmp_path / "invalid.json"
    valid = tmp_path / "valid.json"
    invalid.write_text(json.dumps({"items": []}), encoding="utf-8")
    write_payload(valid, [{"code": "1", "label": "One"}])

    with pytest.raises(ValueError, match="data array"):
        compare_list_metadata(invalid, valid)
