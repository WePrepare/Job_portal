/** The detail pane: one job, its eligibility, and what to do next. */

import { useState } from "react";
import { Link } from "react-router-dom";

import { ErrorNote, Icon, SkeletonRows } from "@ai/core";

import { errorText, useJob, useMyApplications, useSaveJob } from "../api";
import {
  JOB_TYPE_LABEL,
  WORK_MODE_LABEL,
  ctcText,
  deadlineText,
  isClosed,
  stipendText,
} from "../lib/format";
import { Tabs } from "../ui/Tabs";
import type { JobDetail as JobDetailData } from "../types";
import { EligibilityChip, FitChip, Tag, failedReasons } from "./Chips";

type DetailTab = "overview" | "hiring" | "company";

function Fact({ label, value }: { label: string; value: string | null }) {
  if (value === null) return null;
  return (
    <div>
      <dt className="text-xs text-ink-faint">{label}</dt>
      <dd className="text-sm font-medium text-ink" data-numeric>
        {value}
      </dd>
    </div>
  );
}

function EligibilityPanel({ job }: { job: JobDetailData }) {
  if (job.eligibility === "eligible") {
    return (
      <div className="rounded-lg border border-confirmed-line bg-confirmed-soft p-3 text-sm text-confirmed">
        <p className="flex items-center gap-2 font-medium">
          <Icon name="checkCircle" size={16} /> You're eligible to apply
        </p>
      </div>
    );
  }
  if (job.eligibility === "not_eligible") {
    const reasons = failedReasons(job);
    return (
      <div className="rounded-lg border border-contested-line bg-contested-soft p-3 text-sm text-contested">
        <p className="flex items-center gap-2 font-medium">
          <Icon name="alert" size={16} /> You're not eligible for this job
        </p>
        {reasons.length > 0 && (
          <ul className="mt-1.5 list-disc space-y-0.5 pl-9">
            {reasons.map((reason) => (
              <li key={reason}>{reason}</li>
            ))}
          </ul>
        )}
      </div>
    );
  }
  return (
    <div className="rounded-lg border border-line bg-surface-sunken p-3 text-sm text-ink-soft">
      <p className="flex items-center gap-2 font-medium text-ink">
        <Icon name="info" size={16} /> We can't check this yet
      </p>
      {job.eligibility_note && <p className="mt-1.5 pl-6">{job.eligibility_note}</p>}
      <Link to="/resume" className="mt-1.5 inline-block pl-6 font-medium text-brand hover:underline">
        Add or update your resume
      </Link>
    </div>
  );
}

function TabBody({ tab, job }: { tab: DetailTab; job: JobDetailData }) {
  if (tab === "overview") {
    return job.description.trim() ? (
      <p className="whitespace-pre-line text-sm leading-relaxed text-ink-soft">{job.description}</p>
    ) : (
      <p className="text-sm text-ink-soft">The placement cell hasn't added a description yet.</p>
    );
  }
  if (tab === "hiring") {
    return (
      <p className="text-sm text-ink-soft">
        The placement cell hasn't added hiring-process details yet.
      </p>
    );
  }
  return (
    <div className="space-y-2 text-sm text-ink-soft">
      <p>The placement cell hasn't added company details yet.</p>
      {job.company_id && (
        <Link
          to={`/companies/${encodeURIComponent(job.company_id)}`}
          className="inline-flex items-center gap-1.5 font-medium text-brand hover:underline"
        >
          See what {job.company_name} asks <Icon name="arrowRight" size={14} />
        </Link>
      )}
    </div>
  );
}

export function JobDetail({
  jobId,
  onApply,
}: {
  jobId: string | undefined;
  /** Opens the apply dialog for this job. */
  onApply: (job: JobDetailData) => void;
}) {
  const { data: job, isLoading, error, refetch } = useJob(jobId);
  const applications = useMyApplications();
  const save = useSaveJob();
  const [tab, setTab] = useState<DetailTab>("overview");

  if (!jobId) {
    return <div className="panel p-6 text-sm text-ink-soft">Select a job to see its details.</div>;
  }
  if (isLoading) return <SkeletonRows label="Loading the job" rows={5} />;
  if (error || !job) {
    return (
      <ErrorNote message={errorText(error)} onRetry={() => refetch()} />
    );
  }

  const applied = (applications.data ?? []).find(
    (a) => a.job.id === job.id && a.status !== "withdrawn",
  );
  const closed = isClosed(job);
  const applyLabel = applied ? "Applied" : closed ? "Closed" : "Apply";
  const prepLink =
    "inline-flex items-center gap-1.5 rounded-lg border border-line bg-surface px-3 py-2 text-sm font-medium text-ink hover:bg-surface-sunken";

  return (
    <article className="panel p-5" aria-label={`${job.title} at ${job.company_name}`}>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-sm font-medium text-ink-soft">{job.company_name}</p>
          <h2 className="mt-0.5 text-section font-semibold tracking-tight text-ink">{job.title}</h2>
        </div>
        <button
          type="button"
          onClick={() => save.mutate({ jobId: job.id, saved: !job.saved })}
          disabled={save.isPending}
          aria-pressed={job.saved}
          aria-label={job.saved ? "Remove from saved jobs" : "Save this job"}
          className={`grid h-9 w-9 shrink-0 place-items-center rounded-lg border border-line hover:bg-surface-sunken ${
            job.saved ? "text-brand" : "text-ink-faint"
          }`}
        >
          <Icon name="star" size={18} fill={job.saved ? "currentColor" : "none"} />
        </button>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-1.5">
        <Tag>{JOB_TYPE_LABEL[job.job_type]}</Tag>
        {job.batch != null && <Tag>Batch {job.batch}</Tag>}
        <FitChip fit={job.fit} />
        <EligibilityChip job={job} />
      </div>
      {save.error && (
        <p role="alert" className="mt-2 text-sm text-contested">
          {errorText(save.error)}
        </p>
      )}

      <dl className="mt-4 grid grid-cols-2 gap-x-4 gap-y-3 sm:grid-cols-3">
        <Fact label="CTC" value={ctcText(job)} />
        <Fact label="Stipend" value={stipendText(job)} />
        <Fact label="Location" value={job.location || null} />
        <Fact label="Work mode" value={WORK_MODE_LABEL[job.work_mode]} />
        <Fact label="Batch" value={job.batch != null ? String(job.batch) : null} />
      </dl>

      <div className="mt-4 flex flex-wrap items-center gap-3">
        <button
          type="button"
          onClick={() => onApply(job)}
          disabled={closed || Boolean(applied)}
          className="rounded-lg bg-brand px-5 py-2 text-sm font-medium text-on-brand hover:bg-brand-hover disabled:cursor-not-allowed disabled:opacity-50"
        >
          {applyLabel}
        </button>
        <span className="text-sm text-ink-soft" data-numeric>
          {deadlineText(job)}
        </span>
      </div>

      <div className="mt-5">
        <EligibilityPanel job={job} />
      </div>

      <div className="mt-5">
        <Tabs
          label="Job sections"
          idBase="job-detail"
          value={tab}
          onChange={setTab}
          tabs={[
            { id: "overview", label: "Overview" },
            { id: "hiring", label: "Hiring process" },
            { id: "company", label: "Company" },
          ]}
        />
        <div
          role="tabpanel"
          id="job-detail-panel"
          aria-labelledby={`job-detail-tab-${tab}`}
          className="pt-4"
        >
          <TabBody tab={tab} job={job} />
        </div>
      </div>

      <section aria-label="Prepare for this job" className="mt-6 border-t border-line pt-4">
        <h3 className="text-sm font-semibold text-ink">Prepare for this job</h3>
        <div className="mt-2 flex flex-wrap gap-2">
          <Link to="/jd" className={prepLink}>
            <Icon name="listChecks" size={15} /> Skills coverage plan
          </Link>
          <Link to="/mock" className={prepLink}>
            <Icon name="mic" size={15} /> Mock interview
          </Link>
          {job.company_id && (
            <Link to={`/companies/${encodeURIComponent(job.company_id)}`} className={prepLink}>
              <Icon name="building" size={15} /> About {job.company_name}
            </Link>
          )}
        </div>
      </section>
    </article>
  );
}
