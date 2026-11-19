/**
 * M22 - Jobs · wire types.
 *
 * Field names follow the backend's response and request models
 * (backend_M22_Jobs/student.py, analysis.py, router.py) exactly.
 */

export type JobType = "full_time" | "internship" | "internship_ppo";
export type WorkMode = "on_site" | "hybrid" | "remote";
export type JobStatus = "open" | "closed";
export type ApplicationStatus =
  | "applied"
  | "shortlisted"
  | "interview"
  | "offer"
  | "rejected"
  | "withdrawn";

export type Eligibility = "eligible" | "not_eligible" | "unassessed";

/** One checked criterion. `detail` is a sentence written to the student (officers never see it); M02 may add more keys. */
export interface Verdict {
  criterion: string;
  state: "meets" | "fails" | "unknown" | "scale_mismatch" | string;
  detail?: string;
  /** What the posting demands / what the resume said, when M02 gave them. */
  required?: string | null;
  yours?: string | null;
  [extra: string]: unknown;
}

export interface Fit {
  /** 0-100, or null when it could not be measured. */
  score: number | null;
  matched: string[];
  missing: string[];
  basis: string;
}

export interface JobCard {
  id: string;
  company_id: string | null;
  company_name: string;
  title: string;
  job_type: JobType;
  location: string;
  work_mode: WorkMode;
  ctc_min_lpa: number | null;
  ctc_max_lpa: number | null;
  stipend_monthly: number | null;
  batch: number | null;
  deadline: string;
  status: JobStatus;
  created_at: string;
  eligibility: Eligibility;
  eligibility_note: string | null;
  verdicts: Verdict[];
  saved: boolean;
  /** null only for a job M02 has not parsed. */
  fit: Fit | null;
}

/** `GET /v1/jobs/{id}` adds the posting text. */
export interface JobDetail extends JobCard {
  description: string;
}

export interface JobList {
  items: JobCard[];
  total: number;
  page: number;
}

export type JobTab = "all" | "recommended" | "saved";

export interface JobQuery {
  tab: JobTab;
  q: string;
  location: string;
  job_type: JobType | "";
  /** Minimum CTC in LPA; empty string = no filter. */
  ctc_min: string;
  eligible_only: boolean;
  page: number;
  page_size: number;
}

export interface ApplyIn {
  candidate_id: string;
  resume_id: string;
  /** A real boolean; unticked unless the student says so. */
  cohort_consent: boolean;
}

export interface ApplyOut {
  application_id: string;
}

export interface ApplicationCard {
  application_id: string;
  job: {
    id: string;
    title: string;
    company_name: string;
    deadline: string;
    status: JobStatus;
  };
  status: ApplicationStatus;
  applied_at: string;
  cohort_consent: boolean;
}

export interface ApplicationStatusOut {
  application_id: string;
  status: ApplicationStatus;
}

export interface FitGap {
  label: string;
  /** null when no cohort figure may be shown. */
  shortlisted_rate: number | null;
  next_step: "rewrite" | "practise" | "learn" | string;
}

export interface FitAnalysis {
  compatibility: number | null;
  gaps: FitGap[];
  cohort_used: boolean;
  note: string;
  summary: string;
  generated_at: string;
}

export interface FeedItem {
  kind: "update" | "reminder";
  job_id: string | null;
  job_title: string | null;
  text: string;
  created_at: string;
}

/** Officer request body (`POST /v1/jobs`). */
export interface JobCriteria {
  min_cgpa?: number | null;
  max_backlogs?: number | null;
  batch?: number | null;
  branches?: string[] | null;
}

export interface JobIn {
  company_id?: string | null;
  company_name: string;
  title: string;
  job_type: JobType;
  location: string;
  work_mode: WorkMode;
  ctc_min_lpa?: number | null;
  ctc_max_lpa?: number | null;
  stipend_monthly?: number | null;
  batch?: number | null;
  description?: string;
  criteria?: JobCriteria;
  deadline: string;
}

/** A row of `GET /v1/jobs/{id}/applicants`. Officers never see a resume's content. */
export interface Applicant {
  application_id: string;
  candidate_id: string;
  resume_id: string;
  status: ApplicationStatus;
  applied_at: string;
  verdicts: Verdict[] | null;
}

/** The slice of M01's `ResumeOut` needed to label a resume in a picker. */
export interface ResumeSummary {
  id: string;
  candidate_id: string;
  filename: string | null;
  created_at: string;
  is_active: boolean;
  parse_status: string;
  page_count: number;
}

/** The slice of the job that the officer's write endpoints return. */
export interface PostedJob {
  id: string;
  title: string;
  company_name: string;
  status: JobStatus;
  round_closed_at: string | null;
}

/** `GET /v1/officer/jobs[/{id}]`: one posting as the officer's list shows it. */
export interface OfficerJob {
  id: string;
  company_name: string;
  title: string;
  job_type: JobType;
  location: string;
  work_mode: WorkMode;
  deadline: string;
  status: JobStatus;
  round_closed_at: string | null;
  /** Applications that are not withdrawn. */
  applicant_count: number;
  created_at: string;
}

/** `POST /v1/jobs/{id}/updates` */
export interface PostedUpdate {
  id: string;
  text: string;
}

/** The M02 branch codes an eligibility rule may name (anything else is refused). */
export const BRANCH_CODES = [
  "CSE",
  "IT",
  "ISE",
  "ECE",
  "EEE",
  "EIE",
  "MECH",
  "CIVIL",
  "AIDS",
  "AIML",
  "CSBS",
  "CHEMICAL",
  "BIOTECH",
] as const;
