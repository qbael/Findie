import { defineConfig, devices } from "@playwright/test";
import { fileURLToPath } from "node:url";

const root = fileURLToPath(new URL("../../", import.meta.url));
const frontend = fileURLToPath(new URL("../../frontend/", import.meta.url));
const port = process.env.PORT || "5174";
const baseURL = `http://127.0.0.1:${port}`;
const realBackend = process.env.FINDIE_INTEGRATION === "1";
const backendURL = "http://127.0.0.1:8012";
export default defineConfig({
  testDir: `${frontend}/e2e/specs`,
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 2 : 0,
  workers: process.env.CI ? 1 : undefined,
  reporter: [["html", { outputFolder: `${frontend}/playwright-report`, open: "never" }], ["list"]],
  use: { baseURL, trace: "on-first-retry", screenshot: "only-on-failure" },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
  webServer: [{
    command: `npm run dev --workspace frontend -- --port ${port}`,
    cwd: root,
    url: baseURL,
    reuseExistingServer: !process.env.CI && !realBackend,
    timeout: 30000,
    env: realBackend ? { API_PROXY_TARGET: backendURL } : {},
  }, ...(realBackend ? [{
    command: "uv run --project backend --frozen python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8012",
    cwd: root,
    url: backendURL + "/health/ready",
    env: { CORS_ORIGINS: JSON.stringify([baseURL]), MAINTENANCE_ENABLED: "false" },
    timeout: 30000,
  }] : [])],
});
