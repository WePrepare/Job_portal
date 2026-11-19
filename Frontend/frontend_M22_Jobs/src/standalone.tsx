/**
 * M22 running alone on :5222.
 *
 * Same routes and components as the shell mounts; this file only supplies the
 * providers the shell would otherwise own. The stylesheet is a copy of the
 * shell's tokens and is imported HERE and nowhere else.
 */

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";

import { ensureSession } from "@ai/core";

import { m22Routes } from "./routes";
import "./ui/standalone-theme.css";

// Alone there is no sign-in screen (that is the shell's). Without one, this
// browser is a student of its own; `?as=placement_officer` opens the staff view.
ensureSession({ role: "student", subject: crypto.randomUUID() });

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 30_000, retry: 1, refetchOnWindowFocus: false },
  },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <main className="mx-auto min-h-screen max-w-6xl px-4 py-8 sm:px-6">
          <Routes>
            <Route index element={<Navigate to="/jobs" replace />} />
            {m22Routes}
            <Route path="*" element={<p className="text-ink-soft">Nothing at this address.</p>} />
          </Routes>
        </main>
      </BrowserRouter>
    </QueryClientProvider>
  </StrictMode>,
);
