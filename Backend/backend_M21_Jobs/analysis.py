"""M21 - Jobs · "how your profile compares" (student only).

Privacy rules this file keeps:
- the caller's own application only; everything else is refused before any work;
- M02 is only ever asked about the caller; the cohort is built from M21's own database;
- the cohort is computed once per job and reused, so repeated requests cannot show how the
  cohort changed;
- nothing here logs, and nothing returned carries an id or a cohort size.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from . import explain, fit, upstream
from .cohort import CohortRates, cohort_rates
from .deps import SessionDep, guard
from .models import Application, ApplicationStatus, FitAnalysis, Job, JobCohort
from .student import StudentId

router = APIRouter(prefix="/v1", tags=["M21 Jobs"], dependencies=[Depends(guard)])

#: A fit analysis is for applicants who were not taken forward.
_ELIGIBLE_STATUSES = (ApplicationStatus.applied, ApplicationStatus.rejected)
#: Whose evidence forms the comparison pool (withdrawn and everything else excluded).
_POOL_STATUSES = (
    ApplicationStatus.shortlisted,
    ApplicationStatus.interview,
    ApplicationStatus.offer,
)


def _compute_cohort(session: Session, job: Job) -> dict | None:
    rows = session.exec(
        select(Application.evidence_snapshot).where(
            Application.job_id == job.id,
            Application.cohort_consent == True,  # noqa: E712 - SQL comparison
            Application.status.in_(_POOL_STATUSES),  # type: ignore[attr-defined]
        )
    ).all()
    applicants = [
        {"evidenced": snap.get("evidenced"), "must_have_evidence": snap.get("must_have_evidence")}
        for snap in rows
        if isinstance(snap, dict)
    ]
    rates = cohort_rates(applicants)
    return rates.model_dump() if rates is not None else None


def _job_cohort(session: Session, job: Job) -> CohortRates | None:
    """The stored cohort for this job; computed and stored on the first call only."""
    row = session.get(JobCohort, job.id)
    if row is None:
        session.add(JobCohort(job_id=job.id, payload=_compute_cohort(session, job)))
        try:
            session.commit()
        except IntegrityError:
            session.rollback()  # another request stored it first: use theirs
        row = session.get(JobCohort, job.id)
    if row is None or row.payload is None:
        return None
    return CohortRates(**row.payload)


@router.get("/applications/{application_id}/fit-analysis")
def fit_analysis(application_id: uuid.UUID, candidate_id: StudentId, session: SessionDep):
    application = session.get(Application, application_id)
    if application is None:
        raise HTTPException(404, "Application not found")
    if application.candidate_id != candidate_id:
        raise HTTPException(403, "That isn't your application.")
    job = session.get(Job, application.job_id)
    if job is None or job.round_closed_at is None:
        raise HTTPException(409, "The shortlist round for this job hasn't closed yet.")
    if application.status not in _ELIGIBLE_STATUSES:
        raise HTTPException(409, "A fit analysis isn't available for an application in this state.")

    stored = session.get(FitAnalysis, application.id)
    if stored is not None:
        return stored.payload

    unavailable = HTTPException(503, "Analysis unavailable right now; try again shortly.")
    if job.jd_id is None:
        raise unavailable
    # The caller's own fresh answers, fetched as the caller.
    match = upstream.get_match(job.jd_id, candidate_id)
    if match is None or not fit.well_formed(match):
        raise unavailable
    coverage = upstream.get_coverage(job.jd_id, candidate_id)

    consented = application.cohort_consent
    cohort = _job_cohort(session, job) if consented else None
    analysis = explain.build_analysis(
        match, coverage if isinstance(coverage, dict) else None, cohort, consented=consented
    )
    payload = {
        **analysis,
        "summary": explain.write_summary(analysis),
        "generated_at": datetime.now(UTC).isoformat(),
    }
    session.add(FitAnalysis(application_id=application.id, payload=payload))
    try:
        session.commit()
    except IntegrityError:
        session.rollback()
        stored = session.get(FitAnalysis, application.id)
        if stored is not None:
            return stored.payload
        raise unavailable from None
    return payload
