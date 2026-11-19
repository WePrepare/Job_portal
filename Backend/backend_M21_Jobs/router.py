"""M21 - Jobs · API surface: officer and student routes."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from typing import Annotated

from ai_core.identity import Principal
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlmodel import func, select

from . import cohort_store, notify, upstream
from .criteria import check_parse, criteria_to_text
from .deps import STUDENT_QUERY, SessionDep, guard, job_or_404, placement_staff
from .models import (
    Application,
    ApplicationStatus,
    Job,
    JobStatus,
    JobType,
    JobUpdate,
    WorkMode,
)

__all__ = ["STUDENT_QUERY", "router"]  # STUDENT_QUERY re-exported for the guard test

log = logging.getLogger(__name__)

router = APIRouter(prefix="/v1", tags=["M21 Jobs"], dependencies=[Depends(guard)])

#: M02's branch codes.
BRANCHES = frozenset("CSE IT ISE ECE EEE EIE MECH CIVIL AIDS AIML CSBS CHEMICAL BIOTECH".split())

#: What an officer may do to an application, from where it stands.
TRANSITIONS: dict[ApplicationStatus, frozenset[ApplicationStatus]] = {
    ApplicationStatus.applied: frozenset(
        {ApplicationStatus.shortlisted, ApplicationStatus.rejected}
    ),
    ApplicationStatus.shortlisted: frozenset(
        {ApplicationStatus.interview, ApplicationStatus.rejected}
    ),
    ApplicationStatus.interview: frozenset({ApplicationStatus.offer, ApplicationStatus.rejected}),
}


class Criteria(BaseModel):
    model_config = ConfigDict(extra="forbid")

    min_cgpa: float | None = Field(default=None, ge=0, le=10)
    max_backlogs: int | None = Field(default=None, ge=0)
    batch: int | None = Field(default=None, ge=2000, le=2100)
    branches: list[str] | None = None

    @field_validator("branches")
    @classmethod
    def _known_branches(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        codes = [v.strip().upper() for v in value]
        unknown = sorted(set(codes) - BRANCHES)
        if unknown:
            raise ValueError(f"unknown branch code(s): {', '.join(unknown)}")
        return codes


def _aware(value):
    if value is not None and value.tzinfo is None:
        raise ValueError("deadline must include a timezone")
    return value


def _future(value):
    value = _aware(value)
    if value is not None and value <= datetime.now(UTC):
        raise ValueError("deadline must be in the future")
    return value


def _check_ctc(low: float | None, high: float | None) -> None:
    if low is not None and high is not None and low > high:
        raise ValueError("ctc_min_lpa cannot exceed ctc_max_lpa")


class JobIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    company_id: uuid.UUID | None = None
    company_name: str = Field(min_length=1)
    title: str = Field(min_length=1)
    job_type: JobType
    location: str
    work_mode: WorkMode
    ctc_min_lpa: float | None = None
    ctc_max_lpa: float | None = None
    stipend_monthly: int | None = None
    batch: int | None = None
    description: str = ""
    criteria: Criteria = Field(default_factory=Criteria)
    deadline: datetime

    _deadline_future = field_validator("deadline")(_future)

    @model_validator(mode="after")
    def _ctc_range(self):
        _check_ctc(self.ctc_min_lpa, self.ctc_max_lpa)
        return self


class JobPatch(BaseModel):
    """Editable fields; only those sent are changed."""

    model_config = ConfigDict(extra="forbid")

    company_name: str | None = Field(default=None, min_length=1)
    title: str | None = Field(default=None, min_length=1)
    job_type: JobType | None = None
    location: str | None = None
    work_mode: WorkMode | None = None
    ctc_min_lpa: float | None = None
    ctc_max_lpa: float | None = None
    stipend_monthly: int | None = None
    batch: int | None = None
    description: str | None = None
    criteria: Criteria | None = None
    deadline: datetime | None = None

    _deadline_aware = field_validator("deadline")(_aware)

    @model_validator(mode="after")
    def _ctc_range(self):
        _check_ctc(self.ctc_min_lpa, self.ctc_max_lpa)
        return self


class StatusIn(BaseModel):
    status: ApplicationStatus


class UpdateIn(BaseModel):
    text: str = Field(min_length=1, max_length=500)


def _identity(officer: Principal) -> dict[str, str]:
    return {"X-Role": str(officer.role.value), "X-Candidate-Id": officer.subject}


def _officer_id(officer: Principal) -> uuid.UUID:
    try:
        return uuid.UUID(officer.subject)
    except ValueError:
        raise HTTPException(403, "Officer identity is not a valid id") from None


def _parse(
    description: str,
    title: str,
    company: str,
    criteria: dict,
    officer: Principal,
) -> tuple[uuid.UUID | None, JSONResponse | None]:
    """Ask M02 to read the posting and check it read the criteria as typed."""
    text = f"{description}\n\n{criteria_to_text(criteria)}".strip()
    jd = upstream.create_jd(text, title, company, headers=_identity(officer))
    if jd is None:
        return None, JSONResponse({"detail": "Job parsing unavailable"}, status_code=503)
    try:
        jd_id = uuid.UUID(str(jd["id"]))
    except (KeyError, ValueError):
        return None, JSONResponse({"detail": "Job parsing unavailable"}, status_code=503)
    mismatches = check_parse(criteria, jd.get("eligibility") or {})
    if mismatches:
        body = {"detail": "M02 read the criteria differently", "mismatches": mismatches}
        return None, JSONResponse(body, status_code=422)
    return jd_id, None


def _job_out(job: Job) -> dict:
    return job.model_dump(mode="json")


Officer = Annotated[Principal, Depends(placement_staff)]


class OfficerJobCard(BaseModel):
    """What the officer's job list shows. No criteria, no M02 id, no student data."""

    id: uuid.UUID
    company_name: str
    title: str
    job_type: JobType
    location: str
    work_mode: WorkMode
    deadline: datetime
    status: JobStatus
    round_closed_at: datetime | None
    applicant_count: int
    created_at: datetime


def _card(job: Job, applicant_count: int) -> OfficerJobCard:
    return OfficerJobCard(
        id=job.id,
        company_name=job.company_name,
        title=job.title,
        job_type=job.job_type,
        location=job.location,
        work_mode=job.work_mode,
        deadline=job.deadline,
        status=job.status,
        round_closed_at=job.round_closed_at,
        applicant_count=applicant_count,
        created_at=job.created_at,
    )


@router.get("/officer/jobs", response_model=list[OfficerJobCard])
def officer_jobs(officer: Officer, session: SessionDep):
    """Every posting, newest first, with how many live applications it has."""
    counts = dict(
        session.exec(
            select(Application.job_id, func.count())
            .where(Application.status != ApplicationStatus.withdrawn)
            .group_by(Application.job_id)
        ).all()
    )
    jobs = session.exec(select(Job).order_by(Job.created_at.desc())).all()
    return [_card(job, counts.get(job.id, 0)) for job in jobs]


@router.get("/officer/jobs/{job_id}", response_model=OfficerJobCard)
def officer_job(job_id: uuid.UUID, officer: Officer, session: SessionDep):
    job = job_or_404(session, job_id)
    count = session.exec(
        select(func.count())
        .select_from(Application)
        .where(Application.job_id == job_id, Application.status != ApplicationStatus.withdrawn)
    ).one()
    return _card(job, count)


@router.post("/jobs", status_code=201)
def post_job(body: JobIn, officer: Officer, session: SessionDep):
    posted_by = _officer_id(officer)
    criteria = body.criteria.model_dump(exclude_none=True)
    jd_id, failure = _parse(body.description, body.title, body.company_name, criteria, officer)
    if failure is not None:
        return failure
    data = body.model_dump(exclude={"criteria"})
    job = Job(**data, criteria=criteria, jd_id=jd_id, status=JobStatus.open, posted_by=posted_by)
    session.add(job)
    session.commit()
    session.refresh(job)
    return _job_out(job)


@router.patch("/jobs/{job_id}")
def patch_job(job_id: uuid.UUID, body: JobPatch, officer: Officer, session: SessionDep):
    job = job_or_404(session, job_id)
    changes = body.model_dump(exclude_unset=True, exclude={"criteria"})
    for required in ("company_name", "title", "job_type", "location", "work_mode", "deadline"):
        if required in changes and changes[required] is None:
            raise HTTPException(422, f"{required} cannot be cleared")
    low = changes.get("ctc_min_lpa", job.ctc_min_lpa)
    high = changes.get("ctc_max_lpa", job.ctc_max_lpa)
    if low is not None and high is not None and low > high:
        raise HTTPException(
            422, "The lowest CTC cannot be more than the highest CTC, including the saved values."
        )
    criteria = job.criteria
    if body.criteria is not None:
        criteria = body.criteria.model_dump(exclude_none=True)

    jd_id = None
    if body.criteria is not None or "description" in changes:
        description = changes.get("description", job.description) or ""
        jd_id, failure = _parse(
            description,
            changes.get("title", job.title),
            changes.get("company_name", job.company_name),
            criteria,
            officer,
        )
        if failure is not None:
            return failure

    for name, value in changes.items():
        setattr(job, name, value)
    job.criteria = criteria  # reassigned whole, never mutated in place
    if jd_id is not None:  # never overwrite an existing jd_id with nothing
        job.jd_id = jd_id
    session.add(job)
    session.commit()
    session.refresh(job)
    return _job_out(job)


@router.post("/jobs/{job_id}/close")
def close_job(job_id: uuid.UUID, officer: Officer, session: SessionDep):
    job = job_or_404(session, job_id)
    job.status = JobStatus.closed
    session.add(job)
    session.commit()
    session.refresh(job)
    return _job_out(job)


@router.post("/jobs/{job_id}/close-round")
def close_round(job_id: uuid.UUID, officer: Officer, session: SessionDep):
    job = job_or_404(session, job_id)
    if job.round_closed_at is None:  # a repeat call keeps the first closing time
        job.round_closed_at = datetime.now(UTC)
        session.add(job)
        session.commit()
    # Freeze the anonymous cohort now, from the statuses as they stand (idempotent).
    try:
        cohort_store.freeze_cohort(session, job)
    except Exception as exc:  # the round is closed either way; analysis.py freezes lazily
        session.rollback()
        log.warning("cohort freeze failed at close-round: %s", type(exc).__name__)
    session.refresh(job)
    return _job_out(job)


@router.get("/jobs/{job_id}/applicants")
def applicants(job_id: uuid.UUID, officer: Officer, session: SessionDep):
    """Read from M21's own table only: an officer never reads a student's match via M02."""
    job_or_404(session, job_id)
    rows = session.exec(
        select(Application).where(Application.job_id == job_id).order_by(Application.applied_at)
    ).all()
    return [
        {
            "application_id": str(row.id),
            "candidate_id": str(row.candidate_id),
            "resume_id": str(row.resume_id),
            "status": row.status.value,
            "applied_at": row.applied_at.isoformat(),
            "verdicts": row.verdicts,
        }
        for row in rows
    ]


@router.patch("/applications/{application_id}/status")
def set_status(application_id: uuid.UUID, body: StatusIn, officer: Officer, session: SessionDep):
    application = session.get(Application, application_id)
    if application is None:
        raise HTTPException(404, "Application not found")
    allowed = TRANSITIONS.get(application.status, frozenset())
    if body.status not in allowed:
        raise HTTPException(
            409,
            f"An application that is {application.status.value} cannot become {body.status.value}.",
        )
    application.status = body.status
    if body.status == ApplicationStatus.shortlisted and application.shortlisted_at is None:
        application.shortlisted_at = datetime.now(UTC)  # first time only, never cleared
    session.add(application)
    # Deliberately no job update here: the feed is shown to everyone following the job, so a
    # status notice would leak the shortlist size and peers' outcomes. A student sees their
    # own status on Applications; officers announce through POST /jobs/{id}/updates.
    session.commit()
    return {"application_id": str(application.id), "status": application.status.value}


@router.post("/jobs/{job_id}/updates", status_code=201)
def post_job_update(job_id: uuid.UUID, body: UpdateIn, officer: Officer, session: SessionDep):
    job_or_404(session, job_id)
    update: JobUpdate = notify.post_update(session, job_id, body.text)
    return update.model_dump(mode="json")
