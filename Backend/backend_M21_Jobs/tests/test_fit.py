"""Eligibility rule and the shared fit cache."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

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
