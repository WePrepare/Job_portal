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

from ai_core.guard import require_role
from ai_core.identity import Role
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError

from . import cohort_store, explain, fit, upstream
from .deps import SessionDep, guard
from .models import Application, ApplicationStatus, FitAnalysis, Job
from .student import StudentId

student_only = require_role(Role.student)

router = APIRouter(
    prefix="/v1", tags=["M21 Jobs"], dependencies=[Depends(guard), Depends(student_only)]
)

#: A fit analysis is for applicants who were not taken forward.
_ELIGIBLE_STATUSES = (ApplicationStatus.applied, ApplicationStatus.rejected)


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
    if application.shortlisted_at is not None:  # shortlisted -> ... -> rejected is a normal path
        raise HTTPException(409, "This comparison is for applications that weren't shortlisted.")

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
    # Stored for the job whoever asks first; this student's consent only decides whether
    # THEY are shown a comparison.
    stored_cohort = cohort_store.freeze_cohort(session, job)
    cohort = stored_cohort if consented else None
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
