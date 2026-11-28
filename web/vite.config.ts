/// <reference types="vitest/config" />
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The web app has its own port; the API runs on 127.0.0.1:8765 (`make serve`).
// Changing this port means changing api.cors_origins in config.yaml too.
const PORT = 5173;

export default defineConfig({
  plugins: [react()],
  server: { host: "127.0.0.1", port: PORT, strictPort: true },
  preview: { host: "127.0.0.1", port: PORT, strictPort: true },
  test: {
    environment: "jsdom",
    setupFiles: ["src/test/setup.ts"],
    env: { VITE_API_URL: "http://api.test:8765" },
  },
});
