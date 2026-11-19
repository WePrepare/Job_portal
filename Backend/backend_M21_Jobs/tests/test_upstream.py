"""The upstream client degrades to None instead of raising."""

from __future__ import annotations

import socket
import uuid

import httpx
import pytest

from backend_M21_Jobs import upstream

JD, CAND, RESUME = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()


def _closed_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_upstream_returns_none_when_m02_down(monkeypatch):
    monkeypatch.setenv("M02_URL", f"http://127.0.0.1:{_closed_port()}")
    assert upstream.get_match(JD, CAND) is None
    assert upstream.get_coverage(JD, CAND) is None
    assert upstream.create_jd("text", "Role", None) is None


def test_resume_belongs_to_none_when_m01_down(monkeypatch):
    monkeypatch.setenv("M01_URL", f"http://127.0.0.1:{_closed_port()}")
    assert upstream.resume_belongs_to(RESUME, CAND) is None


def _mock(monkeypatch, handler):
    monkeypatch.setattr(upstream, "_transport", httpx.MockTransport(handler))


def test_sends_service_headers_and_parses(monkeypatch):
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"resume_status": "ok"})

    _mock(monkeypatch, handler)
    assert upstream.get_match(JD, CAND) == {"resume_status": "ok"}
    assert seen[0].headers["x-role"] == "student"
    assert seen[0].headers["x-candidate-id"] == str(CAND)
    assert "x-service-secret" not in seen[0].headers
    assert seen[0].url.path == f"/v1/jds/{JD}/match/{CAND}"


def test_coverage_sends_student_identity(monkeypatch):
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"coverage_score": None})

    _mock(monkeypatch, handler)
    assert upstream.get_coverage(JD, CAND) == {"coverage_score": None}
    assert seen[0].headers["x-role"] == "student"
    assert seen[0].headers["x-candidate-id"] == str(CAND)


def test_resume_belongs_to_sends_student_identity(monkeypatch):
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"candidate_id": str(CAND)})

    _mock(monkeypatch, handler)
    assert upstream.resume_belongs_to(RESUME, CAND) is True
    assert seen[0].headers["x-role"] == "student"
    assert seen[0].headers["x-candidate-id"] == str(CAND)


def test_create_jd_posts_m02_body_with_forwarded_headers(monkeypatch):
    import json

    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((request.url.path, json.loads(request.content), request.headers))
        return httpx.Response(201, json={"id": "x"})

    _mock(monkeypatch, handler)
    officer = {"X-Role": "officer", "X-Candidate-Id": "off-1"}
    assert upstream.create_jd("the text", "Engineer", "Acme", headers=officer) == {"id": "x"}
    path, body, sent = seen[0]
    assert path == "/v1/jds/parse"
    assert body == {"company_name": "Acme", "role_title": "Engineer", "raw_text": "the text"}
    assert sent["x-role"] == "officer" and sent["x-candidate-id"] == "off-1"
    assert "x-service-secret" not in sent


def test_create_jd_company_fallback(monkeypatch):
    import json

    bodies = []

    def handler(request):
        bodies.append(json.loads(request.content))
        return httpx.Response(201, json={})

    _mock(monkeypatch, handler)
    upstream.create_jd("t", "R", None)
    assert bodies[0]["company_name"] == "Unspecified"


@pytest.mark.parametrize("status", [404, 422, 500, 503])
def test_non_2xx_is_none_and_body_not_logged(monkeypatch, caplog, status):
    _mock(monkeypatch, lambda r: httpx.Response(status, text="secret-personal-data"))
    with caplog.at_level("WARNING"):
        assert upstream.get_coverage(JD, CAND) is None
    assert "M02" in caplog.text and str(status) in caplog.text
    assert "secret-personal-data" not in caplog.text


def test_resume_belongs_to_compares_candidate(monkeypatch):
    def handler(request):
        return httpx.Response(200, json={"id": str(RESUME), "candidate_id": str(CAND)})

    _mock(monkeypatch, handler)
    assert upstream.resume_belongs_to(RESUME, CAND) is True
    assert upstream.resume_belongs_to(RESUME, uuid.uuid4()) is False


def test_resume_belongs_to_none_on_404(monkeypatch):
    _mock(monkeypatch, lambda r: httpx.Response(404))
    assert upstream.resume_belongs_to(RESUME, CAND) is None


def test_fake_upstream_is_steerable(fake_upstream):
    assert upstream.get_match(JD, CAND)["resume_status"] == "ok"
    fake_upstream.match = None
    assert upstream.get_match(JD, CAND) is None
    fake_upstream.resume_owner_ok = False
    assert upstream.resume_belongs_to(RESUME, CAND) is False


def test_non_dict_json_body_is_none(monkeypatch):
    _mock(monkeypatch, lambda request: httpx.Response(200, json=["not", "a", "dict"]))
    assert upstream.get_match(JD, CAND) is None
