import { defineConfig, devices } from '@playwright/test';

// Browser behaviour tests against the running dev stack (docker compose up).
// Specs live in e2e/ and use the *.e2e.ts suffix so Vitest never collects them.
export default defineConfig({
  testDir: './e2e',
  testMatch: '**/*.e2e.ts',
  outputDir: './e2e/.artifacts/test-results',
  fullyParallel: false,
  // The journeys share one stateful fixture on the dev stack (REF design A): they must not run concurrently
  workers: 1,
  retries: 0,
  reporter: [['list'], ['html', { outputFolder: './e2e/.artifacts/report', open: 'never' }]],
  use: {
    baseURL: process.env.OPSYN_E2E_BASE_URL ?? 'http://localhost:5173',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
});
