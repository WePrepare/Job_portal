import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import tailwindcss from "@tailwindcss/vite";

/**
 * M22 - Jobs, standalone on its reserved port 5222. The platform shell mounts
 * the same `src/routes.tsx`; this config only serves the module on its own.
 */
const JOBS = process.env.VITE_API_BASE ?? "http://127.0.0.1:8122";
const RESUMES = process.env.VITE_RESUMES_BASE ?? "http://127.0.0.1:8101";
const JDS = process.env.VITE_JDS_BASE ?? "http://127.0.0.1:8102";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  optimizeDeps: {
    // @ai/core ships TypeScript source, so Vite must transform it.
    exclude: ["@ai/core"],
  },
  server: {
    port: 5222,
    proxy: {
      "/v1/jobs": { target: JOBS, changeOrigin: true },
      "/v1/officer": { target: JOBS, changeOrigin: true },
      "/v1/applications": { target: JOBS, changeOrigin: true },
      "/v1/job-updates": { target: JOBS, changeOrigin: true },
      // Standalone only: the resume picker reads M01, and M02 is for links.
      "/v1/resumes": { target: RESUMES, changeOrigin: true },
      "/v1/jds": { target: JDS, changeOrigin: true },
    },
  },
  preview: { port: 5222 },
});
