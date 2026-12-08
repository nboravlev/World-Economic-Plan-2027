import csv

import pytest

from wem2027.food_balances import OUTPUT_COLUMNS
from wem2027.food_balance_geography import (
    _parse_m49_html,
    reconcile_food_balance_geographies,
)


M49_HTML = """<!doctype html>
<html><body>
<table>
<tr><th>Global Code</th><th>Global Name</th><th>Region Code</th><th>Region Name</th>
<th>Sub-region Code</th><th>Sub-region Name</th><th>Intermediate Region Code</th>
<th>Intermediate Region Name</th><th>Country or Area</th><th>M49 Code</th>
<th>ISO-alpha2 Code</th><th>ISO-alpha3 Code</th><th>LDC</th><th>LLDC</th><th>SIDS</th></tr>
<tr><td>001</td><td>World</td><td>142</td><td>Asia</td><td>034</td><td>Southern Asia</td>
<td></td><td></td><td>Afghanistan</td><td>004</td><td>AF</td><td>AFG</td>
<td>x</td><td>x</td><td></td></tr>
<tr><td>001</td><td>World</td><td>142</td><td>Asia</td><td>034</td><td>Southern Asia</td>
<td></td><td></td><td>Pakistan</td><td>586</td><td>PK</td><td>PAK</td>
<td></td><td>x</td><td></td></tr>
</table>
</body></html>"""


def _write_food_balances(path, rows):
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=OUTPUT_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)


def _food_row(code="004", area="Afghanistan", region_id="UN_M49:004"):
    return {
        "observation_id": "obs-1",
        "region_id": region_id,
        "area_code_m49": code,
        "area": area,
        "item_code": "15",
        "item": "Wheat",
        "element_code": "5511",
        "element": "Production",
        "reference_year": "2020",
        "value": "1",
        "unit": "tonnes",
        "flag": "A",
        "flag_description": "Official figure",
        "note": "",
        "evidence_class": "estimated",
        "source_id": "FAOSTAT_FOOD_BALANCES",
        "source_dataset": "Food Balances (2010-)",
        "source_url": "https://www.fao.org/faostat/en/#data/FBS",
        "retrieved_at": "2026-12-08T10:00:00+00:00",
        "transformation": "No unit conversion",
        "uncertainty_note": "Source flag retained",
    }


def test_parse_m49_hierarchy_includes_aggregates_and_country_areas(tmp_path):
    source = tmp_path / "m49.html"
    source.write_text(M49_HTML, encoding="utf-8")

    crosswalk, digest = _parse_m49_html(source)

    assert crosswalk["001"]["classification"] == "global_aggregate"
    assert crosswalk["142"]["classification"] == "region_aggregate"
    assert crosswalk["034"]["classification"] == "subregion_aggregate"
    assert crosswalk["004"]["classification"] == "country_or_area"
    assert crosswalk["004"]["iso_alpha3"] == "AFG"
    assert len(digest) == 64


def test_reconciliation_matches_codes_and_keeps_unmatched_separate(tmp_path):
    food = tmp_path / "food.csv"
    m49 = tmp_path / "m49.html"
    output = tmp_path / "out"
    _write_food_balances(food, [
        _food_row(),
        _food_row(
            code="586",
            area="Pakistan",
            region_id="UN_M49:586",
        ),
        _food_row(
            code="999",
            area="Unknown Area",
            region_id="UN_M49:999",
        ),
    ])
    m49.write_text(M49_HTML, encoding="utf-8")

    report = reconcile_food_balance_geographies(food, m49, output_dir=output)

    assert report["record_count"] == 3
    assert report["geography_count"] == 3
    assert report["unmatched_geographies"] == 1
    assert report["classification_counts"]["country_or_area"] == 2
    assert report["classification_counts"]["unmatched"] == 1
    with (output / "faostat_geography_reconciliation.csv").open(
        encoding="utf-8", newline=""
    ) as stream:
        rows = list(csv.DictReader(stream))
    assert rows[0]["classification"] == "country_or_area"
    assert rows[0]["name_match"] == "true"
    assert rows[2]["classification"] == "unmatched"
    assert (output / "un_m49_geography_crosswalk.csv").exists()
    assert (output / "faostat_geography_unmatched.csv").exists()


def test_reconciliation_does_not_fallback_to_name_when_code_differs(tmp_path):
    food = tmp_path / "food.csv"
    m49 = tmp_path / "m49.html"
    _write_food_balances(food, [_food_row(code="005", area="Afghanistan")])
    m49.write_text(M49_HTML, encoding="utf-8")

    report = reconcile_food_balance_geographies(food, m49, output_dir=tmp_path / "out")

    assert report["unmatched_geographies"] == 1


def test_parser_rejects_non_m49_html(tmp_path):
    source = tmp_path / "bad.html"
    source.write_text("<html><body><table><tr><td>Not M49</td></tr></table></body></html>")

    with pytest.raises(ValueError, match="header"):
        _parse_m49_html(source)
