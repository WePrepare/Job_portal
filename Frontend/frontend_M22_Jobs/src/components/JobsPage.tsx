/**
 * Jobs: browse, filter, read one, apply.
 *
 * The selected job lives in the address (`/jobs/:jobId`) so a job is a link a
 * student can send. With nothing in the address, wide screens show the first
 * result in the detail pane; a phone stacks the detail under the list.
 */

import { useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router-dom";

import { EmptyState, ErrorNote, Icon, PageHeader, SkeletonRows } from "@ai/core";

import { errorText, useCandidateId, useJobs, useSaveJob } from "../api";
import { JOB_TYPE_LABEL } from "../lib/format";
import { useDebounced } from "../lib/useDebounced";
import { Tabs } from "../ui/Tabs";
import type { JobCard, JobDetail as JobDetailData, JobQuery, JobTab, JobType } from "../types";
import { ApplyDialog } from "./ApplyDialog";
import { JobDetail } from "./JobDetail";
import { JobList, Pagination } from "./JobList";
import { SignInNeeded } from "./SignInNeeded";

const PAGE_SIZE = 4;

const TAB_NOUN: Record<JobTab, string> = {
  all: "available",
  recommended: "recommended",
  saved: "saved",
};

const field =
  "w-full rounded-lg border border-line bg-surface px-3 py-2 text-sm text-ink placeholder:text-ink-faint";

export function JobsPage() {
  const { jobId } = useParams();
  const navigate = useNavigate();

  const [tab, setTab] = useState<JobTab>("all");
  const [search, setSearch] = useState("");
  const [location, setLocation] = useState("");
  const [jobType, setJobType] = useState<JobType | "">("");
  const [ctcMin, setCtcMin] = useState("");
  const [eligibleOnly, setEligibleOnly] = useState(false);

  // Typing fires one request when the student pauses, not one per keystroke.
  const q = useDebounced(search);
  const loc = useDebounced(location);
  const ctc = useDebounced(ctcMin);

  /*
    The page belongs to the filters it was chosen under. Keying it by them means
    a new filter reads as page 1 on the very render it arrives, with no effect
    and no wasted request for "page 3 of the old filter".
  */
  const filterKey = JSON.stringify([tab, q, loc, jobType, ctc, eligibleOnly]);
  const [paging, setPaging] = useState({ key: filterKey, page: 1 });
  if (paging.key !== filterKey) {
    // Filters changed: forget the old page for good, so going back to an earlier
    // filter starts at page 1 too. (Setting state while rendering is React's
    // supported way to derive state from changing inputs.)
    setPaging({ key: filterKey, page: 1 });
  }
  const page = paging.key === filterKey ? paging.page : 1;
  const setPage = (next: number) => setPaging({ key: filterKey, page: next });

  const query: JobQuery = {
    tab,
    q,
    location: loc,
    job_type: jobType,
    ctc_min: ctc,
    eligible_only: eligibleOnly,
    page,
    page_size: PAGE_SIZE,
  };
  const candidate = useCandidateId();
  const jobs = useJobs(query);
  const save = useSaveJob();

  const [applyTo, setApplyTo] = useState<JobDetailData | null>(null);
  const [notice, setNotice] = useState("");

  // After applying, the dialog's trigger is disabled, so put focus on the notice.
  const noticeRef = useRef<HTMLParagraphElement>(null);
  useEffect(() => {
    if (notice) noticeRef.current?.focus();
  }, [notice]);

  useEffect(() => {
    if (!notice) return;
    const id = setTimeout(() => setNotice(""), 6000);
    return () => clearTimeout(id);
  }, [notice]);

  const items = jobs.data?.items ?? [];
  const total = jobs.data?.total ?? 0;

  // If the list shrinks under us (a job closed, a save removed from "Saved"),
  // never point past the last page.
  useEffect(() => {
    if (!jobs.data || jobs.isPlaceholderData) return;
    const last = Math.max(1, Math.ceil(jobs.data.total / PAGE_SIZE));
    if (page > last) setPaging({ key: filterKey, page: last });
  }, [jobs.data, jobs.isPlaceholderData, page, filterKey]);
  const selectedId = jobId ?? items[0]?.id;

  const toggleSave = (job: JobCard) => save.mutate({ jobId: job.id, saved: !job.saved });
  const savingId = save.isPending ? (save.variables?.jobId ?? null) : null;

  const filtered = Boolean(q.trim() || loc.trim() || jobType || ctc.trim() || eligibleOnly);

  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader
        title={
          <span className="flex flex-wrap items-center gap-3">
            Jobs
            {jobs.data && (
              <span className="rounded-full border border-brand-line bg-brand-soft px-2.5 py-0.5 text-sm font-medium text-brand">
                <span data-numeric>{total}</span> {TAB_NOUN[tab]}
              </span>
            )}
          </span>
        }
        subtitle="Openings from your placement cell, with a check of whether you're eligible."
      />

      {/* Said once, to everyone, politely: "Application sent" and nothing else. */}
      <div aria-live="polite" role="status" className="mt-4 min-h-0">
        {notice && (
          <p
            ref={noticeRef}
            tabIndex={-1}
            className="flex items-center gap-2 rounded-lg border border-confirmed-line bg-confirmed-soft px-3 py-2 text-sm font-medium text-confirmed outline-none"
          >
            <Icon name="checkCircle" size={16} /> {notice}
          </p>
        )}
      </div>

      <div className="mt-6">
        <Tabs
          label="Job lists"
          idBase="jobs"
          value={tab}
          onChange={setTab}
          tabs={[
            { id: "all", label: "All jobs" },
            { id: "recommended", label: "Recommended" },
            { id: "saved", label: "Saved" },
          ]}
        />
      </div>

      <form
        role="search"
        aria-label="Filter jobs"
        onSubmit={(event) => event.preventDefault()}
        className="mt-4 space-y-3"
      >
        <div className="relative">
          <Icon
            name="search"
            size={16}
            className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 text-ink-faint"
          />
          <input
            type="search"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
            placeholder="Search by title, company or keyword"
            aria-label="Search jobs"
            className={`${field} pl-9`}
          />
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <label className="block text-xs font-medium text-ink-soft">
            Location
            <input
              type="text"
              value={location}
              onChange={(event) => setLocation(event.target.value)}
              placeholder="Any city"
              className={`${field} mt-1`}
            />
          </label>
          <label className="block text-xs font-medium text-ink-soft">
            Job type
            <select
              value={jobType}
              onChange={(event) => setJobType(event.target.value as JobType | "")}
              className={`${field} mt-1`}
            >
              <option value="">Any type</option>
              {(Object.keys(JOB_TYPE_LABEL) as JobType[]).map((type) => (
                <option key={type} value={type}>
                  {JOB_TYPE_LABEL[type]}
                </option>
              ))}
            </select>
          </label>
          <label className="block text-xs font-medium text-ink-soft">
            Minimum CTC (LPA)
            <input
              type="number"
              min={0}
              step="any"
              inputMode="decimal"
              value={ctcMin}
              onChange={(event) => setCtcMin(event.target.value)}
              placeholder="e.g. 8"
              className={`${field} mt-1`}
            />
          </label>
        </div>
        <label className="inline-flex items-center gap-2 text-sm text-ink">
          <input
            type="checkbox"
            checked={eligibleOnly}
            onChange={(event) => setEligibleOnly(event.target.checked)}
            className="h-4 w-4 accent-brand"
          />
          Only jobs I'm eligible for
        </label>
      </form>

      <div
        role="tabpanel"
        id="jobs-panel"
        aria-labelledby={`jobs-tab-${tab}`}
        className="mt-6 grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]"
      >
        <section aria-label="Results" className="min-w-0">
          {candidate === null ? (
            <SignInNeeded />
          ) : jobs.isLoading ? (
            <SkeletonRows label="Loading jobs" rows={4} />
          ) : jobs.error ? (
            <ErrorNote message={errorText(jobs.error)} onRetry={() => jobs.refetch()} />
          ) : items.length === 0 ? (
            <EmptyState
              title={
                tab === "saved"
                  ? "No saved jobs"
                  : filtered
                    ? "No jobs match these filters"
                    : "No jobs yet"
              }
            >
              {tab === "saved"
                ? "Save a job with the star and it will wait for you here."
                : filtered
                  ? "Try removing a filter or searching for something broader."
                  : "Your placement cell hasn't posted anything yet."}
            </EmptyState>
          ) : (
            <>
              <JobList
                items={items}
                selectedId={selectedId}
                onSelect={(id) => navigate(`/jobs/${id}`)}
                onToggleSave={toggleSave}
                savingId={savingId}
              />
              <Pagination page={page} pageSize={PAGE_SIZE} total={total} onPage={setPage} />
            </>
          )}
        </section>

        <section aria-label="Job details" className="min-w-0 lg:sticky lg:top-4">
          <JobDetail key={selectedId} jobId={selectedId} onApply={setApplyTo} />
        </section>
      </div>

      {applyTo && (
        <ApplyDialog
          job={applyTo}
          onClose={() => setApplyTo(null)}
          onApplied={() => {
            setApplyTo(null);
            setNotice("Application sent");
          }}
        />
      )}
    </div>
  );
}
