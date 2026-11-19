"""The student's updates feed: stored updates plus computed deadline reminders."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from ai_core.guard import identity_headers
from sqlmodel import select

from backend_M21_Jobs.models import (
    Application,
    JobStatus,
    JobUpdate,
    SavedJob,
)

from .test_student_api import ME, STUDENT, _job

OTHER = uuid.uuid4()


def _feed(bare, candidate=ME, headers=STUDENT):
    return bare.get("/v1/job-updates", params={"candidate_id": str(candidate)}, headers=headers)


def _apply(session, job, candidate=ME):
    session.add(
        Application(
            job_id=job.id,
            candidate_id=candidate,
            resume_id=uuid.uuid4(),
            consent_text_version="v",
            consent_at=datetime.now(UTC),
        )
    )
    session.commit()


def _save(session, job, candidate=ME):
    session.add(SavedJob(job_id=job.id, candidate_id=candidate))
    session.commit()


def _update(session, job, text, age_minutes=0):
    session.add(
        JobUpdate(
            job_id=job.id if job else None,
            text=text,
            created_at=datetime.now(UTC) - timedelta(minutes=age_minutes),
        )
    )
    session.commit()


def _texts(response):
    return [item["text"] for item in response.json()]


def test_feed_lists_updates_for_applied_and_saved_jobs_only(bare, session):
    applied, saved, neither = _job(session, 0), _job(session, 1), _job(session, 2)
    _apply(session, applied)
    _save(session, saved)
    _update(session, applied, "about applied")
    _update(session, saved, "about saved")
    _update(session, neither, "about neither")
    response = _feed(bare)
    assert response.status_code == 200
    assert set(_texts(response)) == {"about applied", "about saved"}
    titles = {item["text"]: item["job_title"] for item in response.json()}
    assert titles["about applied"] == applied.title
    assert {item["kind"] for item in response.json()} == {"update"}


def test_feed_includes_global_updates(bare, session):
    _update(session, None, "campus closed on Friday")
    item = _feed(bare).json()[0]
    assert item["text"] == "campus closed on Friday"
    assert item["job_id"] is None and item["job_title"] is None and item["kind"] == "update"


def test_feed_hides_other_jobs_updates(bare, session):
    mine, theirs = _job(session, 0), _job(session, 1)
    _apply(session, mine)
    _apply(session, theirs, candidate=OTHER)
    _update(session, theirs, "secret to the other job")
    assert _texts(_feed(bare)) == []
    assert "secret" not in _feed(bare).text


def test_feed_newest_first_and_capped_at_50(bare, session):
    job = _job(session)
    _save(session, job)
    for n in range(60):
        _update(session, job, f"u{n}", age_minutes=n)
    items = _feed(bare).json()
    assert len(items) == 50
    assert items[0]["text"] == "u0" and items[-1]["text"] == "u49"
    stamps = [item["created_at"] for item in items]
    assert stamps == sorted(stamps, reverse=True)
    assert datetime.fromisoformat(stamps[0]).tzinfo is not None


def test_reminder_for_saved_open_job_within_72h(bare, session):
    job = _job(session, deadline=datetime.now(UTC) + timedelta(hours=30))
    _save(session, job)
    (item,) = _feed(bare).json()
    assert item["kind"] == "reminder" and item["job_id"] == str(job.id)
    assert item["job_title"] == job.title
    assert item["text"] == f"Applications for {job.title} close in 1 day."
    assert datetime.fromisoformat(item["created_at"]).tzinfo is not None


def test_no_reminder_when_applied_or_closed_or_past_or_not_saved(bare, session):
    soon = datetime.now(UTC) + timedelta(hours=10)
    applied = _job(session, 0, deadline=soon)
    closed = _job(session, 1, deadline=soon, status=JobStatus.closed)
    past = _job(session, 2, deadline=datetime.now(UTC) - timedelta(hours=1))
    unsaved = _job(session, 3, deadline=soon)
    far = _job(session, 4, deadline=datetime.now(UTC) + timedelta(days=5))
    for job in (applied, closed, past, far):
        _save(session, job)
    _apply(session, applied)
    assert unsaved
    assert _feed(bare).json() == []


def test_reminder_text_days_vs_hours(bare, session):
    now = datetime.now(UTC)
    hours = _job(session, 0, title="H", deadline=now + timedelta(hours=5, minutes=30))
    minutes = _job(session, 1, title="M", deadline=now + timedelta(minutes=10))
    days = _job(session, 2, title="D", deadline=now + timedelta(days=2, hours=1))
    for job in (hours, minutes, days):
        _save(session, job)
    texts = set(_texts(_feed(bare)))
    assert texts == {
        "Applications for H close in 5 hours.",
        "Applications for M close in 1 hour.",
        "Applications for D close in 2 days.",
    }


def test_now_is_injectable(session):
    from backend_M21_Jobs import student

    job = _job(session, deadline=datetime(2030, 1, 3, tzinfo=UTC))
    _save(session, job)
    soon = student.feed_items(session, ME, datetime(2030, 1, 1, 12, tzinfo=UTC))
    assert [i["kind"] for i in soon] == ["reminder"]
    assert student.feed_items(session, ME, datetime(2029, 12, 1, tzinfo=UTC)) == []


def test_reminders_come_before_updates_soonest_first(bare, session):
    now = datetime.now(UTC)
    late = _job(session, 0, title="Late", deadline=now + timedelta(hours=60))
    soon = _job(session, 1, title="Soon", deadline=now + timedelta(hours=5))
    for job in (late, soon):
        _save(session, job)
    _update(session, soon, "an update")
    items = _feed(bare).json()
    assert [i["kind"] for i in items] == ["reminder", "reminder", "update"]
    assert [i["job_title"] for i in items[:2]] == ["Soon", "Late"]


def test_feed_refuses_another_student(bare):
    response = bare.get(
        "/v1/job-updates",
        params={"candidate_id": str(ME)},
        headers=identity_headers(OTHER),
    )
    assert response.status_code == 403


def test_feed_two_student_names_422(bare):
    response = bare.get(
        "/v1/job-updates",
        params={"candidate_id": str(ME), "for_candidate": str(OTHER)},
        headers=STUDENT,
    )
    assert response.status_code == 422


def test_feed_items_carry_no_student_identifiers(bare, session):
    job = _job(session, deadline=datetime.now(UTC) + timedelta(hours=10))
    _save(session, job)
    _apply(session, job, candidate=OTHER)
    _update(session, job, "Shortlisted for Role 0")
    response = _feed(bare)
    assert [i["kind"] for i in response.json()] == ["reminder", "update"]
    assert str(ME) not in response.text and str(OTHER) not in response.text
    for item in response.json():
        assert set(item) == {"kind", "job_id", "job_title", "text", "created_at"}
    assert session.exec(select(Application)).all()
