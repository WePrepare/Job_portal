/** Apply: pick a resume, decide about the anonymous-statistics consent, send. */

import { useEffect, useId, useState } from "react";
import { Link } from "react-router-dom";

import { Icon } from "@ai/core";

import { errorText, useApply, useMyResumes } from "../api";
import { dateText } from "../lib/format";
import { Modal } from "../ui/Modal";
import type { JobCard } from "../types";

export const CONSENT_LABEL =
  "Let my resume be included in anonymous statistics for this job, and show me how my profile compares.";

export function ApplyDialog({
  job,
  onClose,
  onApplied,
}: {
  job: Pick<JobCard, "id" | "title" | "company_name">;
  onClose: () => void;
  onApplied: () => void;
}) {
  const headingId = useId();
  const selectId = useId();
  const consentId = useId();
  const resumes = useMyResumes();
  const apply = useApply();

  const [resumeId, setResumeId] = useState("");
  // Unticked by default: consent is something the student gives, never assumed.
  const [consent, setConsent] = useState(false);

  // Preselect the resume M01 marks active: applications are checked against it. Fall back
  // to the newest (the list is newest-first) when none is marked.
  const list = resumes.data ?? [];
  useEffect(() => {
    if (!resumeId && list.length > 0) {
      setResumeId((list.find((resume) => resume.is_active) ?? list[0]!).id);
    }
  }, [list, resumeId]);

  const submit = () => {
    apply.mutate(
      { jobId: job.id, resumeId, cohortConsent: consent },
      { onSuccess: onApplied },
    );
  };

  return (
    <Modal open onClose={onClose} labelledBy={headingId} dismissable={!apply.isPending}>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          if (resumeId && !apply.isPending) submit();
        }}
        className="p-6"
      >
        <div className="flex items-start justify-between gap-3">
          <div className="min-w-0">
            <h2 id={headingId} className="text-section font-semibold tracking-tight text-ink">
              Apply to {job.title}
            </h2>
            <p className="mt-0.5 text-sm text-ink-soft">{job.company_name}</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={apply.isPending}
            data-modal-close
            aria-label="Close"
            className="grid h-8 w-8 shrink-0 place-items-center rounded-lg text-ink-faint hover:bg-surface-sunken"
          >
            <Icon name="close" size={16} />
          </button>
        </div>

        <fieldset className="mt-5">
          <legend className="flex items-center gap-3">
            <span className="grid h-10 w-10 shrink-0 place-items-center rounded-xl bg-brand-soft text-brand">
              <Icon name="document" size={20} />
            </span>
            <span>
              <span className="block text-base font-semibold text-ink">Resume to send</span>
              <span className="block text-sm text-ink-soft">
                Choose a resume from your profile to send with your application.
              </span>
            </span>
          </legend>
          {resumes.isLoading ? (
            <p className="mt-3 text-sm text-ink-soft">Loading your resumes&hellip;</p>
          ) : resumes.error ? (
            <p role="alert" className="mt-3 text-sm text-contested">
              {errorText(resumes.error)}
            </p>
          ) : list.length === 0 ? (
            <p className="mt-3 text-sm text-ink-soft">
              You don't have a resume on file yet.{" "}
              <Link to="/resume" className="font-medium text-brand hover:underline">
                Add your resume
              </Link>{" "}
              and then come back to apply.
            </p>
          ) : (
            <div className="mt-3 max-h-64 space-y-2 overflow-y-auto pr-0.5">
              {list.map((resume, index) => {
                const selected = resume.id === resumeId;
                return (
                  <label
                    key={resume.id}
                    className={`flex cursor-pointer items-center gap-3 rounded-xl border px-3 py-3 transition-colors focus-within:ring-2 focus-within:ring-brand/40 ${
                      selected
                        ? "border-brand bg-brand-soft"
                        : "border-line bg-surface hover:bg-surface-sunken"
                    }`}
                  >
                    <input
                      type="radio"
                      name={selectId}
                      value={resume.id}
                      checked={selected}
                      onChange={() => setResumeId(resume.id)}
                      data-autofocus={selected ? true : undefined}
                      className="sr-only"
                    />
                    <span
                      aria-hidden="true"
                      className={`grid h-5 w-5 shrink-0 place-items-center rounded-full border-2 ${
                        selected ? "border-brand" : "border-line"
                      }`}
                    >
                      {selected && <span className="h-2.5 w-2.5 rounded-full bg-brand" />}
                    </span>
                    <span
                      aria-hidden="true"
                      className="grid h-10 w-10 shrink-0 place-items-center rounded-lg border border-line bg-surface text-brand"
                    >
                      <Icon name="document" size={18} />
                    </span>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-sm font-semibold text-ink">
                        {resume.filename ?? "Untitled resume"}
                      </span>
                      <span className="block text-xs text-ink-soft">
                        Added {dateText(resume.created_at)}
                        {resume.page_count > 0 &&
                          ` · ${resume.page_count} ${resume.page_count === 1 ? "page" : "pages"}`}
                      </span>
                    </span>
                    {(resume.is_active || index === 0) && (
                      <span className="inline-flex shrink-0 items-center gap-1 rounded-full border border-brand/30 bg-surface px-2.5 py-1 text-xs font-medium text-brand">
                        <Icon name="sparkles" size={12} />
                        {resume.is_active ? "Active" : "Most recent"}
                      </span>
                    )}
                  </label>
                );
              })}
            </div>
          )}
        </fieldset>

        <label
          htmlFor={consentId}
          className="mt-4 flex cursor-pointer items-start gap-3 rounded-xl border border-line bg-surface-sunken p-3 focus-within:ring-2 focus-within:ring-brand/40"
        >
          <input
            id={consentId}
            type="checkbox"
            checked={consent}
            onChange={(event) => setConsent(event.target.checked)}
            className="mt-1 h-4 w-4 shrink-0 accent-brand"
          />
          <span className="grid h-10 w-10 shrink-0 place-items-center rounded-lg bg-brand-soft text-brand">
            <Icon name="chart" size={18} />
          </span>
          <span className="min-w-0">
            <span className="block text-sm font-medium text-ink">{CONSENT_LABEL}</span>
            <span className="mt-1 block text-xs text-ink-soft">
              You can still apply without ticking this. If you don't, you'll see a comparison with
              the job's requirements only.
            </span>
          </span>
        </label>

        <p className="mt-3 text-xs text-ink-soft">
          The placement cell sees whether you meet the job's eligibility rules, and the grade,
          branch and batch read from your resume.
        </p>

        <div aria-live="polite" className="mt-4 min-h-5">
          {apply.error && (
            <p role="alert" className="text-sm text-contested">
              {errorText(apply.error)}
            </p>
          )}
        </div>

        <div className="mt-2 flex justify-end gap-2">
          <button
            type="button"
            onClick={onClose}
            disabled={apply.isPending}
            className="rounded-lg border border-line bg-surface px-4 py-2 text-sm font-medium text-ink hover:bg-surface-sunken"
          >
            Cancel
          </button>
          <button
            type="submit"
            disabled={!resumeId || apply.isPending}
            className="rounded-lg bg-brand px-5 py-2 text-sm font-medium text-on-brand hover:bg-brand-hover disabled:cursor-not-allowed disabled:opacity-50"
          >
            {apply.isPending ? "Applying…" : "Apply"}
          </button>
        </div>
      </form>
    </Modal>
  );
}
