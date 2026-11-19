/** My postings (placement staff): every job in the cell, newest first, with where each one stands. */

import { Link } from "react-router-dom";

import { EmptyState, ErrorNote, PageHeader, SkeletonRows, isStaff, useSession } from "@ai/core";

import { errorText, useOfficerJobs } from "../api";
import { JOB_TYPE_LABEL, dateText } from "../lib/format";
import type { OfficerJob } from "../types";
import { StaffOnly } from "./StaffOnly";

const chip =
  "inline-flex items-center rounded-full border px-2 py-0.5 text-[0.6875rem] font-medium";

/** Open / Closed, from the server's status. */
export function JobStatusChip({ status }: { status: OfficerJob["status"] }) {
  return status === "open" ? (
    <span className={`${chip} border-confirmed-line bg-confirmed-soft text-confirmed`}>Open</span>
  ) : (
    <span className={`${chip} border-line bg-surface-sunken text-ink-soft`}>Closed</span>
  );
}

/** Neutral: the shortlist round has been closed for this job. */
export function RoundClosedChip() {
  return <span className={`${chip} border-line bg-surface-sunken text-ink-soft`}>Round closed</span>;
}

const postButton =
  "inline-flex items-center rounded-lg bg-brand px-4 py-2 text-sm font-medium text-on-brand hover:bg-brand-hover";

function PostLink() {
  return (
    <Link to="/jobs/post" className={postButton}>
      Post a job
    </Link>
  );
}

function Posting({ job }: { job: OfficerJob }) {
  const count = job.applicant_count;
  return (
    <li className="panel p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <h2 className="break-words text-base font-semibold text-ink">{job.title}</h2>
          <p className="break-words text-sm text-ink-soft">{job.company_name}</p>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <JobStatusChip status={job.status} />
          {job.round_closed_at && <RoundClosedChip />}
        </div>
      </div>
      <p className="mt-2 break-words text-sm text-ink-soft">
        {JOB_TYPE_LABEL[job.job_type] ?? job.job_type} · {job.location} · Deadline{" "}
        <span data-numeric>{dateText(job.deadline)}</span>
      </p>
      <div className="mt-3 flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-ink">
          <span className="font-semibold" data-numeric>
            {count}
          </span>{" "}
          {count === 1 ? "applicant" : "applicants"}
        </p>
        <Link
          to={`/jobs/${job.id}/applicants`}
          aria-label={`Applicants for ${job.title} at ${job.company_name}`}
          className="text-sm font-medium text-brand hover:underline"
        >
          Applicants
        </Link>
      </div>
    </li>
  );
}

export function ManageJobsPage() {
  const staff = isStaff(useSession());
  const jobs = useOfficerJobs();

  if (!staff) return <StaffOnly />;

  const rows = jobs.data ?? [];
  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader
        title="My postings"
        subtitle="Every job posted for the cell, newest first."
        actions={<PostLink />}
      />
      <section aria-label="Postings" className="mt-6">
        {jobs.isLoading ? (
          <SkeletonRows label="Loading postings" rows={3} />
        ) : jobs.error ? (
          <ErrorNote message={errorText(jobs.error)} onRetry={() => jobs.refetch()} />
        ) : rows.length === 0 ? (
          <EmptyState title="No postings yet">
            <p>Jobs you post will be listed here.</p>
            <div className="mt-3">
              <PostLink />
            </div>
          </EmptyState>
        ) : (
          <ul className="space-y-3">
            {rows.map((job) => (
              <Posting key={job.id} job={job} />
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
