"""M21 - Jobs · student routes: browse, eligibility, detail, save."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from typing import Annotated, Literal

from ai_core.guard import require_candidate
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, StrictBool
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, col, func, select

from . import fit, upstream
from .deps import STUDENT_QUERY, SessionDep, guard, job_or_404
from .models import (
    Application,
    ApplicationStatus,
    Job,
    JobStatus,
    JobType,
    SavedJob,
    WorkMode,
)

#: The wording of the cohort-consent checkbox the student saw; bump it when the text changes.
CONSENT_TEXT_VERSION = "2026-11-19.1"

router = APIRouter(prefix="/v1", tags=["M21 Jobs"], dependencies=[Depends(guard)])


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
    eligibility_note: str | None = None
    verdicts: list[Verdict]
    saved: bool
    #: {score, matched, missing, basis}; None only for a job M02 has not parsed.
    fit: dict | None = None


class JobDetail(JobCard):
    description: str


class JobPage(BaseModel):
    items: list[JobCard]
    total: int
    page: int


def _card(job: Job, assessment: tuple, saved: bool, model: type[JobCard] = JobCard):
    eligibility, verdicts, note, fit_card = assessment
    fields = {
        name: getattr(job, name)
        for name in model.model_fields
        if name not in ("eligibility", "eligibility_note", "verdicts", "saved", "fit")
    }
    return model(
        **fields,
        eligibility=eligibility,
        eligibility_note=note,
        verdicts=verdicts,
        saved=saved,
        fit=fit_card,
    )


def student_id(request: Request) -> uuid.UUID:
    """The one student a request is about, read the way `candidate_guard` reads it.

    The guard checks the first name present in STUDENT_QUERY, so a handler that read a
    different one could be pointed at someone else. Two names must agree.
    """
    values = {
        request.query_params[name] for name in STUDENT_QUERY if request.query_params.get(name)
    }
    if len(values) > 1:
        raise HTTPException(422, "Name one student, not two.")
    if not values:
        raise HTTPException(422, "Name the student with candidate_id or for_candidate.")
    try:
        return uuid.UUID(values.pop())
    except ValueError:
        raise HTTPException(422, "The student id is not a valid id.") from None


StudentId = Annotated[uuid.UUID, Depends(student_id)]


def _assess_with(session: Session, candidate_id: uuid.UUID):
    """An assessor that stops calling M02 for the rest of the request once it fails.

    The match and the coverage have a breaker each: a coverage outage costs only the
    skills half of the fit score, never the eligibility check.
    """
    match_down = coverage_down = False

    def assess(job: Job) -> tuple[str, list[dict], str | None, dict | None]:
        nonlocal match_down, coverage_down
        match = coverage = None
        if job.jd_id is not None:
            if not match_down:
                match = fit.load_match(session, job, candidate_id)
                match_down = match is None
            if not coverage_down:
                coverage = fit.load_coverage(session, job, candidate_id)
                coverage_down = coverage is None
        state, verdicts = fit.eligibility_of(match)
        fit_card = None
        if job.jd_id is not None:
            fit_card = fit.compute_fit(match, coverage).model_dump()
        return state, verdicts, fit.eligibility_note(match), fit_card

    return assess


def _rank(fit_card: dict | None) -> tuple[bool, int]:
    """Sort key: best score first, jobs with no score last."""
    score = (fit_card or {}).get("score")
    return score is None, -(score or 0)


def _saved_ids(session: Session, candidate_id: uuid.UUID) -> set[uuid.UUID]:
    rows = session.exec(select(SavedJob.job_id).where(SavedJob.candidate_id == candidate_id))
    return set(rows.all())


@router.get("/jobs", response_model=JobPage)
def list_jobs(
    session: SessionDep,
    candidate_id: StudentId,
    tab: Literal["all", "saved", "recommended"] = "all",
    q: str | None = None,
    location: str | None = None,
    job_type: JobType | None = None,
    ctc_min: float | None = None,
    eligible_only: bool = False,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=50)] = 4,
):
    saved = _saved_ids(session, candidate_id)
    query = select(Job)
    if tab == "saved":
        query = query.where(col(Job.id).in_(saved))
    else:
        query = query.where(Job.status == JobStatus.open)
    if q:
        needle = q.lower()
        query = query.where(
            func.lower(Job.title).contains(needle, autoescape=True)
            | func.lower(Job.company_name).contains(needle, autoescape=True)
            | func.lower(Job.description).contains(needle, autoescape=True)
        )
    if location:
        query = query.where(func.lower(Job.location).contains(location.lower(), autoescape=True))
    if job_type:
        query = query.where(Job.job_type == job_type)
    if ctc_min is not None:
        query = query.where(col(Job.ctc_max_lpa) >= ctc_min)
    jobs = list(session.exec(query.order_by(col(Job.created_at).desc())).all())

    assess = _assess_with(session, candidate_id)
    start = (page - 1) * page_size
    if eligible_only or tab == "recommended":
        # Filtering and ranking have to run before paging, so every matching job is assessed.
        assessed = [(job, assess(job)) for job in jobs]
        assessed = [row for row in assessed if row[1][0] != fit.NOT_ELIGIBLE]
        if tab == "recommended":
            # Stable sort: ties keep the newest-first order of the query.
            assessed.sort(key=lambda row: _rank(row[1][3]))
        total, window = len(assessed), assessed[start : start + page_size]
    else:
        total = len(jobs)
        window = [(job, assess(job)) for job in jobs[start : start + page_size]]
    items = [_card(job, assessment, job.id in saved) for job, assessment in window]
    return JobPage(items=items, total=total, page=page)


@router.get("/jobs/{job_id}", response_model=JobDetail)
def get_job(job_id: uuid.UUID, candidate_id: StudentId, session: SessionDep):
    job = job_or_404(session, job_id)
    assessment = _assess_with(session, candidate_id)(job)
    saved = job.id in _saved_ids(session, candidate_id)
    return _card(job, assessment, saved, JobDetail)


@router.put("/jobs/{job_id}/save", status_code=204)
def save_job(job_id: uuid.UUID, candidate_id: StudentId, session: SessionDep):
    job_or_404(session, job_id)
    if session.get(SavedJob, (job_id, candidate_id)) is None:
        session.add(SavedJob(job_id=job_id, candidate_id=candidate_id))
        session.commit()
    return Response(status_code=204)


@router.delete("/jobs/{job_id}/save", status_code=204)
def unsave_job(job_id: uuid.UUID, candidate_id: StudentId, session: SessionDep):
    row = session.get(SavedJob, (job_id, candidate_id))
    if row is not None:
        session.delete(row)
        session.commit()
    return Response(status_code=204)


class ApplyIn(BaseModel):
    candidate_id: uuid.UUID
    resume_id: uuid.UUID
    #: A real boolean, never a string; unticked unless the student says so.
    cohort_consent: StrictBool = False


class ApplyOut(BaseModel):
    application_id: uuid.UUID


class ApplicationJob(BaseModel):
    id: uuid.UUID
    title: str
    company_name: str
    deadline: datetime
    status: JobStatus


class ApplicationStatusOut(BaseModel):
    application_id: uuid.UUID
    status: ApplicationStatus


class ApplicationCard(BaseModel):
    application_id: uuid.UUID
    job: ApplicationJob
    status: ApplicationStatus
    applied_at: datetime
    cohort_consent: bool


def _unmet(verdicts: list[dict]) -> str:
    reasons = [
        str(v.get("detail") or v["criterion"]) for v in verdicts if v.get("state") == "fails"
    ]
    return "You don't meet: " + "; ".join(reasons)


def _evidence_snapshot(match: dict | None, now: datetime) -> dict | None:
    """The evidence M02 found, and nothing else about the resume; None without a match."""
    if match is None or not fit.well_formed(match):
        return None

    def names(key: str) -> list[str]:
        items = match.get(key)
        return [i for i in items if isinstance(i, str)] if isinstance(items, list) else []

    score = match.get("must_have_evidence")
    if match.get("resume_status") != "ok":
        score = None  # a placeholder figure with no resume behind it must never count
    if isinstance(score, bool) or not isinstance(score, int | float):
        score = None
    return {
        "evidenced": names("evidenced"),
        "unevidenced": names("unevidenced"),
        "must_have_evidence": score,
        "snapshot_at": now.isoformat(),
    }


@router.post("/jobs/{job_id}/apply", response_model=ApplyOut, status_code=201)
def apply(
    job_id: uuid.UUID,
    body: ApplyIn,
    request: Request,
    session: SessionDep,
    principal=Depends(guard),
):
    require_candidate(principal, body.candidate_id)
    named = {request.query_params[name] for name in STUDENT_QUERY if request.query_params.get(name)}
    if any(value != str(body.candidate_id) for value in named):
        raise HTTPException(422, "The student in the request body and in the URL must be the same.")
    job = job_or_404(session, job_id)
    now = datetime.now(UTC)
    if job.status != JobStatus.open:
        raise HTTPException(409, "This job is closed to applications.")
    if now >= job.deadline:
        raise HTTPException(409, "The deadline for this job has passed.")
    taken = session.exec(
        select(Application.id).where(
            Application.job_id == job.id, Application.candidate_id == body.candidate_id
        )
    ).first()
    if taken is not None:
        raise HTTPException(409, "You have already applied to this job.")
    owns = upstream.resume_belongs_to(body.resume_id, body.candidate_id)
    if owns is None:
        raise HTTPException(503, "Resume service unavailable; try again shortly.")
    if not owns:
        raise HTTPException(403, "That resume isn't yours.")

    # A fresh M02 answer decides, never the 15-minute browse cache.
    match = upstream.get_match(job.jd_id, body.candidate_id) if job.jd_id is not None else None
    if job.jd_id is not None and (match is None or not fit.well_formed(match)):
        # Never store an unverified application: no verdicts would read as "met everything".
        raise HTTPException(503, "Eligibility check unavailable; try again shortly.")
    state, verdicts = fit.eligibility_of(match)
    if state == fit.NOT_ELIGIBLE:
        raise HTTPException(409, _unmet(verdicts))

    application = Application(
        job_id=job.id,
        candidate_id=body.candidate_id,
        resume_id=body.resume_id,
        cohort_consent=body.cohort_consent,
        consent_text_version=CONSENT_TEXT_VERSION,
        consent_at=now,
        applied_at=now,
        verdicts=verdicts if job.jd_id is not None else None,
        evidence_snapshot=_evidence_snapshot(match, now) if body.cohort_consent else None,
    )
    session.add(application)
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        raise HTTPException(409, "You have already applied to this job.") from None
    return ApplyOut(application_id=application.id)


@router.get("/applications/mine", response_model=list[ApplicationCard])
def my_applications(candidate_id: StudentId, session: SessionDep):
    rows = session.exec(
        select(Application, Job)
        .join(Job, col(Job.id) == col(Application.job_id))
        .where(Application.candidate_id == candidate_id)
        .order_by(col(Application.applied_at).desc())
    ).all()
    return [
        ApplicationCard(
            application_id=application.id,
            job=ApplicationJob(
                id=job.id,
                title=job.title,
                company_name=job.company_name,
                deadline=job.deadline,
                status=job.status,
            ),
            status=application.status,
            applied_at=application.applied_at,
            cohort_consent=application.cohort_consent,
        )
        for application, job in rows
    ]


@router.patch("/applications/{application_id}/withdraw", response_model=ApplicationStatusOut)
def withdraw(application_id: uuid.UUID, candidate_id: StudentId, session: SessionDep):
    application = session.get(Application, application_id)
    if application is None:
        raise HTTPException(404, "Application not found")
    if application.candidate_id != candidate_id:
        raise HTTPException(403, "That isn't your application.")
    if application.status != ApplicationStatus.applied:
        raise HTTPException(409, "Only an application that is still pending can be withdrawn.")
    application.status = ApplicationStatus.withdrawn
    application.evidence_snapshot = None  # data minimisation; the row stays
    session.add(application)
    session.commit()
    return ApplicationStatusOut(application_id=application.id, status=application.status)
