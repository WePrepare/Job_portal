"""Eligibility rule and the shared fit cache."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlmodel import select

from backend_M21_Jobs import fit
from backend_M21_Jobs.models import FitCache, Job

CAND = uuid.uuid4()


JD = uuid.uuid4()


def _job(session, jd_id=JD) -> Job:
    job = Job(
        company_name="Acme",
        title="SDE",
        job_type="full_time",
        location="Pune",
        work_mode="hybrid",
        posted_by=uuid.uuid4(),
        jd_id=jd_id,
        deadline=datetime.now(UTC) + timedelta(days=7),
    )
    session.add(job)
    session.commit()
    return job


def _match(*states, status="ok"):
    return {
        "resume_status": status,
        "verdicts": [{"criterion": f"c{i}", "state": s} for i, s in enumerate(states)],
    }


def _match_calls(fake_upstream) -> int:
    return len([c for c in fake_upstream.calls if c[0] == "get_match"])


def test_not_eligible_when_any_verdict_fails():
    state, verdicts = fit.eligibility_of(_match("meets", "unknown", "fails"))
    assert state == "not_eligible"
    assert len(verdicts) == 3


def test_eligibility_rule_table():
    assert fit.eligibility_of(_match("meets", "meets"))[0] == "eligible"
    assert fit.eligibility_of(_match("meets", "unknown"))[0] == "unassessed"
    assert fit.eligibility_of(_match("scale_mismatch"))[0] == "unassessed"
    assert fit.eligibility_of(_match("meets", status="no_resume"))[0] == "unassessed"
    assert fit.eligibility_of(None) == ("unassessed", [])
    assert fit.eligibility_of(_match())[0] == "eligible"  # no criteria stated
    assert fit.eligibility_of(_match("meets", "pending"))[0] == "unassessed"
    assert fit.eligibility_of(_match("meets", "pending", "fails"))[0] == "not_eligible"
    assert fit.eligibility_of({"verdicts": [{"state": "meets"}]})[0] == "unassessed"
    assert fit.eligibility_of({"resume_status": "ok", "verdicts": "x"})[0] == "unassessed"


def test_cache_reused_within_ttl_and_refreshed_after(session, fake_upstream):
    job = _job(session)
    t0 = datetime.now(UTC)
    assert fit.load_match(session, job, CAND, now=t0) == fake_upstream.match
    assert fit.load_match(session, job, CAND, now=t0 + timedelta(minutes=14)) is not None
    assert _match_calls(fake_upstream) == 1
    fake_upstream.match = {**fake_upstream.match, "must_have_evidence": 0.5}
    refreshed = fit.load_match(session, job, CAND, now=t0 + timedelta(minutes=16))
    assert refreshed["must_have_evidence"] == 0.5
    assert _match_calls(fake_upstream) == 2
    assert session.get(FitCache, (job.id, CAND)).payload["match"]["must_have_evidence"] == 0.5


def test_failed_upstream_is_not_cached(session, fake_upstream):
    job = _job(session)
    fake_upstream.match = None
    assert fit.load_match(session, job, CAND) is None
    assert session.get(FitCache, (job.id, CAND)) is None


def test_job_without_jd_skips_upstream(session, fake_upstream):
    job = _job(session, jd_id=None)
    assert fit.load_match(session, job, CAND) is None
    assert fake_upstream.calls == []


def _coverage_calls(fake_upstream) -> int:
    return len([c for c in fake_upstream.calls if c[0] == "get_coverage"])


def test_fit_cache_reuses_coverage_within_ttl_and_refreshes_after(session, fake_upstream):
    job = _job(session)
    t0 = datetime.now(UTC)
    first = fit.load_fit(session, job, CAND, now=t0)
    fit.load_fit(session, job, CAND, now=t0 + timedelta(minutes=14))
    assert _coverage_calls(fake_upstream) == 1 and _match_calls(fake_upstream) == 1
    assert session.get(FitCache, (job.id, CAND)).payload["coverage"] == fake_upstream.coverage
    fake_upstream.coverage = {"coverage_score": 0.0}
    later = fit.load_fit(session, job, CAND, now=t0 + timedelta(minutes=16))
    assert _coverage_calls(fake_upstream) == 2 and later.score < first.score


def test_old_cache_entry_without_coverage_is_refetched(session, fake_upstream):
    job = _job(session)
    now = datetime.now(UTC)
    session.add(
        FitCache(
            job_id=job.id,
            candidate_id=CAND,
            payload={"match": fake_upstream.match},
            computed_at=now,
        )
    )
    session.commit()
    result = fit.load_fit(session, job, CAND, now=now)
    assert _match_calls(fake_upstream) == 0 and _coverage_calls(fake_upstream) == 1
    assert result.basis == "resume+skills"
    assert session.get(FitCache, (job.id, CAND)).payload["coverage"] == fake_upstream.coverage


def test_coverage_failure_is_not_cached_and_renormalises(session, fake_upstream):
    job = _job(session)
    fake_upstream.coverage = None
    result = fit.load_fit(session, job, CAND)
    assert result.score == 100 and result.basis == "resume only"
    assert "coverage" not in session.get(FitCache, (job.id, CAND)).payload


def test_no_coverage_call_without_jd(session, fake_upstream):
    job = _job(session, jd_id=None)
    assert fit.load_fit(session, job, CAND).score is None
    assert fake_upstream.calls == []


def test_score_blends_60_40():
    result = fit.compute_fit({"must_have_evidence": 0.8}, {"coverage_score": 0.5})
    assert result.score == 68 and result.basis == "resume+skills"


def test_score_renormalises_when_coverage_missing():
    for coverage in (None, {"coverage_score": None}, {}):
        result = fit.compute_fit({"must_have_evidence": 0.8}, coverage)
        assert result.score == 80 and result.basis == "resume only"
    assert fit.compute_fit(None, {"coverage_score": 0.5}).score == 50
    assert fit.compute_fit(None, {"coverage_score": 0.5}).basis == "skills only"


def test_score_none_when_both_missing():
    result = fit.compute_fit(None, None)
    assert result == fit.FitScore(score=None, matched=[], missing=[], basis="none")
    assert fit.compute_fit({"evidenced": ["x"]}, {"coverage_score": None}).score is None


def test_same_inputs_same_score():
    match = {"must_have_evidence": 0.37, "evidenced": ["a", "b", "c"], "unevidenced": ["d"]}
    coverage = {"coverage_score": 0.61}
    assert fit.compute_fit(match, coverage) == fit.compute_fit(match, coverage)
    assert fit.compute_fit(match, coverage).matched == ["a", "b"]
    assert fit.compute_fit(match, coverage).missing == ["d"]


def test_inputs_clamped():
    assert fit.compute_fit({"must_have_evidence": 1.7}, {"coverage_score": -0.3}).score == 60
    assert fit.compute_fit({"must_have_evidence": 9}, None).score == 100
    assert fit.compute_fit({"must_have_evidence": "high"}, None).score is None


def test_cold_cache_race_does_not_500_and_returns_the_match(session, fake_upstream, monkeypatch):
    """Two requests both read an empty cache; the other one commits its row first."""
    from sqlmodel import Session

    from backend_M21_Jobs import upstream

    job = _job(session)
    winner = {"match": {**fake_upstream.match, "must_have_evidence": 0.1}}

    def get_match_while_a_rival_commits(jd_id, candidate_id):
        with Session(session.get_bind()) as other:
            other.add(FitCache(job_id=job.id, candidate_id=candidate_id, payload=winner))
            other.commit()
        return fake_upstream.match

    monkeypatch.setattr(upstream, "get_match", get_match_while_a_rival_commits)
    match = fit.load_match(session, job, CAND)
    assert match is not None and match["must_have_evidence"] == 1.0
    session.expire_all()
    assert len(session.exec(select(FitCache)).all()) == 1  # the winner's row stands
    assert fit.load_match(session, job, CAND) is not None  # and the session is still usable


def test_eligible_branches_label_is_not_a_fit_chip():
    match = {
        "resume_status": "ok",
        "verdicts": [],
        "evidenced": ["Python", " eligible branches: CSE, IT.", "SQL"],
        "unevidenced": ["Eligible Branches: CSE, IT.", "Go", "Docker"],
        "must_have_evidence": 0.5,
    }
    result = fit.compute_fit(match, None)
    assert result.matched == ["Python", "SQL"]
    assert result.missing == ["Go", "Docker"]
