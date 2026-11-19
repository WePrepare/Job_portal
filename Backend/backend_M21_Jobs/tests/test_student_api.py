"""Student API: browse, eligibility, detail, save."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlmodel import select

from backend_M21_Jobs.models import Job, JobStatus, JobType, SavedJob

ME = uuid.uuid4()
STUDENT = {"X-Role": "student", "X-Candidate-Id": str(ME)}


def _job(session, n=0, **over) -> Job:
    fields = dict(
        company_name="Acme",
        title=f"Role {n}",
        job_type=JobType.full_time,
        location="Pune",
        work_mode="hybrid",
        ctc_min_lpa=6.0,
        ctc_max_lpa=10.0,
        description="Build things.",
        posted_by=uuid.uuid4(),
        jd_id=uuid.uuid4(),
        deadline=datetime.now(UTC) + timedelta(days=7),
        created_at=datetime.now(UTC) - timedelta(minutes=n),
    )
    fields.update(over)
    job = Job(**fields)
    session.add(job)
    session.commit()
    return job


def _verdicts(*states, status="ok"):
    return {
        "resume_status": status,
        "verdicts": [{"criterion": f"c{i}", "state": s} for i, s in enumerate(states)],
        "evidenced": [],
        "unevidenced": [],
        "must_have_evidence": 1.0,
    }


def _list(bare, **params):
    params = {"for_candidate": str(ME), **params}
    return bare.get("/v1/jobs", params=params, headers=STUDENT)


def _save(bare, job_id, method="put", candidate=ME):
    return getattr(bare, method)(
        f"/v1/jobs/{job_id}/save", params={"candidate_id": str(candidate)}, headers=STUDENT
    )


def test_unknown_grade_is_unassessed_not_ineligible(bare, session, fake_upstream):
    _job(session)
    fake_upstream.match = _verdicts("meets", "unknown")
    card = _list(bare).json()["items"][0]
    assert card["eligibility"] == "unassessed"
    assert [v["state"] for v in card["verdicts"]] == ["meets", "unknown"]
    assert card["fit"] is None and card["saved"] is False
    for hidden in ("posted_by", "jd_id", "criteria", "description"):
        assert hidden not in card


def test_not_eligible_card(bare, session, fake_upstream):
    _job(session)
    fake_upstream.match = _verdicts("meets", "fails")
    assert _list(bare).json()["items"][0]["eligibility"] == "not_eligible"


def test_eligible_only_keeps_unassessed(bare, session, fake_upstream, monkeypatch):
    from backend_M21_Jobs import upstream

    ok, bad, unk = _job(session, 0), _job(session, 1), _job(session, 2)
    by_jd = {
        ok.jd_id: _verdicts("meets"),
        bad.jd_id: _verdicts("fails"),
        unk.jd_id: _verdicts("unknown"),
    }
    monkeypatch.setattr(upstream, "get_match", lambda jd_id, cand: by_jd[jd_id])
    body = _list(bare, eligible_only="true").json()
    assert body["total"] == 2
    assert {c["id"] for c in body["items"]} == {str(ok.id), str(unk.id)}


def test_m02_down_gives_unassessed(bare, session, fake_upstream):
    _job(session)
    fake_upstream.match = None
    body = _list(bare, eligible_only="true").json()
    assert body["total"] == 1
    assert body["items"][0]["eligibility"] == "unassessed"
    assert body["items"][0]["verdicts"] == []


def test_filters_and_pagination(bare, session, fake_upstream):
    for n in range(6):
        _job(session, n)
    body = _list(bare).json()
    assert body["total"] == 6 and body["page"] == 1
    assert [c["title"] for c in body["items"]] == [f"Role {n}" for n in range(4)]
    assert [c["title"] for c in _list(bare, page=2).json()["items"]] == ["Role 4", "Role 5"]
    assert len(_list(bare, page_size=2, page=3).json()["items"]) == 2

    _job(
        session,
        10,
        title="Data Analyst",
        company_name="Globex",
        location="Delhi",
        job_type=JobType.internship,
        ctc_max_lpa=20.0,
        description="SQL and dashboards",
    )
    assert _list(bare, q="analyst").json()["total"] == 1
    assert _list(bare, q="GLOBEX").json()["total"] == 1
    assert _list(bare, q="dashboards").json()["total"] == 1
    assert _list(bare, location="del").json()["total"] == 1
    assert _list(bare, job_type="internship").json()["total"] == 1
    assert _list(bare, ctc_min=15).json()["total"] == 1
    assert _list(bare, ctc_min=5).json()["total"] == 7


def test_closed_jobs_hidden_from_all_tab(bare, session, fake_upstream):
    _job(session, 0)
    _job(session, 1, status=JobStatus.closed)
    assert _list(bare).json()["total"] == 1


def test_save_is_idempotent_and_listed_in_saved_tab(bare, session, fake_upstream):
    open_job = _job(session, 0)
    closed = _job(session, 1, status=JobStatus.closed)
    _job(session, 2)
    for job in (open_job, closed):
        for _ in range(2):
            assert _save(bare, job.id).status_code == 204
    assert len(session.exec(select(SavedJob)).all()) == 2
    body = _list(bare, tab="saved").json()
    assert body["total"] == 2
    assert {c["status"] for c in body["items"]} == {"open", "closed"}
    assert all(c["saved"] for c in body["items"])
    assert _list(bare).json()["total"] == 2  # all tab: open only
    for _ in range(2):
        assert _save(bare, open_job.id, "delete").status_code == 204
    assert _list(bare, tab="saved").json()["total"] == 1


def test_save_unknown_job_is_404(bare):
    assert _save(bare, uuid.uuid4()).status_code == 404


def test_job_detail(bare, session, fake_upstream):
    job = _job(session)
    fake_upstream.match = _verdicts("meets")
    r = bare.get(f"/v1/jobs/{job.id}", params={"for_candidate": str(ME)}, headers=STUDENT)
    body = r.json()
    assert body["description"] == "Build things." and body["eligibility"] == "eligible"
    for hidden in ("jd_id", "posted_by", "criteria"):
        assert hidden not in body
    ghost = bare.get(f"/v1/jobs/{uuid.uuid4()}", params={"for_candidate": str(ME)}, headers=STUDENT)
    assert ghost.status_code == 404


def test_student_cannot_list_for_another_candidate(bare, session, fake_upstream):
    r = bare.get("/v1/jobs", params={"for_candidate": str(uuid.uuid4())}, headers=STUDENT)
    assert r.status_code == 403
    assert _save(bare, uuid.uuid4(), candidate=uuid.uuid4()).status_code == 403
