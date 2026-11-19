"""M21 - Jobs · API surface: officer and student routes."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from ai_core.db import get_session
from ai_core.guard import candidate_guard, require_role
from ai_core.identity import Principal, Role
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from sqlmodel import Session, col, func, select

from . import fit, notify, upstream
from .criteria import check_parse, criteria_to_text
from .models import (
    Application,
    ApplicationStatus,
    Job,
    JobStatus,
    JobType,
    JobUpdate,
    SavedJob,
    WorkMode,
)

#: Query parameters that name a student, so the guard checks them.
STUDENT_QUERY = ("candidate_id", "for_candidate")

guard = candidate_guard(query=STUDENT_QUERY)
router = APIRouter(prefix="/v1", tags=["M21 Jobs"], dependencies=[Depends(guard)])

placement_staff = require_role(Role.placement_officer, Role.admin)

#: M02's branch codes.
BRANCHES = frozenset(
    "CSE IT ISE ECE EEE EIE MECH CIVIL AIDS AIML CSBS CHEMICAL BIOTECH".split()
)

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

    _deadline_aware = field_validator("deadline")(_aware)

    @model_validator(mode="after")
    def _ctc_range(self):
        low, high = self.ctc_min_lpa, self.ctc_max_lpa
        if low is not None and high is not None and low > high:
            raise ValueError("ctc_min_lpa cannot exceed ctc_max_lpa")
        return self


class JobPatch(BaseModel):
    """Editable fields; only those sent are changed."""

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


def _job_or_404(session: Session, job_id: uuid.UUID) -> Job:
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    return job


def _job_out(job: Job) -> dict:
    return job.model_dump(mode="json")


Officer = Annotated[Principal, Depends(placement_staff)]
SessionDep = Annotated[Session, Depends(get_session)]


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
    job = _job_or_404(session, job_id)
    changes = body.model_dump(exclude_unset=True, exclude={"criteria"})
    for required in ("company_name", "title", "job_type", "location", "work_mode", "deadline"):
        if required in changes and changes[required] is None:
            raise HTTPException(422, f"{required} cannot be cleared")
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
    job = _job_or_404(session, job_id)
    job.status = JobStatus.closed
    session.add(job)
    session.commit()
    session.refresh(job)
    return _job_out(job)


@router.post("/jobs/{job_id}/close-round")
def close_round(job_id: uuid.UUID, officer: Officer, session: SessionDep):
    job = _job_or_404(session, job_id)
    job.round_closed_at = datetime.now(UTC)
    session.add(job)
    session.commit()
    session.refresh(job)
    return _job_out(job)


@router.get("/jobs/{job_id}/applicants")
def applicants(job_id: uuid.UUID, officer: Officer, session: SessionDep):
    """Read from M21's own table only: an officer never reads a student's match via M02."""
    _job_or_404(session, job_id)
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
            "verdicts": row.verdicts or [],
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
            f"An application that is {application.status.value} cannot become "
            f"{body.status.value}.",
        )
    application.status = body.status
    session.add(application)
    job = session.get(Job, application.job_id)
    title = job.title if job else "a job"
    # No student name: the feed is visible to everyone following the job.
    notify.post_update(
        session, application.job_id, f"An application for {title} is now {body.status.value}."
    )
    return {"application_id": str(application.id), "status": application.status.value}


@router.post("/jobs/{job_id}/updates", status_code=201)
def post_job_update(job_id: uuid.UUID, body: UpdateIn, officer: Officer, session: SessionDep):
    _job_or_404(session, job_id)
    update: JobUpdate = notify.post_update(session, job_id, body.text)
    return update.model_dump(mode="json")


# --- Student half: browse, eligibility, save -------------------------------------------------


class Verdict(BaseModel):
    model_config = ConfigDict(extra="allow")

    criterion: str
    state: str


class JobCard(BaseModel):
    id: uuid.UUID
    company_id: uuid.UUID | None
    company_name: str
    title: str
    job_type: JobType
    location: str
    work_mode: WorkMode
    ctc_min_lpa: float | None
    ctc_max_lpa: float | None
    stipend_monthly: int | None
    batch: int | None
    deadline: datetime
    status: JobStatus
    created_at: datetime
    eligibility: Literal["eligible", "not_eligible", "unassessed"]
    verdicts: list[Verdict]
    saved: bool
    #: {score, matched, missing}; filled by the recommended tab (Task 7).
    fit: dict | None = None


class JobDetail(JobCard):
    description: str


class JobPage(BaseModel):
    items: list[JobCard]
    total: int
    page: int


def _card(
    job: Job, eligibility: str, verdicts: list[dict], saved: bool, model: type[JobCard] = JobCard
):
    fields = {
        name: getattr(job, name)
        for name in model.model_fields
        if name not in ("eligibility", "verdicts", "saved", "fit")
    }
    return model(**fields, eligibility=eligibility, verdicts=verdicts, saved=saved)


def _saved_ids(session: Session, candidate_id: uuid.UUID) -> set[uuid.UUID]:
    rows = session.exec(select(SavedJob.job_id).where(SavedJob.candidate_id == candidate_id))
    return set(rows.all())


@router.get("/jobs", response_model=JobPage)
def list_jobs(
    session: SessionDep,
    for_candidate: uuid.UUID,
    tab: Literal["all", "saved"] = "all",
    q: str | None = None,
    location: str | None = None,
    job_type: JobType | None = None,
    ctc_min: float | None = None,
    eligible_only: bool = False,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 4,
):
    saved = _saved_ids(session, for_candidate)
    query = select(Job)
    if tab == "saved":
        query = query.where(col(Job.id).in_(saved))
    else:
        query = query.where(Job.status == JobStatus.open)
    if q:
        like = f"%{q.lower()}%"
        query = query.where(
            func.lower(Job.title).like(like)
            | func.lower(Job.company_name).like(like)
            | func.lower(Job.description).like(like)
        )
    if location:
        query = query.where(func.lower(Job.location).like(f"%{location.lower()}%"))
    if job_type:
        query = query.where(Job.job_type == job_type)
    if ctc_min is not None:
        query = query.where(col(Job.ctc_max_lpa) >= ctc_min)
    jobs = list(session.exec(query.order_by(col(Job.created_at).desc())).all())

    def assess(job: Job) -> tuple[Job, str, list[dict]]:
        return (job, *fit.eligibility_of(fit.load_match(session, job, for_candidate)))

    start = (page - 1) * page_size
    if eligible_only:
        # The filter has to run before paging, so every matching job is assessed.
        assessed = [row for row in map(assess, jobs) if row[1] != fit.NOT_ELIGIBLE]
        total, window = len(assessed), assessed[start : start + page_size]
    else:
        total = len(jobs)
        window = [assess(job) for job in jobs[start : start + page_size]]
    items = [_card(job, state, verdicts, job.id in saved) for job, state, verdicts in window]
    return JobPage(items=items, total=total, page=page)


@router.get("/jobs/{job_id}", response_model=JobDetail)
def get_job(job_id: uuid.UUID, for_candidate: uuid.UUID, session: SessionDep):
    job = _job_or_404(session, job_id)
    state, verdicts = fit.eligibility_of(fit.load_match(session, job, for_candidate))
    saved = job.id in _saved_ids(session, for_candidate)
    return _card(job, state, verdicts, saved, JobDetail)


@router.put("/jobs/{job_id}/save", status_code=204)
def save_job(job_id: uuid.UUID, candidate_id: uuid.UUID, session: SessionDep):
    _job_or_404(session, job_id)
    if session.get(SavedJob, (job_id, candidate_id)) is None:
        session.add(SavedJob(job_id=job_id, candidate_id=candidate_id))
        session.commit()
    return Response(status_code=204)


@router.delete("/jobs/{job_id}/save", status_code=204)
def unsave_job(job_id: uuid.UUID, candidate_id: uuid.UUID, session: SessionDep):
    row = session.get(SavedJob, (job_id, candidate_id))
    if row is not None:
        session.delete(row)
        session.commit()
    return Response(status_code=204)
