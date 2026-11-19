"""Criteria -> JD text, and the check that M02 read the rules as typed."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from backend_M21_Jobs.criteria import check_parse, criteria_to_text

FULL = {"min_cgpa": 7.0, "max_backlogs": 0, "batch": 2027, "branches": ["CSE", "IT"]}
# Shaped like M02's EligibilityCriteria.model_dump() for the same rules.
PARSED = {
    "min_cgpa": 7.0,
    "max_backlogs_active": 0,
    "year_of_passing": [2027],
    "allowed_branches": ["CSE", "IT"],
}


def test_text_contains_each_rule():
    text = criteria_to_text(FULL)
    assert text == "Minimum 7.0 CGPA. No active backlogs. 2027 batch. Eligible branches: CSE, IT."


def test_text_backlog_limit_and_partial_rules():
    assert criteria_to_text({"max_backlogs": 2}) == "At most 2 active backlogs."
    assert criteria_to_text({"min_cgpa": 6.5, "batch": None, "branches": []}) == "Minimum 6.5 CGPA."


def test_text_empty_when_nothing_set():
    assert criteria_to_text({}) == ""
    assert (
        criteria_to_text({"min_cgpa": None, "max_backlogs": None, "batch": None, "branches": None})
        == ""
    )


def test_check_parse_empty_when_equal():
    assert check_parse(FULL, PARSED) == []


def test_check_parse_reports_cgpa_mismatch():
    msgs = check_parse(FULL, {**PARSED, "min_cgpa": 6.0})
    assert len(msgs) == 1
    assert "7.0" in msgs[0] and "6.0" in msgs[0]
    assert msgs[0] == "Minimum CGPA: you set 7.0, parsed 6.0"


def test_check_parse_ignores_rules_not_set_by_officer():
    # M02 found extra rules in the description; the officer set none of them.
    assert check_parse({}, PARSED) == []
    assert check_parse({"min_cgpa": 7.0}, PARSED) == []


def test_check_parse_reports_unparsed_rule():
    msgs = check_parse(FULL, {})
    assert len(msgs) == 4
    assert any("CGPA" in m and "nothing" in m for m in msgs)
    msgs = check_parse({"max_backlogs": 0}, {"max_backlogs_active": None})
    assert len(msgs) == 1 and "backlogs" in msgs[0].lower()


def test_check_parse_backlog_and_batch_mismatch():
    msgs = check_parse(FULL, {**PARSED, "max_backlogs_active": 1, "year_of_passing": [2026]})
    assert len(msgs) == 2
    assert any("you set 0, parsed 1" in m for m in msgs)
    assert any("you set 2027, parsed 2026" in m for m in msgs)


def test_check_parse_batch_extra_year_is_mismatch():
    assert len(check_parse({"batch": 2027}, {"year_of_passing": [2026, 2027]})) == 1


def test_check_parse_branches_case_and_order_insensitive():
    assert check_parse({"branches": ["cse", "IT"]}, {"allowed_branches": ["IT", "CSE"]}) == []
    msgs = check_parse({"branches": ["CSE", "IT"]}, {"allowed_branches": ["CSE"]})
    assert len(msgs) == 1 and "CSE, IT" in msgs[0] and "parsed CSE" in msgs[0]


def test_check_parse_cgpa_compares_as_floats():
    assert check_parse({"min_cgpa": 7}, {"min_cgpa": 7.0}) == []


def _m02_extract():
    root = Path(__file__).resolve().parents[4] / "jd-parser-coverage" / "Backend"
    if not root.is_dir():
        pytest.skip("M02 checkout not available")
    sys.path.insert(0, str(root))
    try:
        from backend_M02_JD_Parser.extract import extract_eligibility
    except Exception as exc:  # pragma: no cover
        pytest.skip(f"M02 extractor not importable: {exc}")
    finally:
        sys.path.remove(str(root))
    return extract_eligibility


@pytest.mark.parametrize(
    "criteria",
    [
        FULL,
        {"min_cgpa": 8.5, "max_backlogs": 2, "batch": 2026, "branches": ["ECE", "EEE", "MECH"]},
        {"max_backlogs": 0},
        {"batch": 2028},
    ],
)
def test_real_m02_parses_generated_text_as_typed(criteria):
    parsed = _m02_extract()(criteria_to_text(criteria)).model_dump()
    assert check_parse(criteria, parsed) == []
