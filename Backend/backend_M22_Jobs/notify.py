"""Job updates: the student-facing notice feed.

Callers pass text without any student's name: an update is visible to every
student following the job.
"""

from __future__ import annotations

import uuid

from sqlmodel import Session

from .models import JobUpdate


def post_update(session: Session, job_id: uuid.UUID | None, text: str) -> JobUpdate:
    update = JobUpdate(job_id=job_id, text=text)
    session.add(update)
    session.commit()
    session.refresh(update)
    return update
