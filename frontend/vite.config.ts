import { defineConfig } from "vitest/config";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: { "/api": process.env.API_PROXY_TARGET || "http://127.0.0.1:28777" },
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
        manualChunks: {
          charts: ["recharts"],
          icons: ["lucide-react"],
          react: ["react", "react-dom", "react-router-dom"],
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
