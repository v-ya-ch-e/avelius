import { defineConfig, devices } from "@playwright/test"

const baseURL = process.env.STUDIO_TEST_URL || "http://127.0.0.1:4187"

export default defineConfig({
  testDir: "./tests/e2e",
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: 0,
  reporter: "list",
  use: {
    ...devices["Desktop Chrome"],
    baseURL,
    viewport: { width: 1440, height: 944 },
    trace: "off",
  },
  webServer: process.env.STUDIO_TEST_URL ? undefined : {
    command: "python3 -m http.server 4187 --bind 127.0.0.1 --directory out",
    url: baseURL,
    reuseExistingServer: false,
  },
})
