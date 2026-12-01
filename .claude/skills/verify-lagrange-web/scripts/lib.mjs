// Journey runtime for verify-web. Run journeys through `verify-web drive`,
// which sets the VERIFY_* environment; do not run them with bare `node`.
import { appendFileSync, mkdirSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { chromium, expect } from "@playwright/test";

export { expect };

function required(name) {
  const value = process.env[name];
  if (!value) {
    throw new Error(`${name} is not set; run this journey with: verify-web drive <journey.mjs>`);
  }
  return value;
}

/**
 * runJourney(id, options, body)
 *   id       feature id used for the evidence folder, e.g. "recommendations"
 *   options  { locale: "en" | "ko", viewport: { width, height } }
 *   body     async ({ page, context, step, capture, scenario, baseURL }) => void
 * Exits the process with code 0 on success and 1 on failure.
 */
export async function runJourney(id, options, body) {
  const baseURL = required("VERIFY_WEB_URL");
  const apiURL = required("VERIFY_API_URL");
  const evidenceRoot = required("VERIFY_EVIDENCE_DIR");
  const dir = join(evidenceRoot, "journeys", `${new Date().toISOString().replace(/[:.]/g, "")}-${id}`);
  mkdirSync(dir, { recursive: true, mode: 0o700 });
  const journal = join(dir, "journal.jsonl");
  const networkLog = join(dir, "network.jsonl");
  const log = (file, record) => appendFileSync(file, `${JSON.stringify(record)}\n`);
  const locale = options?.locale ?? "en";
  const viewport = options?.viewport ?? { width: 1280, height: 900 };
  let shot = 0;
  const steps = [];

  const browser = await chromium.launch({ headless: true });
  const context = await browser.newContext({ baseURL, viewport, locale: locale === "ko" ? "ko-KR" : "en-US" });
  await context.addCookies([{ name: "locale", value: locale, url: baseURL }]);
  const page = await context.newPage();
  page.setDefaultTimeout(30_000);

  page.on("requestfinished", async (request) => {
    const url = new URL(request.url());
    if (!url.pathname.startsWith("/api/v1/") && !url.pathname.startsWith("/auth/")) return;
    const response = await request.response().catch(() => null);
    let requestBody = null;
    try {
      requestBody = request.postDataJSON();
    } catch {
      requestBody = request.postData();
    }
    log(networkLog, {
      at: new Date().toISOString(),
      method: request.method(),
      path: `${url.pathname}${url.search}`,
      status: response?.status() ?? null,
      body: requestBody,
    });
  });
  page.on("pageerror", (error) => log(journal, { kind: "pageerror", message: String(error) }));

  async function capture(label, locator) {
    shot += 1;
    const stem = join(dir, `${String(shot).padStart(2, "0")}-${label.replace(/[^a-zA-Z0-9_-]+/g, "-")}`);
    await page.screenshot({ path: `${stem}.png`, fullPage: true });
    const aria = await (locator ?? page.locator("body")).ariaSnapshot();
    writeFileSync(`${stem}.aria.yml`, `# url: ${page.url()}\n${aria}\n`);
    log(journal, { kind: "capture", label, url: page.url(), files: [`${stem}.png`, `${stem}.aria.yml`] });
  }

  async function step(label, action) {
    const started = Date.now();
    log(journal, { kind: "step-start", label, url: page.url() });
    try {
      await action();
      steps.push({ label, ok: true, ms: Date.now() - started });
      log(journal, { kind: "step-ok", label, url: page.url(), ms: Date.now() - started });
    } catch (error) {
      steps.push({ label, ok: false, ms: Date.now() - started, error: String(error).slice(0, 2000) });
      log(journal, { kind: "step-fail", label, url: page.url(), error: String(error).slice(0, 2000) });
      await capture(`FAIL-${label}`).catch(() => {});
      throw error;
    }
  }

  async function scenario(values) {
    const response = await fetch(`${apiURL}/__test/scenario`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify(values ?? {}),
    });
    if (!response.ok) throw new Error(`scenario POST failed: ${response.status}`);
    log(journal, { kind: "scenario", values });
  }

  let ok = false;
  try {
    await body({ page, context, step, capture, scenario, baseURL });
    ok = true;
  } catch (error) {
    console.error(String(error));
  } finally {
    await browser.close().catch(() => {});
    writeFileSync(
      join(dir, "summary.json"),
      `${JSON.stringify(
        {
          journey: id,
          result: ok ? "passed" : "failed",
          proof_scope: "web UI against the synthetic API contract; not Rust API or database behaviour",
          run_id: process.env.VERIFY_RUN_ID,
          head: process.env.VERIFY_HEAD,
          base_url: baseURL,
          locale,
          finished_at: new Date().toISOString(),
          steps,
        },
        null,
        2,
      )}\n`,
    );
    console.log(`${ok ? "PASSED" : "FAILED"} ${id}; evidence ${dir}`);
  }
  process.exit(ok ? 0 : 1);
}
