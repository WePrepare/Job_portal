/** Applicants for one job (placement staff): review, move along, close the round, post an update. */

import { useId, useState } from "react";
import { Link, useParams } from "react-router-dom";

import {
  EmptyState,
  ErrorNote,
  Icon,
  PageHeader,
  SkeletonRows,
  isStaff,
  useSession,
} from "@ai/core";

import {
  errorText,
  useApplicants,
  useCloseJob,
  useCloseRound,
  useOfficerJob,
  usePostJobUpdate,
  useSetApplicationStatus,
} from "../api";
import { ApplicantRow } from "./ApplicantRow";
import { ConfirmDialog } from "./ConfirmDialog";
import { JobStatusChip, RoundClosedChip } from "./ManageJobsPage";
import { StaffOnly } from "./StaffOnly";

const UPDATE_MAX = 500;
const outlineButton =
  "rounded-lg border border-line bg-surface px-4 py-2 text-sm font-medium text-ink hover:bg-surface-sunken disabled:cursor-not-allowed disabled:opacity-55";

function UpdateBox({ jobId }: { jobId: string }) {
  const post = usePostJobUpdate();
  const [text, setText] = useState("");
  const [posted, setPosted] = useState(false);
  const labelId = useId();
  const counterId = useId();
  const trimmed = text.trim();
  return (
    <section aria-labelledby={labelId} className="panel p-4">
      <h2 id={labelId} className="text-base font-semibold text-ink">
        Post an update
      </h2>
      <p className="mt-0.5 text-sm text-ink-soft">
        Students following this job see it in their updates.
      </p>
      <form
        className="mt-3"
        onSubmit={(event) => {
          event.preventDefault();
          if (!trimmed) return;
          setPosted(false);
          post.mutate(
            { jobId, text: trimmed },
            {
              onSuccess: () => {
                setText("");
                setPosted(true);
              },
            },
          );
        }}
      >
        <textarea
          rows={3}
          maxLength={UPDATE_MAX}
          value={text}
          onChange={(event) => {
            setText(event.target.value);
            setPosted(false);
            if (post.isError) post.reset();
          }}
          aria-labelledby={labelId}
          aria-describedby={counterId}
          className="w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink"
        />
        <div className="mt-1 flex flex-wrap items-center justify-between gap-2">
          <p id={counterId} className="text-xs text-ink-soft" data-numeric>
            {text.length} / {UPDATE_MAX}
          </p>
          <button
            type="submit"
            disabled={post.isPending || !trimmed}
            className="rounded-lg bg-brand px-4 py-2 text-sm font-medium text-on-brand hover:bg-brand-hover disabled:cursor-not-allowed disabled:opacity-55"
          >
            {post.isPending ? "Posting…" : "Post update"}
          </button>
        </div>
        <div aria-live="polite" className="min-h-5">
          {post.error ? (
            <p role="alert" className="mt-1 text-sm text-contested">
              {errorText(post.error)}
            </p>
          ) : posted ? (
            <p className="mt-1 text-sm text-confirmed">Update posted.</p>
          ) : null}
        </div>
      </form>
    </section>
  );
}

export function ApplicantsPage() {
  const staff = isStaff(useSession());
  const { jobId } = useParams();
  const job = useOfficerJob(jobId);
  const applicants = useApplicants(jobId);
  const setStatus = useSetApplicationStatus(jobId);
  const closeRound = useCloseRound();
  const closeJob = useCloseJob();
  const [confirm, setConfirm] = useState<"round" | "job" | null>(null);

  if (!staff) return <StaffOnly />;

  const title = job.data?.title;
  const rows = applicants.data ?? [];
  const movingId = setStatus.isPending ? setStatus.variables?.applicationId : undefined;
  const failedId = setStatus.isError ? setStatus.variables?.applicationId : undefined;
  // From the server, so they survive a reload.
  const closed = job.data?.status === "closed";
  const roundClosed = Boolean(job.data?.round_closed_at);
  const count = job.data?.applicant_count ?? rows.length;

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader
        eyebrow={job.data ? job.data.company_name : undefined}
        title={title ? `${title}: applicants` : "Applicants"}
        subtitle={
          job.data || applicants.data
            ? `${count} ${count === 1 ? "applicant" : "applicants"}`
            : undefined
        }
        actions={
          <Link to="/jobs/manage" className="inline-flex items-center gap-1.5 text-sm font-medium text-brand">
            <Icon name="arrowLeft" size={14} /> All jobs
          </Link>
        }
      >
        {job.error && (
          <p className="mt-3 text-sm text-ink-soft">
            This posting couldn&apos;t be loaded. It may have been removed, or you may not have
            access to it.
          </p>
        )}
        {job.data && (
          <div className="mt-3 flex flex-wrap items-center gap-1.5">
            <JobStatusChip status={job.data.status} />
            {roundClosed && <RoundClosedChip />}
          </div>
        )}
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <button
            type="button"
            className={outlineButton}
            disabled={roundClosed || !job.data}
            onClick={() => {
              closeRound.reset();
              setConfirm("round");
            }}
          >
            {roundClosed ? "Round closed" : "Close shortlist round"}
          </button>
          <button
            type="button"
            className={outlineButton}
            disabled={closed || !job.data}
            onClick={() => {
              closeJob.reset();
              setConfirm("job");
            }}
          >
            {closed ? "Job closed" : "Close job"}
          </button>
        </div>
      </PageHeader>

      <div className="mt-6 space-y-6">
        <section aria-label="Applicants">
          {applicants.isLoading ? (
            <SkeletonRows label="Loading applicants" rows={3} />
          ) : applicants.error ? (
            <ErrorNote message={errorText(applicants.error)} onRetry={() => applicants.refetch()} />
          ) : rows.length === 0 ? (
            <EmptyState title="No applicants yet">Applications will show up here.</EmptyState>
          ) : (
            <>
              <p className="mb-3 text-xs text-ink-soft">
                Applicants appear by reference only. Eligibility is what each student's resume
                showed when they applied.
              </p>
              <ul className="space-y-3">
                {rows.map((applicant) => (
                  <ApplicantRow
                    key={applicant.application_id}
                    applicant={applicant}
                    pending={movingId === applicant.application_id}
                    error={
                      failedId === applicant.application_id ? errorText(setStatus.error) : null
                    }
                    onMove={(status) =>
                      setStatus.mutate({ applicationId: applicant.application_id, status })
                    }
                  />
                ))}
              </ul>
            </>
          )}
        </section>

        {jobId && <UpdateBox jobId={jobId} />}
      </div>

      {confirm === "round" && jobId && (
        <ConfirmDialog
          title="Close the shortlist round?"
          confirmLabel="Close round"
          pendingLabel={"Closing…"}
          pending={closeRound.isPending}
          error={closeRound.error}
          onClose={() => setConfirm(null)}
          onConfirm={() => closeRound.mutate(jobId, { onSuccess: () => setConfirm(null) })}
        >
          Set the final statuses first. Closing the round freezes the anonymous comparison
          students may see, and can&apos;t be undone.
        </ConfirmDialog>
      )}
      {confirm === "job" && jobId && (
        <ConfirmDialog
          title="Close this job?"
          confirmLabel="Close job"
          pendingLabel={"Closing…"}
          pending={closeJob.isPending}
          error={closeJob.error}
          onClose={() => setConfirm(null)}
          onConfirm={() => closeJob.mutate(jobId, { onSuccess: () => setConfirm(null) })}
        >
          Students will no longer be able to apply. Applications already made stay as they are.
        </ConfirmDialog>
      )}
    </div>
  );
}
