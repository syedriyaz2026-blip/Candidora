import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": process.env.API_PROXY_TARGET || "http://127.0.0.1:28777",
      "/ws": {
        target: process.env.API_PROXY_TARGET || "http://127.0.0.1:28777",
        ws: true,
      },
    },
    // Browser reports and test artifacts are generated under the repository
    // but are not application source. Ignoring them prevents Vite's dev
    // watcher from crashing when Playwright rewrites traces during E2E runs.
    watch: {
      ignored: ["**/playwright-report/**", "**/test-results/**", "**/.runtime/**"],
    },
  },
  build: {
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes("node_modules/recharts")) return "charts";
          if (id.includes("node_modules/lucide-react")) return "icons";
          if (
            id.includes("node_modules/react/") ||
            id.includes("node_modules/react-dom/") ||
            id.includes("node_modules/react-router-dom/")
          ) {
            return "react";
          }
        },
      },
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: "./src/test-setup.ts",
    exclude: ["e2e/**", "node_modules/**"],
  },
});
