"""Cohort statistics: the privacy floor and what the result may carry."""

from __future__ import annotations

import json

from backend_M21_Jobs.cohort import MIN_COHORT, CohortRates, cohort_rates, suppression_note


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
    assert out.rates == {"Python": 60, "SQL": 40, "Docker": 20}
    assert out.median_must_have == 0.6


def test_applicants_without_score_do_not_count_toward_five():
    apps = [_a(["Python"]) for _ in range(4)] + [_a(["Python"], None) for _ in range(3)]
    assert cohort_rates(apps) is None


def test_unscored_excluded_from_shares_and_median():
    apps = [_a(["Python"], 0.1) for _ in range(5)] + [_a([], None) for _ in range(5)]
    out = cohort_rates(apps)
    assert out.rates == {"Python": 100}
    assert out.median_must_have == 0.1


def test_result_has_no_identifying_fields():
    out = cohort_rates([_a(["Python"]) for _ in range(5)])
    assert set(json.loads(out.model_dump_json())) == {"rates", "median_must_have"}


def test_extra_keys_never_copied():
    apps = [_a(["Python"], 0.5, candidate_id="SECRET-ID", name="Zed") for _ in range(5)]
    out = cohort_rates(apps)
    assert "SECRET-ID" not in out.model_dump_json()
    assert "Zed" not in out.model_dump_json()


def test_duplicates_count_once():
    apps = [_a(["Python", "Python", " Python "])] + [_a([]) for _ in range(4)]
    assert cohort_rates(apps).rates == {"Python": 20}


def test_median_even_and_odd_counts():
    odd = cohort_rates([_a([], s) for s in (0.9, 0.1, 0.5, 0.3, 0.7)])
    assert odd.median_must_have == 0.5
    even = cohort_rates([_a([], s) for s in (0.1, 0.2, 0.3, 0.4, 0.5, 0.6)])
    assert even.median_must_have == 0.35


def test_zero_share_skills_absent():
    apps = [_a(["Python", 7, None, "  "]) for _ in range(5)]
    assert cohort_rates(apps).rates == {"Python": 100}


def test_half_up_rounding():
    apps = [_a(["Go"])] + [_a([]) for _ in range(7)]
    assert cohort_rates(apps).rates == {"Go": 13}  # 12.5 -> 13, not banker's 12


def test_nan_and_bool_scores_do_not_count():
    apps = [_a(["Python"], float("nan")), _a(["Python"], float("inf")), _a(["Python"], True)]
    apps += [_a(["Python"], 0.5) for _ in range(4)]
    assert cohort_rates(apps) is None


def test_suppression_note_has_no_digits():
    for n in (0, 3, 4, 12):
        note = suppression_note(n)
        assert not any(ch.isdigit() for ch in note)
    assert suppression_note(0) == suppression_note(4)
