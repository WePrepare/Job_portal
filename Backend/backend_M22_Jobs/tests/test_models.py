"""Data model behaviour: uniqueness, JSON round-trips, aware datetimes, enums."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from backend_M22_Jobs.models import (
    Application,
    FitAnalysis,
    FitCache,
    Job,
    JobType,
    SavedJob,
    WorkMode,
)


def _job(**over) -> Job:
    data = dict(
        company_name="Acme",
        title="SDE",
        job_type=JobType.full_time,
        location="Pune",
        work_mode=WorkMode.hybrid,
        description="Build things",
        deadline=datetime.now(UTC) + timedelta(days=7),
        posted_by=uuid.uuid4(),
    )
    data.update(over)
    return Job(**data)


def _application(job_id, candidate_id, **over) -> Application:
    data = dict(
        job_id=job_id,
        candidate_id=candidate_id,
        resume_id=uuid.uuid4(),
        consent_text_version="v1",
        consent_at=datetime.now(UTC),
    )
    data.update(over)
    return Application(**data)


def test_application_unique_per_job_and_candidate(session: Session):
    job = _job()
    session.add(job)
    session.commit()
    candidate = uuid.uuid4()
    session.add(_application(job.id, candidate))
    session.commit()
    session.add(_application(job.id, candidate))
    with pytest.raises(IntegrityError):
        session.commit()


def test_saved_job_unique_per_job_and_candidate(session: Session):
    job_id, candidate = uuid.uuid4(), uuid.uuid4()
    session.add(SavedJob(job_id=job_id, candidate_id=candidate))
    session.commit()
    session.add(SavedJob(job_id=job_id, candidate_id=candidate))
    with pytest.raises(IntegrityError):
        session.commit()


def test_job_roundtrips_criteria_json(session: Session):
    criteria = {"min_cgpa": 7.5, "max_backlogs": 0, "batch": 2026, "branches": ["CSE", "IT"]}
    job = _job(criteria=criteria)
    session.add(job)
    session.commit()
    session.expire_all()
    assert session.get(Job, job.id).criteria == criteria


def test_datetimes_come_back_timezone_aware(session: Session):
    job = _job()
    session.add(job)
    session.commit()
    app_row = _application(job.id, uuid.uuid4())
    session.add(app_row)
    session.commit()
    session.expire_all()
    loaded_job = session.get(Job, job.id)
    loaded_app = session.get(Application, app_row.id)
    assert loaded_job.deadline.tzinfo is not None
    assert loaded_job.deadline.utcoffset() == timedelta(0)
    assert loaded_job.created_at.tzinfo is not None
    assert loaded_app.applied_at.tzinfo is not None
    assert loaded_app.consent_at.tzinfo is not None


def test_naive_datetime_is_treated_as_utc(session: Session):
    job = _job(deadline=datetime(2030, 1, 1, 12, 0))
    session.add(job)
    session.commit()
    session.expire_all()
    assert session.get(Job, job.id).deadline == datetime(2030, 1, 1, 12, 0, tzinfo=UTC)


def test_fit_cache_and_analysis_roundtrip(session: Session):
    job_id, cand, app_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    session.add(FitCache(job_id=job_id, candidate_id=cand, payload={"score": 71}))
    session.add(FitAnalysis(application_id=app_id, payload={"gaps": ["sql"]}))
    session.commit()
    session.expire_all()
    cache = session.get(FitCache, (job_id, cand))
    assert cache.payload == {"score": 71}
    assert cache.resume_id is None
    assert cache.computed_at.tzinfo is not None
    analysis = session.get(FitAnalysis, app_id)
    assert analysis.payload == {"gaps": ["sql"]}
    assert analysis.generated_at.tzinfo is not None


@pytest.mark.parametrize(
    "field,value",
    [
        ("job_type", "contract"),
        ("work_mode", "underwater"),
        ("status", "paused"),
    ],
)
def test_job_rejects_invalid_enum_values(field, value):
    data = _job().model_dump()
    data[field] = value
    with pytest.raises(ValidationError):
        Job.model_validate(data)


def test_application_rejects_invalid_status():
    data = _application(uuid.uuid4(), uuid.uuid4()).model_dump()
    data["status"] = "hired"
    with pytest.raises(ValidationError):
        Application.model_validate(data)


def test_ensure_schema_adds_application_json_columns_to_an_old_db():
    from sqlalchemy import inspect, text
    from sqlalchemy.pool import StaticPool
    from sqlmodel import create_engine

    from backend_M22_Jobs.schema import ensure_schema

    engine = create_engine("sqlite://", poolclass=StaticPool)
    with engine.begin() as c:
        c.execute(text("CREATE TABLE m22_application (id CHAR(32) PRIMARY KEY)"))
    changes = ensure_schema(engine)
    cols = {c["name"] for c in inspect(engine).get_columns("m22_application")}
    assert {"verdicts", "evidence_snapshot"} <= cols
    assert "m22_application.verdicts" in changes


def test_ensure_schema_adds_shortlisted_at_as_a_nullable_column():
    from sqlalchemy import inspect, text
    from sqlalchemy.pool import StaticPool
    from sqlmodel import create_engine

    from backend_M22_Jobs.schema import ensure_schema

    engine = create_engine("sqlite://", poolclass=StaticPool)
    with engine.begin() as c:
        c.execute(text("CREATE TABLE m22_application (id CHAR(32) PRIMARY KEY)"))
        c.execute(text("INSERT INTO m22_application (id) VALUES ('a')"))
    changes = ensure_schema(engine)
    cols = {c["name"]: c for c in inspect(engine).get_columns("m22_application")}
    assert "m22_application.shortlisted_at" in changes
    assert cols["shortlisted_at"]["nullable"]
    with engine.connect() as c:
        assert c.execute(text("SELECT shortlisted_at FROM m22_application")).scalar() is None
