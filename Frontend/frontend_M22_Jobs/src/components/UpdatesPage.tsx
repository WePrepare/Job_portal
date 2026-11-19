/** Job updates: deadline reminders for jobs you saved, then notices from the placement cell. */

import { Link } from "react-router-dom";

import { EmptyState, ErrorNote, Icon, PageHeader, SkeletonRows } from "@ai/core";

import { errorText, useCandidateId, useJobUpdates } from "../api";
import { shortDay } from "../lib/format";
import type { FeedItem } from "../types";
import { SignInNeeded } from "./SignInNeeded";

function Item({ item }: { item: FeedItem }) {
  const reminder = item.kind === "reminder";
  return (
    <li className="panel flex gap-3 p-4">
      <span
        aria-hidden
        className={`grid h-9 w-9 shrink-0 place-items-center rounded-lg ${
          reminder ? "bg-reported-soft text-reported" : "bg-surface-sunken text-ink-soft"
        }`}
      >
        <Icon name={reminder ? "clock" : "info"} size={16} />
      </span>
      <div className="min-w-0">
        <p className="text-xs font-medium text-ink-faint">
          {reminder ? "Reminder" : "Update"}
          {item.job_title && (
            <>
              {" · "}
              {item.job_id ? (
                <Link to={`/jobs/${item.job_id}`} className="text-brand hover:underline">
                  {item.job_title}
                </Link>
              ) : (
                item.job_title
              )}
            </>
          )}
        </p>
        <p className="mt-0.5 text-sm text-ink">{item.text}</p>
        {/* A reminder has no date by design: its `created_at` is just "now", so showing
            it would claim the reminder was written today. Only stored updates carry one. */}
        {!reminder && <p className="provenance mt-1">{shortDay(item.created_at)}</p>}
      </div>
    </li>
  );
}

export function UpdatesPage() {
  const candidate = useCandidateId();
  const updates = useJobUpdates();
  const items = updates.data ?? [];
  // The backend already sends reminders first; a stable partition keeps that true here.
  const ordered = [
    ...items.filter((i) => i.kind === "reminder"),
    ...items.filter((i) => i.kind !== "reminder"),
  ];

  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader
        title="Job updates"
        subtitle="Deadlines closing soon on jobs you saved, and notes from your placement cell."
      />
      <section aria-label="Updates" aria-live="polite" className="mt-6">
        {candidate === null ? (
          <SignInNeeded />
        ) : updates.isLoading ? (
          <SkeletonRows label="Loading updates" rows={3} />
        ) : updates.error ? (
          <ErrorNote message={errorText(updates.error)} onRetry={() => updates.refetch()} />
        ) : ordered.length === 0 ? (
          <EmptyState title="Nothing new" icon="clock">
            Save a job to get a reminder before its deadline, and updates for jobs you follow will
            appear here.
          </EmptyState>
        ) : (
          <ul className="space-y-3">
            {ordered.map((item, index) => (
              <Item
                key={`${item.kind}-${item.job_id ?? "all"}-${item.created_at}-${index}`}
                item={item}
              />
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}
