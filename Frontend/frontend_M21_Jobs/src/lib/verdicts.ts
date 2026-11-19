/**
 * Third-person wording for one eligibility verdict, for the officer's screens.
 *
 * M02's own `detail` sentence speaks to the student ("You have 8.9, the cutoff is
 * 8.0 ..."), so officers never see it. This builds a neutral line from the
 * structured fields (`criterion`, `state`, `required`, `yours`). When the stored
 * verdict has no `required`/`yours`, it falls back to the criterion and state alone.
 */

import type { Verdict } from "../types";

const LABELS: Record<string, string> = {
  cgpa: "CGPA",
  branch: "Branch",
  year_of_passing: "Batch",
  backlogs: "Backlogs",
};

export function criterionLabel(criterion: string): string {
  const known = LABELS[criterion];
  if (known) return known;
  const spaced = criterion.replace(/_/g, " ").trim();
  return spaced ? spaced.charAt(0).toUpperCase() + spaced.slice(1) : "Criterion";
}

const text = (value: unknown): string | null =>
  typeof value === "string" && value.trim() ? value.trim() : null;

/** "8.0 CGPA" -> "8.0", "2027 batch" -> "2027": the label already names what it is. */
function bare(criterion: string, value: string): string {
  if (criterion === "cgpa") return value.replace(/\s*cgpa$/i, "");
  if (criterion === "year_of_passing") return value.replace(/\s*batch$/i, "");
  return value;
}

export function verdictLine(verdict: Verdict): string {
  const label = criterionLabel(verdict.criterion);
  if (verdict.state !== "meets" && verdict.state !== "fails") {
    return `${label}: couldn't check from the resume`;
  }
  const required = text(verdict.required);
  const yours = text(verdict.yours);
  if (required && yours) {
    return `${label}: requires ${bare(verdict.criterion, required)}, resume says ${yours}`;
  }
  if (required) return `${label}: requires ${bare(verdict.criterion, required)}`;
  return label;
}
