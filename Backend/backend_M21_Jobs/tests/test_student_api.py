"""Student API: browse, eligibility, detail, save."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

from sqlmodel import delete, select

from backend_M21_Jobs.models import Job, JobStatus, JobType, SavedJob

ME = uuid.uuid4()
STUDENT = {"X-Role": "student", "X-Candidate-Id": str(ME)}


def _job(session, n=0, **over) -> Job:
    fields = dict(
        company_name="Acme",
        title=f"Role {n}",
        job_type=JobType.full_time,
        location="Pune",
        work_mode="hybrid",
        ctc_min_lpa=6.0,
        ctc_max_lpa=10.0,
        description="Build things.",
        posted_by=uuid.uuid4(),
        jd_id=uuid.uuid4(),
        deadline=datetime.now(UTC) + timedelta(days=7),
        created_at=datetime.now(UTC) - timedelta(minutes=n),
    )
    fields.update(over)
    job = Job(**fields)
    session.add(job)
    session.commit()
    return job


def _verdicts(*states, status="ok"):
    return {
        "resume_status": status,
        "verdicts": [{"criterion": f"c{i}", "state": s} for i, s in enumerate(states)],
        "evidenced": [],
        "unevidenced": [],
        "must_have_evidence": 1.0,
    }


def _list(bare, **params):
    params = {"for_candidate": str(ME), **params}
    return bare.get("/v1/jobs", params=params, headers=STUDENT)


def _save(bare, job_id, method="put", candidate=ME):
    return getattr(bare, method)(
        f"/v1/jobs/{job_id}/save", params={"candidate_id": str(candidate)}, headers=STUDENT
    )


def test_unknown_grade_is_unassessed_not_ineligible(bare, session, fake_upstream):
    _job(session)
    fake_upstream.match = _verdicts("meets", "unknown")
    card = _list(bare).json()["items"][0]
    assert card["eligibility"] == "unassessed"
    assert [v["state"] for v in card["verdicts"]] == ["meets", "unknown"]
    assert card["fit"]["score"] == 92 and card["saved"] is False
    for hidden in ("posted_by", "jd_id", "criteria", "description"):
        assert hidden not in card


def test_not_eligible_card(bare, session, fake_upstream):
    _job(session)
    fake_upstream.match = _verdicts("meets", "fails")
    assert _list(bare).json()["items"][0]["eligibility"] == "not_eligible"


def test_eligible_only_keeps_unassessed(bare, session, fake_upstream, monkeypatch):
    from backend_M21_Jobs import upstream

    ok, bad, unk = _job(session, 0), _job(session, 1), _job(session, 2)
    by_jd = {
        ok.jd_id: _verdicts("meets"),
        bad.jd_id: _verdicts("fails"),
        unk.jd_id: _verdicts("unknown"),
    }
    monkeypatch.setattr(upstream, "get_match", lambda jd_id, cand: by_jd[jd_id])
    body = _list(bare, eligible_only="true").json()
    assert body["total"] == 2
    assert {c["id"] for c in body["items"]} == {str(ok.id), str(unk.id)}


def test_m02_down_gives_unassessed(bare, session, fake_upstream):
    _job(session)
    fake_upstream.match = None
    body = _list(bare, eligible_only="true").json()
    assert body["total"] == 1
    assert body["items"][0]["eligibility"] == "unassessed"
    assert body["items"][0]["verdicts"] == []


def test_filters_and_pagination(bare, session, fake_upstream):
    for n in range(6):
        _job(session, n)
    body = _list(bare).json()
    assert body["total"] == 6 and body["page"] == 1
    assert [c["title"] for c in body["items"]] == [f"Role {n}" for n in range(4)]
    assert [c["title"] for c in _list(bare, page=2).json()["items"]] == ["Role 4", "Role 5"]
    assert len(_list(bare, page_size=2, page=3).json()["items"]) == 2

    _job(
        session,
        10,
        title="Data Analyst",
        company_name="Globex",
        location="Delhi",
        job_type=JobType.internship,
        ctc_max_lpa=20.0,
        description="SQL and dashboards",
    )
    assert _list(bare, q="analyst").json()["total"] == 1
    assert _list(bare, q="GLOBEX").json()["total"] == 1
    assert _list(bare, q="dashboards").json()["total"] == 1
    assert _list(bare, location="del").json()["total"] == 1
    assert _list(bare, job_type="internship").json()["total"] == 1
    assert _list(bare, ctc_min=15).json()["total"] == 1
    assert _list(bare, ctc_min=5).json()["total"] == 7


def test_closed_jobs_hidden_from_all_tab(bare, session, fake_upstream):
    _job(session, 0)
    _job(session, 1, status=JobStatus.closed)
    assert _list(bare).json()["total"] == 1


def test_save_is_idempotent_and_listed_in_saved_tab(bare, session, fake_upstream):
    open_job = _job(session, 0)
    closed = _job(session, 1, status=JobStatus.closed)
    _job(session, 2)
    for job in (open_job, closed):
        for _ in range(2):
            assert _save(bare, job.id).status_code == 204
    assert len(session.exec(select(SavedJob)).all()) == 2
    body = _list(bare, tab="saved").json()
    assert body["total"] == 2
    assert {c["status"] for c in body["items"]} == {"open", "closed"}
    assert all(c["saved"] for c in body["items"])
    assert _list(bare).json()["total"] == 2  # all tab: open only
    for _ in range(2):
        assert _save(bare, open_job.id, "delete").status_code == 204
    assert _list(bare, tab="saved").json()["total"] == 1


def test_save_unknown_job_is_404(bare):
    assert _save(bare, uuid.uuid4()).status_code == 404


def test_job_detail(bare, session, fake_upstream):
    job = _job(session)
    fake_upstream.match = _verdicts("meets")
    r = bare.get(f"/v1/jobs/{job.id}", params={"for_candidate": str(ME)}, headers=STUDENT)
    body = r.json()
    assert body["description"] == "Build things." and body["eligibility"] == "eligible"
    for hidden in ("jd_id", "posted_by", "criteria"):
        assert hidden not in body
    ghost = bare.get(f"/v1/jobs/{uuid.uuid4()}", params={"for_candidate": str(ME)}, headers=STUDENT)
    assert ghost.status_code == 404


def test_student_cannot_list_for_another_candidate(bare, session, fake_upstream):
    r = bare.get("/v1/jobs", params={"for_candidate": str(uuid.uuid4())}, headers=STUDENT)
    assert r.status_code == 403
    assert _save(bare, uuid.uuid4(), candidate=uuid.uuid4()).status_code == 403


def _calls_for(fake_upstream, candidate):
    return [c for c in fake_upstream.calls if c[0] == "get_match" and c[2] == candidate]


def test_two_student_names_naming_different_students_is_422(bare, session, fake_upstream):
    _job(session)
    victim = uuid.uuid4()
    r = bare.get(
        "/v1/jobs",
        params={"candidate_id": str(ME), "for_candidate": str(victim)},
        headers=STUDENT,
    )
    assert r.status_code == 422
    assert "Name one student, not two." in r.text
    assert _calls_for(fake_upstream, victim) == []
    job = _job(session, 1)
    r = bare.get(
        f"/v1/jobs/{job.id}",
        params={"candidate_id": str(ME), "for_candidate": str(victim)},
        headers=STUDENT,
    )
    assert r.status_code == 422
    assert _calls_for(fake_upstream, victim) == []


def test_two_student_names_naming_the_same_student_works(bare, session, fake_upstream):
    _job(session)
    r = bare.get(
        "/v1/jobs",
        params={"candidate_id": str(ME), "for_candidate": str(ME)},
        headers=STUDENT,
    )
    assert r.status_code == 200 and r.json()["total"] == 1


def test_no_student_name_is_422(bare, session, fake_upstream):
    assert bare.get("/v1/jobs", headers=STUDENT).status_code == 422
    assert bare.put(f"/v1/jobs/{uuid.uuid4()}/save", headers=STUDENT).status_code == 422


def test_save_two_name_attack_is_refused(bare, session, fake_upstream):
    job = _job(session)
    victim = uuid.uuid4()
    for method in ("put", "delete"):
        r = getattr(bare, method)(
            f"/v1/jobs/{job.id}/save",
            params={"candidate_id": str(ME), "for_candidate": str(victim)},
            headers=STUDENT,
        )
        assert r.status_code == 422
    assert session.exec(select(SavedJob)).all() == []


def test_m02_down_makes_one_call_per_request(bare, session, fake_upstream):
    for n in range(5):
        _job(session, n)
    fake_upstream.match = None
    body = _list(bare, eligible_only="true").json()
    assert [c for c in fake_upstream.calls if c[0] == "get_match"].__len__() == 1
    assert body["total"] == 5
    assert {c["eligibility"] for c in body["items"]} == {"unassessed"}


def test_like_wildcards_in_search_are_literal(bare, session, fake_upstream):
    _job(session, 0)
    _job(session, 1, title="100% remote", location="Pune_East")
    assert _list(bare, q="%").json()["total"] == 1
    assert _list(bare, q="_").json()["total"] == 0
    assert _list(bare, location="%").json()["total"] == 0
    assert _list(bare, location="u_e").json()["total"] == 0
    assert _list(bare, location="Pune_East").json()["total"] == 1


def test_malformed_upstream_payload_degrades_and_is_not_cached(bare, session, fake_upstream):
    from backend_M21_Jobs.models import FitCache

    _job(session)
    fake_upstream.match = {"resume_status": "ok", "verdicts": [{"state": "meets"}]}
    assert _list(bare).json()["items"][0]["eligibility"] == "unassessed"
    fake_upstream.match = {**_verdicts("meets"), "resume_id": "not-a-uuid"}
    assert _list(bare).json()["items"][0]["eligibility"] == "unassessed"
    assert session.exec(select(FitCache)).all() == []


def test_eligibility_note_by_cause(bare, session, fake_upstream):
    from backend_M21_Jobs.models import FitCache

    _job(session)

    def note():
        session.exec(delete(FitCache))  # a fresh match each time, not the cached one
        session.commit()
        return _list(bare).json()["items"][0]["eligibility_note"]

    fake_upstream.match = _verdicts("meets", status="no_resume")
    assert note() == "No resume on file yet"
    fake_upstream.match = _verdicts("meets", "unknown")
    assert note() == "We couldn't read a grade on your resume"
    fake_upstream.match = None
    assert note() == "The eligibility checker is unavailable right now"
    fake_upstream.match = _verdicts("meets")
    assert note() is None
    fake_upstream.match = _verdicts("fails")
    assert note() is None


# --- Best-fit score and the recommended tab -------------------------------------------------


def _by_jd(monkeypatch, table):
    """Make the M02 match depend on the job: {jd_id: match}."""
    from backend_M21_Jobs import upstream

    monkeypatch.setattr(upstream, "get_match", lambda jd_id, cand: table[jd_id])


def _m(evidence, *states):
    return {**_verdicts(*states), "must_have_evidence": evidence}


def test_recommended_orders_by_score(bare, session, fake_upstream, monkeypatch):
    fake_upstream.coverage = {"coverage_score": 0.5}
    high, tie, mid, low = (_job(session, n) for n in range(4))
    _by_jd(
        monkeypatch,
        {
            low.jd_id: _m(0.2, "meets"),  # 32
            high.jd_id: _m(0.9, "meets"),  # 74
            mid.jd_id: _m(0.5, "meets"),  # 50
            tie.jd_id: _m(0.9, "meets"),  # 74, but older than `high`
        },
    )
    body = _list(bare, tab="recommended").json()
    assert [i["id"] for i in body["items"]] == [str(j.id) for j in (high, tie, mid, low)]
    assert [i["fit"]["score"] for i in body["items"]] == [74, 74, 50, 32]
    assert body["total"] == 4
    page2 = _list(bare, tab="recommended", page=2, page_size=3).json()
    assert [i["id"] for i in page2["items"]] == [str(low.id)] and page2["total"] == 4


def test_recommended_excludes_not_eligible(bare, session, fake_upstream, monkeypatch):
    ok, bad, closed = _job(session, 0), _job(session, 1), _job(session, 2, status=JobStatus.closed)
    _by_jd(
        monkeypatch,
        {ok.jd_id: _m(0.5, "meets"), bad.jd_id: _m(1.0, "fails"), closed.jd_id: _m(1.0, "meets")},
    )
    body = _list(bare, tab="recommended").json()
    assert [i["id"] for i in body["items"]] == [str(ok.id)] and body["total"] == 1


def test_none_scores_sort_last(bare, session, fake_upstream, monkeypatch):
    fake_upstream.coverage = None
    unscored = _job(session, 0)  # newest, but M02 gave it no evidence figure
    no_jd = _job(session, 1, jd_id=None)
    scored = _job(session, 2)
    no_figure = {**_verdicts("meets")}
    del no_figure["must_have_evidence"]
    _by_jd(monkeypatch, {unscored.jd_id: no_figure, scored.jd_id: _m(0.3, "meets")})
    items = _list(bare, tab="recommended").json()["items"]
    assert [i["id"] for i in items] == [str(j.id) for j in (scored, unscored, no_jd)]
    assert items[0]["fit"]["score"] == 30
    assert items[1]["fit"]["score"] is None
    assert items[2]["fit"] is None


def test_fit_never_zero_when_no_data(bare, session, fake_upstream):
    from backend_M21_Jobs.models import FitCache

    _job(session)
    fake_upstream.match = None
    fake_upstream.coverage = None
    fit_card = _list(bare).json()["items"][0]["fit"]
    assert fit_card == {"score": None, "matched": [], "missing": [], "basis": "none"}

    session.exec(delete(FitCache))
    session.commit()
    # A placeholder zero for a student with no resume is not a real score.
    fake_upstream.match = {**_verdicts("meets", status="no_resume"), "must_have_evidence": 0.0}
    fake_upstream.coverage = None
    assert _list(bare).json()["items"][0]["fit"]["score"] is None
    session.exec(delete(FitCache))
    session.commit()
    fake_upstream.coverage = {"coverage_score": 0.8}
    assert _list(bare).json()["items"][0]["fit"]["score"] == 80  # skills only


def test_fit_card_carries_evidence_lists(bare, session, fake_upstream):
    _job(session)
    fake_upstream.match = {
        **_verdicts("meets"),
        "evidenced": ["Python", "SQL", "Git"],
        "unevidenced": ["Kafka", "Go", "Rust"],
    }
    card = _list(bare).json()["items"][0]["fit"]
    assert card["matched"] == ["Python", "SQL"] and card["missing"] == ["Kafka", "Go"]
    assert card["basis"] == "resume+skills"


def test_coverage_failure_does_not_trip_breaker(bare, session, fake_upstream):
    from backend_M21_Jobs.models import FitCache

    for n in range(3):
        _job(session, n)
    fake_upstream.coverage = None
    items = _list(bare, tab="recommended").json()["items"]
    assert [c[0] for c in fake_upstream.calls].count("get_match") == 3
    assert {i["eligibility"] for i in items} == {"eligible"}
    assert {i["fit"]["basis"] for i in items} == {"resume only"}
    assert {i["fit"]["score"] for i in items} == {100}
    cached = session.exec(select(FitCache)).all()
    assert len(cached) == 3 and all("coverage" not in row.payload for row in cached)


# ---- apply with consent, applications/mine, withdraw ----

from backend_M21_Jobs.models import Application, ApplicationStatus  # noqa: E402

RESUME = uuid.uuid4()


def _apply(bare, job, candidate=ME, headers=STUDENT, params=None, **body):
    payload = {"candidate_id": str(candidate), "resume_id": str(RESUME), **body}
    return bare.post(f"/v1/jobs/{job.id}/apply", json=payload, headers=headers, params=params)


def _rows(session):
    session.expire_all()
    return list(session.exec(select(Application)).all())


def _withdraw(bare, app_id, candidate=ME, headers=STUDENT):
    return bare.patch(
        f"/v1/applications/{app_id}/withdraw",
        params={"candidate_id": str(candidate)},
        headers=headers,
    )


def test_apply_closed_job_409(bare, session, fake_upstream):
    job = _job(session, status=JobStatus.closed)
    response = _apply(bare, job)
    assert response.status_code == 409 and "closed" in response.json()["detail"].lower()


def test_apply_after_deadline_409(bare, session, fake_upstream):
    job = _job(session, deadline=datetime.now(UTC) - timedelta(minutes=1))
    assert _apply(bare, job).status_code == 409


def test_apply_unknown_job_404(bare, session, fake_upstream):
    job = _job(session)
    session.delete(job)
    session.commit()
    assert _apply(bare, job).status_code == 404


def test_apply_twice_409(bare, session, fake_upstream):
    job = _job(session)
    assert _apply(bare, job).status_code == 201
    assert _apply(bare, job).status_code == 409
    assert _withdraw(bare, _rows(session)[0].id).status_code == 200
    assert _apply(bare, job).status_code == 409


def test_apply_with_someone_elses_resume_403(bare, session, fake_upstream):
    job = _job(session)
    fake_upstream.resume_owner_ok = False
    response = _apply(bare, job)
    assert response.status_code == 403
    assert response.json()["detail"] == "That resume isn't yours."
    assert _rows(session) == []


def test_apply_m01_down_is_503_not_allowed(bare, session, fake_upstream):
    job = _job(session)
    fake_upstream.resume_owner_ok = None
    response = _apply(bare, job)
    assert response.status_code == 503
    assert response.json()["detail"] == "Resume service unavailable; try again shortly."
    assert _rows(session) == []


def test_not_eligible_student_409_with_reasons(bare, session, fake_upstream):
    job = _job(session)
    fake_upstream.match = {
        **_verdicts("meets", "fails"),
        "verdicts": [
            {"criterion": "cgpa", "state": "meets", "detail": "fine"},
            {"criterion": "backlogs", "state": "fails", "detail": "2 backlogs, max 0"},
        ],
    }
    response = _apply(bare, job)
    assert response.status_code == 409
    assert response.json()["detail"] == "You don't meet: 2 backlogs, max 0"
    assert _rows(session) == []


def test_unassessed_student_can_apply(bare, session, fake_upstream):
    job = _job(session)
    fake_upstream.match = _verdicts("unknown")
    assert _apply(bare, job).status_code == 201
    no_jd = _job(session, 1, jd_id=None)
    assert _apply(bare, no_jd).status_code == 201


def test_apply_stores_consent_flag_and_version(bare, session, fake_upstream):
    from backend_M21_Jobs.student import CONSENT_TEXT_VERSION

    assert CONSENT_TEXT_VERSION == "2026-11-19.1"
    job = _job(session)
    response = _apply(bare, job, cohort_consent=True)
    assert response.status_code == 201
    row = _rows(session)[0]
    assert str(row.id) == response.json()["application_id"]
    assert row.cohort_consent is True and row.consent_text_version == "2026-11-19.1"
    assert row.consent_at is not None and row.applied_at.tzinfo is not None
    assert row.status == ApplicationStatus.applied and row.resume_id == RESUME


def test_consent_defaults_false_and_snapshot_absent(bare, session, fake_upstream):
    job = _job(session)
    assert _apply(bare, job).status_code == 201
    row = _rows(session)[0]
    assert row.cohort_consent is False and row.evidence_snapshot is None
    assert row.consent_text_version == "2026-11-19.1" and row.consent_at is not None


def test_consent_true_stores_evidence_snapshot_only_evidence_fields(bare, session, fake_upstream):
    job = _job(session)
    fake_upstream.match = {
        **_verdicts("meets"),
        "evidenced": ["python"],
        "unevidenced": ["go"],
        "must_have_evidence": 0.5,
        "resume_text": "SECRET RESUME BODY",
        "phone": "123",
    }
    assert _apply(bare, job, cohort_consent=True).status_code == 201
    snap = _rows(session)[0].evidence_snapshot
    assert set(snap) == {"evidenced", "must_have_evidence", "snapshot_at"}
    assert "unevidenced" not in snap and "go" not in str(snap)
    assert snap["evidenced"] == ["python"] and snap["must_have_evidence"] == 0.5
    assert datetime.fromisoformat(snap["snapshot_at"]).tzinfo is not None
    assert "SECRET" not in str(snap)


def test_verdicts_stored_even_without_consent(bare, session, fake_upstream):
    job = _job(session)
    fake_upstream.match = _verdicts("meets", "unknown")
    assert _apply(bare, job).status_code == 201
    row = _rows(session)[0]
    assert [v["state"] for v in row.verdicts] == ["meets", "unknown"]
    assert row.evidence_snapshot is None


def test_apply_uses_fresh_match_not_cache(bare, session, fake_upstream):
    from backend_M21_Jobs.models import FitCache

    job = _job(session)
    session.add(
        FitCache(
            job_id=job.id,
            candidate_id=ME,
            payload={"match": _verdicts("meets")},
            computed_at=datetime.now(UTC),
        )
    )
    session.commit()
    fake_upstream.match = _verdicts("fails")
    assert _apply(bare, job).status_code == 409


def test_apply_body_and_query_candidate_mismatch_422(bare, session, fake_upstream):
    job = _job(session)
    params = {"candidate_id": str(ME), "for_candidate": str(uuid.uuid4())}
    assert _apply(bare, job, params=params).status_code == 422
    assert _rows(session) == []


def test_cannot_apply_as_another_student_403(bare, session, fake_upstream):
    job = _job(session)
    assert _apply(bare, job, candidate=uuid.uuid4()).status_code == 403
    assert _rows(session) == []


def test_consent_must_be_boolean(bare, session, fake_upstream):
    job = _job(session)
    for bad in ("true", "yes", 1, "false"):
        assert _apply(bare, job, cohort_consent=bad).status_code == 422
    assert _rows(session) == []


def _mine(bare, candidate=ME, headers=STUDENT):
    return bare.get(
        "/v1/applications/mine", params={"candidate_id": str(candidate)}, headers=headers
    )


def test_applications_mine_lists_only_own(bare, session, fake_upstream):
    j1, j2, j3 = _job(session, 0), _job(session, 1), _job(session, 2)
    assert _apply(bare, j1, cohort_consent=True).status_code == 201
    assert _apply(bare, j2).status_code == 201
    other = uuid.uuid4()
    other_headers = {"X-Role": "student", "X-Candidate-Id": str(other)}
    assert _apply(bare, j3, candidate=other, headers=other_headers).status_code == 201
    cards = _mine(bare).json()
    assert [c["job"]["id"] for c in cards] == [str(j2.id), str(j1.id)]
    assert set(cards[0]) == {"application_id", "job", "status", "applied_at", "cohort_consent"}
    assert set(cards[0]["job"]) == {"id", "title", "company_name", "deadline", "status"}
    assert cards[1]["cohort_consent"] is True and cards[0]["status"] == "applied"
    assert _mine(bare, candidate=other).status_code == 403


def test_withdraw_rules(bare, session, fake_upstream):
    job = _job(session)
    assert _apply(bare, job, cohort_consent=True).status_code == 201
    app_id = _rows(session)[0].id
    other = uuid.uuid4()
    other_headers = {"X-Role": "student", "X-Candidate-Id": str(other)}

    assert _withdraw(bare, uuid.uuid4()).status_code == 404
    assert _withdraw(bare, app_id, other, other_headers).status_code == 403
    assert _rows(session)[0].status == ApplicationStatus.applied
    assert _withdraw(bare, app_id).status_code == 200
    row = _rows(session)[0]
    assert row.status == ApplicationStatus.withdrawn and row.evidence_snapshot is None
    assert _withdraw(bare, app_id).status_code == 409
    assert _mine(bare).json()[0]["status"] == "withdrawn"
    row.status = ApplicationStatus.shortlisted
    session.add(row)
    session.commit()
    assert _withdraw(bare, app_id).status_code == 409


def test_apply_m02_down_is_503_and_stores_nothing(bare, session, fake_upstream):
    job = _job(session)
    fake_upstream.match = None
    for consent in (False, True):
        response = _apply(bare, job, cohort_consent=consent)
        assert response.status_code == 503
        assert response.json()["detail"] == "Eligibility check unavailable; try again shortly."
    assert _rows(session) == []


def test_apply_job_without_jd_id_stores_null_verdicts(bare, session, fake_upstream):
    job = _job(session, jd_id=None)
    assert _apply(bare, job, cohort_consent=True).status_code == 201
    row = _rows(session)[0]
    assert row.verdicts is None and row.evidence_snapshot is None
    officer = {"X-Role": "placement_officer", "X-Candidate-Id": str(uuid.uuid4())}
    listed = bare.get(f"/v1/jobs/{job.id}/applicants", headers=officer)
    assert listed.status_code == 200 and listed.json()[0]["verdicts"] is None


def test_no_resume_snapshot_has_no_score(bare, session, fake_upstream):
    job = _job(session)
    fake_upstream.match = {**_verdicts("meets", status="no_resume"), "must_have_evidence": 0.0}
    assert _apply(bare, job, cohort_consent=True).status_code == 201
    assert _rows(session)[0].evidence_snapshot["must_have_evidence"] is None


def test_apply_after_the_round_closed_409_before_any_upstream_call(bare, session, fake_upstream):
    job = _job(session, round_closed_at=datetime.now(UTC) - timedelta(hours=1))
    response = _apply(bare, job, cohort_consent=True)
    assert response.status_code == 409
    assert response.json()["detail"] == "The shortlist round for this job has closed."
    assert fake_upstream.calls == [] and _rows(session) == []


def test_apply_with_a_resume_that_is_not_the_active_one_409(bare, session, fake_upstream):
    job = _job(session)
    fake_upstream.match = {**_verdicts("meets"), "resume_id": str(uuid.uuid4())}
    response = _apply(bare, job, cohort_consent=True)
    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Applications use your active resume; make it active in Resume first."
    )
    assert _rows(session) == []


def test_apply_with_the_active_resume_stores_it(bare, session, fake_upstream):
    job = _job(session)
    fake_upstream.match = {**_verdicts("meets"), "resume_id": str(RESUME)}
    assert _apply(bare, job).status_code == 201
    assert _rows(session)[0].resume_id == RESUME


def test_apply_when_match_names_no_resume_still_works(bare, session, fake_upstream):
    job = _job(session)
    fake_upstream.match = {**_verdicts("meets", status="no_resume"), "resume_id": None}
    assert _apply(bare, job).status_code == 201


def test_wrong_resume_beats_not_eligible_refusal(bare, session, fake_upstream):
    job = _job(session)
    fake_upstream.match = {**_verdicts("meets", "fails"), "resume_id": str(uuid.uuid4())}
    response = _apply(bare, job, cohort_consent=True)
    assert response.status_code == 409
    assert response.json()["detail"] == (
        "Applications use your active resume; make it active in Resume first."
    )
    assert _rows(session) == []


def test_same_resume_id_in_other_formatting_is_not_refused(bare, session, fake_upstream):
    job = _job(session)
    fake_upstream.match = {**_verdicts("meets"), "resume_id": str(RESUME).upper()}
    assert _apply(bare, job).status_code == 201


def test_unparsable_active_resume_id_skips_the_check(bare, session, fake_upstream, monkeypatch):
    job = _job(session)
    monkeypatch.setattr("backend_M21_Jobs.fit.well_formed", lambda match: True)
    fake_upstream.match = {**_verdicts("meets"), "resume_id": "not-a-uuid"}
    assert _apply(bare, job).status_code == 201
