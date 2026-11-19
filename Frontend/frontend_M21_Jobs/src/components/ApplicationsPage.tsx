/** Your applications: where each one stands, and what you can do about it. */

import { useEffect, useId, useRef, useState } from "react";
import { Link } from "react-router-dom";

import { EmptyState, ErrorNote, Icon, PageHeader, SkeletonRows } from "@ai/core";

import { errorText, useCandidateId, useMyApplications, useWithdraw } from "../api";
import { dateText } from "../lib/format";
import { Modal } from "../ui/Modal";
import type { ApplicationCard, ApplicationStatus } from "../types";
import { SignInNeeded } from "./SignInNeeded";

const STATUS_LABEL: Record<ApplicationStatus, string> = {
  applied: "Applied",
  shortlisted: "Shortlisted",
  interview: "Interview",
  offer: "Offer",
  rejected: "Rejected",
  withdrawn: "Withdrawn",
};

const STATUS_TONE: Record<ApplicationStatus, string> = {
  applied: "border-line bg-surface-sunken text-ink-soft",
  shortlisted: "border-brand-line bg-brand-soft text-brand",
  interview: "border-brand-line bg-brand-soft text-brand",
  offer: "border-confirmed-line bg-confirmed-soft text-confirmed",
  rejected: "border-line bg-surface-sunken text-ink-soft",
  withdrawn: "border-line bg-surface-sunken text-ink-faint",
};

/** A status this screen does not know (the backend gained one) still renders, neutrally. */
function statusChip(status: string): { label: string; tone: string } {
  const known = status as ApplicationStatus;
  return {
    label: STATUS_LABEL[known] ?? status.charAt(0).toUpperCase() + status.slice(1),
    tone: STATUS_TONE[known] ?? "border-line bg-surface-sunken text-ink-soft",
  };
}

function WithdrawDialog({
  application,
  onClose,
}: {
  application: ApplicationCard;
  /** `refocusList` is true when the row's Withdraw button is (about to be) gone. */
  onClose: (refocusList: boolean) => void;
}) {
  const headingId = useId();
  const withdraw = useWithdraw();
  // A refused withdraw (409) means the row is being refreshed under us.
  const close = () => onClose(withdraw.isError);
  return (
    <Modal open onClose={close} labelledBy={headingId} dismissable={!withdraw.isPending}>
      <div className="p-6">
        <h2 id={headingId} className="text-section font-semibold tracking-tight text-ink">
          Withdraw your application?
        </h2>
        <p className="mt-2 text-sm text-ink-soft">
          {application.job.title} at {application.job.company_name}. The placement cell will see it
          as withdrawn, and you can't undo this.
        </p>
        <div aria-live="polite" className="mt-3 min-h-5">
          {withdraw.error && (
            <p role="alert" className="text-sm text-contested">
              {errorText(withdraw.error)}
            </p>
          )}
        </div>
        <div className="mt-2 flex justify-end gap-2">
          <button
            type="button"
            onClick={close}
            disabled={withdraw.isPending}
            className="rounded-lg border border-line bg-surface px-4 py-2 text-sm font-medium text-ink hover:bg-surface-sunken disabled:opacity-50"
          >
            Keep it
          </button>
          <button
            type="button"
            disabled={withdraw.isPending}
            onClick={() => withdraw.mutate(application.application_id, { onSuccess: () => onClose(true) })}
            className="rounded-lg bg-brand px-5 py-2 text-sm font-medium text-on-brand hover:bg-brand-hover disabled:cursor-not-allowed disabled:opacity-50"
          >
            {withdraw.isPending ? "Withdrawing…" : "Withdraw"}
          </button>
        </div>
      </div>
    </Modal>
  );
}

function Row({
  application,
  onWithdraw,
}: {
  application: ApplicationCard;
  onWithdraw: () => void;
}) {
  const { job, status } = application;
  const chip = statusChip(status);
  const comparable = status === "applied" || status === "rejected";
  const link = "font-medium text-brand hover:underline";
  return (
    <li className="panel p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-xs font-medium text-ink-soft">{job.company_name}</p>
          <h2 className="text-base font-semibold text-ink">{job.title}</h2>
        </div>
        <span
          className={`rounded-full border px-2 py-0.5 text-[0.6875rem] font-medium ${chip.tone}`}
        >
          {chip.label}
        </span>
      </div>
      <p className="mt-1 text-sm text-ink-soft" data-numeric>
        Applied {dateText(application.applied_at)} &middot; Deadline {dateText(job.deadline)}
      </p>
      <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-2 text-sm">
        <Link to={`/jobs/${job.id}`} className={link}>
          View job
        </Link>
        {comparable && (
          <Link to={`/applications/${application.application_id}/fit`} className={link}>
            How your profile compares
          </Link>
        )}
        {status === "applied" && (
          <button
            type="button"
            onClick={onWithdraw}
            aria-label={`Withdraw application for ${job.title} at ${job.company_name}`}
            className="font-medium text-ink-soft hover:text-ink hover:underline"
          >
            Withdraw
          </button>
        )}
      </div>
    </li>
  );
}

export function ApplicationsPage() {
  const candidate = useCandidateId();
  const applications = useMyApplications();
  const [withdrawing, setWithdrawing] = useState<ApplicationCard | null>(null);
  const items = applications.data ?? [];

  /*
    Closing the dialog hands focus back to the row's Withdraw button, but that
    button disappears once the refreshed data says the application is no longer
    "applied", and focus would then drop to <body>. So, when the dialog closes
    after a withdraw (or a refused one), remember which application it was and,
    once the data shows it is no longer pending, park focus on the list. Effects
    only: nothing here depends on timing or on document.activeElement.

    The flag is one-shot and only acts on the refresh that this withdraw started:
    we wait for that refresh to settle, then either move focus (the row is no
    longer "applied") or just drop the flag (still "applied", or gone). Without
    that, a failed withdraw would leave the flag armed, and a later refetch that
    changes the row (an officer shortlisting it, a window-focus refresh) would
    pull focus to the list at a random moment.
  */
  const listRef = useRef<HTMLElement>(null);
  const [refocusFor, setRefocusFor] = useState<string | null>(null);
  useEffect(() => {
    if (refocusFor === null || withdrawing !== null) return;
    if (applications.isFetching) return; // wait for the refresh to settle
    const row = applications.data?.find((a) => a.application_id === refocusFor);
    if (row && row.status !== "applied") listRef.current?.focus();
    setRefocusFor(null);
  }, [refocusFor, withdrawing, applications.data, applications.isFetching]);

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader
        title="My applications"
        subtitle="Where each application stands."
        actions={
          <Link to="/jobs" className="inline-flex items-center gap-1.5 text-sm font-medium text-brand">
            <Icon name="arrowLeft" size={14} /> All jobs
          </Link>
        }
      />
      <section
        ref={listRef}
        tabIndex={-1}
        aria-label="Applications"
        className="mt-6"
      >
        {candidate === null ? (
          <SignInNeeded />
        ) : applications.isLoading ? (
          <SkeletonRows label="Loading your applications" rows={3} />
        ) : applications.error ? (
          <ErrorNote message={errorText(applications.error)} onRetry={() => applications.refetch()} />
        ) : items.length === 0 ? (
          <EmptyState
            title="No applications yet"
            action={
              <Link to="/jobs" className="text-sm font-medium text-brand hover:underline">
                Browse jobs
              </Link>
            }
          >
            When you apply to a job, it will show up here.
          </EmptyState>
        ) : (
          <ul className="space-y-3">
            {items.map((application) => (
              <Row
                key={application.application_id}
                application={application}
                onWithdraw={() => {
                  setRefocusFor(null); // a new dialog supersedes any pending refocus
                  setWithdrawing(application);
                }}
              />
            ))}
          </ul>
        )}
      </section>
      {withdrawing && (
        <WithdrawDialog
          application={withdrawing}
          onClose={(refocusList) => {
            if (refocusList) setRefocusFor(withdrawing.application_id);
            setWithdrawing(null);
          }}
        />
      )}
    </div>
  );
}
