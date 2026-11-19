"""Pieces shared by the officer and student routers."""

from __future__ import annotations

import uuid
from typing import Annotated

from ai_core.db import get_session
from ai_core.guard import candidate_guard, require_role
from ai_core.identity import Role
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
