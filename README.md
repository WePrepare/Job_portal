# M22 - Jobs

Part of the [AI Interviewer](https://github.com/MNEMOS-PREP) platform. This
repo holds one module: job postings from the placement cell, student
applications, and a "How your profile compares" analysis for each application
a student was not shortlisted for.

Students browse and save jobs (eligibility and a best-fit score come from M02),
apply with their active resume, follow their applications and an updates feed,
and, once the officer has closed the shortlist round, read a plain-language
comparison with the job's requirements and, if they shared their profile,
anonymous results from shortlisted applicants. Placement officers post jobs,
see applicants by reference (with the eligibility check), move applications
along, post announcements and close the round.

## Run it

```bat
start.bat       API :8122
```

Backend by hand:

```bat
cd Backend
python -m venv .venv
.venv\Scripts\pip install -e ..\..\Platform_Core\python
.venv\Scripts\pip install -e .[dev]
.venv\Scripts\python -m pytest
.venv\Scripts\uvicorn backend_M22_Jobs.app:app --reload --port 8122
```

`GET /health` returns `{"status":"ok","module":"M22"}`.

Frontend (standalone on web :5222; proxies to the API on :8122, M01 on :8101 and M02 on :8102):

```bat
cd Frontend
npm install
npm run dev
```

The full flow needs M01 (resumes) and M02 (parsing, eligibility, coverage) running.
`ANTHROPIC_API_KEY` is optional: without it the comparison summary is a fixed template.

## Routes

Student: `/jobs`, `/jobs/:jobId`, `/applications`, `/applications/:applicationId/fit`, `/updates`.
Officer: `/jobs/manage`, `/jobs/post`, `/jobs/:jobId/applicants`.

## Platform shell

The shell mounts the module from `Frontend/frontend_M22_Jobs/src/index.ts` (`m22Routes`), and the
module uses only the shell's design tokens. The edits the shell needs (port, alias, API nouns,
theme source, module list, route mount) are recorded in `docs/shell-wiring.patch`; apply them in
the platform repos, they are not part of this one. The patch is against Platform_Shell `origin/main` (2026-11-19, with the new logo and themes); from that repo's root run `git apply -p2 path/to/shell-wiring.patch`. M21 there is Rovix, which is why Jobs is M22.

## What an officer sees

Applicants appear by reference only, never a name, a resume or a fit analysis. The placement
cell does see whether each applicant meets the job's eligibility rules, and the values read from
the resume the student applied with (grade, branch and batch), whether or not the student ticked
the cohort-comparison box. The Apply dialog says so.

## Closing a shortlist round

Officers must set the final shortlisted / interview / offer statuses BEFORE closing the round
(`POST /v1/jobs/{id}/close-round`): the anonymous cohort used for students' fit analyses is
frozen at that moment and is never recomputed, so later status changes do not affect it.
Close the round after the application deadline: once it is closed nobody can apply to the job.
Status changes are not announced in the updates feed (everyone following the job sees it);
students see their own status on Applications.

## Known gaps in v1

- No edit-job screen. The backend `PATCH /v1/jobs/{id}` exists; close the job and repost instead.
- No company picker on the post form, so a job has no M15 company link.
- "Prepare for this job" links are generic (`/jd` and `/mock`) and do not pass the posting along.
- The "Only jobs I'm eligible for" toggle can't exclude jobs whose eligibility could not be assessed.
- A job description left behind in M02 after a rejected post or a re-parse is not cleaned up.
- An admin can apply and withdraw as any student (this follows from the platform's `may_see`).
