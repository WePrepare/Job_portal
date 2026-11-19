import { EmptyState } from "@ai/core";

/**
 * Shown while the session names no student (signed out, still loading, or a
 * staff account). Without it a screen would answer "nothing here" when the
 * truth is "we don't know who you are yet".
 */
export function SignInNeeded() {
  return (
    <EmptyState title="Sign in as a student" icon="student">
      This page shows your own jobs and applications, so it needs a student account.
    </EmptyState>
  );
}
