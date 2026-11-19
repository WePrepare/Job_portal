/**
 * How your profile compares: the job's requirements against your resume and,
 * if you chose to share yours, anonymous results from shortlisted applicants.
 * It describes a comparison and next steps. It never claims to know the
 * company's reason.
 */

import { Link, useParams } from "react-router-dom";

import { ApiError, ErrorNote, Icon, PageHeader, SkeletonRows } from "@ai/core";

import { errorText, useCandidateId, useFitAnalysis } from "../api";
import type { FitGap } from "../types";
import { SignInNeeded } from "./SignInNeeded";

const NEXT_STEP: Record<string, { to: string; label: string }> = {
  practise: { to: "/mock", label: "Practise this" },
  rewrite: { to: "/resume", label: "Rewrite this on your resume" },
  learn: { to: "/skills", label: "Learn this" },
};

function Gap({ gap }: { gap: FitGap }) {
  const step = NEXT_STEP[gap.next_step];
  return (
    <li className="panel flex flex-wrap items-center justify-between gap-3 p-4">
      <div className="min-w-0">
        <p className="font-medium text-ink">{gap.label}</p>
        {gap.shortlisted_rate !== null && (
          <p className="mt-0.5 text-sm text-ink-soft" data-numeric>
            {gap.shortlisted_rate}% of shortlisted applicants who shared their profile showed this
          </p>
        )}
      </div>
      {step && (
        <Link
          to={step.to}
          className="inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface px-3 py-2 text-sm font-medium text-ink hover:bg-surface-sunken"
        >
          {step.label} <Icon name="arrowRight" size={14} />
        </Link>
      )}
    </li>
  );
}

export function FitAnalysisPage() {
  const { applicationId } = useParams();
  const candidate = useCandidateId();
  const fit = useFitAnalysis(applicationId);
  const error = fit.error;
  // A refusal the backend explains in a sentence is an answer, not a crash.
  const calm = error instanceof ApiError && (error.status === 409 || error.status === 503);
  const back = (
    <Link to="/applications" className="inline-flex items-center gap-1.5 text-sm font-medium text-brand">
      <Icon name="arrowLeft" size={14} /> My applications
    </Link>
  );

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader
        title="How your profile compares"
        subtitle="This compares your profile with the job's requirements and, if you chose to share yours, with anonymous results from shortlisted applicants. It is not the company's reason."
        actions={back}
      />

      {/* Only this short line is announced; the result itself is not re-read. */}
      <p role="status" aria-live="polite" className="sr-only">
        {candidate === null
          ? ""
          : fit.isLoading
            ? "Preparing your comparison"
            : error
              ? calm
                ? "Not available" // the sentence itself is shown once, in the page body
                : errorText(error)
              : fit.data
                ? "Analysis ready"
                : ""}
      </p>

      <div className="mt-6">
        {candidate === null ? (
          <SignInNeeded />
        ) : fit.isLoading ? (
          <SkeletonRows label="Preparing your comparison" rows={4} />
        ) : calm ? (
          <div className="panel p-5">
            <p className="text-sm text-ink-soft">{errorText(error)}</p>
            <div className="mt-3">{back}</div>
          </div>
        ) : error ? (
          <ErrorNote message={errorText(error)} onRetry={() => fit.refetch()} />
        ) : fit.data ? (
          <div className="space-y-6">
            <section aria-label="Compatibility" className="panel p-5">
              <p className="text-xs font-medium text-ink-faint">Compatibility</p>
              {fit.data.compatibility === null ? (
                <>
                  <p className="mt-1 text-display font-semibold tracking-tight text-ink-faint">
                    &mdash;
                  </p>
                  <p className="mt-1 text-sm text-ink-soft">
                    We couldn't compute a score from your resume yet.
                  </p>
                </>
              ) : (
                <p className="mt-1 text-display font-semibold tracking-tight text-ink" data-numeric>
                  {fit.data.compatibility}%
                </p>
              )}
              {/* The summary often already says this; do not say it twice. */}
              {fit.data.note && !(fit.data.summary ?? "").includes(fit.data.note) && (
                <p className="mt-2 text-sm text-ink-soft">{fit.data.note}</p>
              )}
            </section>

            {(fit.data.summary ?? "") !== "" && (
              <section aria-label="Summary">
                <p className="whitespace-pre-line text-answer text-ink">{fit.data.summary}</p>
              </section>
            )}

            {fit.data.gaps.length > 0 && (
              <section aria-labelledby="gaps-heading">
                <h2 id="gaps-heading" className="text-section font-semibold tracking-tight text-ink">
                  Where to focus first
                </h2>
                <ol className="mt-3 space-y-3">
                  {fit.data.gaps.map((gap) => (
                    <Gap key={gap.label} gap={gap} />
                  ))}
                </ol>
              </section>
            )}
          </div>
        ) : null}
      </div>
    </div>
  );
}
