/** One applicant: who (by reference only), where they stand, the eligibility check, and next steps. */

import { Link } from "react-router-dom";

import { Icon } from "@ai/core";

import { dateText } from "../lib/format";
import type { Applicant, ApplicationStatus, Verdict } from "../types";
import { statusChip } from "./Chips";

/** What an officer may do from each status; mirrors the backend's transition table. */
const NEXT: Partial<Record<ApplicationStatus, { to: ApplicationStatus; label: string }[]>> = {
  applied: [
    { to: "shortlisted", label: "Shortlist" },
    { to: "rejected", label: "Reject" },
  ],
  shortlisted: [
    { to: "interview", label: "Move to interview" },
    { to: "rejected", label: "Reject" },
  ],
  interview: [
    { to: "offer", label: "Make offer" },
    { to: "rejected", label: "Reject" },
  ],
};

const chipBase =
  "inline-flex max-w-full items-start gap-1 rounded-lg border px-2 py-1 text-xs break-words";

function VerdictChip({ verdict }: { verdict: Verdict }) {
  const text = verdict.detail ? `${verdict.criterion}: ${verdict.detail}` : verdict.criterion;
  if (verdict.state === "meets") {
    return (
      <li className={`${chipBase} border-confirmed-line bg-confirmed-soft text-confirmed`}>
        <Icon name="checkCircle" size={12} className="mt-0.5 shrink-0" />
        <span>
          <span className="font-semibold">Met: </span>
          {text}
        </span>
      </li>
    );
  }
  if (verdict.state === "fails") {
    return (
      <li className={`${chipBase} border-contested-line bg-contested-soft text-contested`}>
        <Icon name="alert" size={12} className="mt-0.5 shrink-0" />
        <span>
          <span className="font-semibold">Not met: </span>
          {text}
        </span>
      </li>
    );
  }
  return (
    <li className={`${chipBase} border-line bg-surface-sunken text-ink-soft`}>
      <Icon name="info" size={12} className="mt-0.5 shrink-0" />
      <span>
        <span className="sr-only">Couldn&apos;t check. </span>
        {text}
        <span aria-hidden> (couldn&apos;t check)</span>
      </span>
    </li>
  );
}

export const applicantRef = (candidateId: string) => candidateId.slice(0, 8);

export function ApplicantRow({
  applicant,
  pending,
  error,
  onMove,
}: {
  applicant: Applicant;
  /** A status change for this row is in flight. */
  pending: boolean;
  /** The backend's sentence if the last change to this row was refused. */
  error: string | null;
  onMove: (status: ApplicationStatus) => void;
}) {
  const ref = applicantRef(applicant.candidate_id);
  const chip = statusChip(applicant.status);
  const moves = NEXT[applicant.status] ?? [];
  return (
    <li className="panel p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-xs font-medium text-ink-soft">Applicant ref</p>
          <h2 className="text-base font-semibold text-ink" data-numeric>
            {ref}
          </h2>
        </div>
        <span
          className={`rounded-full border px-2 py-0.5 text-[0.6875rem] font-medium ${chip.tone}`}
        >
          {chip.label}
        </span>
      </div>
      <p className="mt-1 text-sm text-ink-soft" data-numeric>
        Applied {dateText(applicant.applied_at)}
      </p>

      <div className="mt-3">
        <p className="text-xs font-medium text-ink-soft">Eligibility</p>
        {applicant.verdicts === null ? (
          <p className="mt-1 text-sm text-ink-soft">Not assessed</p>
        ) : applicant.verdicts.length === 0 ? (
          <p className="mt-1 text-sm text-ink-soft">No rules to check</p>
        ) : (
          <ul className="mt-1 flex flex-wrap gap-1.5">
            {applicant.verdicts.map((verdict, index) => (
              <VerdictChip key={`${verdict.criterion}-${index}`} verdict={verdict} />
            ))}
          </ul>
        )}
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-2">
        <Link
          to={`/resumes/${applicant.resume_id}`}
          aria-label={`Open resume for applicant ${ref}`}
          className="mr-2 text-sm font-medium text-brand hover:underline"
        >
          Open resume
        </Link>
        {moves.map((move) => (
          <button
            key={move.to}
            type="button"
            disabled={pending}
            aria-label={`${move.label}: applicant ${ref}`}
            onClick={() => onMove(move.to)}
            className={
              move.to === "rejected"
                ? "rounded-lg border border-line bg-surface px-3 py-1.5 text-sm font-medium text-ink hover:bg-surface-sunken disabled:cursor-not-allowed disabled:opacity-55"
                : "rounded-lg bg-brand px-3 py-1.5 text-sm font-medium text-on-brand hover:bg-brand-hover disabled:cursor-not-allowed disabled:opacity-55"
            }
          >
            {move.label}
          </button>
        ))}
      </div>
      <div aria-live="polite">
        {error && (
          <p role="alert" className="mt-2 text-sm text-contested">
            {error}
          </p>
        )}
      </div>
    </li>
  );
}
