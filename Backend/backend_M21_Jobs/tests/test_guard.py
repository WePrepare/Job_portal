"""Who may ask, and that the module is alive."""

from __future__ import annotations


def test_health_reports_m21(bare):
    assert bare.get("/health").json() == {"status": "ok", "module": "M21"}


def test_status_names_the_module(bare):
    assert bare.get("/status").json() == {"module": "M21", "name": "Jobs"}


# ── who may ask ──────────────────────────────────────────────────────────────

import uuid  # noqa: E402

from ai_core.guard import identity_headers  # noqa: E402
from ai_core.testing import assert_refuses_strangers, assert_staff_only  # noqa: E402

from backend_M21_Jobs import router as router_module  # noqa: E402

STUDENT = uuid.uuid4()
STRANGER = uuid.uuid4()


def test_every_route_that_names_a_student_refuses_strangers(bare):
    """The shared check is told the same query names the guard is, so a route added
    later that names a student is covered by this test."""
    from backend_M21_Jobs.app import app

    checked = assert_refuses_strangers(bare, app, query=router_module.STUDENT_QUERY)
    assert ("GET", "/v1/jobs") in checked
    assert ("POST", "/v1/jobs/{job_id}/apply") in checked
    assert ("GET", "/v1/job-updates") in checked


def test_officer_routes_are_staff_only(bare):
    from backend_M21_Jobs.app import app

    gated = assert_staff_only(bare, app, expect_at_least=9)
    for route in (
        ("POST", "/v1/jobs"),
        ("PATCH", "/v1/jobs/{job_id}"),
        ("POST", "/v1/jobs/{job_id}/close"),
        ("POST", "/v1/jobs/{job_id}/close-round"),
        ("GET", "/v1/jobs/{job_id}/applicants"),
        ("PATCH", "/v1/applications/{application_id}/status"),
        ("POST", "/v1/jobs/{job_id}/updates"),
        ("GET", "/v1/officer/jobs"),
        ("GET", "/v1/officer/jobs/{job_id}"),
    ):
        assert route in gated, route


def test_a_student_sees_their_own_jobs_and_a_stranger_gets_403(bare):
    url = f"/v1/jobs?for_candidate={STUDENT}"
    assert bare.get(url, headers=identity_headers(STUDENT)).status_code == 200
    assert bare.get(url, headers=identity_headers(STRANGER)).status_code == 403


def test_declared_student_query_names_match_the_guards():
    import inspect

    from backend_M21_Jobs.student import named_students

    assert tuple(inspect.signature(named_students).parameters) == router_module.STUDENT_QUERY
