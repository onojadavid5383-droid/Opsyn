import { defineConfig, devices } from '@playwright/test';

// Browser behaviour tests against the running dev stack's API and database (docker compose up).
// Specs live in e2e/ and use the *.e2e.ts suffix so Vitest never collects them.
//
// The pages are served from a production build (`vite build`, then `vite preview` on :4173, started here), not from
// the Vite dev server on :5173: on this stack the dev server (in a container, polling files over the Windows mount)
// stopped answering for up to two minutes during runs and then reloaded the page under test (chunk 4.3, U19). The build
// is also what users get. To run against another address (the dev server included), set OPSYN_E2E_BASE_URL; nothing
// is built or started then.
const external = process.env.OPSYN_E2E_BASE_URL;
const previewPort = process.env.OPSYN_E2E_PREVIEW_PORT ?? '4173';
const previewUrl = `http://localhost:${previewPort}`;
export default defineConfig({
  testDir: './e2e',
  testMatch: '**/*.e2e.ts',
  outputDir: './e2e/.artifacts/test-results',
  fullyParallel: false,
  // The journeys share one stateful fixture on the dev stack (REF design A): they must not run concurrently
  workers: 1,
  retries: 0,
  // Real dev stack: under load one request takes 2-4 s, so an operation plus its refetch can exceed the 5 s default.
  // A wrong screen still fails; this only waits longer for a right one.
  expect: { timeout: 15_000 },
  reporter: [['list'], ['html', { outputFolder: './e2e/.artifacts/report', open: 'never' }]],
  use: {
    baseURL: external ?? previewUrl,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
  // Always a fresh build of the current source (never a server left over from an earlier run)
  webServer: external ? undefined : {
    command: `npm run build && npx vite preview --port ${previewPort} --strictPort`,
    url: previewUrl,
    // as the dev stack builds it (docker-compose.yml): API calls go to /api/v1 on the page's own origin, and the
    // preview server proxies them to the backend
    // The preview server proxies /api to the backend. 127.0.0.1, not "localhost": on Windows Node may resolve localhost
    // to ::1 first, a separate path through Docker's port forwarding; the sign-in requests of one run got no response
    // through the proxy while the backend answered directly (chunk 4.4, U22).
    env: { VITE_API_BASE_URL: '/api/v1', VITE_APP_NAME: 'Opsyn', VITE_API_PROXY_TARGET: 'http://127.0.0.1:8000' },
    reuseExistingServer: false,
    timeout: 300_000,
    stdout: 'ignore',
    stderr: 'pipe',
  },
});
