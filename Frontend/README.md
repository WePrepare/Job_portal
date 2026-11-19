# M21 Jobs - frontend

Student screens for the job portal (`@ai/m21-jobs`). The platform shell mounts `m21Routes` from `frontend_M21_Jobs/src/index.ts`; the module ships no CSS of its own and uses the shell's design tokens.

    npm install
    npm run dev        # standalone on http://localhost:5221 (backend on :8121)
    npm run typecheck
    npm run build

Standalone only: `/v1/resumes` proxies to M01 (:8101) and `/v1/jds` to M02 (:8102).

Routes exported by `m21Routes`: `/jobs`, `/jobs/:jobId`, `/applications`, `/applications/:applicationId/fit`, `/updates`.
