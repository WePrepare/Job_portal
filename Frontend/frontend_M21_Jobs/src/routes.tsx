/**
 * M21 - Jobs · routes.
 *
 * Flat, absolute paths, like M15, so "here is the job" is a link a student can
 * send.
 */

import { Route } from "react-router-dom";

import { ApplicationsPage } from "./components/ApplicationsPage";
import { FitAnalysisPage } from "./components/FitAnalysisPage";
import { JobsPage } from "./components/JobsPage";
import { UpdatesPage } from "./components/UpdatesPage";

export const m21Routes = (
  <Route key="m21">
    <Route path="/jobs" element={<JobsPage />} />
    <Route path="/jobs/:jobId" element={<JobsPage />} />
    <Route path="/applications" element={<ApplicationsPage />} />
    <Route path="/applications/:applicationId/fit" element={<FitAnalysisPage />} />
    <Route path="/updates" element={<UpdatesPage />} />
  </Route>
);
