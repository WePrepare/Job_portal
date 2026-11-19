"""Fit data shared by browse, apply and detail: the cached M02 match and the
eligibility rule that reads it."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlmodel import Session

from . import upstream
from .models import FitCache, Job

FIT_CACHE_TTL = timedelta(minutes=15)

ELIGIBLE = "eligible"
NOT_ELIGIBLE = "not_eligible"
UNASSESSED = "unassessed"


def eligibility_of(match: dict | None) -> tuple[str, list[dict]]:
    """Fails beat unknown: one failed criterion makes a student not eligible, while
    an unknown grade or a missing match only leaves them unassessed."""
    if match is None:
        return UNASSESSED, []
    verdicts = list(match.get("verdicts") or [])
    states = {v.get("state") for v in verdicts}
    if "fails" in states:
        return NOT_ELIGIBLE, verdicts
    if match.get("resume_status") != "ok" or states & {"unknown", "scale_mismatch"}:
        return UNASSESSED, verdicts
    return ELIGIBLE, verdicts


def load_match(
    session: Session, job: Job, candidate_id: uuid.UUID, now: datetime | None = None
) -> dict | None:
    """M02's match for this student and job, cached for `FIT_CACHE_TTL`.
    A failed lookup returns None and is never cached."""
    if job.jd_id is None:
        return None
    now = now or datetime.now(UTC)
    row = session.get(FitCache, (job.id, candidate_id))
    if row is not None and now - row.computed_at < FIT_CACHE_TTL:
        match = (row.payload or {}).get("match")
        if match is not None:
            return match
    match = upstream.get_match(job.jd_id, candidate_id)
    if match is None:
        return None
    resume_id = match.get("resume_id")
    if row is None:
        row = FitCache(job_id=job.id, candidate_id=candidate_id)
    row.payload = {"match": match}  # reassigned whole so the JSON column registers it
    row.resume_id = uuid.UUID(str(resume_id)) if resume_id else None
    row.computed_at = now
    session.add(row)
    session.commit()
    return match
