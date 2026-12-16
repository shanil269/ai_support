import { defineConfig, devices } from "@playwright/test";

// Offline E2E. Both builds are served with the production security headers
// (scripts/serve.mjs mirrors infra/web.yaml). "prod" is the real production
// build; "e2e" is the same app with the mock live client for the invite flows.
const desktop = { ...devices["Desktop Chrome"], viewport: { width: 1280, height: 800 } };
const mobile = { ...devices["Pixel 7"] };

export default defineConfig({
  testDir: "e2e",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? [["list"], ["html", { open: "never" }]] : "list",
  use: { locale: "en-US", trace: "retain-on-failure", serviceWorkers: "block" },
  projects: [
    { name: "prod-desktop", use: { ...desktop, baseURL: "http://127.0.0.1:4173" }, grepInvert: /@mock/ },
    { name: "prod-mobile", use: { ...mobile, baseURL: "http://127.0.0.1:4173" }, grepInvert: /@mock|@desktop/ },
    { name: "e2e-desktop", use: { ...desktop, baseURL: "http://127.0.0.1:4174" }, grep: /@mock/ },
    { name: "e2e-mobile", use: { ...mobile, baseURL: "http://127.0.0.1:4174" }, grep: /@mock/, grepInvert: /@desktop/ },
  ],
  webServer: [
    { command: "node scripts/serve.mjs dist 4173", url: "http://127.0.0.1:4173", reuseExistingServer: false },
    { command: "node scripts/serve.mjs dist-e2e 4174", url: "http://127.0.0.1:4174", reuseExistingServer: false },
  ],
});
