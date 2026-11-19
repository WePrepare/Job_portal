/** Labels and small formatters shared by the Jobs components. */

import type { JobCard, JobType, WorkMode } from "../types";

export const JOB_TYPE_LABEL: Record<JobType, string> = {
  full_time: "Full-time",
  internship: "Internship",
  internship_ppo: "Internship + PPO",
};

export const WORK_MODE_LABEL: Record<WorkMode, string> = {
  on_site: "On-site",
  hybrid: "Hybrid",
  remote: "Remote",
};

const lpa = (n: number) => `${Number.isInteger(n) ? n : n.toFixed(1)}`;

/** "12-18 LPA", "12 LPA" or "Up to 18 LPA"; null when the posting has no CTC. */
export function ctcText(job: Pick<JobCard, "ctc_min_lpa" | "ctc_max_lpa">): string | null {
  const { ctc_min_lpa: low, ctc_max_lpa: high } = job;
  if (low != null && high != null) {
    return low === high ? `${lpa(low)} LPA` : `${lpa(low)}\u2013${lpa(high)} LPA`;
  }
  if (high != null) return `Up to ${lpa(high)} LPA`;
  if (low != null) return `From ${lpa(low)} LPA`;
  return null;
}

/** "40,000 / month"; null when there is no stipend. */
export function stipendText(job: Pick<JobCard, "stipend_monthly">): string | null {
  return job.stipend_monthly == null
    ? null
    : `${job.stipend_monthly.toLocaleString("en-IN")} / month`;
}

/** What a job pays, in one line, for the list card. */
export function payText(job: JobCard): string {
  const parts = [ctcText(job), stipendText(job)].filter((p): p is string => p !== null);
  return parts.length > 0 ? parts.join(" \u00b7 ") : "Pay not listed";
}

/** "12 Nov": a short date for a feed. */
export function shortDay(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

export function dateText(iso: string): string {
  return new Date(iso).toLocaleDateString(undefined, {
    day: "numeric",
    month: "short",
    year: "numeric",
  });
}

/** True once the application window has shut, by status or by the clock. */
export function isClosed(job: Pick<JobCard, "status" | "deadline">): boolean {
  return job.status !== "open" || new Date(job.deadline).getTime() <= Date.now();
}

export function deadlineText(job: Pick<JobCard, "status" | "deadline">): string {
  return isClosed(job) ? `Closed ${dateText(job.deadline)}` : `Apply by ${dateText(job.deadline)}`;
}

/** A resume's label in a picker: its file name and when it was added. */
export function resumeLabel(resume: { filename: string | null; created_at: string }): string {
  return `${resume.filename ?? "Untitled resume"} \u00b7 added ${dateText(resume.created_at)}`;
}
