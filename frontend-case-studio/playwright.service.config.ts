import {defineConfig} from "@playwright/test";

const url = new URL(process.env.STUDIO_TEST_URL ?? "https://studio.localhost:58443");
if (url.protocol !== "https:" || !["studio.localhost","studio.test"].includes(url.hostname) ||
  url.username || url.password || url.search || url.hash || url.pathname !== "/") {
  throw new Error("STUDIO_TEST_URL must identify the disposable HTTPS Studio stack.");
}
export default defineConfig({
  testDir:"./tests/service", testMatch:"**/*.spec.ts", timeout:120000, workers:1, retries:0, forbidOnly:true,
  reporter:"./tests/service/reporter.ts", preserveOutput:"never",
  use:{
    baseURL:url.origin, browserName:"chromium", ignoreHTTPSErrors:true,
    screenshot:"off", trace:"off", video:"off", actionTimeout:8000, navigationTimeout:12000,
    launchOptions:url.hostname==="studio.localhost"?{args:["--host-resolver-rules=MAP studio.localhost 127.0.0.1"]}:{},
  },
});
