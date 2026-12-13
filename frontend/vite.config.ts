import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const staticDemo = process.env.VITE_STATIC_DEMO === "true";

// In development the web app runs on port 5173 and passes /api requests
// on to the Python server on port 8000, so the two feel like one site.
// The static demo build (VITE_STATIC_DEMO=true) uses relative paths and packs
// the flag pictures into the stylesheet, so it can be hosted as a few plain files.
export default defineConfig({
  plugins: [react()],
  base: staticDemo ? "./" : "/",
  build: staticDemo ? { assetsInlineLimit: 100_000 } : {},
  server: { proxy: { "/api": "http://localhost:8000" } },
});
