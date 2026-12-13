# M22 · Jobs

Job postings from the placement cell, student applications, and a "How your profile compares" analysis for each application where the student was not shortlisted.

Students browse and save jobs (eligibility and a best-fit score come from M02), apply with their active resume, and follow their applications and an updates feed. Once the officer closes the shortlist round, they read a plain-language comparison with the job's requirements and, if they shared their profile, anonymous results from shortlisted applicants. Placement officers post jobs, see applicants by reference with the eligibility check, move applications along, post announcements and close the round.

| | |
|---|---|
| Ports | API 8122 · web 5222 |
| Needs | M01 (resumes) and M02 (parsing, eligibility, coverage) for the full flow |
| Optional | `ANTHROPIC_API_KEY`. Without it the comparison summary is a fixed template |

## Run

```bat
start.bat
cd Frontend && npm run dev
```

`GET /health` returns `{"status":"ok","module":"M22"}`. Run the backend tests with `python -m pytest` in `Backend`.

## Routes

- Student: `/jobs`, `/jobs/:jobId`, `/applications`, `/applications/:applicationId/fit`, `/updates`
- Officer: `/jobs/manage`, `/jobs/post`, `/jobs/:jobId/applicants`

## Platform shell

The shell mounts the module from `Frontend/frontend_M22_Jobs/src/index.ts` (`m22Routes`). The shell edits it needs are in `docs/shell-wiring.patch`, written against Platform_Shell `origin/main` as of 2026-11-19. Apply it from that repo's root with `git apply -p2`.

## What an officer sees

Applicants appear by reference only: never a name, a resume or a fit analysis. The placement cell does see whether each applicant meets the eligibility rules, and the grade, branch and batch read from the resume used to apply, whether or not the student ticked the cohort-comparison box. The Apply dialog says so.

## Closing a shortlist round

Set the final shortlisted, interview and offer statuses before closing (`POST /v1/jobs/{id}/close-round`). The anonymous cohort used for fit analyses is frozen at that moment and never recomputed. Close the round after the application deadline, because nobody can apply once it is closed. Status changes are not announced in the updates feed; students see their own status on Applications.

## Known gaps in v1

- No edit-job screen. `PATCH /v1/jobs/{id}` exists, so close the job and repost instead.
- No company picker on the post form, so a job has no M15 company link.
- "Prepare for this job" links are generic and don't pass the posting along.
- "Only jobs I'm eligible for" can't exclude jobs whose eligibility couldn't be assessed.
- A job description left in M02 after a rejected post or re-parse is not cleaned up.
- An admin can apply and withdraw as any student (a consequence of the platform's `may_see`).
