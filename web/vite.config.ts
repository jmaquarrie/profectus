import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development, Vite serves the SPA and proxies API calls to the FastAPI
// process. In production the API serves the built files itself.
const apiTarget = process.env.PROFECTUS_API_URL ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "0.0.0.0",
    port: 5173,
    proxy: {
      "/api": apiTarget,
      "/health": apiTarget,
    },
  },
});
