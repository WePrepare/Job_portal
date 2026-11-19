"""Calls to M02 (JD parser) and M01 (resumes).

Every function returns `None` rather than raising when the upstream is down,
slow, or answers non-2xx, so callers can degrade. Failures log the module and
status only: a response body can carry a student's personal data.

Requests carry the student's identity headers (`ai_core.guard.identity_headers`),
not the service secret: a student's data is only ever fetched on behalf of that
student, as M02 itself does when it calls M01. `create_jd` forwards the headers
of whoever (an officer) is posting the job.
"""

from __future__ import annotations

import logging
import os
import uuid
from collections.abc import Mapping
from typing import Any

import httpx
from ai_core.guard import identity_headers

log = logging.getLogger(__name__)

TIMEOUT = 5.0
_DEFAULTS = {"M01": "http://127.0.0.1:8101", "M02": "http://127.0.0.1:8102"}

#: Test hook: an httpx transport (e.g. MockTransport) used instead of the network.
_transport: httpx.BaseTransport | None = None


def _base(module: str) -> str:
    return os.getenv(f"{module}_URL", _DEFAULTS[module]).rstrip("/")


def _call(
    module: str,
    method: str,
    path: str,
    headers: Mapping[str, str],
    json: dict | None = None,
) -> Any | None:
    url = f"{_base(module)}{path}"
    try:
        with httpx.Client(timeout=TIMEOUT, transport=_transport) as client:
            response = client.request(method, url, json=json, headers=dict(headers))
    except httpx.HTTPError as exc:
        log.warning("%s unreachable: %s", module, type(exc).__name__)
        return None
    if not response.is_success:
        log.warning("%s answered status %s", module, response.status_code)
        return None
    try:
        body = response.json()
    except ValueError:
        log.warning("%s answered status %s with a non-JSON body", module, response.status_code)
        return None
    if not isinstance(body, dict):
        log.warning("%s answered status %s with a non-object body", module, response.status_code)
        return None
    return body


def create_jd(
    description: str,
    title: str,
    company: str | None = None,
    headers: Mapping[str, str] | None = None,
) -> dict | None:
    """Parse a posting in M02. Its `JdParseIn` needs a company name, so a missing one
    is sent as "Unspecified"."""
    body = {
        "company_name": company or "Unspecified",
        "role_title": title,
        "raw_text": description,
    }
    return _call("M02", "POST", "/v1/jds/parse", headers or {}, json=body)


def get_match(jd_id: uuid.UUID, candidate_id: uuid.UUID) -> dict | None:
    return _call(
        "M02", "GET", f"/v1/jds/{jd_id}/match/{candidate_id}", identity_headers(candidate_id)
    )


def get_coverage(jd_id: uuid.UUID, candidate_id: uuid.UUID) -> dict | None:
    return _call(
        "M02", "GET", f"/v1/jds/{jd_id}/coverage/{candidate_id}", identity_headers(candidate_id)
    )


def resume_belongs_to(resume_id: uuid.UUID, candidate_id: uuid.UUID) -> bool | None:
    """True/False if M01 says whose resume it is, None if M01 cannot say."""
    resume = _call("M01", "GET", f"/v1/resumes/{resume_id}", identity_headers(candidate_id))
    if not isinstance(resume, dict) or "candidate_id" not in resume:
        return None
    return str(resume["candidate_id"]) == str(candidate_id)
