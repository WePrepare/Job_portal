"""Cohort statistics: the privacy floor and what the result may carry."""

from __future__ import annotations

import copy
import json

import pytest

from backend_M22_Jobs.cohort import (
    MIN_COHORT,
    MIN_SKILL_HOLDERS,
    CohortRates,
    cohort_rates,
    suppression_note,
)


def _a(evidenced, score=0.5, **extra):
    return {"evidenced": evidenced, "must_have_evidence": score, **extra}


def test_none_below_five():
    assert MIN_COHORT == 5
    assert cohort_rates([_a(["Python"]) for _ in range(4)]) is None
    assert cohort_rates([]) is None


def test_rates_for_five():
    apps = [
        _a(["Python", "SQL"], 0.2),
        _a(["Python"], 0.4),
        _a(["Python", "Docker"], 0.6),
        _a(["SQL"], 0.8),
        _a([], 1.0),
    ]
    out = cohort_rates(apps)
    assert isinstance(out, CohortRates)
    assert out.rates == {"Python": 60, "SQL": 40}
    assert out.median_must_have == pytest.approx(0.6)


def test_applicants_without_score_do_not_count_toward_five():
    apps = [_a(["Python"]) for _ in range(4)] + [_a(["Python"], None) for _ in range(3)]
    assert cohort_rates(apps) is None


def test_unscored_excluded_from_shares_and_median():
    apps = [_a(["Python"], 0.1) for _ in range(5)] + [_a([], None) for _ in range(5)]
    out = cohort_rates(apps)
    assert out.rates == {"Python": 100}
    assert out.median_must_have == pytest.approx(0.1)


def test_result_has_no_identifying_fields():
    out = cohort_rates([_a(["Python"]) for _ in range(5)])
    assert set(json.loads(out.model_dump_json())) == {"rates", "median_must_have"}


def test_extra_keys_never_copied():
    apps = [_a(["Python"], 0.5, candidate_id="SECRET-ID", name="Zed") for _ in range(5)]
    out = cohort_rates(apps)
    assert "SECRET-ID" not in out.model_dump_json()
    assert "Zed" not in out.model_dump_json()


def test_duplicates_count_once():
    apps = [_a(["Python", "Python", " Python "]), _a(["Python"])] + [_a([]) for _ in range(3)]
    assert cohort_rates(apps).rates == {"Python": 40}


def test_median_even_and_odd_counts():
    odd = cohort_rates([_a([], s) for s in (0.9, 0.1, 0.5, 0.3, 0.7)])
    assert odd.median_must_have == pytest.approx(0.5)
    even = cohort_rates([_a([], s) for s in (0.1, 0.2, 0.3, 0.4, 0.5, 0.6)])
    assert even.median_must_have == pytest.approx(0.35)


def test_zero_share_skills_absent():
    apps = [_a(["Python", 7, None, "  "]) for _ in range(5)]
    assert cohort_rates(apps).rates == {"Python": 100}


def test_half_up_rounding():
    apps = [_a(["Go"]), _a(["Go"])] + [_a([]) for _ in range(14)]
    assert cohort_rates(apps).rates == {"Go": 13}  # 12.5 -> 13, not banker's 12
    apps = [_a(["Go"]) for _ in range(5)] + [_a([]) for _ in range(3)]
    assert cohort_rates(apps).rates == {"Go": 63}  # 62.5 -> 63


def test_nan_and_bool_scores_do_not_count():
    apps = [_a(["Python"], float("nan")), _a(["Python"], float("inf")), _a(["Python"], True)]
    apps += [_a(["Python"], 0.5) for _ in range(4)]
    assert cohort_rates(apps) is None


def test_suppression_note_has_no_digits():
    for n in (0, 3, 4, 12):
        note = suppression_note(n)
        assert not any(ch.isdigit() for ch in note)
    assert suppression_note(0) == suppression_note(4)


def test_skill_with_single_holder_is_absent():
    assert MIN_SKILL_HOLDERS == 2
    apps = [_a(["Rare"])] + [_a([]) for _ in range(4)]
    assert cohort_rates(apps).rates == {}
    apps = [_a(["Rare"]), _a(["Rare"])] + [_a([]) for _ in range(3)]
    assert cohort_rates(apps).rates == {"Rare": 40}


def test_median_rounded_to_nearest_005_half_up():
    def med(x):
        return cohort_rates([_a([], x) for _ in range(5)]).median_must_have

    assert med(0.62) == pytest.approx(0.6)
    assert med(0.63) == pytest.approx(0.65)
    assert med(0.625) == pytest.approx(0.65)
    assert med(0.0) == 0.0
    assert med(1) == pytest.approx(1.0)
    # five distinct scores: the median is no longer any one applicant's exact score
    assert cohort_rates([_a([], s) for s in (0.1, 0.2, 0.33, 0.8, 0.9)]).median_must_have == (
        pytest.approx(0.35)
    )


@pytest.mark.parametrize("bad", [7, -3, 10**400, 1.0000001, "0.5", [0.5], object()])
def test_out_of_range_or_unconvertible_scores_do_not_count(bad):
    five = [_a(["Python"], 0.5) for _ in range(4)]
    assert cohort_rates(five + [_a(["Python"], bad)]) is None
    out = cohort_rates(five + [_a([], 0.5), _a(["Python"], bad)])
    assert out.median_must_have == pytest.approx(0.5)
    assert out.rates == {"Python": 80}


def test_does_not_mutate_input():
    apps = [_a(["Python", " Python", "SQL"], 0.4, candidate_id="x") for _ in range(6)]
    before = copy.deepcopy(apps)
    cohort_rates(apps)
    assert apps == before


def test_labels_are_case_sensitive():
    apps = [_a(["Python"]), _a(["python"]), _a(["Python"]), _a(["python"]), _a([])]
    assert cohort_rates(apps).rates == {"Python": 40, "python": 40}
