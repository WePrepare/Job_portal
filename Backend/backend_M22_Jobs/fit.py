"""Fit data shared by browse, apply and detail: the cached M02 match and the
eligibility rule that reads it."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session

from . import upstream
from .models import FitCache, Job

FIT_CACHE_TTL = timedelta(minutes=15)

#: Weights of the two M02 inputs to the best-fit score.
RESUME_WEIGHT = 0.6
SKILLS_WEIGHT = 0.4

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
    row.payload = {
        "match": match
    }  # reassigned whole so the JSON column registers it; coverage is refetched
    row.resume_id = uuid.UUID(str(resume_id)) if resume_id else None
    row.computed_at = now
    session.add(row)
    try:
        session.commit()
    except IntegrityError:
        # A concurrent request cached first (a cold deep link fires two reads at once).
        # The cache is only a cache: drop our write and answer with what we fetched.
        session.rollback()
    return match


class FitScore(BaseModel):
    score: int | None
    matched: list[str]
    missing: list[str]
    basis: str


def _unit(value: object) -> float | None:
    """A number clamped to [0, 1]; None for anything that is not one."""
    if isinstance(value, bool) or not isinstance(value, int | float):
        return None
    if value != value:  # NaN
        return None
    return min(1.0, max(0.0, float(value)))


def is_branch_label(label: str) -> bool:
    """criteria_to_text appends "Eligible branches: CSE, IT." and M02 reads it as a skill
    requirement. It is eligibility, not a skill, so it never shows as matched/missing.
    A heuristic on the label prefix."""
    return label.strip().lower().startswith("eligible branches")


def _first_two(match: dict | None, key: str) -> list[str]:
    items = (match or {}).get(key)
    if not isinstance(items, list):
        return []
    return [i for i in items if isinstance(i, str) and not is_branch_label(i)][:2]


def compute_fit(match: dict | None, coverage: dict | None) -> FitScore:
    """Blend M02's must-have evidence (60%) with its skill coverage (40%).

    A missing input hands its weight to the other; with neither the score is None, never 0.
    A student with no resume has no real evidence figure, so that input counts as missing.
    """
    match = match if isinstance(match, dict) else None
    coverage = coverage if isinstance(coverage, dict) else None
    resume = None
    if match is not None and match.get("resume_status") != "no_resume":
        resume = _unit(match.get("must_have_evidence"))
    skills = _unit(coverage.get("coverage_score")) if coverage is not None else None

    parts = [
        (weight, value)
        for weight, value in ((RESUME_WEIGHT, resume), (SKILLS_WEIGHT, skills))
        if value is not None
    ]
    basis = {
        (True, True): "resume+skills",
        (True, False): "resume only",
        (False, True): "skills only",
        (False, False): "none",
    }[(resume is not None, skills is not None)]
    score = None
    if parts:
        score = round(100 * sum(w * v for w, v in parts) / sum(w for w, _ in parts))
    return FitScore(
        score=score,
        matched=_first_two(match, "evidenced"),
        missing=_first_two(match, "unevidenced"),
        basis=basis,
    )


def load_coverage(
    session: Session, job: Job, candidate_id: uuid.UUID, now: datetime | None = None
) -> dict | None:
    """M02's skill coverage, cached beside the match for the same 15 minutes.

    A failed lookup returns None and is never cached. Coverage is only stored on a fresh
    entry, so it never makes a stale match look new; an entry without it is refetched.
    """
    if job.jd_id is None:
        return None
    now = now or datetime.now(UTC)
    row = session.get(FitCache, (job.id, candidate_id))
    fresh = row is not None and now - row.computed_at < FIT_CACHE_TTL
    if fresh:
        cached = (row.payload or {}).get("coverage")
        if isinstance(cached, dict):
            return cached
    coverage = upstream.get_coverage(job.jd_id, candidate_id)
    if not isinstance(coverage, dict):
        return None
    if fresh:
        row.payload = {**(row.payload or {}), "coverage": coverage}
        session.add(row)
        session.commit()
    return coverage


def load_fit(
    session: Session, job: Job, candidate_id: uuid.UUID, now: datetime | None = None
) -> FitScore:
    """The best-fit score for this student and job, from the cached M02 inputs."""
    now = now or datetime.now(UTC)
    match = load_match(session, job, candidate_id, now=now)
    coverage = load_coverage(session, job, candidate_id, now=now)
    return compute_fit(match, coverage)
