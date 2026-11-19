"""M21 - Jobs · data models.

Spec: docs/superpowers/specs/2026-11-19-job-portal-design.md ("Data (M21 owns)").
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import JSON, Column, DateTime, UniqueConstraint
from sqlalchemy.types import TypeDecorator
from sqlmodel import Field, SQLModel


def _utcnow() -> datetime:
    return datetime.now(UTC)


class UTCDateTime(TypeDecorator):
    """A DateTime that is aware UTC on the way out.

    SQLite drops tzinfo and hands back naive datetimes; this re-attaches UTC on
    read (and treats a naive value written as UTC) so callers never compare a
    naive datetime with an aware one.
    """

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _dt(**kwargs):
    return Field(sa_type=UTCDateTime, **kwargs)


class JobType(StrEnum):
    full_time = "full_time"
    internship = "internship"
    internship_ppo = "internship_ppo"


class WorkMode(StrEnum):
    on_site = "on_site"
    hybrid = "hybrid"
    remote = "remote"


class JobStatus(StrEnum):
    open = "open"
    closed = "closed"


class ApplicationStatus(StrEnum):
    applied = "applied"
    shortlisted = "shortlisted"
    interview = "interview"
    offer = "offer"
    rejected = "rejected"
    withdrawn = "withdrawn"


class Job(SQLModel, table=True):
    __tablename__ = "m21_job"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    company_id: uuid.UUID | None = None
    company_name: str
    title: str
    job_type: JobType
    location: str
    work_mode: WorkMode
    ctc_min_lpa: float | None = None
    ctc_max_lpa: float | None = None
    stipend_monthly: int | None = None
    batch: int | None = None
    description: str = ""
    #: {"min_cgpa", "max_backlogs", "batch", "branches"}
    criteria: dict = Field(default_factory=dict, sa_column=Column(JSON))
    jd_id: uuid.UUID | None = None
    deadline: datetime = _dt()
    status: JobStatus = JobStatus.open
    round_closed_at: datetime | None = _dt(default=None)
    posted_by: uuid.UUID
    created_at: datetime = _dt(default_factory=_utcnow)


class Application(SQLModel, table=True):
    __tablename__ = "m21_application"
    __table_args__ = (UniqueConstraint("job_id", "candidate_id", name="uq_m21_application"),)

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    job_id: uuid.UUID = Field(foreign_key="m21_job.id", index=True)
    candidate_id: uuid.UUID = Field(index=True)
    resume_id: uuid.UUID
    status: ApplicationStatus = ApplicationStatus.applied
    cohort_consent: bool = False
    consent_text_version: str
    consent_at: datetime = _dt()
    applied_at: datetime = _dt(default_factory=_utcnow)
    #: Set the first time an officer shortlists this application; never cleared.
    shortlisted_at: datetime | None = _dt(default=None)
    #: M02 verdicts at Apply time (list of dicts). What an officer sees.
    verdicts: list | None = Field(default=None, sa_column=Column(JSON(none_as_null=True)))
    #: Consent-only evidence snapshot, written at Apply time. Never shown to officers.
    evidence_snapshot: dict | None = Field(default=None, sa_column=Column(JSON(none_as_null=True)))


class SavedJob(SQLModel, table=True):
    __tablename__ = "m21_saved_job"

    job_id: uuid.UUID = Field(primary_key=True)
    candidate_id: uuid.UUID = Field(primary_key=True)
    created_at: datetime = _dt(default_factory=_utcnow)


class JobUpdate(SQLModel, table=True):
    __tablename__ = "m21_job_update"

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    job_id: uuid.UUID | None = Field(default=None, index=True)
    text: str
    created_at: datetime = _dt(default_factory=_utcnow)


class FitCache(SQLModel, table=True):
    __tablename__ = "m21_fit_cache"

    job_id: uuid.UUID = Field(primary_key=True)
    candidate_id: uuid.UUID = Field(primary_key=True)
    #: Informational: the resume the payload was computed from.
    resume_id: uuid.UUID | None = None
    payload: dict = Field(default_factory=dict, sa_column=Column(JSON))
    computed_at: datetime = _dt(default_factory=_utcnow)


class JobCohort(SQLModel, table=True):
    """The cohort statistics for a job, computed once and then only ever read.

    `payload` is `CohortRates.model_dump()`, or None when fewer than five scored consenting
    shortlisted applicants existed at that moment (a stored None is final too).
    """

    __tablename__ = "m21_job_cohort"

    job_id: uuid.UUID = Field(primary_key=True)
    payload: dict | None = Field(default=None, sa_column=Column(JSON(none_as_null=True)))
    computed_at: datetime = _dt(default_factory=_utcnow)


class FitAnalysis(SQLModel, table=True):
    __tablename__ = "m21_fit_analysis"

    application_id: uuid.UUID = Field(primary_key=True)
    payload: dict = Field(default_factory=dict, sa_column=Column(JSON))
    generated_at: datetime = _dt(default_factory=_utcnow)
