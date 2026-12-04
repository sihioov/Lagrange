import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { defineConfig } from "@playwright/test";

function configuredPort(name: string, fallback: number): number {
  const value = process.env[name];
  if (value === undefined) return fallback;
  if (!/^\d+$/.test(value)) throw new Error(`${name} must be a TCP port number`);
  const port = Number(value);
  if (!Number.isInteger(port) || port < 1024 || port > 65535) {
    throw new Error(`${name} must be between 1024 and 65535`);
  }
  return port;
}

const webRoot = resolve(dirname(fileURLToPath(import.meta.url)), "../..");
const apiPort = configuredPort("INVITED_ETF_E2E_API_PORT", 38240);
const webPort = configuredPort("INVITED_ETF_E2E_WEB_PORT", 33240);
if (apiPort === webPort) throw new Error("Invited ETF browser ports must be distinct");

const apiOrigin = `http://127.0.0.1:${apiPort}`;
const appOrigin = `http://127.0.0.1:${webPort}`;
process.env["INVITED_ETF_E2E_API_ORIGIN"] = apiOrigin;

export default defineConfig({
  expect: { timeout: 5_000 },
  fullyParallel: false,
  outputDir: "test-results/invited-browser",
  projects: [
    {
      name: "chromium-invited-synthetic",
      use: {
        browserName: "chromium",
        viewport: { height: 900, width: 1280 },
      },
    },
  ],
  reporter: [["line"]],
  testDir: ".",
  testMatch: "**/*.spec.ts",
  timeout: 30_000,
  use: {
    baseURL: appOrigin,
    screenshot: "only-on-failure",
    trace: "retain-on-failure",
    video: "retain-on-failure",
  },
  webServer: [
    {
      command: "node tests/e2e/support/synthetic-api.mjs",
      cwd: webRoot,
      env: { SYNTHETIC_API_PORT: String(apiPort) },
      reuseExistingServer: false,
      timeout: 120_000,
      url: `${apiOrigin}/api/v1/auth/session`,
    },
    {
      command: `node ../../node_modules/next/dist/bin/next dev --hostname 127.0.0.1 -p ${webPort}`,
      cwd: webRoot,
      env: {
        API_INTERNAL_URL: apiOrigin,
        HOSTNAME: "127.0.0.1",
        INVITED_ETF_MODE: "synthetic",
        NEXT_TELEMETRY_DISABLED: "1",
        PORT: String(webPort),
      },
      reuseExistingServer: false,
      timeout: 120_000,
      url: `${appOrigin}/healthz`,
    },
  ],
  workers: 1,
});
