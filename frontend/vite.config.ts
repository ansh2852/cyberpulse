import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development the web app runs on port 5173 and passes /api requests
// on to the Python server on port 8000, so the two feel like one site.
export default defineConfig({
  plugins: [react()],
  server: { proxy: { "/api": "http://localhost:8000" } },
});
