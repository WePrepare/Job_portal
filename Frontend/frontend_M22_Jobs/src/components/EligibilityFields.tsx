/** The eligibility rules of the post-a-job form. M02 reads them back; a mismatch is refused. */

import { useId } from "react";

import type { FormErrors, JobFormState } from "../lib/jobForm";
import { BRANCH_CODES } from "../types";
import { FormField, fieldClass } from "./FormField";

export function EligibilityFields({
  form,
  errors,
  onChange,
}: {
  form: JobFormState;
  errors: FormErrors;
  onChange: (patch: Partial<JobFormState>) => void;
}) {
  const noBacklogsId = useId();
  const branchHintId = useId();
  const toggleBranch = (code: string, on: boolean) =>
    onChange({
      branches: on ? [...form.branches, code] : form.branches.filter((b) => b !== code),
    });

  return (
    <fieldset className="panel min-w-0 p-4 sm:p-5">
      <legend className="px-1 text-section font-semibold tracking-tight text-ink">
        Eligibility rules
      </legend>
      <p className="mt-1 text-sm text-ink-soft">
        All optional. Leave a rule empty to not restrict on it.
      </p>
      <div className="mt-4 grid gap-4 sm:grid-cols-2">
        <FormField label="Minimum CGPA" error={errors.minCgpa} hint="Out of 10.">
          <input
            type="number"
            min={0}
            max={10}
            step="any"
            inputMode="decimal"
            value={form.minCgpa}
            onChange={(e) => onChange({ minCgpa: e.target.value })}
            className={fieldClass}
          />
        </FormField>
        <FormField label="Eligible batch" error={errors.eligibleBatch} hint="Year of passing.">
          <input
            type="number"
            min={2000}
            max={2100}
            inputMode="numeric"
            placeholder="e.g. 2027"
            value={form.eligibleBatch}
            onChange={(e) => onChange({ eligibleBatch: e.target.value })}
            className={fieldClass}
          />
        </FormField>
        <div>
          <FormField
            label="Maximum backlogs"
            error={errors.maxBacklogs}
            hint={form.noBacklogs ? "Not used while No active backlogs is ticked." : undefined}
          >
            <input
              type="number"
              min={0}
              inputMode="numeric"
              disabled={form.noBacklogs}
              value={form.noBacklogs ? "" : form.maxBacklogs}
              onChange={(e) => onChange({ maxBacklogs: e.target.value })}
              className={`${fieldClass} disabled:opacity-55`}
            />
          </FormField>
          <div className="mt-2 flex items-center gap-2">
            <input
              id={noBacklogsId}
              type="checkbox"
              checked={form.noBacklogs}
              onChange={(e) => onChange({ noBacklogs: e.target.checked })}
              className="h-4 w-4 accent-brand"
            />
            <label htmlFor={noBacklogsId} className="text-sm text-ink">
              No active backlogs
            </label>
          </div>
        </div>
      </div>

      <fieldset className="mt-5 min-w-0" aria-describedby={branchHintId}>
        <legend className="text-sm font-medium text-ink">
          Branches <span className="font-normal text-ink-faint">(optional)</span>
        </legend>
        <p id={branchHintId} className="mt-0.5 text-xs text-ink-soft">
          Pick the branches that may apply. None ticked means every branch.
        </p>
        <div className="mt-2 flex flex-wrap gap-2">
          {BRANCH_CODES.map((code) => {
            const on = form.branches.includes(code);
            return (
              <label
                key={code}
                className={`inline-flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-1.5 text-sm ${
                  on
                    ? "border-brand-line bg-brand-soft text-brand"
                    : "border-line bg-surface text-ink hover:border-line-strong"
                }`}
              >
                <input
                  type="checkbox"
                  checked={on}
                  onChange={(e) => toggleBranch(code, e.target.checked)}
                  className="h-4 w-4 accent-brand"
                />
                {code}
              </label>
            );
          })}
        </div>
      </fieldset>
    </fieldset>
  );
}
