import { defineConfig } from "@playwright/test";
if (
  !process.env.TWIGGY_TEST_RUN?.startsWith("twiggy_browser_") ||
  !/^http:\/\/127\.0\.0\.1:\d+\/api$/.test(process.env.VITE_API_URL ?? "")
)
  throw Error("Use the isolated Python browser runner.");
export default defineConfig({
  testDir: "integration",
  use: { channel: "chrome", baseURL: "http://127.0.0.1:5189" },
  webServer: {
    command: "npm run dev -- --host 127.0.0.1 --port 5189 --strictPort",
    url: "http://127.0.0.1:5189",
    reuseExistingServer: false,
  },
});
