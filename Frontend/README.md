# M22 Jobs - frontend

Student and placement-officer screens for the job portal (`@ai/m22-jobs`). The platform shell mounts `m22Routes` from `frontend_M22_Jobs/src/index.ts`; the module ships no CSS of its own and uses the shell's design tokens.

    npm install
    npm run dev        # standalone on http://localhost:5222 (backend on :8122)
    npm run typecheck
    npm run build

Standalone only: `/v1/resumes` proxies to M01 (:8101) and `/v1/jds` to M02 (:8102).

Routes exported by `m22Routes`:

- Student: `/jobs`, `/jobs/:jobId`, `/applications`, `/applications/:applicationId/fit`, `/updates`.
- Officer (placement staff): `/jobs/manage`, `/jobs/post`, `/jobs/:jobId/applicants`.
