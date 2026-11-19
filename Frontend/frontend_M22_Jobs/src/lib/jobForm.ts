/** The post-a-job form: its state, its checks, and the request body it becomes. */

import type { JobCriteria, JobIn, JobType, WorkMode } from "../types";

export interface JobFormState {
  company: string;
  title: string;
  jobType: JobType;
  location: string;
  workMode: WorkMode;
  ctcMin: string;
  ctcMax: string;
  stipend: string;
  batch: string;
  description: string;
  minCgpa: string;
  noBacklogs: boolean;
  maxBacklogs: string;
  eligibleBatch: string;
  branches: string[];
  /** `datetime-local` value: local wall-clock time with no zone. */
  deadline: string;
}

export const EMPTY_FORM: JobFormState = {
  company: "",
  title: "",
  jobType: "full_time",
  location: "",
  workMode: "on_site",
  ctcMin: "",
  ctcMax: "",
  stipend: "",
  batch: "",
  description: "",
  minCgpa: "",
  noBacklogs: false,
  maxBacklogs: "",
  eligibleBatch: "",
  branches: [],
  deadline: "",
};

export type FormErrors = Partial<Record<keyof JobFormState, string>>;

const blank = (value: string) => value.trim() === "";

function checkNumber(
  value: string,
  label: string,
  { min, max, integer }: { min: number; max?: number; integer?: boolean },
): string | undefined {
  if (blank(value)) return undefined;
  const n = Number(value);
  if (!Number.isFinite(n)) return `${label} must be a number.`;
  if (integer && !Number.isInteger(n)) return `${label} must be a whole number.`;
  if (n < min) return `${label} must be at least ${min}.`;
  if (max !== undefined && n > max) return `${label} must be at most ${max}.`;
  return undefined;
}

/** The deadline as an instant, or null when empty or unreadable. */
export function deadlineInstant(local: string): Date | null {
  if (blank(local)) return null;
  const date = new Date(local); // no zone in the string, so it is read as local time
  return Number.isNaN(date.getTime()) ? null : date;
}

export function validateJobForm(form: JobFormState, now: Date = new Date()): FormErrors {
  const errors: FormErrors = {};
  if (blank(form.company)) errors.company = "Enter the company name.";
  if (blank(form.title)) errors.title = "Enter the job title.";
  if (blank(form.location)) errors.location = "Enter the location.";
  if (blank(form.description)) errors.description = "Paste or write the job description.";

  errors.ctcMin = checkNumber(form.ctcMin, "Minimum CTC", { min: 0 });
  errors.ctcMax = checkNumber(form.ctcMax, "Maximum CTC", { min: 0 });
  if (!errors.ctcMin && !errors.ctcMax && !blank(form.ctcMin) && !blank(form.ctcMax)) {
    if (Number(form.ctcMax) < Number(form.ctcMin)) {
      errors.ctcMax = "Maximum CTC can't be lower than the minimum.";
    }
  }
  errors.stipend = checkNumber(form.stipend, "Stipend", { min: 0, integer: true });
  errors.batch = checkNumber(form.batch, "Batch year", { min: 2000, max: 2100, integer: true });
  errors.minCgpa = checkNumber(form.minCgpa, "Minimum CGPA", { min: 0, max: 10 });
  if (!form.noBacklogs) {
    errors.maxBacklogs = checkNumber(form.maxBacklogs, "Maximum backlogs", {
      min: 0,
      integer: true,
    });
  }
  errors.eligibleBatch = checkNumber(form.eligibleBatch, "Eligible batch", {
    min: 2000,
    max: 2100,
    integer: true,
  });

  if (blank(form.deadline)) {
    errors.deadline = "Choose the application deadline.";
  } else {
    const instant = deadlineInstant(form.deadline);
    if (instant === null) errors.deadline = "That date and time isn't valid.";
    else if (instant.getTime() <= now.getTime()) {
      errors.deadline = "The deadline must be in the future.";
    }
  }

  for (const key of Object.keys(errors) as (keyof JobFormState)[]) {
    if (errors[key] === undefined) delete errors[key];
  }
  return errors;
}

const num = (value: string) => (blank(value) ? null : Number(value));

/** Only call with a form that has no errors. */
export function toJobIn(form: JobFormState): JobIn {
  const criteria: JobCriteria = {};
  if (!blank(form.minCgpa)) criteria.min_cgpa = Number(form.minCgpa);
  if (form.noBacklogs) criteria.max_backlogs = 0;
  else if (!blank(form.maxBacklogs)) criteria.max_backlogs = Number(form.maxBacklogs);
  if (!blank(form.eligibleBatch)) criteria.batch = Number(form.eligibleBatch);
  if (form.branches.length > 0) criteria.branches = form.branches;

  return {
    company_name: form.company.trim(),
    title: form.title.trim(),
    job_type: form.jobType,
    location: form.location.trim(),
    work_mode: form.workMode,
    ctc_min_lpa: num(form.ctcMin),
    ctc_max_lpa: num(form.ctcMax),
    stipend_monthly: num(form.stipend),
    batch: num(form.batch),
    description: form.description.trim(),
    criteria,
    // An aware UTC instant, never a zoneless string.
    deadline: deadlineInstant(form.deadline)!.toISOString(),
  };
}
