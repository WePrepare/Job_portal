import { Icon } from "@ai/core";

import type { Eligibility, Fit, JobCard } from "../types";

const base =
  "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[0.6875rem] font-medium";

/** What the student's resume fits, as a percentage; "—" when it cannot be measured. */
export function FitChip({ fit }: { fit: Fit | null }) {
  const score = fit?.score ?? null;
  const detail = fit
    ? [
        fit.matched.length > 0 ? `Matches: ${fit.matched.join(", ")}` : null,
        fit.missing.length > 0 ? `Missing: ${fit.missing.join(", ")}` : null,
        fit.basis,
      ]
        .filter(Boolean)
        .join(". ")
    : "We haven't read this posting's skills yet.";
  return (
    <span
      className={`${base} border-line bg-surface-sunken text-ink-soft`}
      title={detail}
      aria-label={score === null ? "Fit not available" : `${score} percent fit`}
    >
      <Icon name="target" size={12} />
      <span data-numeric>{score === null ? "\u2014" : `${score}% fit`}</span>
    </span>
  );
}

/** Three states: eligible, not eligible, and "check your resume" for unassessed. */
export function EligibilityChip({ job }: { job: Pick<JobCard, "eligibility"> }) {
  const state: Eligibility = job.eligibility;
  if (state === "eligible") {
    return (
      <span className={`${base} border-confirmed-line bg-confirmed-soft text-confirmed`}>
        <Icon name="checkCircle" size={12} /> Eligible
      </span>
    );
  }
  if (state === "not_eligible") {
    return (
      <span className={`${base} border-contested-line bg-contested-soft text-contested`}>
        <Icon name="alert" size={12} /> Not eligible
      </span>
    );
  }
  return (
    <span className={`${base} border-line bg-surface-sunken text-ink-soft`}>
      <Icon name="info" size={12} /> Check your resume
    </span>
  );
}

export function Tag({ children }: { children: React.ReactNode }) {
  return (
    <span className="rounded-md bg-surface-sunken px-2 py-0.5 text-xs text-ink-soft">{children}</span>
  );
}

/** The failing verdicts' sentences, for a "not eligible" card or panel. */
export function failedReasons(job: Pick<JobCard, "verdicts">): string[] {
  return job.verdicts
    .filter((v) => v.state === "fails")
    .map((v) => String(v.detail ?? v.criterion));
}
