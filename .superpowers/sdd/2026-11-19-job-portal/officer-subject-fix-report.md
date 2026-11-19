# Officer subject fix

Bug: officer subject "placement-officer-1" / "admin-1" (shell dev sign-in) got 403 on POST /v1/jobs because `_officer_id` required a UUID.
Scope found: only `post_job` needed a UUID (`posted_by`); other officer routes never parsed the subject. notify.py and cohort_store.py do not use the officer id.

Fix: `deps.py` adds `OFFICER_NAMESPACE` and `officer_uuid(principal)`: UUID subject unchanged, otherwise `uuid5(OFFICER_NAMESPACE, subject)`. Router's `_officer_id` removed; `post_job` uses `officer_uuid`.
M02 forwarding: unchanged, the raw subject is forwarded as `X-Candidate-Id`. M02's `parse_jd` is behind `candidate_guard()` with no query params and ai_core's dev principal/guard never parse the subject as a UUID, so M02 accepts it.
Unchanged: no principal -> 401, student -> 403, student routes still need UUID candidate_id, assert_staff_only/refuses_strangers pass. No existing test asserted the old 403; no README line mentioned it.
Tests: new backend_M21_Jobs/tests/test_officer_identity.py (7 tests). Suite 253 -> 260 passed (also with -W error). ruff check clean.
