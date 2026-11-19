/** Post a job (placement staff): the posting, and the eligibility rules M02 must read the same way. */

import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { Icon, PageHeader, isStaff, useSession } from "@ai/core";

import { errorText, mismatchesOf, usePostJob } from "../api";
import {
  EMPTY_FORM,
  toJobIn,
  validateJobForm,
  type JobFormState,
} from "../lib/jobForm";
import { JOB_TYPE_LABEL, WORK_MODE_LABEL } from "../lib/format";
import type { JobType, WorkMode } from "../types";
import { EligibilityFields } from "./EligibilityFields";
import { FormField, fieldClass } from "./FormField";
import { StaffOnly } from "./StaffOnly";

export function PostJobPage() {
  const staff = isStaff(useSession());
  const navigate = useNavigate();
  const post = usePostJob();
  const [form, setForm] = useState<JobFormState>(EMPTY_FORM);
  const [submitted, setSubmitted] = useState(false);
  /** Counts refused attempts, so focus moves to the first bad field after each one. */
  const [invalidAttempts, setInvalidAttempts] = useState(0);
  const refusalRef = useRef<HTMLDivElement>(null);

  const change = (patch: Partial<JobFormState>) => {
    if (post.isError) post.reset(); // the old refusal is about the old answers
    setForm((current) => ({ ...current, ...patch }));
  };
  const allErrors = validateJobForm(form);
  // Messages appear once the officer has tried to submit, then follow every keystroke.
  const errors = submitted ? allErrors : {};
  const mismatches = mismatchesOf(post.error);

  // A refusal is the thing to read next: move focus to it.
  useEffect(() => {
    if (post.error) refusalRef.current?.focus();
  }, [post.error]);

  useEffect(() => {
    if (invalidAttempts > 0) {
      document.querySelector<HTMLElement>("form [aria-invalid='true']")?.focus();
    }
  }, [invalidAttempts]);

  if (!staff) return <StaffOnly />;

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    setSubmitted(true);
    // Recomputed now, not taken from the last render: a near-future deadline may have passed.
    const current = validateJobForm(form);
    if (Object.keys(current).length > 0) {
      setInvalidAttempts((n) => n + 1);
      return;
    }
    post.mutate(toJobIn(form), {
      onSuccess: (job) =>
        navigate(`/jobs/${job.id}/applicants`),
    });
  };

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader
        title="Post a job"
        subtitle="Students see it as soon as it is posted."
        actions={
          <Link to="/jobs/manage" className="inline-flex items-center gap-1.5 text-sm font-medium text-brand">
            <Icon name="arrowLeft" size={14} /> All jobs
          </Link>
        }
      />
      <form onSubmit={submit} noValidate className="mt-6 space-y-5">
        <fieldset className="panel min-w-0 p-4 sm:p-5">
          <legend className="px-1 text-section font-semibold tracking-tight text-ink">
            The job
          </legend>
          <p className="mt-1 text-sm text-ink-soft">
            Fields marked <span aria-hidden className="text-contested">*</span>
            <span className="sr-only">with an asterisk</span> are required.
          </p>
          <div className="mt-4 grid gap-4 sm:grid-cols-2">
            <FormField label="Company name" required error={errors.company}>
              <input
                type="text"
                value={form.company}
                onChange={(e) => change({ company: e.target.value })}
                className={fieldClass}
              />
            </FormField>
            <FormField label="Job title" required error={errors.title}>
              <input
                type="text"
                value={form.title}
                onChange={(e) => change({ title: e.target.value })}
                className={fieldClass}
              />
            </FormField>
            <FormField label="Job type" required>
              <select
                value={form.jobType}
                onChange={(e) => change({ jobType: e.target.value as JobType })}
                className={fieldClass}
              >
                {(Object.keys(JOB_TYPE_LABEL) as JobType[]).map((type) => (
                  <option key={type} value={type}>
                    {JOB_TYPE_LABEL[type]}
                  </option>
                ))}
              </select>
            </FormField>
            <FormField label="Work mode" required>
              <select
                value={form.workMode}
                onChange={(e) => change({ workMode: e.target.value as WorkMode })}
                className={fieldClass}
              >
                {(Object.keys(WORK_MODE_LABEL) as WorkMode[]).map((mode) => (
                  <option key={mode} value={mode}>
                    {WORK_MODE_LABEL[mode]}
                  </option>
                ))}
              </select>
            </FormField>
            <FormField label="Location" required error={errors.location}>
              <input
                type="text"
                value={form.location}
                onChange={(e) => change({ location: e.target.value })}
                className={fieldClass}
              />
            </FormField>
            <FormField label="Batch year" error={errors.batch} hint="The graduating batch this posting is for.">
              <input
                type="number"
                min={2000}
                max={2100}
                inputMode="numeric"
                value={form.batch}
                onChange={(e) => change({ batch: e.target.value })}
                className={fieldClass}
              />
            </FormField>
            <FormField label="Minimum CTC (LPA)" error={errors.ctcMin}>
              <input
                type="number"
                min={0}
                step="any"
                inputMode="decimal"
                value={form.ctcMin}
                onChange={(e) => change({ ctcMin: e.target.value })}
                className={fieldClass}
              />
            </FormField>
            <FormField label="Maximum CTC (LPA)" error={errors.ctcMax}>
              <input
                type="number"
                min={0}
                step="any"
                inputMode="decimal"
                value={form.ctcMax}
                onChange={(e) => change({ ctcMax: e.target.value })}
                className={fieldClass}
              />
            </FormField>
            <FormField label="Monthly stipend" error={errors.stipend} hint="In rupees, for internships.">
              <input
                type="number"
                min={0}
                inputMode="numeric"
                value={form.stipend}
                onChange={(e) => change({ stipend: e.target.value })}
                className={fieldClass}
              />
            </FormField>
            <FormField
              label="Application deadline"
              required
              error={errors.deadline}
              hint="In your local time."
            >
              <input
                type="datetime-local"
                value={form.deadline}
                onChange={(e) => change({ deadline: e.target.value })}
                className={fieldClass}
              />
            </FormField>
          </div>
          <div className="mt-4">
            <FormField
              label="Description"
              required
              error={errors.description}
              hint="Responsibilities, skills and anything students should know. M02 reads this."
            >
              <textarea
                rows={8}
                value={form.description}
                onChange={(e) => change({ description: e.target.value })}
                className={fieldClass}
              />
            </FormField>
          </div>
        </fieldset>

        <EligibilityFields form={form} errors={errors} onChange={change} />

        <div ref={refusalRef} tabIndex={-1} className="outline-none">
          {post.error && (
            <div
              role="alert"
              className="break-words rounded-lg border border-contested-line bg-contested-soft p-3 text-sm text-contested"
            >
              <p className="font-medium">{errorText(post.error)}</p>
              {mismatches.length > 0 && (
                <>
                  <ul className="mt-1.5 list-disc space-y-0.5 pl-5">
                    {mismatches.map((line) => (
                      <li key={line}>{line}</li>
                    ))}
                  </ul>
                  <p className="mt-1.5 text-ink-soft">
                    Your answers are still here. Change the rule or the description so they agree,
                    then post again.
                  </p>
                </>
              )}
            </div>
          )}
        </div>

        <div className="flex flex-wrap items-center justify-end gap-3">
          {submitted && Object.keys(allErrors).length > 0 && (
            <p className="text-sm text-contested">Fix the fields marked above to continue.</p>
          )}
          <button
            type="submit"
            disabled={post.isPending}
            className="rounded-lg bg-brand px-5 py-2 text-sm font-medium text-on-brand hover:bg-brand-hover disabled:cursor-not-allowed disabled:opacity-55"
          >
            {post.isPending ? "Posting…" : "Post job"}
          </button>
        </div>
      </form>
    </div>
  );
}
