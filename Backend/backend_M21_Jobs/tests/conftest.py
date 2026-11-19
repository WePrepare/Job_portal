"""Shared fixtures for M21 tests."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from ai_core.db import get_session
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine


@pytest.fixture(autouse=True)
def _service_secret(monkeypatch):
    """A known platform secret, so no test reads or writes the developer's
    machine secret under their home directory (Platform_Core v0.12.0)."""
    monkeypatch.setenv("SERVICE_SECRET", "m21-test-secret")


@pytest.fixture(name="engine")
def engine_fixture():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    return engine


@pytest.fixture(name="session")
def session_fixture(engine) -> Iterator[Session]:
    with Session(engine) as session:
        yield session


@pytest.fixture(name="bare")
def bare_fixture(session: Session) -> Iterator[TestClient]:
    """A client with no default identity: who may ask is tested with explicit headers."""
    from backend_M21_Jobs.app import app

    app.dependency_overrides[get_session] = lambda: session
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()


@pytest.fixture
def fake_upstream(monkeypatch):
    """Canned M02/M01 answers. Tests change `fake_upstream.<name>` to steer a case:

    set a value to `None` for "that module is down", or to another dict.
    `resume_owner_ok` is what `resume_belongs_to` answers (True/False/None).
    """
    from types import SimpleNamespace

    from backend_M21_Jobs import upstream

    state = SimpleNamespace(
        jd={"id": "00000000-0000-0000-0000-0000000000a1", "eligibility": {}},
        match={
            "resume_status": "ok",
            "verdicts": [],
            "evidenced": [],
            "unevidenced": [],
            "must_have_evidence": 1.0,
        },
        coverage={"coverage_score": 0.8},
        resume_owner_ok=True,
        calls=[],
    )

    def create_jd(description, title, company=None, headers=None):
        state.calls.append(("create_jd", title, company, headers))
        return state.jd

    def get_match(jd_id, candidate_id):
        state.calls.append(("get_match", jd_id, candidate_id))
        return state.match

    def get_coverage(jd_id, candidate_id):
        state.calls.append(("get_coverage", jd_id, candidate_id))
        return state.coverage

    def resume_belongs_to(resume_id, candidate_id):
        state.calls.append(("resume_belongs_to", resume_id, candidate_id))
        return state.resume_owner_ok

    monkeypatch.setattr(upstream, "create_jd", create_jd)
    monkeypatch.setattr(upstream, "get_match", get_match)
    monkeypatch.setattr(upstream, "get_coverage", get_coverage)
    monkeypatch.setattr(upstream, "resume_belongs_to", resume_belongs_to)
    return state
