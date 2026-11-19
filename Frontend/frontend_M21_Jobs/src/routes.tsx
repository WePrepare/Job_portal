/**
 * M21 - Jobs · routes.
 *
 * Flat, absolute paths, like M15, so "here is the job" is a link a student can
 * send. The applications, fit-analysis and updates routes arrive with 12b.
 */

import { Route } from "react-router-dom";

import { JobsPage } from "./components/JobsPage";

export const m21Routes = (
  <Route key="m21">
    <Route path="/jobs" element={<JobsPage />} />
    <Route path="/jobs/:jobId" element={<JobsPage />} />
  </Route>
);
