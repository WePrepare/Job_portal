"""Fit analysis: the pure functions (analysis dict and summary)."""

from __future__ import annotations

import pytest

from backend_M22_Jobs import explain, llm
from backend_M22_Jobs.cohort import CohortRates

CLOSER = (
    "We can't see the company's actual criteria or how interviews went, "
    "so this is a comparison, not a reason."
)
BANNED = ("rejected because", "why you were rejected", "the reason you")


@pytest.fixture(autouse=True)
def _no_model():
    llm.set_llm(llm.NullLLM())
    yield
    llm.set_llm(None)


def _match(unevidenced=("K8s", "Go"), must=0.4, status="ok"):
    return {
        "resume_status": status,
        "evidenced": ["Python"],
        "unevidenced": list(unevidenced),
        "must_have_evidence": must,
    }


def _cohort(rates=None, median=0.8):
    return CohortRates(
        rates=rates if rates is not None else {"K8s": 78, "Go": 40}, median_must_have=median
    )


def test_gaps_ranked_by_shortlisted_rate():
    match = _match(unevidenced=["A", "B", "C", "D", "E", "F", "G"])
    cohort = _cohort(rates={"C": 90, "A": 20, "E": 55}, median=0.8)
    out = explain.build_analysis(match, None, cohort)
    assert [g["label"] for g in out["gaps"]] == ["C", "E", "A", "B", "D"]
    assert [g["shortlisted_rate"] for g in out["gaps"]] == [90, 55, 20, None, None]
    assert out["cohort_used"] is True


def test_gaps_without_cohort_keep_order_and_have_no_rate():
    match = _match(unevidenced=list("ABCDEFG"))
    out = explain.build_analysis(match, None, None)
    assert [g["label"] for g in out["gaps"]] == list("ABCDE")
    assert all(g["shortlisted_rate"] is None for g in out["gaps"])
    assert out["cohort_used"] is False


def test_next_step_rules():
    match = _match(unevidenced=["Wrote", "Weak", "Unmeasured", "Unknown"])
    coverage = {"covered": ["Wrote"], "weak": ["Weak"], "not_measured": ["Unmeasured"]}
    gaps = explain.build_analysis(match, coverage, None)["gaps"]
    assert {g["label"]: g["next_step"] for g in gaps} == {
        "Wrote": "rewrite",
        "Weak": "practise",
        "Unmeasured": "practise",
        "Unknown": "learn",
    }
    # No coverage at all: everything is "learn".
    gaps = explain.build_analysis(match, None, None)["gaps"]
    assert {g["next_step"] for g in gaps} == {"learn"}


def test_compatibility_with_cohort_is_capped_at_100():
    assert (
        explain.build_analysis(_match(must=0.4), None, _cohort(median=0.8))["compatibility"] == 50
    )
    assert (
        explain.build_analysis(_match(must=0.9), None, _cohort(median=0.6))["compatibility"] == 100
    )


def test_compatibility_never_divides_by_zero():
    assert (
        explain.build_analysis(_match(must=0.0), None, _cohort(median=0.0))["compatibility"] == 100
    )
    assert (
        explain.build_analysis(_match(must=0.5), None, _cohort(median=0.0))["compatibility"] == 100
    )


def test_compatibility_without_cohort_is_own_evidence():
    assert explain.build_analysis(_match(must=0.62), None, None)["compatibility"] == 62


def test_no_resume_does_not_produce_zero_compatibility():
    out = explain.build_analysis(_match(must=0.0, status="no_resume"), None, None)
    assert out["compatibility"] is None
    out = explain.build_analysis(_match(must=0.0, status="no_resume"), None, _cohort())
    assert out["compatibility"] is None
    out = explain.build_analysis({"unevidenced": ["A"]}, None, None)
    assert out["compatibility"] is None


def test_notes():
    assert "anonymous results" in explain.build_analysis(_match(), None, _cohort())["note"]
    declined = explain.build_analysis(_match(), None, None, consented=False)["note"]
    assert declined.startswith("You chose not to share your profile for this job")
    small = explain.build_analysis(_match(), None, None, consented=True)["note"]
    assert "enough" in small and not any(c.isdigit() for c in small)


def test_summary_falls_back_without_model():
    analysis = explain.build_analysis(_match(), {"covered": ["K8s"]}, _cohort())
    text = explain.write_summary(analysis)
    assert text.endswith(CLOSER)
    assert "K8s" in text and "78%" in text


def test_wording_never_says_rejected_because():
    for cohort in (None, _cohort()):
        text = explain.write_summary(explain.build_analysis(_match(), None, cohort)).lower()
        assert not any(p in text for p in BANNED)


class _Model:
    name = "fake"

    def __init__(self, reply):
        self.reply, self.seen = reply, []

    def complete(self, *, system, user, max_tokens=600):
        self.seen.append((system, user))
        return self.reply


def test_model_reply_is_used_and_closer_appended():
    model = _Model("You cover most of what was asked.")
    llm.set_llm(model)
    text = explain.write_summary(explain.build_analysis(_match(), None, None))
    assert text.startswith("You cover most of what was asked.") and text.endswith(CLOSER)
    # The model sees only the analysis: no ids, no resume text.
    assert "K8s" in model.seen[0][1] and "candidate" not in model.seen[0][1].lower()


def test_model_reply_with_closer_is_not_doubled():
    llm.set_llm(_Model("Fine. " + CLOSER))
    assert explain.write_summary(explain.build_analysis(_match(), None, None)).count(CLOSER) == 1


@pytest.mark.parametrize("phrase", BANNED)
def test_banned_model_reply_is_discarded(phrase):
    llm.set_llm(_Model(f"You were {phrase} you lacked Go."))
    text = explain.write_summary(explain.build_analysis(_match(), None, None))
    assert phrase not in text.lower() and text.endswith(CLOSER)


@pytest.mark.parametrize("reply", ["", "   ", None])
def test_empty_or_failed_model_falls_back(reply):
    llm.set_llm(_Model(reply))
    assert explain.write_summary(explain.build_analysis(_match(), None, None)).endswith(CLOSER)


def test_raising_model_falls_back():
    class Boom:
        name = "boom"

        def complete(self, **_):
            raise RuntimeError("down")

    llm.set_llm(Boom())
    assert explain.write_summary(explain.build_analysis(_match(), None, None)).endswith(CLOSER)


@pytest.mark.parametrize(
    "reply",
    [
        "You weren't shortlisted because of Go.",
        "Not shortlisted because the profile was thin.",
        "You were Rejected due to gaps.",
        "The Reason For Your Rejection is clear.",
        "That was the reason you missed out.",
        "Why you were rejected: no K8s.",
        "REJECTED BECAUSE of skills.",
    ],
)
def test_broader_banned_phrases_discarded(reply):
    llm.set_llm(_Model(reply))
    text = explain.write_summary(explain.build_analysis(_match(), None, None))
    assert reply not in text and text.endswith(CLOSER)


def test_summary_call_allows_1000_tokens():
    seen = {}

    class Spy:
        name = "spy"

        def complete(self, *, system, user, max_tokens=600):
            seen["n"] = max_tokens
            return "ok."

    llm.set_llm(Spy())
    explain.write_summary(explain.build_analysis(_match(), None, None))
    assert seen["n"] == 1000


def test_eligible_branches_label_is_not_a_gap_and_does_not_take_a_slot():
    match = _match(unevidenced=["Eligible branches: CSE, IT.", " eligible branches: ECE.", "K8s"])
    analysis = explain.build_analysis(match, None, _cohort(rates={"K8s": 50}))
    assert [g["label"] for g in analysis["gaps"]] == ["K8s"]
    assert "Eligible branches" not in str(analysis)


def test_anthropic_client_has_a_short_timeout_and_one_retry(monkeypatch):
    import sys
    import types

    seen = {}

    class FakeClient:
        def __init__(self, **kwargs):
            seen.update(kwargs)
            self.messages = types.SimpleNamespace(
                create=lambda **kw: types.SimpleNamespace(stop_reason="end_turn", content=[])
            )

    monkeypatch.setitem(sys.modules, "anthropic", types.SimpleNamespace(Anthropic=FakeClient))
    llm.AnthropicLLM(api_key="k").complete(system="s", user="u")
    assert seen["timeout"] == 20 and seen["max_retries"] == 1
