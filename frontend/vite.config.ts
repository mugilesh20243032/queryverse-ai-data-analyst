/// <reference types="vitest" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev server proxies /api to the backend (prod: nginx does the same; browsers authenticate with the session cookie).
const target = process.env.API_URL ?? "http://localhost:8102";
const apiKey = process.env.API_KEY;

export default defineConfig({
  plugins: [react()],
  // Monaco (~600 kB gz) and Three.js/R3F (~220 kB gz) are large by nature; both are lazy chunks loaded only by the pages
  // that need them (Query Studio; landing/overview/schema in 3D), never on first paint.
  build: { chunkSizeWarningLimit: 2600 },
  server: {
    port: Number(process.env.VITE_PORT ?? 5173),
    watch: process.env.VITE_POLL === "true" ? { usePolling: true, interval: 300 } : undefined,
    proxy: { "/api": { target, changeOrigin: true, headers: apiKey ? { "x-api-key": apiKey } : undefined } },
  },
  test: { environment: "jsdom", globals: true, setupFiles: ["./src/test/setup.ts"], css: false },
});
