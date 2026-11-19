"""The stored, once-computed cohort for a job (privacy: see analysis.py).

One implementation, used by the officer close-round handler and, as a fallback, by the
analysis route. The row is written once and never recomputed or overwritten.
"""

from __future__ import annotations

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from .cohort import CohortRates, cohort_rates
from .models import Application, ApplicationStatus, Job, JobCohort

#: Whose evidence forms the comparison pool (withdrawn and everything else excluded).
POOL_STATUSES = (
    ApplicationStatus.shortlisted,
    ApplicationStatus.interview,
    ApplicationStatus.offer,
)


def _compute(session: Session, job: Job) -> dict | None:
    rows = session.exec(
        select(Application.evidence_snapshot).where(
            Application.job_id == job.id,
            Application.cohort_consent == True,  # noqa: E712 - SQL comparison
            Application.status.in_(POOL_STATUSES),  # type: ignore[attr-defined]
        )
    ).all()
    applicants = [
        {"evidenced": snap.get("evidenced"), "must_have_evidence": snap.get("must_have_evidence")}
        for snap in rows
        if isinstance(snap, dict)
    ]
    rates = cohort_rates(applicants)
    return rates.model_dump() if rates is not None else None


def freeze_cohort(session: Session, job: Job) -> CohortRates | None:
    """Store the job's cohort if none is stored yet, then return the stored one.

    Idempotent: an existing row (even a stored None) is returned untouched. On an insert
    race the loser rolls back and reads the winner's row.
    """
    row = session.get(JobCohort, job.id)
    if row is None:
        session.add(JobCohort(job_id=job.id, payload=_compute(session, job)))
        try:
            session.commit()
        except IntegrityError:
            session.rollback()
        row = session.get(JobCohort, job.id)
    if row is None or row.payload is None:
        return None
    return CohortRates(**row.payload)
