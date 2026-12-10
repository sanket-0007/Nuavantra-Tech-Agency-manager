import { defineConfig, devices } from "@playwright/test";

/**
 * E2E runs against the LOCAL stack started by `e2e/run.sh`:
 *   fireemu (Auth :9099 + Firestore :8080) → backend :8000 → vite :5173 → these tests.
 * The chromium binary comes from @sparticuz/chromium (no CDN downloads available);
 * run.sh extracts it and exports CHROMIUM_EXECUTABLE_PATH / CHROMIUM_ARGS.
 */
const executablePath = process.env.CHROMIUM_EXECUTABLE_PATH;
const args: string[] = process.env.CHROMIUM_ARGS
  ? (JSON.parse(process.env.CHROMIUM_ARGS) as string[])
  : ["--no-sandbox", "--disable-setuid-sandbox", "--disable-dev-shm-usage"];

export default defineConfig({
  testDir: "./e2e",
  timeout: 120_000,
  expect: { timeout: 20_000 },
  fullyParallel: false,
  workers: 1, // one shared emulator + one agency per spec file — serial
  retries: 0,
  reporter: [["list"], ["html", { outputFolder: "e2e-report", open: "never" }]],
  use: {
    baseURL: "http://localhost:5173",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    launchOptions: { executablePath, args }
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } },
      testIgnore: /mobile\.spec\.ts/
    },
    {
      name: "mobile",
      use: { ...devices["Pixel 7"] },
      testMatch: /mobile\.spec\.ts/
    }
  ]
});
