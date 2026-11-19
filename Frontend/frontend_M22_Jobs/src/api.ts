/**
 * M22 - Jobs · API client.
 *
 * `@ai/core`'s `api` already carries the session's identity headers and turns a
 * non-2xx response into an `ApiError` whose `detail` is the backend's sentence.
 * The student's id always comes from the session, never from a field.
 */

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { ApiError, api, candidateIdOf, isStaff, sessionHeaders, useSession } from "@ai/core";
import type {
  Applicant,
  ApplicationCard,
  ApplicationStatus,
  ApplicationStatusOut,
  ApplyOut,
  FeedItem,
  FitAnalysis,
  JobDetail,
  JobList,
  JobIn,
  JobQuery,
  OfficerJob,
  PostedJob,
  PostedUpdate,
  ResumeSummary,
} from "./types";

export const m22Keys = {
  all: ["m22"] as const,
  jobs: (candidate: string | null, query: JobQuery) =>
    ["m22", "jobs", candidate, query] as const,
  job: (candidate: string | null, id: string) => ["m22", "job", candidate, id] as const,
  applications: (candidate: string | null) => ["m22", "applications", candidate] as const,
  fit: (candidate: string | null, applicationId: string) =>
    ["m22", "fit", candidate, applicationId] as const,
  updates: (candidate: string | null) => ["m22", "updates", candidate] as const,
  officerJobs: () => ["m22", "officer-jobs"] as const,
  officerJob: (jobId: string) => ["m22", "officer-job", jobId] as const,
  applicants: (jobId: string) => ["m22", "applicants", jobId] as const,
  resumes: (candidate: string | null) => ["m22", "resumes", candidate] as const,
};

/**
 * `@ai/core`'s client has get/post/put/del but no patch, and withdrawing is a
 * PATCH. Same headers, same `ApiError`, so errors read identically.
 */
async function patchJson<T>(path: string): Promise<T> {
  const response = await fetch(`${import.meta.env.VITE_API_BASE ?? ""}${path}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json", ...sessionHeaders() },
  });
  if (!response.ok) {
    let detail = response.statusText;
    try {
      const body = await response.json();
      detail = body.detail ?? detail;
    } catch {
      /* non-JSON error body: keep the status text */
    }
    throw new ApiError(response.status, detail);
  }
  return (await response.json()) as T;
}

/** The sentence to show for any failure: the backend's own `detail` when it sent one. */
export function errorText(error: unknown): string {
  if (error instanceof ApiError) {
    return error.detail && typeof error.detail === "string"
      ? error.detail
      : "Something went wrong. Please try again.";
  }
  return "We couldn't reach the server. Check your connection and try again.";
}

/** The signed-in student's id, or null for staff / signed-out. */
export function useCandidateId(): string | null {
  return candidateIdOf(useSession());
}

function queryString(values: Record<string, string | number | boolean | undefined>): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) {
    if (value === undefined || value === "" || value === false) continue;
    params.set(key, String(value));
  }
  return params.toString();
}

export function useJobs(query: JobQuery) {
  const candidate = useCandidateId();
  return useQuery({
    queryKey: m22Keys.jobs(candidate, query),
    enabled: candidate !== null,
    // Keep the old page on screen while the next one loads, so paging does not flash.
    placeholderData: keepPreviousData,
    queryFn: () =>
      api.get<JobList>(
        `/v1/jobs?${queryString({
          for_candidate: candidate ?? "",
          tab: query.tab,
          q: query.q.trim(),
          location: query.location.trim(),
          job_type: query.job_type,
          ctc_min: query.ctc_min.trim(),
          eligible_only: query.eligible_only,
          page: query.page,
          page_size: query.page_size,
        })}`,
      ),
  });
}

export function useJob(id: string | undefined) {
  const candidate = useCandidateId();
  return useQuery({
    queryKey: m22Keys.job(candidate, id ?? ""),
    enabled: candidate !== null && Boolean(id),
    queryFn: () =>
      api.get<JobDetail>(`/v1/jobs/${id}?for_candidate=${encodeURIComponent(candidate ?? "")}`),
  });
}

/** Save or unsave. `saved` is the state to move TO. */
export function useSaveJob() {
  const qc = useQueryClient();
  const candidate = useCandidateId();
  return useMutation({
    mutationFn: ({ jobId, saved }: { jobId: string; saved: boolean }) => {
      const path = `/v1/jobs/${jobId}/save?candidate_id=${encodeURIComponent(candidate ?? "")}`;
      return saved ? api.put<void>(path) : api.del<void>(path);
    },
    onSuccess: () => {
      // Lists, the detail pane, the Saved tab and the reminders in the feed all read this.
      qc.invalidateQueries({ queryKey: ["m22", "jobs"] });
      qc.invalidateQueries({ queryKey: ["m22", "job"] });
      qc.invalidateQueries({ queryKey: ["m22", "updates"] });
    },
  });
}

export function useApply() {
  const qc = useQueryClient();
  const candidate = useCandidateId();
  return useMutation({
    mutationFn: ({
      jobId,
      resumeId,
      cohortConsent,
    }: {
      jobId: string;
      resumeId: string;
      cohortConsent: boolean;
    }) =>
      api.post<ApplyOut>(
        `/v1/jobs/${jobId}/apply?candidate_id=${encodeURIComponent(candidate ?? "")}`,
        { candidate_id: candidate, resume_id: resumeId, cohort_consent: cohortConsent },
      ),
    // On refusal too: a 409 "already applied" means the screen was out of date.
    onSettled: () => {
      qc.invalidateQueries({ queryKey: ["m22", "applications"] });
      qc.invalidateQueries({ queryKey: ["m22", "jobs"] });
      qc.invalidateQueries({ queryKey: ["m22", "job"] });
      qc.invalidateQueries({ queryKey: ["m22", "updates"] });
    },
  });
}

export function useMyApplications() {
  const candidate = useCandidateId();
  return useQuery({
    queryKey: m22Keys.applications(candidate),
    enabled: candidate !== null,
    queryFn: () =>
      api.get<ApplicationCard[]>(
        `/v1/applications/mine?candidate_id=${encodeURIComponent(candidate ?? "")}`,
      ),
  });
}

export function useWithdraw() {
  const qc = useQueryClient();
  const candidate = useCandidateId();
  return useMutation({
    mutationFn: (applicationId: string) =>
      patchJson<ApplicationStatusOut>(
        `/v1/applications/${applicationId}/withdraw?candidate_id=${encodeURIComponent(candidate ?? "")}`,
      ),
    // On refusal too ("status already changed"): the screen was out of date.
    onSettled: () => {
      qc.invalidateQueries({ queryKey: ["m22", "applications"] });
      qc.invalidateQueries({ queryKey: ["m22", "fit"] });
      qc.invalidateQueries({ queryKey: ["m22", "jobs"] });
      qc.invalidateQueries({ queryKey: ["m22", "job"] });
      qc.invalidateQueries({ queryKey: ["m22", "updates"] });
    },
  });
}

export function useFitAnalysis(applicationId: string | undefined) {
  const candidate = useCandidateId();
  return useQuery({
    queryKey: m22Keys.fit(candidate, applicationId ?? ""),
    enabled: candidate !== null && Boolean(applicationId),
    // This GET generates and STORES the analysis server-side (and may call a
    // language model), so it is fetched once and never refetched behind the
    // student's back. useWithdraw invalidates it when the application changes.
    staleTime: Infinity,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
    // A 409 (round not closed) or 503 is an answer to show, not something to retry.
    retry: false,
    queryFn: () =>
      api.get<FitAnalysis>(
        `/v1/applications/${applicationId}/fit-analysis?candidate_id=${encodeURIComponent(candidate ?? "")}`,
      ),
  });
}

export function useJobUpdates() {
  const candidate = useCandidateId();
  return useQuery({
    queryKey: m22Keys.updates(candidate),
    enabled: candidate !== null,
    queryFn: () =>
      api.get<FeedItem[]>(`/v1/job-updates?candidate_id=${encodeURIComponent(candidate ?? "")}`),
  });
}

/** The student's resumes, from M01, newest first. */
export function useMyResumes() {
  const candidate = useCandidateId();
  return useQuery({
    queryKey: m22Keys.resumes(candidate),
    enabled: candidate !== null,
    queryFn: () => api.get<ResumeSummary[]>(`/v1/resumes/candidate/${candidate}`),
  });
}

/* ------------------------------------------------------------------ */
/*  Officer side                                                       */
/* ------------------------------------------------------------------ */

/**
 * A refusal that carries the backend's whole body. The 422 for "M02 read the
 * criteria differently" lists what differed in `mismatches`, and `@ai/core`'s
 * `ApiError` keeps only `detail`. It IS an `ApiError`, so `errorText` and any
 * `instanceof ApiError` check keep working.
 */
export class JobRefusalError extends ApiError {
  constructor(
    status: number,
    detail: string,
    readonly mismatches: string[],
  ) {
    super(status, detail);
    this.name = "JobRefusalError";
  }
}

/** The mismatch lines of a refused posting, or [] for any other error. */
export function mismatchesOf(error: unknown): string[] {
  return error instanceof JobRefusalError ? error.mismatches : [];
}

/** JSON request for the officer endpoints; same headers as `api`, richer errors. */
async function officerRequest<T>(method: string, path: string, body?: unknown): Promise<T> {
  const response = await fetch(`${import.meta.env.VITE_API_BASE ?? ""}${path}`, {
    method,
    headers: { "Content-Type": "application/json", ...sessionHeaders() },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    let detail = response.statusText;
    let mismatches: string[] = [];
    try {
      const parsed = await response.json();
      if (typeof parsed.detail === "string") detail = parsed.detail;
      else if (Array.isArray(parsed.detail)) detail = "Some of the fields are not valid.";
      if (Array.isArray(parsed.mismatches)) mismatches = parsed.mismatches.map(String);
    } catch {
      /* non-JSON error body: keep the status text */
    }
    throw new JobRefusalError(response.status, detail, mismatches);
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

/** Staff-only queries stay off for a student, so no request is made on their behalf. */
function useIsStaff(): boolean {
  return isStaff(useSession());
}

export function useApplicants(jobId: string | undefined) {
  const staff = useIsStaff();
  return useQuery({
    queryKey: m22Keys.applicants(jobId ?? ""),
    enabled: staff && Boolean(jobId),
    queryFn: () => officerRequest<Applicant[]>("GET", `/v1/jobs/${jobId}/applicants`),
  });
}

/** The officer's own list and read of postings (cell-wide, newest first). */
export function useOfficerJobs() {
  const staff = useIsStaff();
  return useQuery({
    queryKey: m22Keys.officerJobs(),
    enabled: staff,
    queryFn: () => officerRequest<OfficerJob[]>("GET", "/v1/officer/jobs"),
  });
}

export function useOfficerJob(jobId: string | undefined) {
  const staff = useIsStaff();
  return useQuery({
    queryKey: m22Keys.officerJob(jobId ?? ""),
    enabled: staff && Boolean(jobId),
    // A 404 is an answer ("no such posting"), not something to retry.
    retry: false,
    queryFn: () => officerRequest<OfficerJob>("GET", `/v1/officer/jobs/${jobId}`),
  });
}

function invalidateAfterJobChange(qc: ReturnType<typeof useQueryClient>) {
  return Promise.all([
    qc.invalidateQueries({ queryKey: ["m22", "jobs"] }),
    qc.invalidateQueries({ queryKey: ["m22", "job"] }),
    qc.invalidateQueries({ queryKey: ["m22", "updates"] }),
    qc.invalidateQueries({ queryKey: m22Keys.officerJobs() }),
    qc.invalidateQueries({ queryKey: ["m22", "officer-job"] }),
  ]);
}

export function usePostJob() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (body: JobIn) => officerRequest<PostedJob>("POST", "/v1/jobs", body),
    onSettled: () => invalidateAfterJobChange(qc),
  });
}

export function useCloseJob() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (jobId: string) => officerRequest<PostedJob>("POST", `/v1/jobs/${jobId}/close`),
    onSettled: () => invalidateAfterJobChange(qc),
  });
}

export function useCloseRound() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (jobId: string) =>
      officerRequest<PostedJob>("POST", `/v1/jobs/${jobId}/close-round`),
    onSettled: () =>
      Promise.all([
        invalidateAfterJobChange(qc),
        qc.invalidateQueries({ queryKey: ["m22", "fit"] }),
      ]),
  });
}

export function useSetApplicationStatus(jobId: string | undefined) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ applicationId, status }: { applicationId: string; status: ApplicationStatus }) =>
      officerRequest<ApplicationStatusOut>("PATCH", `/v1/applications/${applicationId}/status`, {
        status,
      }),
    // On refusal too: a 409 means the list on screen was out of date.
    // Returned, so the mutation stays pending until the refetch lands.
    onSettled: () =>
      Promise.all([
        qc.invalidateQueries({ queryKey: m22Keys.applicants(jobId ?? "") }),
        qc.invalidateQueries({ queryKey: ["m22", "applications"] }),
        qc.invalidateQueries({ queryKey: ["m22", "updates"] }),
        qc.invalidateQueries({ queryKey: m22Keys.officerJobs() }),
        qc.invalidateQueries({ queryKey: ["m22", "officer-job"] }),
      ]),
  });
}

export function usePostJobUpdate() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ jobId, text }: { jobId: string; text: string }) =>
      officerRequest<PostedUpdate>("POST", `/v1/jobs/${jobId}/updates`, { text }),
    onSettled: () => qc.invalidateQueries({ queryKey: ["m22", "updates"] }),
  });
}
