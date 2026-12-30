import { defineConfig, devices } from "@playwright/test";

const API_URL = process.env.E2E_API_URL ?? "http://localhost:8000";
const WEB_URL = process.env.E2E_WEB_URL ?? "http://localhost:3000";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  timeout: 60_000,
  reporter: [["list"]],
  use: {
    baseURL: WEB_URL,
    trace: "retain-on-failure",
    ...devices["Desktop Chrome"],
    viewport: { width: 1366, height: 900 },
  },
  webServer:
    process.env.E2E_REUSE_EXISTING === "1"
      ? undefined
      : [
          {
            command: "python -m app.migrations.runner && python scripts/bootstrap_demo.py && uvicorn app.main:app --host 127.0.0.1 --port 8000",
            url: `${API_URL}/api/v1/health`,
            reuseExistingServer: true,
            timeout: 120_000,
            cwd: "../api",
            env: {
              DATABASE_URL: process.env.E2E_DATABASE_URL ?? "postgresql://medlattice:medlattice@localhost:5432/medlattice_e2e",
              CORS_ORIGINS: WEB_URL,
              DEMO_ENGINEER_PASSWORD: "Engine-Pass-123456",
              DEMO_ANALYST_PASSWORD: "Analyst-Pass-123456",
              DEMO_REVIEWER_PASSWORD: "Reviewer-Pass-123456",
            },
          },
          {
            command: "npm run start",
            url: WEB_URL,
            reuseExistingServer: true,
            timeout: 120_000,
            env: { NEXT_PUBLIC_API_URL: API_URL },
          },
        ],
});
