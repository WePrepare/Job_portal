/** Applicants for one job (placement staff): review, move along, close the round, post an update. */

import { useId, useState } from "react";
import { Link, useLocation, useParams } from "react-router-dom";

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
  usePostJobUpdate,
  useSetApplicationStatus,
} from "../api";
import { ApplicantRow } from "./ApplicantRow";
import { ConfirmDialog } from "./ConfirmDialog";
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
  const location = useLocation();
  const applicants = useApplicants(jobId);
  const setStatus = useSetApplicationStatus(jobId);
  const closeRound = useCloseRound();
  const closeJob = useCloseJob();
  const [confirm, setConfirm] = useState<"round" | "job" | null>(null);

  if (!staff) return <StaffOnly />;

  const title = (location.state as { title?: string } | null)?.title;
  const rows = applicants.data ?? [];
  const movingId = setStatus.isPending ? setStatus.variables?.applicationId : undefined;
  const failedId = setStatus.isError ? setStatus.variables?.applicationId : undefined;
  const closed = closeJob.isSuccess;
  const roundClosed = closeRound.isSuccess;

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader
        eyebrow={closed ? "Job closed" : undefined}
        title={title ? `${title}: applicants` : "Applicants"}
        subtitle={applicants.data ? `${rows.length} ${rows.length === 1 ? "applicant" : "applicants"}` : undefined}
        actions={
          <Link to="/jobs" className="inline-flex items-center gap-1.5 text-sm font-medium text-brand">
            <Icon name="arrowLeft" size={14} /> All jobs
          </Link>
        }
      >
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <button
            type="button"
            className={outlineButton}
            disabled={roundClosed}
            onClick={() => {
              closeRound.reset();
              setConfirm("round");
            }}
          >
            Close shortlist round
          </button>
          <button
            type="button"
            className={outlineButton}
            disabled={closed}
            onClick={() => {
              closeJob.reset();
              setConfirm("job");
            }}
          >
            Close job
          </button>
          <p aria-live="polite" className="text-sm text-confirmed">
            {roundClosed ? "Round closed" : ""}
            {roundClosed && closed ? ". " : ""}
            {closed ? "Job closed" : ""}
          </p>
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
                Applicants appear by reference only. Whether you can open a resume is decided by
                the resume service.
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
