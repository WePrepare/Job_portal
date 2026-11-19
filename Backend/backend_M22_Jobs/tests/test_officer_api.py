"""Officer API: post, edit, close, applicants, status changes, updates."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from ai_core.guard import identity_headers
from ai_core.testing import assert_staff_only
from sqlmodel import select

from backend_M22_Jobs.models import (
    Application,
    ApplicationStatus,
    Job,
    JobStatus,
    JobUpdate,
)

OFFICER_ID = uuid.uuid4()
OFFICER = {"X-Role": "placement_officer", "X-Candidate-Id": str(OFFICER_ID)}
STUDENT = uuid.uuid4()

JD_ID = "00000000-0000-0000-0000-0000000000a1"
PARSED = {
    "min_cgpa": 7.0,
    "max_backlogs_active": 0,
    "year_of_passing": [2027],
    "allowed_branches": ["CSE", "IT"],
}
CRITERIA = {"min_cgpa": 7.0, "max_backlogs": 0, "batch": 2027, "branches": ["CSE", "IT"]}


def _body(**over):
    body = {
        "company_name": "Acme",
        "title": "SDE",
        "job_type": "full_time",
        "location": "Pune",
        "work_mode": "hybrid",
        "ctc_min_lpa": 8.0,
        "ctc_max_lpa": 12.0,
        "batch": 2027,
        "description": "Build things.",
        "criteria": dict(CRITERIA),
        "deadline": (datetime.now(UTC) + timedelta(days=7)).isoformat(),
    }
    body.update(over)
    return body


def _job(session, **over) -> Job:
    job = Job(
        company_name="Acme",
        title="SDE",
        job_type="full_time",
        location="Pune",
        work_mode="hybrid",
        criteria=dict(CRITERIA),
        posted_by=OFFICER_ID,
        deadline=datetime.now(UTC) + timedelta(days=7),
        **over,
    )
    session.add(job)
    session.commit()
    return job


def _application(session, job, status=ApplicationStatus.applied, verdicts=None) -> Application:
    row = Application(
        job_id=job.id,
        candidate_id=uuid.uuid4(),
        resume_id=uuid.uuid4(),
        status=status,
        consent_text_version="v1",
        consent_at=datetime.now(UTC),
        verdicts=verdicts,
    )
    session.add(row)
    session.commit()
    return row


@pytest.fixture
def matching(fake_upstream):
    fake_upstream.jd = {"id": JD_ID, "eligibility": PARSED}
    return fake_upstream


def test_post_job_creates_job_and_jd(bare, session, matching):
    r = bare.post("/v1/jobs", json=_body(), headers=OFFICER)
    assert r.status_code == 201, r.text
    job = session.exec(select(Job)).one()
    assert str(job.jd_id) == JD_ID
    assert job.status == JobStatus.open
    assert job.posted_by == OFFICER_ID
    name, title, _company, headers = matching.calls[0]
    assert name == "create_jd" and title == "SDE"
    assert headers["X-Role"] == "placement_officer"


def test_post_job_sends_criteria_text_to_m02(bare, matching, monkeypatch):
    from backend_M22_Jobs import upstream

    seen = {}
    real = upstream.create_jd

    def spy(description, title, company=None, headers=None):
        seen["description"] = description
        return real(description, title, company, headers)

    monkeypatch.setattr(upstream, "create_jd", spy)
    bare.post("/v1/jobs", json=_body(), headers=OFFICER)
    assert seen["description"].startswith("Build things.")
    assert "Minimum 7.0 CGPA." in seen["description"]


def test_post_job_422_on_parse_mismatch(bare, session, fake_upstream):
    fake_upstream.jd = {"id": JD_ID, "eligibility": {**PARSED, "min_cgpa": 6.0}}
    r = bare.post("/v1/jobs", json=_body(), headers=OFFICER)
    assert r.status_code == 422
    assert r.json()["detail"] == "M02 read the criteria differently"
    assert any("Minimum CGPA" in m for m in r.json()["mismatches"])


def test_post_job_503_when_m02_down(bare, session, fake_upstream):
    fake_upstream.jd = None
    r = bare.post("/v1/jobs", json=_body(), headers=OFFICER)
    assert r.status_code == 503
    assert r.json() == {"detail": "Job parsing unavailable"}


def test_post_job_stores_nothing_on_failure(bare, session, fake_upstream):
    fake_upstream.jd = None
    bare.post("/v1/jobs", json=_body(), headers=OFFICER)
    fake_upstream.jd = {"id": JD_ID, "eligibility": {}}
    bare.post("/v1/jobs", json=_body(), headers=OFFICER)
    assert session.exec(select(Job)).all() == []


def test_unknown_branch_code_is_422(bare, session, matching):
    body = _body(criteria={**CRITERIA, "branches": ["CSE", "WIZARDRY"]})
    assert bare.post("/v1/jobs", json=body, headers=OFFICER).status_code == 422
    assert matching.calls == []


def test_naive_deadline_and_bad_enum_are_422(bare, matching):
    naive = _body(deadline="2030-01-01T00:00:00")
    assert bare.post("/v1/jobs", json=naive, headers=OFFICER).status_code == 422
    bad = _body(job_type="gig")
    assert bare.post("/v1/jobs", json=bad, headers=OFFICER).status_code == 422


def test_patch_job_edits_title_without_reparse(bare, session, fake_upstream):
    job = _job(session)
    r = bare.patch(f"/v1/jobs/{job.id}", json={"title": "SDE II"}, headers=OFFICER)
    assert r.status_code == 200
    session.refresh(job)
    assert job.title == "SDE II"
    assert fake_upstream.calls == []


def test_patch_criteria_reparses_and_reassigns(bare, session, matching):
    job = _job(session)
    new_jd = "00000000-0000-0000-0000-0000000000b2"
    matching.jd = {"id": new_jd, "eligibility": {**PARSED, "min_cgpa": 8.0}}
    new = {**CRITERIA, "min_cgpa": 8.0}
    r = bare.patch(f"/v1/jobs/{job.id}", json={"criteria": new}, headers=OFFICER)
    assert r.status_code == 200, r.text
    session.refresh(job)
    assert job.criteria["min_cgpa"] == 8.0
    assert str(job.jd_id) == new_jd


def test_patch_criteria_mismatch_changes_nothing(bare, session, matching):
    job = _job(session)
    r = bare.patch(
        f"/v1/jobs/{job.id}", json={"criteria": {**CRITERIA, "min_cgpa": 9.0}}, headers=OFFICER
    )
    assert r.status_code == 422
    session.refresh(job)
    assert job.criteria["min_cgpa"] == 7.0
    matching.jd = None
    r = bare.patch(f"/v1/jobs/{job.id}", json={"description": "New"}, headers=OFFICER)
    assert r.status_code == 503
    session.refresh(job)
    assert job.description == ""


def test_close_job_is_soft(bare, session, fake_upstream):
    job = _job(session)
    assert bare.post(f"/v1/jobs/{job.id}/close", headers=OFFICER).status_code == 200
    session.refresh(job)
    assert job.status == JobStatus.closed
    assert session.get(Job, job.id) is not None


def test_close_round_sets_timestamp_and_keeps_statuses(bare, session):
    job = _job(session)
    row = _application(session, job)
    assert bare.post(f"/v1/jobs/{job.id}/close-round", headers=OFFICER).status_code == 200
    session.refresh(job)
    session.refresh(row)
    assert job.round_closed_at is not None and job.round_closed_at.tzinfo is not None
    assert job.status == JobStatus.open
    assert row.status == ApplicationStatus.applied


def test_status_transition_rules(bare, session):
    job = _job(session)
    row = _application(session, job)
    url = f"/v1/applications/{row.id}/status"
    assert bare.patch(url, json={"status": "offer"}, headers=OFFICER).status_code == 409
    for nxt in ("shortlisted", "interview", "offer"):
        assert bare.patch(url, json={"status": nxt}, headers=OFFICER).status_code == 200
    assert bare.patch(url, json={"status": "rejected"}, headers=OFFICER).status_code == 409
    assert bare.patch(url, json={"status": "withdrawn"}, headers=OFFICER).status_code == 409


def test_status_change_adds_nothing_to_any_feed(bare, session):
    job = _job(session)
    row = _application(session, job)
    url = f"/v1/applications/{row.id}/status"
    assert bare.patch(url, json={"status": "shortlisted"}, headers=OFFICER).status_code == 200
    assert session.exec(select(JobUpdate)).all() == []
    session.refresh(row)
    assert row.status == ApplicationStatus.shortlisted  # and the change itself is committed


def test_status_change_never_reaches_another_students_feed(bare, session):
    from backend_M22_Jobs.models import SavedJob

    job = _job(session)
    rows = [_application(session, job) for _ in range(6)]
    bystander = uuid.uuid4()
    session.add(SavedJob(job_id=job.id, candidate_id=bystander))
    session.commit()
    for row in rows[:5]:
        url = f"/v1/applications/{row.id}/status"
        assert bare.patch(url, json={"status": "shortlisted"}, headers=OFFICER).status_code == 200
    url = f"/v1/applications/{rows[5].id}/status"
    assert bare.patch(url, json={"status": "rejected"}, headers=OFFICER).status_code == 200
    feed = bare.get(
        "/v1/job-updates",
        params={"candidate_id": str(bystander)},
        headers=identity_headers(bystander),
    )
    assert feed.status_code == 200
    assert [i for i in feed.json() if i["kind"] == "update"] == []
    assert "shortlisted" not in feed.text and "rejected" not in feed.text


def test_first_shortlisting_stamps_shortlisted_at_and_it_is_never_cleared(bare, session):
    job = _job(session)
    row = _application(session, job)
    assert row.shortlisted_at is None
    url = f"/v1/applications/{row.id}/status"
    bare.patch(url, json={"status": "shortlisted"}, headers=OFFICER)
    session.refresh(row)
    stamped = row.shortlisted_at
    assert stamped is not None and stamped.tzinfo is not None
    bare.patch(url, json={"status": "rejected"}, headers=OFFICER)
    session.refresh(row)
    assert row.status == ApplicationStatus.rejected and row.shortlisted_at == stamped


def test_rejecting_straight_from_applied_leaves_shortlisted_at_empty(bare, session):
    job = _job(session)
    row = _application(session, job)
    bare.patch(f"/v1/applications/{row.id}/status", json={"status": "rejected"}, headers=OFFICER)
    session.refresh(row)
    assert row.shortlisted_at is None


def test_post_job_update(bare, session):
    job = _job(session)
    url = f"/v1/jobs/{job.id}/updates"
    assert bare.post(url, json={"text": "Test on Friday"}, headers=OFFICER).status_code == 201
    assert session.exec(select(JobUpdate)).one().text == "Test on Friday"
    assert bare.post(url, json={"text": ""}, headers=OFFICER).status_code == 422
    assert bare.post(url, json={"text": "x" * 501}, headers=OFFICER).status_code == 422


def test_applicants_hide_fit_analysis(bare, session):
    from backend_M22_Jobs.models import FitAnalysis

    job = _job(session)
    verdicts = [{"rule": "min_cgpa", "verdict": "pass"}]
    row = _application(session, job, verdicts=verdicts)
    session.add(FitAnalysis(application_id=row.id, payload={"secret": "analysis"}))
    row.evidence_snapshot = {"evidence": "private"}
    session.add(row)
    session.commit()
    r = bare.get(f"/v1/jobs/{job.id}/applicants", headers=OFFICER)
    assert r.status_code == 200
    (item,) = r.json()
    assert set(item) == {
        "application_id",
        "candidate_id",
        "resume_id",
        "status",
        "applied_at",
        "verdicts",
    }
    assert item["verdicts"] == verdicts
    assert "analysis" not in r.text and "private" not in r.text


def test_applicants_makes_no_upstream_calls(bare, session, fake_upstream):
    job = _job(session)
    _application(session, job)
    assert bare.get(f"/v1/jobs/{job.id}/applicants", headers=OFFICER).status_code == 200
    assert fake_upstream.calls == []


def test_unknown_job_or_application_is_404(bare, fake_upstream):
    ghost = uuid.uuid4()
    assert bare.post(f"/v1/jobs/{ghost}/close", headers=OFFICER).status_code == 404
    r = bare.patch(f"/v1/applications/{ghost}/status", json={"status": "rejected"}, headers=OFFICER)
    assert r.status_code == 404


def test_officer_routes_refuse_students(bare):
    from backend_M22_Jobs.app import app

    gated = assert_staff_only(bare, app, expect_at_least=7)
    assert ("POST", "/v1/jobs") in gated
    assert ("GET", "/v1/jobs/{job_id}/applicants") in gated
    r = bare.get(f"/v1/jobs/{uuid.uuid4()}/applicants", headers=identity_headers(STUDENT))
    assert r.status_code == 403


def test_m02_answer_without_id_is_503_and_stores_nothing(bare, session, fake_upstream):
    fake_upstream.jd = {"eligibility": {}}
    r = bare.post("/v1/jobs", json=_body(), headers=OFFICER)
    assert r.status_code == 503
    assert r.json() == {"detail": "Job parsing unavailable"}
    assert session.exec(select(Job)).all() == []


def test_failed_patch_keeps_old_jd_id(bare, session, fake_upstream):
    job = _job(session)
    old = uuid.UUID(JD_ID)
    job.jd_id = old
    session.add(job)
    session.commit()
    fake_upstream.jd = {"eligibility": {}}  # no id
    r = bare.patch(f"/v1/jobs/{job.id}", json={"description": "New"}, headers=OFFICER)
    assert r.status_code == 503
    session.refresh(job)
    assert job.jd_id == old and job.description != "New"


def test_min_ctc_above_max_is_422(bare, matching):
    r = bare.post("/v1/jobs", json=_body(ctc_min_lpa=20.0, ctc_max_lpa=10.0), headers=OFFICER)
    assert r.status_code == 422


def test_unknown_job_field_is_422(bare, matching):
    r = bare.post("/v1/jobs", json=_body(posted_by=str(uuid.uuid4())), headers=OFFICER)
    assert r.status_code == 422


def test_close_round_twice_keeps_first_timestamp(bare, session):
    job = _job(session)
    assert bare.post(f"/v1/jobs/{job.id}/close-round", headers=OFFICER).status_code == 200
    session.refresh(job)
    first = job.round_closed_at
    assert bare.post(f"/v1/jobs/{job.id}/close-round", headers=OFFICER).status_code == 200
    session.refresh(job)
    assert job.round_closed_at == first


def test_close_round_survives_freeze_failure(bare, session, monkeypatch):
    from backend_M22_Jobs import cohort_store

    def boom(*_args, **_kwargs):
        raise RuntimeError("disk on fire")

    monkeypatch.setattr(cohort_store, "freeze_cohort", boom)
    job = _job(session)
    response = bare.post(f"/v1/jobs/{job.id}/close-round", headers=OFFICER)
    assert response.status_code == 200
    assert response.json()["round_closed_at"] is not None
    session.refresh(job)
    assert job.round_closed_at is not None


# ── officer job list and read ────────────────────────────────────────────────

CARD_KEYS = {
    "id",
    "company_name",
    "title",
    "job_type",
    "location",
    "work_mode",
    "deadline",
    "status",
    "round_closed_at",
    "applicant_count",
    "created_at",
}


def test_officer_jobs_lists_newest_first(bare, session):
    now = datetime.now(UTC)
    old = _job(session, created_at=now - timedelta(days=2))
    new = _job(session, created_at=now)
    mid = _job(session, created_at=now - timedelta(days=1))
    r = bare.get("/v1/officer/jobs", headers=OFFICER)
    assert r.status_code == 200
    assert [row["id"] for row in r.json()] == [str(new.id), str(mid.id), str(old.id)]


def test_applicant_count_excludes_withdrawn(bare, session):
    job = _job(session)
    other = _job(session)
    _application(session, job)
    _application(session, job, status=ApplicationStatus.shortlisted)
    _application(session, job, status=ApplicationStatus.withdrawn)
    _application(session, other, status=ApplicationStatus.withdrawn)
    rows = {r["id"]: r for r in bare.get("/v1/officer/jobs", headers=OFFICER).json()}
    assert rows[str(job.id)]["applicant_count"] == 2
    assert rows[str(other.id)]["applicant_count"] == 0
    one = bare.get(f"/v1/officer/jobs/{job.id}", headers=OFFICER).json()
    assert one["applicant_count"] == 2


def test_officer_job_detail_and_404(bare, session):
    job = _job(session)
    r = bare.get(f"/v1/officer/jobs/{job.id}", headers=OFFICER)
    assert r.status_code == 200
    body = r.json()
    assert body["id"] == str(job.id) and body["title"] == "SDE"
    assert body["deadline"].endswith(("Z", "+00:00"))
    assert body["created_at"].endswith(("Z", "+00:00"))
    assert bare.get(f"/v1/officer/jobs/{uuid.uuid4()}", headers=OFFICER).status_code == 404


def test_officer_jobs_carry_round_closed_at_and_status(bare, session):
    job = _job(session)
    card = bare.get(f"/v1/officer/jobs/{job.id}", headers=OFFICER).json()
    assert card["round_closed_at"] is None and card["status"] == "open"
    bare.post(f"/v1/jobs/{job.id}/close-round", headers=OFFICER)
    card = bare.get(f"/v1/officer/jobs/{job.id}", headers=OFFICER).json()
    assert card["round_closed_at"] is not None and card["status"] == "open"
    assert card["round_closed_at"].endswith(("Z", "+00:00"))
    bare.post(f"/v1/jobs/{job.id}/close", headers=OFFICER)
    listed = bare.get("/v1/officer/jobs", headers=OFFICER).json()[0]
    assert listed["status"] == "closed" and listed["round_closed_at"] is not None


def test_officer_jobs_payload_has_exact_keys(bare, session):
    job = _job(session)
    _application(session, job)
    assert set(bare.get(f"/v1/officer/jobs/{job.id}", headers=OFFICER).json()) == CARD_KEYS
    rows = bare.get("/v1/officer/jobs", headers=OFFICER).json()
    assert all(set(row) == CARD_KEYS for row in rows)


def test_student_is_refused_on_officer_jobs(bare, session):
    job = _job(session)
    headers = identity_headers(STUDENT)
    assert bare.get("/v1/officer/jobs", headers=headers).status_code == 403
    assert bare.get(f"/v1/officer/jobs/{job.id}", headers=headers).status_code == 403


def test_past_deadline_is_422_on_post(bare, matching):
    past = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    r = bare.post("/v1/jobs", json=_body(deadline=past), headers=OFFICER)
    assert r.status_code == 422


def test_patch_rejects_unknown_fields_and_inverted_ctc(bare, session, fake_upstream):
    job = _job(session)
    url = f"/v1/jobs/{job.id}"
    assert bare.patch(url, json={"jd_id": str(uuid.uuid4())}, headers=OFFICER).status_code == 422
    assert bare.patch(url, json={"status": "closed"}, headers=OFFICER).status_code == 422
    bad = {"ctc_min_lpa": 20.0, "ctc_max_lpa": 10.0}
    assert bare.patch(url, json=bad, headers=OFFICER).status_code == 422
    ok = {"ctc_min_lpa": 5.0, "ctc_max_lpa": 10.0}
    assert bare.patch(url, json=ok, headers=OFFICER).status_code == 200


def _ctc_job(session):
    return _job(session, ctc_min_lpa=5.0, ctc_max_lpa=10.0)


def test_patch_only_min_above_stored_max_422_and_unchanged(bare, session, fake_upstream):
    job = _ctc_job(session)
    r = bare.patch(f"/v1/jobs/{job.id}", json={"ctc_min_lpa": 20.0}, headers=OFFICER)
    assert r.status_code == 422 and isinstance(r.json()["detail"], str)
    session.expire_all()
    stored = session.get(Job, job.id)
    assert (stored.ctc_min_lpa, stored.ctc_max_lpa) == (5.0, 10.0)


def test_patch_only_max_below_stored_min_422_and_unchanged(bare, session, fake_upstream):
    job = _ctc_job(session)
    r = bare.patch(f"/v1/jobs/{job.id}", json={"ctc_max_lpa": 2.0}, headers=OFFICER)
    assert r.status_code == 422
    session.expire_all()
    stored = session.get(Job, job.id)
    assert (stored.ctc_min_lpa, stored.ctc_max_lpa) == (5.0, 10.0)


def test_patch_raising_both_and_single_valid_field_work(bare, session, fake_upstream):
    job = _ctc_job(session)
    url = f"/v1/jobs/{job.id}"
    assert (
        bare.patch(
            url, json={"ctc_min_lpa": 20.0, "ctc_max_lpa": 30.0}, headers=OFFICER
        ).status_code
        == 200
    )
    assert bare.patch(url, json={"ctc_min_lpa": 25.0}, headers=OFFICER).status_code == 200
    session.expire_all()
    stored = session.get(Job, job.id)
    assert (stored.ctc_min_lpa, stored.ctc_max_lpa) == (25.0, 30.0)
