"""Pieces shared by the officer and student routers."""

from __future__ import annotations

import uuid
from typing import Annotated

from ai_core.db import get_session
from ai_core.guard import candidate_guard, require_role
from ai_core.identity import Principal, Role
from fastapi import Depends, HTTPException
from sqlmodel import Session

from .models import Job

#: Query parameters that name a student, so the guard checks them.
STUDENT_QUERY = ("candidate_id", "for_candidate")

guard = candidate_guard(query=STUDENT_QUERY)

placement_staff = require_role(Role.placement_officer, Role.admin)

SessionDep = Annotated[Session, Depends(get_session)]


def job_or_404(session: Session, job_id: uuid.UUID) -> Job:
    job = session.get(Job, job_id)
    if job is None:
        raise HTTPException(404, "Job not found")
    return job


#: Fixed namespace for deriving an officer's id from a non-UUID session subject.
OFFICER_NAMESPACE = uuid.UUID("6d21f1a0-0000-4000-8000-0000000000e1")


def officer_uuid(principal: Principal) -> uuid.UUID:
    """The id stored as `Job.posted_by`.

    A UUID subject is kept as is. Any other subject (the shell's dev sign-in uses
    "placement-officer-1" and "admin-1") maps to a stable uuid5, so the same
    sign-in always posts as the same officer. Students keep their strict UUID rule
    elsewhere; this is only ever called behind `placement_staff`.
    """
    try:
        return uuid.UUID(principal.subject)
    except ValueError:
        return uuid.uuid5(OFFICER_NAMESPACE, principal.subject)
