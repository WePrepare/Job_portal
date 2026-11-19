# M21 - Jobs

Part of the [AI Interviewer](https://github.com/MNEMOS-PREP) platform. This
repo holds one module: job postings from the placement cell, student
applications, and a "How your profile compares" analysis for each application.

## Run it

```bat
start.bat       API :8121  (web :5221 once the frontend lands)
```

Backend only, by hand:

```bat
cd Backend
python -m venv .venv
.venv\Scripts\pip install -e ..\..\Platform_Core\python
.venv\Scripts\pip install -e .[dev]
.venv\Scripts\python -m pytest
.venv\Scripts\uvicorn backend_M21_Jobs.app:app --reload --port 8121
```

`GET /health` returns `{"status":"ok","module":"M21"}`.

## Closing a shortlist round

Officers must set the final shortlisted / interview / offer statuses BEFORE closing the round
(`POST /v1/jobs/{id}/close-round`): the anonymous cohort used for students' fit analyses is
frozen at that moment and is never recomputed, so later status changes do not affect it.
