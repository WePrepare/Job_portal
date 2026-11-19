"""An officer's session subject need not be a UUID (the shell's dev sign-in uses
"placement-officer-1"); it maps deterministically to the UUID stored as posted_by."""

from __future__ import annotations

import uuid

from ai_core.guard import identity_headers
from sqlmodel import select

from backend_M22_Jobs.deps import OFFICER_NAMESPACE
from backend_M22_Jobs.models import Application, ApplicationStatus, Job, JobStatus

from .test_officer_api import JD_ID, PARSED, _application, _body, _job

JD = {"id": JD_ID, "eligibility": PARSED}


def _as(subject: str, role: str = "placement_officer") -> dict[str, str]:
    return {"X-Role": role, "X-Candidate-Id": subject}


def test_officer_with_non_uuid_subject_can_post_job(bare, session, fake_upstream):
    fake_upstream.jd = JD
    r = bare.post("/v1/jobs", json=_body(), headers=_as("placement-officer-1"))
    assert r.status_code == 201, r.text
    job = session.exec(select(Job)).one()
    assert isinstance(job.posted_by, uuid.UUID)
    assert job.posted_by == uuid.uuid5(OFFICER_NAMESPACE, "placement-officer-1")
    # M02 accepts any officer subject, so it is forwarded as the shell sent it.
    assert fake_upstream.calls[0][3]["X-Candidate-Id"] == "placement-officer-1"


def test_same_non_uuid_subject_maps_to_same_uuid(bare, session, fake_upstream):
    fake_upstream.jd = JD
    for _ in range(2):
        assert (
            bare.post("/v1/jobs", json=_body(), headers=_as("placement-officer-1")).status_code
            == 201
        )
    first, second = session.exec(select(Job)).all()
    assert first.posted_by == second.posted_by


def test_different_subjects_map_to_different_uuids(bare, session, fake_upstream):
    fake_upstream.jd = JD
    bare.post("/v1/jobs", json=_body(), headers=_as("placement-officer-1"))
    bare.post("/v1/jobs", json=_body(), headers=_as("placement-officer-2"))
    first, second = session.exec(select(Job)).all()
    assert first.posted_by != second.posted_by


def test_uuid_subject_is_kept_unchanged(bare, session, fake_upstream):
    fake_upstream.jd = JD
    own = uuid.uuid4()
    assert bare.post("/v1/jobs", json=_body(), headers=_as(str(own))).status_code == 201
    assert session.exec(select(Job)).one().posted_by == own


def test_admin_non_uuid_subject_works(bare, session, fake_upstream):
    fake_upstream.jd = JD
    r = bare.post("/v1/jobs", json=_body(), headers=_as("admin-1", "admin"))
    assert r.status_code == 201, r.text
    assert session.exec(select(Job)).one().posted_by == uuid.uuid5(OFFICER_NAMESPACE, "admin-1")


def test_officer_non_uuid_subject_can_use_applicants_status_close_round_and_manage_list(
    bare, session, fake_upstream
):
    fake_upstream.jd = JD
    who = _as("placement-officer-1")
    job = _job(session)
    row = _application(session, job)
    assert bare.get("/v1/officer/jobs", headers=who).status_code == 200
    assert bare.get(f"/v1/officer/jobs/{job.id}", headers=who).status_code == 200
    assert bare.get(f"/v1/jobs/{job.id}/applicants", headers=who).status_code == 200
    r = bare.patch(f"/v1/applications/{row.id}/status", json={"status": "shortlisted"}, headers=who)
    assert r.status_code == 200
    assert bare.patch(f"/v1/jobs/{job.id}", json={"title": "New"}, headers=who).status_code == 200
    assert (
        bare.post(f"/v1/jobs/{job.id}/updates", json={"text": "hi"}, headers=who).status_code == 201
    )
    assert bare.post(f"/v1/jobs/{job.id}/close-round", headers=who).status_code == 200
    assert bare.post(f"/v1/jobs/{job.id}/close", headers=who).status_code == 200
    session.refresh(job)
    session.refresh(row)
    assert job.status == JobStatus.closed
    assert row.status == ApplicationStatus.shortlisted
    assert Application is not None


def test_student_still_403_and_anonymous_still_401_on_officer_routes(bare, session):
    job = _job(session)
    student = identity_headers(uuid.uuid4())
    for method, url in (
        ("GET", "/v1/officer/jobs"),
        ("GET", f"/v1/jobs/{job.id}/applicants"),
        ("POST", f"/v1/jobs/{job.id}/close-round"),
    ):
        assert bare.request(method, url, headers=student).status_code == 403
        assert bare.request(method, url).status_code == 401
    # a student with a non-UUID subject is no officer either
    assert (
        bare.get("/v1/officer/jobs", headers=_as("placement-officer-1", "student")).status_code
        == 403
    )
