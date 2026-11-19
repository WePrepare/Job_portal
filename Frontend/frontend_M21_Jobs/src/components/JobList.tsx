/** The result list: one card per job, pagination underneath. */

import { Icon } from "@ai/core";

import { JOB_TYPE_LABEL, WORK_MODE_LABEL, deadlineText, payText } from "../lib/format";
import type { JobCard } from "../types";
import { EligibilityChip, FitChip, Tag, failedReasons } from "./Chips";

function Card({
  job,
  selected,
  onSelect,
  onToggleSave,
  savePending,
}: {
  job: JobCard;
  selected: boolean;
  onSelect: () => void;
  onToggleSave: () => void;
  savePending: boolean;
}) {
  const reasons = job.eligibility === "not_eligible" ? failedReasons(job) : [];
  const fit = job.fit;
  return (
    <li className="relative">
      <div
        className={`panel transition-colors ${
          selected ? "border-brand! bg-brand-soft/40" : "hover:bg-surface-sunken/60"
        }`}
      >
        <button
          type="button"
          onClick={onSelect}
          aria-current={selected ? "true" : undefined}
          className="block w-full rounded-panel p-4 pr-14 text-left"
        >
          <span className="block text-xs font-medium text-ink-soft">{job.company_name}</span>
          <span className="mt-0.5 block text-base font-semibold text-ink">{job.title}</span>
          <span className="mt-1 block text-sm text-ink-soft">
            {job.location} &middot; {WORK_MODE_LABEL[job.work_mode]}
          </span>
          <span className="mt-1 block text-sm font-medium text-ink" data-numeric>
            {payText(job)}
          </span>
          <span className="mt-3 flex flex-wrap items-center gap-1.5">
            <Tag>{JOB_TYPE_LABEL[job.job_type]}</Tag>
            {job.batch != null && <Tag>Batch {job.batch}</Tag>}
            <FitChip fit={fit} />
            <EligibilityChip job={job} />
          </span>
          {fit && (fit.matched.length > 0 || fit.missing.length > 0) && (
            <span className="mt-2 block text-xs text-ink-faint">
              {fit.matched.length > 0 && <>Matches {fit.matched.slice(0, 4).join(", ")}</>}
              {fit.matched.length > 0 && fit.missing.length > 0 && " \u00b7 "}
              {fit.missing.length > 0 && <>Missing {fit.missing.slice(0, 3).join(", ")}</>}
            </span>
          )}
          {reasons.length > 0 && (
            <span className="mt-2 block text-xs text-contested">{reasons.join("; ")}</span>
          )}
          {job.eligibility === "unassessed" && job.eligibility_note && (
            <span className="mt-2 block text-xs text-ink-faint">{job.eligibility_note}</span>
          )}
          <span className="mt-2 block text-xs text-ink-faint">{deadlineText(job)}</span>
        </button>
        <button
          type="button"
          onClick={onToggleSave}
          disabled={savePending}
          aria-pressed={job.saved}
          aria-label={job.saved ? `Remove ${job.title} from saved jobs` : `Save ${job.title}`}
          className={`absolute right-3 top-3 grid h-9 w-9 place-items-center rounded-lg hover:bg-surface-sunken ${
            job.saved ? "text-brand" : "text-ink-faint"
          }`}
        >
          <Icon name="star" size={18} fill={job.saved ? "currentColor" : "none"} />
        </button>
      </div>
    </li>
  );
}

function pageNumbers(page: number, pages: number): (number | "gap")[] {
  const wanted = new Set([1, pages, page - 1, page, page + 1]);
  const sorted = [...wanted].filter((n) => n >= 1 && n <= pages).sort((a, b) => a - b);
  const out: (number | "gap")[] = [];
  sorted.forEach((n, i) => {
    if (i > 0 && n - sorted[i - 1]! > 1) out.push("gap");
    out.push(n);
  });
  return out;
}

export function Pagination({
  page,
  pageSize,
  total,
  onPage,
}: {
  page: number;
  pageSize: number;
  total: number;
  onPage: (page: number) => void;
}) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  const from = total === 0 ? 0 : (page - 1) * pageSize + 1;
  const to = Math.min(total, page * pageSize);
  const step =
    "grid h-9 min-w-9 place-items-center rounded-lg border border-line bg-surface px-2 text-sm text-ink-soft hover:bg-surface-sunken disabled:opacity-40";
  return (
    <nav aria-label="Pagination" className="mt-4 flex flex-wrap items-center justify-between gap-3">
      <p className="text-sm text-ink-soft" data-numeric>
        Showing {from}&ndash;{to} of {total} {total === 1 ? "opportunity" : "opportunities"}
      </p>
      {pages > 1 && (
        <div className="flex items-center gap-1">
          <button
            type="button"
            className={step}
            disabled={page <= 1}
            onClick={() => onPage(page - 1)}
            aria-label="Previous page"
          >
            <Icon name="arrowLeft" size={16} />
          </button>
          {pageNumbers(page, pages).map((n, i) =>
            n === "gap" ? (
              <span key={`gap-${i}`} aria-hidden className="px-1 text-ink-faint">
                &hellip;
              </span>
            ) : (
              <button
                key={n}
                type="button"
                onClick={() => onPage(n)}
                aria-label={`Page ${n}`}
                aria-current={n === page ? "page" : undefined}
                className={
                  n === page
                    ? "grid h-9 min-w-9 place-items-center rounded-lg bg-brand px-2 text-sm font-medium text-on-brand"
                    : step
                }
              >
                {n}
              </button>
            ),
          )}
          <button
            type="button"
            className={step}
            disabled={page >= pages}
            onClick={() => onPage(page + 1)}
            aria-label="Next page"
          >
            <Icon name="arrowRight" size={16} />
          </button>
        </div>
      )}
    </nav>
  );
}

export function JobList({
  items,
  selectedId,
  onSelect,
  onToggleSave,
  savingId,
}: {
  items: JobCard[];
  selectedId: string | undefined;
  onSelect: (id: string) => void;
  onToggleSave: (job: JobCard) => void;
  savingId: string | null;
}) {
  return (
    <ul className="space-y-3" aria-label="Jobs">
      {items.map((job) => (
        <Card
          key={job.id}
          job={job}
          selected={job.id === selectedId}
          onSelect={() => onSelect(job.id)}
          onToggleSave={() => onToggleSave(job)}
          savePending={savingId === job.id}
        />
      ))}
    </ul>
  );
}
