"""GET /v1/applications/{id}/fit-analysis: who may see it, and what it may contain."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from sqlmodel import select

from backend_M22_Jobs import llm
from backend_M22_Jobs.models import (
    Application,
    ApplicationStatus,
    FitAnalysis,
    Job,
    JobCohort,
    JobType,
)

CLOSER = "this is a comparison, not a reason."
OFFICER = {"X-Role": "placement_officer", "X-Candidate-Id": str(uuid.uuid4())}
SKILLS = ["Python", "SQL", "Git", "Docker", "K8s"]


@pytest.fixture(autouse=True)
def _no_model():
    llm.set_llm(llm.NullLLM())
    yield
    llm.set_llm(None)


def _headers(student):
    return {"X-Role": "student", "X-Candidate-Id": str(student)}


def _job(session, closed=True) -> Job:
    job = Job(
        company_name="Acme",
        title="Engineer",
        job_type=JobType.full_time,
        location="Pune",
        work_mode="hybrid",
        posted_by=uuid.uuid4(),
        jd_id=uuid.uuid4(),
        deadline=datetime.now(UTC) + timedelta(days=7),
        round_closed_at=datetime.now(UTC) if closed else None,
    )
    session.add(job)
    session.commit()
    return job


def _app(session, job, status, consent=True, snapshot="auto", must=0.8, evidenced=None):
    candidate = uuid.uuid4()
    if snapshot == "auto":
        snapshot = (
            {"evidenced": evidenced or SKILLS[:4], "unevidenced": [], "must_have_evidence": must}
            if consent
            else None
        )
    row = Application(
        job_id=job.id,
        candidate_id=candidate,
        resume_id=uuid.uuid4(),
        status=status,
        cohort_consent=consent,
        consent_text_version="v",
        consent_at=datetime.now(UTC),
        evidence_snapshot=snapshot,
    )
    session.add(row)
    session.commit()
    return row


def _pool(session, job, n=5, status=ApplicationStatus.shortlisted, evidenced=None):
    return [_app(session, job, status, evidenced=evidenced) for _ in range(n)]


def _get(bare, application, caller=None, headers=None):
    who = caller or application.candidate_id
    return bare.get(
        f"/v1/applications/{application.id}/fit-analysis",
        params={"candidate_id": str(who)},
        headers=headers or _headers(who),
    )


@pytest.fixture
def mine(session, fake_upstream):
    """A rejected, consenting applicant; M02 says they lack K8s and Go."""
    fake_upstream.match = {
        "resume_status": "ok",
        "verdicts": [],
        "evidenced": ["Python"],
        "unevidenced": ["K8s", "Go"],
        "must_have_evidence": 0.4,
    }
    fake_upstream.coverage = {"coverage_score": 0.5, "covered": ["Go"], "weak": ["K8s"]}
    job = _job(session)
    return job, _app(session, job, ApplicationStatus.rejected)


def test_cohort_comparison_used_with_consent_and_five(bare, session, mine):
    job, me = mine
    _pool(session, job, 5, evidenced=["Python", "K8s"])
    body = _get(bare, me).json()
    assert set(body) == {"compatibility", "gaps", "cohort_used", "note", "summary", "generated_at"}
    assert body["cohort_used"] is True
    assert body["compatibility"] == 50  # 0.4 against a median of 0.8
    assert [(g["label"], g["shortlisted_rate"], g["next_step"]) for g in body["gaps"]] == [
        ("K8s", 100, "practise"),
        ("Go", None, "rewrite"),
    ]
    assert body["summary"].endswith(CLOSER)


def test_no_comparison_without_consent(bare, session, mine, fake_upstream):
    job, _ = mine
    _pool(session, job, 6)
    me = _app(session, job, ApplicationStatus.rejected, consent=False)
    body = _get(bare, me).json()
    assert body["cohort_used"] is False
    assert body["note"].startswith("You chose not to share your profile for this job")
    assert all(g["shortlisted_rate"] is None for g in body["gaps"])


def test_suppressed_with_four_and_note_present_without_numbers(bare, session, mine):
    job, me = mine
    _pool(session, job, 4)
    body = _get(bare, me).json()
    assert body["cohort_used"] is False
    assert "enough shortlisted applicants" in body["note"]
    assert not any(c.isdigit() for c in body["note"])
    assert body["compatibility"] == 40
    assert "four" not in (body["note"] + body["summary"]).lower()


def test_unconsented_shortlisted_excluded_from_pool(bare, session, mine):
    job, me = mine
    _pool(session, job, 4)
    _app(session, job, ApplicationStatus.shortlisted, consent=False)  # no snapshot
    _app(
        session,
        job,
        ApplicationStatus.shortlisted,
        consent=False,
        snapshot={"evidenced": SKILLS, "unevidenced": [], "must_have_evidence": 1.0},
    )
    assert _get(bare, me).json()["cohort_used"] is False


def test_withdrawn_applicants_excluded_from_cohort(bare, session, mine):
    job, me = mine
    _pool(session, job, 4)
    _app(session, job, ApplicationStatus.withdrawn)  # snapshot present but withdrawn
    _app(session, job, ApplicationStatus.rejected)
    _app(session, job, ApplicationStatus.applied)
    assert _get(bare, me).json()["cohort_used"] is False


def test_interview_and_offer_count_towards_the_pool(bare, session, mine):
    job, me = mine
    _pool(session, job, 3)
    _app(session, job, ApplicationStatus.interview)
    _app(session, job, ApplicationStatus.offer)
    assert _get(bare, me).json()["cohort_used"] is True


def test_not_available_before_round_closed(bare, session, fake_upstream):
    job = _job(session, closed=False)
    me = _app(session, job, ApplicationStatus.rejected)
    r = _get(bare, me)
    assert r.status_code == 409
    assert r.json()["detail"] == "The shortlist round for this job hasn't closed yet."
    assert fake_upstream.calls == []


@pytest.mark.parametrize(
    "status",
    [
        ApplicationStatus.shortlisted,
        ApplicationStatus.interview,
        ApplicationStatus.offer,
        ApplicationStatus.withdrawn,
    ],
)
def test_not_available_to_shortlisted_student(bare, session, fake_upstream, status):
    job = _job(session)
    me = _app(session, job, status)
    assert _get(bare, me).status_code == 409
    assert fake_upstream.calls == []
    assert session.exec(select(FitAnalysis)).all() == []


def test_ever_shortlisted_then_rejected_is_refused(bare, session, fake_upstream):
    job = _job(session)
    _pool(session, job, 5)
    me = _app(session, job, ApplicationStatus.rejected)
    me.shortlisted_at = datetime.now(UTC)
    session.add(me)
    session.commit()
    r = _get(bare, me)
    assert r.status_code == 409
    assert r.json()["detail"] == "This comparison is for applications that weren't shortlisted."
    assert fake_upstream.calls == []
    assert session.exec(select(FitAnalysis)).all() == []


def test_rejected_without_ever_being_shortlisted_still_works(bare, session, mine):
    job, me = mine
    _pool(session, job, 5)
    assert me.shortlisted_at is None
    assert _get(bare, me).status_code == 200


def test_applied_status_is_allowed(bare, session, mine):
    job, _ = mine
    me = _app(session, job, ApplicationStatus.applied)
    assert _get(bare, me).status_code == 200


def test_response_contains_no_other_candidate_ids(bare, session, mine):
    job, me = mine
    pool = _pool(session, job, 6)
    text = json.dumps(_get(bare, me).json())
    for other in pool:
        for value in (other.candidate_id, other.id, other.resume_id):
            assert str(value) not in text
    for value in (me.id, me.candidate_id, me.resume_id, job.id, job.jd_id):
        assert str(value) not in text
    assert "median" not in text.lower()
    assert "0.8" not in text
    stored = json.dumps(session.get(FitAnalysis, me.id).payload)
    assert str(me.id) not in stored and str(me.candidate_id) not in stored


def test_officer_cannot_read_analysis(bare, session, mine):
    _, me = mine
    r = bare.get(
        f"/v1/applications/{me.id}/fit-analysis",
        params={"candidate_id": str(me.candidate_id)},
        headers=OFFICER,
    )
    assert r.status_code == 403
    r = bare.get(f"/v1/applications/{me.id}/fit-analysis", headers=OFFICER)
    assert r.status_code == 403


def test_other_students_application_is_403(bare, session, mine):
    _, me = mine
    other = uuid.uuid4()
    r = _get(bare, me, caller=other)
    assert r.status_code == 403
    assert str(me.id) not in r.text and str(me.candidate_id) not in r.text
    assert "closed" not in r.text.lower()
    assert session.exec(select(FitAnalysis)).all() == []


def test_unknown_application_404(bare, session, fake_upstream):
    caller = uuid.uuid4()
    r = bare.get(
        f"/v1/applications/{uuid.uuid4()}/fit-analysis",
        params={"candidate_id": str(caller)},
        headers=_headers(caller),
    )
    assert r.status_code == 404


def test_m02_down_is_503_and_stores_nothing(bare, session, mine, fake_upstream):
    job, me = mine
    _pool(session, job, 5)
    fake_upstream.match = None
    r = _get(bare, me)
    assert r.status_code == 503
    assert r.json()["detail"] == "Analysis unavailable right now; try again shortly."
    assert session.exec(select(FitAnalysis)).all() == []
    assert session.exec(select(JobCohort)).all() == []


def test_job_without_jd_is_503(bare, session, fake_upstream):
    job = _job(session)
    job.jd_id = None
    session.add(job)
    session.commit()
    me = _app(session, job, ApplicationStatus.rejected)
    assert _get(bare, me).status_code == 503
    assert session.exec(select(FitAnalysis)).all() == []


def test_coverage_down_still_gives_an_analysis(bare, session, mine, fake_upstream):
    _, me = mine
    fake_upstream.coverage = None
    body = _get(bare, me).json()
    assert {g["next_step"] for g in body["gaps"]} == {"learn"}


def test_stored_analysis_is_returned_unchanged(bare, session, mine, fake_upstream):
    job, me = mine
    _pool(session, job, 5)
    first = _get(bare, me).json()
    fake_upstream.match = {**fake_upstream.match, "unevidenced": ["Rust"]}
    calls = len(fake_upstream.calls)
    assert _get(bare, me).json() == first
    assert len(fake_upstream.calls) == calls


def test_cohort_computed_once_and_reused(bare, session, mine):
    job, me = mine
    pool = _pool(session, job, 5)
    assert _get(bare, me).json()["cohort_used"] is True
    row = session.get(JobCohort, job.id)
    before = (dict(row.payload), row.computed_at)

    for member in pool:  # statuses change after the first request
        member.status = ApplicationStatus.rejected
        session.add(member)
    session.commit()
    second = _app(session, job, ApplicationStatus.rejected)
    body = _get(bare, second).json()
    assert body["cohort_used"] is True and body["gaps"] is not None

    session.expire_all()
    row = session.get(JobCohort, job.id)
    assert (dict(row.payload), row.computed_at) == before
    assert len(session.exec(select(JobCohort)).all()) == 1


def test_suppressed_cohort_is_final_too(bare, session, mine):
    job, me = mine
    _pool(session, job, 4)
    assert _get(bare, me).json()["cohort_used"] is False
    assert session.get(JobCohort, job.id).payload is None
    _pool(session, job, 3)  # more shortlisted later: still suppressed
    second = _app(session, job, ApplicationStatus.rejected)
    assert _get(bare, second).json()["cohort_used"] is False


def test_no_upstream_calls_for_other_applicants(bare, session, mine, fake_upstream):
    job, me = mine
    _pool(session, job, 6)
    assert _get(bare, me).status_code == 200
    assert fake_upstream.calls
    for call in fake_upstream.calls:
        assert call[0] in ("get_match", "get_coverage")
        assert call[2] == me.candidate_id


def test_model_summary_is_stored_and_banned_phrases_dropped(bare, session, mine):
    _, me = mine

    class Banned:
        name = "x"

        def complete(self, **_):
            return "You were rejected because of Go."

    llm.set_llm(Banned())
    summary = _get(bare, me).json()["summary"]
    assert "rejected because" not in summary and summary.endswith(CLOSER)


def _close(bare, job):
    return bare.post(f"/v1/jobs/{job.id}/close-round", headers=OFFICER)


def test_close_round_freezes_cohort(bare, session, fake_upstream):
    job = _job(session, closed=False)
    _pool(session, job, 5)
    assert session.get(JobCohort, job.id) is None
    assert _close(bare, job).status_code == 200
    row = session.get(JobCohort, job.id)
    assert row is not None and row.payload is not None


def test_close_round_is_idempotent_and_never_recomputes(bare, session, fake_upstream):
    job = _job(session, closed=False)
    pool = _pool(session, job, 4)
    _close(bare, job)
    assert session.get(JobCohort, job.id).payload is None  # suppressed, and final
    _pool(session, job, 3)
    _close(bare, job)
    session.expire_all()
    assert session.get(JobCohort, job.id).payload is None
    assert len(session.exec(select(JobCohort)).all()) == 1
    assert pool


def test_statuses_changed_after_close_do_not_change_cohort(bare, session, mine):
    job, me = mine
    pool = _pool(session, job, 5)
    _close(bare, job)
    before = dict(session.get(JobCohort, job.id).payload)
    for member in pool:
        member.status = ApplicationStatus.rejected
        session.add(member)
    session.commit()
    assert _get(bare, me).json()["cohort_used"] is True
    session.expire_all()
    assert dict(session.get(JobCohort, job.id).payload) == before


def test_non_consenting_first_requester_does_not_decide_the_cohort(bare, session, mine):
    job, me = mine
    _pool(session, job, 5)
    quiet = _app(session, job, ApplicationStatus.rejected, consent=False)
    assert _get(bare, quiet).json()["cohort_used"] is False
    assert session.get(JobCohort, job.id).payload is not None
    assert _get(bare, me).json()["cohort_used"] is True


def test_integrity_error_race_rereads_winner(session, mine, monkeypatch):
    from sqlmodel import Session

    from backend_M22_Jobs import cohort_store

    job, _ = mine
    _pool(session, job, 5)
    winner = {"rates": {"K8s": 77}, "median_must_have": 0.4}
    real_compute = cohort_store._compute

    def compute_then_lose_race(sess, j):
        computed = real_compute(sess, j)
        with Session(sess.get_bind()) as other:  # a competing request stores first
            other.add(JobCohort(job_id=j.id, payload=winner))
            other.commit()
        return computed

    monkeypatch.setattr(cohort_store, "_compute", compute_then_lose_race)
    cohort = cohort_store.freeze_cohort(session, job)
    assert cohort is not None and cohort.rates == {"K8s": 77}
    session.expire_all()
    assert session.get(JobCohort, job.id).payload == winner
    assert len(session.exec(select(JobCohort)).all()) == 1


def test_no_resume_applicant_does_not_count_toward_pool(bare, session, mine):
    job, me = mine
    _pool(session, job, 4)
    _app(
        session,
        job,
        ApplicationStatus.shortlisted,
        snapshot={"evidenced": [], "unevidenced": [], "must_have_evidence": None},
    )
    assert _get(bare, me).json()["cohort_used"] is False


def test_close_round_nulls_snapshots_of_consenting_non_pool_applications(
    bare, session, fake_upstream
):
    job = _job(session, closed=False)
    pool = _pool(session, job, 5)
    rejected = _app(session, job, ApplicationStatus.rejected)
    applied = _app(session, job, ApplicationStatus.applied)
    withdrawn = _app(session, job, ApplicationStatus.withdrawn)
    assert _close(bare, job).status_code == 200
    session.expire_all()
    assert session.get(JobCohort, job.id).payload is not None  # computed before the nulling
    for row in (rejected, applied, withdrawn):
        assert session.get(Application, row.id).evidence_snapshot is None
    for row in pool:  # the pool keeps its snapshots
        assert session.get(Application, row.id).evidence_snapshot is not None


def test_nulling_only_touches_this_jobs_applications(bare, session, fake_upstream):
    job, other = _job(session, closed=False), _job(session, closed=False)
    kept = _app(session, other, ApplicationStatus.rejected)
    _close(bare, job)
    session.expire_all()
    assert session.get(Application, kept.id).evidence_snapshot is not None
