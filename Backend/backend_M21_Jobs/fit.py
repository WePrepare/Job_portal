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


def well_formed(match: object) -> bool:
    """True when an M02 answer has the shape this module reads."""
    if not isinstance(match, dict):
        return False
    verdicts = match.get("verdicts", [])
    if not isinstance(verdicts, list):
        return False
    for verdict in verdicts:
        if not isinstance(verdict, dict):
            return False
        if not isinstance(verdict.get("criterion"), str) or not isinstance(
            verdict.get("state"), str
        ):
            return False
    resume_id = match.get("resume_id")
    if resume_id is not None:
        try:
            uuid.UUID(str(resume_id))
        except ValueError:
            return False
    return True


def eligibility_of(match: dict | None) -> tuple[str, list[dict]]:
    """Conservative: `eligible` only for a readable resume where every verdict meets.
    One failed criterion is `not_eligible`; anything else uncertain is `unassessed`."""
    if match is None or not well_formed(match):
        return UNASSESSED, []
    verdicts = list(match.get("verdicts") or [])
    states = {v["state"] for v in verdicts}
    if "fails" in states:
        return NOT_ELIGIBLE, verdicts
    if match.get("resume_status") == "ok" and states <= {"meets"}:
        return ELIGIBLE, verdicts
    return UNASSESSED, verdicts


def eligibility_note(match: dict | None) -> str | None:
    """Why a student is unassessed, in a sentence; None when they are not."""
    state, verdicts = eligibility_of(match)
    if state != UNASSESSED:
        return None
    if match is None or not well_formed(match):
        return "The eligibility checker is unavailable right now"
    if match.get("resume_status") == "no_resume":
        return "No resume on file yet"
    if any(v["state"] in ("unknown", "scale_mismatch") for v in verdicts):
        return "We couldn't read a grade on your resume"
    return "The eligibility checker is unavailable right now"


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
    if match is None or not well_formed(match):
        return None  # down or malformed: degrade, and do not cache
    resume_id = match.get("resume_id")
    if row is None:
        row = FitCache(job_id=job.id, candidate_id=candidate_id)
    row.payload = {"match": match}  # reassigned whole so the JSON column registers it
    row.resume_id = uuid.UUID(str(resume_id)) if resume_id else None
    row.computed_at = now
    session.add(row)
    session.commit()
    return match
