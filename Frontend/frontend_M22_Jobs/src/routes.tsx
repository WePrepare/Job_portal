/**
 * M22 - Jobs · routes.
 *
 * Flat, absolute paths, like M15, so "here is the job" is a link a student can
 * send.
 */

import { Route } from "react-router-dom";

import { ApplicantsPage } from "./components/ApplicantsPage";
import { ApplicationsPage } from "./components/ApplicationsPage";
import { FitAnalysisPage } from "./components/FitAnalysisPage";
import { JobsPage } from "./components/JobsPage";
import { ManageJobsPage } from "./components/ManageJobsPage";
import { PostJobPage } from "./components/PostJobPage";
import { UpdatesPage } from "./components/UpdatesPage";

export const m22Routes = (
  <Route key="m22">
    <Route path="/jobs" element={<JobsPage />} />
    {/* Static before dynamic: react-router ranks `/jobs/post` above `/jobs/:jobId`. */}
    <Route path="/jobs/post" element={<PostJobPage />} />
    <Route path="/jobs/manage" element={<ManageJobsPage />} />
    <Route path="/jobs/:jobId" element={<JobsPage />} />
    <Route path="/jobs/:jobId/applicants" element={<ApplicantsPage />} />
    <Route path="/applications" element={<ApplicationsPage />} />
    <Route path="/applications/:applicationId/fit" element={<FitAnalysisPage />} />
    <Route path="/updates" element={<UpdatesPage />} />
  </Route>
);
