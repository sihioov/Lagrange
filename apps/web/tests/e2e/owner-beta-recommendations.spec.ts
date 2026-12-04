import { expect, test } from "@playwright/test";
import { ownerBetaRunSchema } from "@/lib/products/owner-beta-contracts";
import { appAlert } from "./support/alerts";

const syntheticApiOrigin = process.env["SYNTHETIC_API_ORIGIN"] ?? "http://127.0.0.1:38180";
const appOrigin = process.env["PLAYWRIGHT_BASE_URL"] ?? "http://127.0.0.1:33000";

async function setScenario(
  request: import("@playwright/test").APIRequestContext,
  scenario: Record<string, string>,
): Promise<void> {
  const response = await request.post(`${syntheticApiOrigin}/__test/scenario`, { data: scenario });
  expect(response.ok()).toBe(true);
}

async function paperBalanceCalls(
  request: import("@playwright/test").APIRequestContext,
): Promise<Array<{ readonly body_empty: boolean; readonly has_csrf: boolean }>> {
  const response = await request.get(`${syntheticApiOrigin}/__test/owner-paper-balance-state`);
  expect(response.ok()).toBe(true);
  return ((await response.json()) as { calls: Array<{ body_empty: boolean; has_csrf: boolean }> })
    .calls;
}

async function resolveWithin<T>(promise: Promise<T>, timeoutMs: number, label: string): Promise<T> {
  let timer: ReturnType<typeof setTimeout> | undefined;
  try {
    return await Promise.race([
      promise,
      new Promise<never>((_resolve, reject) => {
        timer = setTimeout(() => reject(new Error(`${label} timed out`)), timeoutMs);
      }),
    ]);
  } finally {
    if (timer !== undefined) clearTimeout(timer);
  }
}

test("owner reads only the sealed price-return recommendation surface", async ({
  page,
  request,
}) => {
  await setScenario(request, {
    entitlement: "active",
    ownerBetaAccessMode: "owner_only",
    role: "owner",
  });

  await page.goto("/recommendations");

  await expect(
    page.getByRole("heading", { level: 1, name: "Owner-only recommendations" }),
  ).toBeVisible();
  const warnings = page.getByRole("status", { name: "Recommendation warnings" }).first();
  await expect(warnings).toContainText("Owner-only");
  await expect(warnings).toContainText("Price-return only");
  await expect(warnings).toContainText("Vendor snapshot");
  await expect(warnings).toContainText("Non-strict PIT");
  const report = page.getByRole("region", {
    name: "Owner-only recommendation",
    exact: true,
  });
  await expect(report.getByText("069500.KRX")).toBeVisible();
  await expect(report).toContainText("Selected under the selection criteria");
  await expect(report).toContainText("Cash allocation: 20.00%");
  await expect(page.getByText("Synthetic QA data")).toHaveCount(0);
});

test("member cannot enumerate owner-beta recommendations", async ({ page, request }) => {
  await setScenario(request, {
    entitlement: "active",
    ownerBetaAccessMode: "owner_only",
    ownerBalance: "enabled",
    role: "member",
  });

  await page.goto("/recommendations");

  await expect(appAlert(page)).toContainText("Owner access required");
  await expect(page.getByText("069500.KRX")).toHaveCount(0);
  await expect(page.getByText("Price-return only")).toHaveCount(0);
  await expect(page.getByRole("heading", { name: "KIS paper account balance" })).toHaveCount(0);
  await expect(page.getByRole("button", { name: "Read balance" })).toHaveCount(0);
  await expect(
    page.getByRole("button", { name: "Generate owner-only recommendation" }),
  ).toHaveCount(0);
});

test("paper balance is manual, independent of recommendations, and retains stale data", async ({
  page,
  request,
}) => {
  await setScenario(request, {
    ...OWNER_DAILY,
    ownerBalance: "stale_after_first",
    ownerBetaRuns: "empty",
  });
  await page.goto("/recommendations");

  const panel = page.getByRole("region", { name: "KIS paper account balance" });
  await expect(panel).toContainText("No balance has been read in this page yet.");
  await expect(page.getByText("No owner-only recommendation runs are available.")).toBeVisible();
  expect(await paperBalanceCalls(request)).toHaveLength(0);

  const runForm = page.getByRole("form", { name: "Generate owner-only recommendation" });
  const submitted = page.waitForResponse(
    (value) =>
      value.request().method() === "POST" &&
      value.url().endsWith("/api/v1/recommendations/owner-beta/price-only/runs"),
  );
  await runForm.getByRole("button", { name: "Generate owner-only recommendation" }).click();
  const submissionResponse = await submitted;
  expect(submissionResponse.status()).toBe(202);
  expect(await submissionResponse.json()).toEqual({
    job_id: "00000000-0000-4000-8000-000000000701",
    run_id: "00000000-0000-4000-8000-000000000601",
    status: "PENDING",
  });
  expect(await paperBalanceCalls(request)).toHaveLength(0);

  await setScenario(request, {
    ...OWNER_DAILY,
    ownerBalance: "stale_after_first",
    ownerBetaRuns: "present",
  });
  await page.reload();
  await expect(page.getByRole("heading", { name: "Owner-only run history" })).toBeVisible();
  await expect(
    page.getByRole("link", { name: "00000000-0000-4000-8000-000000000601" }),
  ).toBeVisible();
  expect(await paperBalanceCalls(request)).toHaveLength(0);

  await panel.getByRole("button", { name: "Read balance" }).click();
  await expect(panel).toContainText("Read complete");
  await expect(panel).toContainText("Test data (VTS fixture)");
  await expect(panel).toContainText("₩321,000");
  const etfRow = panel.getByRole("row").filter({ hasText: "Synthetic ETF" });
  await expect(etfRow).toContainText("069500");
  await expect(etfRow).toContainText("8");
  await expect(etfRow).toContainText("4");
  const stockRow = panel.getByRole("row").filter({ hasText: "Synthetic common stock" });
  await expect(stockRow).toContainText("123456");
  await expect(stockRow).toContainText("2");
  await expect(stockRow).toContainText("1");
  await expect(panel.getByRole("table")).toContainText("Holdings");
  await expect(panel.getByRole("columnheader", { name: "Instrument code" })).toBeVisible();
  await expect(panel.getByRole("columnheader", { name: "Instrument name" })).toBeVisible();

  await panel.getByRole("button", { name: "Read balance" }).click();
  await expect(panel).toContainText("Last read balance · stale");
  expect(await paperBalanceCalls(request)).toEqual([
    { body_empty: true, has_csrf: true },
    { body_empty: true, has_csrf: true },
  ]);
});

test("an unavailable first balance read shows a no-snapshot error", async ({ page, request }) => {
  await setScenario(request, { ...OWNER_DAILY, ownerBalance: "unavailable" });
  await page.goto("/recommendations");
  const panel = page.getByRole("region", { name: "KIS paper account balance" });
  await panel.getByRole("button", { name: "Read balance" }).click();
  await expect(panel).toContainText("Balance read failed: no successful balance is available yet.");
  await expect(panel).not.toContainText("No balance has been read in this page yet.");
  expect(await paperBalanceCalls(request)).toEqual([{ body_empty: true, has_csrf: true }]);
});

test("a recoverable failure keeps the last successful balance marked stale", async ({
  page,
  request,
}) => {
  await setScenario(request, { ...OWNER_DAILY, ownerBalance: "failure_after_first" });
  await page.goto("/recommendations");
  const panel = page.getByRole("region", { name: "KIS paper account balance" });
  await panel.getByRole("button", { name: "Read balance" }).click();
  await expect(panel).toContainText("Read complete");
  await panel.getByRole("button", { name: "Read balance" }).click();
  await expect(panel).toContainText("Balance read failed.");
  await expect(panel).toContainText("Last read balance · stale");
  await expect(panel).toContainText("₩321,000");
});

test("an unavailable balance from another source clears the prior snapshot", async ({
  page,
  request,
}) => {
  await setScenario(request, { ...OWNER_DAILY, ownerBalance: "source_change_after_first" });
  await page.goto("/recommendations");
  const panel = page.getByRole("region", { name: "KIS paper account balance" });
  await panel.getByRole("button", { name: "Read balance" }).click();
  await expect(panel).toContainText("₩321,000");

  await panel.getByRole("button", { name: "Read balance" }).click();
  await expect(panel).toContainText("Balance read failed: no successful balance is available yet.");
  await expect(panel).not.toContainText("₩321,000");
  await expect(panel).not.toContainText("Last read balance · stale");
});

test("same-source unavailable balance retains the last snapshot as stale", async ({
  page,
  request,
}) => {
  await setScenario(request, { ...OWNER_DAILY, ownerBalance: "unavailable_after_first" });
  await page.goto("/recommendations");
  const panel = page.getByRole("region", { name: "KIS paper account balance" });
  await panel.getByRole("button", { name: "Read balance" }).click();
  await expect(panel).toContainText("₩321,000");

  await panel.getByRole("button", { name: "Read balance" }).click();
  await expect(panel).toContainText(
    "Balance read failed. The last read balance, if available, may be stale.",
  );
  await expect(panel).toContainText("Last read balance · stale");
  await expect(panel).toContainText("₩321,000");
});

test("a disabled balance capability clears the displayed snapshot", async ({ page, request }) => {
  await setScenario(request, { ...OWNER_DAILY, ownerBalance: "enabled" });
  await page.goto("/recommendations");
  const panel = page.getByRole("region", { name: "KIS paper account balance" });
  await panel.getByRole("button", { name: "Read balance" }).click();
  await expect(panel).toContainText("₩321,000");

  await setScenario(request, { ...OWNER_DAILY, ownerBalance: "off" });
  await panel.getByRole("button", { name: "Read balance" }).click();
  await expect(panel).toContainText("Owner verification or session access was lost.");
  await expect(panel).not.toContainText("₩321,000");
});

test("logout clears balance immediately and suppresses an in-flight read", async ({
  page,
  request,
}) => {
  await setScenario(request, { ...OWNER_DAILY, ownerBalance: "delayed_after_first" });
  await page.goto("/recommendations");
  const panel = page.getByRole("region", { name: "KIS paper account balance" });
  await panel.getByRole("button", { name: "Read balance" }).click();
  await expect(panel).toContainText("₩321,000");

  const delayedReadFailure = page.waitForEvent(
    "requestfailed",
    (request) =>
      request.method() === "POST" &&
      request.url().endsWith("/api/v1/recommendations/owner-beta/paper-balance/read"),
  );
  await panel.getByRole("button", { name: "Read balance" }).click();
  await expect.poll(async () => paperBalanceCalls(request)).toHaveLength(2);

  let logoutStarted!: () => void;
  const logoutRequestStarted = new Promise<void>((resolve) => {
    logoutStarted = resolve;
  });
  let releaseLogout!: () => void;
  const logoutGate = new Promise<void>((resolve) => {
    releaseLogout = resolve;
  });
  await page.route("**/api/v1/auth/logout", async (route) => {
    logoutStarted();
    await logoutGate;
    await route.fulfill({ status: 204 });
  });
  const logoutResponse = page.waitForResponse(
    (response) =>
      response.request().method() === "POST" && response.url().endsWith("/api/v1/auth/logout"),
  );
  await page.getByRole("button", { name: "Sign out" }).click();
  try {
    await resolveWithin(logoutRequestStarted, 5_000, "same-tab logout request");
    await resolveWithin(delayedReadFailure, 5_000, "same-tab balance abort");
    await expect(panel).toContainText("Owner verification or session access was lost.");
    await expect(panel).not.toContainText("₩321,000");
  } finally {
    releaseLogout();
  }
  expect((await resolveWithin(logoutResponse, 5_000, "same-tab logout response")).status()).toBe(
    204,
  );
  await expect(page).toHaveURL(/\/login$/);
});

test("logout in another tab aborts a balance read and completes without waiting for it", async ({
  page,
  request,
}) => {
  await setScenario(request, { ...OWNER_DAILY, ownerBalance: "delayed_after_first" });
  await page.goto("/recommendations");
  const panel = page.getByRole("region", { name: "KIS paper account balance" });
  await panel.getByRole("button", { name: "Read balance" }).click();
  await expect(panel).toContainText("₩321,000");

  const otherTab = await page.context().newPage();
  await otherTab.goto("/recommendations");
  await expect(otherTab.getByRole("region", { name: "KIS paper account balance" })).toBeVisible();
  const delayedReadFailure = page.waitForEvent(
    "requestfailed",
    (pendingRequest) =>
      pendingRequest.method() === "POST" &&
      pendingRequest.url().endsWith("/api/v1/recommendations/owner-beta/paper-balance/read"),
  );
  await panel.getByRole("button", { name: "Read balance" }).click();
  await expect.poll(async () => paperBalanceCalls(request)).toHaveLength(2);

  await otherTab.route("**/api/v1/auth/logout", (route) => route.fulfill({ status: 204 }));
  const logoutResponse = otherTab.waitForResponse(
    (response) =>
      response.request().method() === "POST" && response.url().endsWith("/api/v1/auth/logout"),
  );
  await otherTab.getByRole("button", { name: "Sign out" }).click();
  expect((await resolveWithin(logoutResponse, 5_000, "second-tab logout")).status()).toBe(204);
  await resolveWithin(delayedReadFailure, 5_000, "second-tab balance abort");
  await expect(panel).toContainText("Owner verification or session access was lost.");
  await expect(panel).not.toContainText("₩321,000");
});

test("Korean paper balance labels name the broker and mark fixture data", async ({
  page,
  request,
}) => {
  await setScenario(request, {
    ...OWNER_DAILY,
    ownerBalance: "enabled",
    ownerBetaRuns: "empty",
  });
  await page.context().addCookies([{ name: "locale", value: "ko", url: appOrigin }]);
  await page.goto("/recommendations");

  const panel = page.getByRole("region", { name: "한투 모의계좌 잔고" });
  await expect(panel.getByRole("button", { name: "잔고 조회" })).toBeVisible();
  await panel.getByRole("button", { name: "잔고 조회" }).click();
  await expect(panel).toContainText("테스트 데이터 (VTS 픽스처)");
  await expect(panel.getByText("조회 시각", { exact: true })).toBeVisible();
  await expect(panel.getByRole("table")).toContainText("보유 종목");
  await expect(panel.getByRole("columnheader", { name: "종목 코드" })).toBeVisible();
  await expect(panel.getByRole("columnheader", { name: "종목명" })).toBeVisible();
  await expect(panel.getByRole("row").filter({ hasText: "Synthetic common stock" })).toContainText(
    "123456",
  );
  await expect(panel.getByRole("columnheader", { name: "보유 수량" })).toBeVisible();
  await expect(panel.getByRole("columnheader", { name: "주문 가능 수량" })).toBeVisible();
  await expect(panel).toContainText("₩321,000");
});

test("owner keeps the beta contract labels when entitlement blocks payloads", async ({
  page,
  request,
}) => {
  await setScenario(request, {
    entitlement: "blocked",
    ownerBetaAccessMode: "owner_only",
    role: "owner",
  });

  await page.goto("/recommendations");

  const warnings = page.getByRole("status", { name: "Recommendation warnings" });
  await expect(warnings).toContainText("Owner-only");
  await expect(warnings).toContainText("Price-return only");
  await expect(warnings).toContainText("Vendor snapshot");
  await expect(warnings).toContainText("Non-strict PIT");
  await expect(appAlert(page)).toContainText("Recommendation data is blocked");
  await expect(page.getByText("069500.KRX")).toHaveCount(0);
});

const DAILY_CONFIG_ID = "00000000-0000-4000-8000-000000000101";
const SECOND_DAILY_CONFIG_ID = "00000000-0000-4000-8000-000000000104";
const DAILY_PATH = "/api/v1/recommendations/owner-beta/price-only/daily-state";
const OWNER_DAILY = {
  entitlement: "active",
  ownerBetaAccessMode: "owner_only",
  role: "owner",
};

test("daily configuration creation requires an explicit unchecked opt-in", async ({
  page,
  request,
}) => {
  await setScenario(request, OWNER_DAILY);
  await page.goto("/strategies");
  const form = page.getByRole("form", { name: "Configure Relative momentum" });
  const checkbox = form.getByRole("checkbox", { name: /^Automatic daily recommendations/ });
  await expect(checkbox).not.toBeChecked();
  const posted = page.waitForRequest(
    (value) =>
      value.method() === "POST" && value.url().endsWith("/strategies/relative_momentum/configs"),
  );
  await form.getByRole("button", { name: "Save strategy configuration" }).click();
  const create = await posted;
  expect(create.postDataJSON()).toEqual({
    config: { lookback_months: 12, top_n: 3 },
    is_active: true,
    owner_beta_daily_enabled: false,
    strategy_version: "1.0.0",
  });
  await expect(form.getByRole("status")).toContainText("Configuration saved");
  await expect(page.getByRole("switch").first()).toHaveAttribute("aria-checked", "false");
  await checkbox.check();
  const optedIn = page.waitForRequest(
    (value) =>
      value.method() === "POST" && value.url().endsWith("/strategies/relative_momentum/configs"),
  );
  await form.getByRole("button", { name: "Save strategy configuration" }).click();
  expect((await optedIn).postDataJSON().owner_beta_daily_enabled).toBe(true);
  await expect(page.getByRole("switch").first()).toHaveAttribute("aria-checked", "true");
});

test("daily toggle persists only the selected preference and keeps runtime-off distinct", async ({
  page,
  request,
}) => {
  await setScenario(request, OWNER_DAILY);
  await page.goto(`/recommendations?daily_config_id=${DAILY_CONFIG_ID}`);
  const toggle = page.getByRole("switch", { name: /^Automatic daily recommendations/ });
  await expect(toggle).toHaveAttribute("aria-checked", "false");
  const pending = page.waitForRequest(
    (value) =>
      value.method() === "PATCH" && value.url().endsWith(`/strategy-configs/${DAILY_CONFIG_ID}`),
  );
  await toggle.click();
  const mutation = await pending;
  expect(mutation.postDataJSON()).toEqual({ owner_beta_daily_enabled: true });
  expect(mutation.headers()["x-csrf-token"]).toBeTruthy();
  expect(mutation.headers()["idempotency-key"]).toBeTruthy();
  await expect(toggle).toHaveAttribute("aria-checked", "true");
  const panel = page.getByRole("region", { name: "Daily recommendation status" });
  await expect(panel).toContainText("Daily execution is disabled for this release or service");
  await page.reload();
  await expect(toggle).toHaveAttribute("aria-checked", "true");
  await toggle.click();
  await expect(toggle).toHaveAttribute("aria-checked", "false");
});

test("daily preference rejection keeps the confirmed setting", async ({ page, request }) => {
  await setScenario(request, { ...OWNER_DAILY, dailyPatch: "denied" });
  await page.goto("/recommendations");
  const toggle = page.getByRole("switch", { name: /^Automatic daily recommendations/ });
  await expect(toggle).toHaveAttribute("aria-checked", "false");
  await toggle.click();
  await expect(appAlert(page)).toContainText("The setting could not be confirmed");
  await expect(toggle).toHaveAttribute("aria-checked", "false");
  await expect(toggle).toBeEnabled();
  expect(page.url()).not.toContain("/login");
});

test("daily result survives missing history discovery with four distinct dates", async ({
  page,
  request,
}) => {
  await setScenario(request, {
    ...OWNER_DAILY,
    dailyDiscovery: "unavailable",
    dailyEnabled: "true",
    dailyRuntime: "enabled",
    dailyState: "current",
  });
  await page.goto("/recommendations");
  const panel = page.getByRole("region", { name: "Daily recommendation status" });
  await expect(panel).toContainText("Expected session published");
  for (const label of [
    "Expected trading session",
    "Daily input coverage ends",
    "Latest daily result as-of",
    "Published at (KST)",
  ]) {
    await expect(panel.getByText(label, { exact: true })).toBeVisible();
  }
  await expect(panel).toContainText("Oct 15, 2026");
  await expect(panel).toContainText("5:00 PM KST");
  await expect(appAlert(page)).toContainText("Manual historical runs unavailable");
  const report = page.getByRole("region", { name: "Owner-only recommendation", exact: true });
  await expect(report).toContainText("Automatic daily run");
  await expect(report.getByText("069500.KRX")).toBeVisible();
  await report.getByText("Audit details", { exact: true }).click();
  await expect(report).toContainText("Daily admission commitment");
  await expect(report).toContainText("Historical base commitments");
});

test("owner sends only the current 069500.KRX Daily target to the synthetic VTS recipient", async ({
  page,
  request,
}, testInfo) => {
  await setScenario(request, {
    ...OWNER_DAILY,
    dailyEnabled: "true",
    dailyRuntime: "enabled",
    dailyState: "current",
  });
  await page.goto(`/recommendations?daily_config_id=${DAILY_CONFIG_ID}`);
  const panel = page.getByRole("region", { name: "Daily recommendation status" });
  const handoff = panel.getByRole("button", { name: "Send 069500.KRX preview to VTS" });
  await expect(handoff).toBeVisible();
  await handoff.click();
  await expect(panel).toContainText("VTS accepted the one-time recommendation preview.");
  await panel.screenshot({ path: testInfo.outputPath("owner-vts-current-handoff.png") });

  const response = await request.get(`${syntheticApiOrigin}/__test/owner-beta/vts-handoff-state`);
  expect(response.ok()).toBe(true);
  const state = (await response.json()) as {
    calls: Array<{
      body: Record<string, unknown>;
      has_csrf: boolean;
      request_id: string;
    }>;
  };
  expect(state.calls).toHaveLength(1);
  expect(state.calls[0]).toEqual({
    body: {
      strategy_config_id: DAILY_CONFIG_ID,
      published_run_id: "00000000-0000-4000-8000-000000000602",
      recommendation_as_of: "2026-10-15",
      published_at: "2026-10-15T08:00:00Z",
      target_instrument_id: "069500.KRX",
      purpose: { kind: "preview" },
    },
    has_csrf: true,
    request_id: expect.stringMatching(/^[0-9a-f-]{36}$/i),
  });
});

test("daily handoff stays hidden when the latest publication is stale", async ({
  page,
  request,
}, testInfo) => {
  await setScenario(request, {
    ...OWNER_DAILY,
    dailyEnabled: "true",
    dailyRuntime: "enabled",
    dailyState: "stale",
  });
  await page.goto(`/recommendations?daily_config_id=${DAILY_CONFIG_ID}`);
  const panel = page.getByRole("region", { name: "Daily recommendation status" });
  await expect(panel).toContainText("Update overdue");
  await expect(panel.getByRole("button", { name: "Send 069500.KRX preview to VTS" })).toHaveCount(
    0,
  );
  await panel.screenshot({ path: testInfo.outputPath("owner-vts-stale-handoff-unavailable.png") });
});

test("daily refresh preserves results through blocked stale and unavailable states", async ({
  page,
  request,
}) => {
  const scenario = { ...OWNER_DAILY, dailyEnabled: "true", dailyRuntime: "enabled" };
  await setScenario(request, { ...scenario, dailyState: "current" });
  await page.goto("/recommendations");
  const panel = page.getByRole("region", { name: "Daily recommendation status" });
  const report = page.getByRole("region", { name: "Owner-only recommendation", exact: true });
  await expect(panel).toContainText("Expected session published");
  for (const [state, label] of [
    ["blocked", "Input blocked"],
    ["stale", "Update overdue"],
    ["unavailable", "Current status not verified"],
  ] as const) {
    await setScenario(request, { ...scenario, dailyState: state });
    await panel.getByRole("button", { name: "Refresh daily status" }).click();
    await expect(panel).toContainText(label);
    await expect(panel).not.toContainText("Expected session published");
    await expect(report.getByText("069500.KRX")).toBeVisible();
    await expect(report).toContainText("2026-10-15");
    await expect(panel).toContainText("Oct 15, 2026");
    if (state !== "unavailable") {
      await page.reload();
      await expect(panel).toContainText(label);
      await expect(report).toContainText("2026-10-15");
    }
  }
});

test("daily overview waits for the matching server report and retries an unacknowledged refresh", async ({
  page,
  request,
}) => {
  await setScenario(request, {
    ...OWNER_DAILY,
    dailyEnabled: "true",
    dailyRuntime: "enabled",
    dailyState: "current",
  });
  await page.goto("/recommendations");
  const panel = page.getByRole("region", { name: "Daily recommendation status" });
  const report = page.getByRole("region", { name: "Owner-only recommendation", exact: true });
  await expect(panel).toContainText("Expected session published");
  let serverRefreshes = 0;
  page.on("request", (request) => {
    if (
      new URL(request.url()).pathname === "/recommendations" &&
      request.headers()["rsc"] === "1"
    ) {
      serverRefreshes += 1;
    }
  });
  await page.route(`**${DAILY_PATH}?*`, async (route) => {
    const response = await route.fetch();
    await route.fulfill({
      response,
      json: {
        ...(await response.json()),
        expected_session: "2026-10-16",
        data_support_end: "2026-10-16",
        recommendation_as_of: "2026-10-16",
        published_run_id: "00000000-0000-4000-8000-000000000604",
        current_reservation_run_id: "00000000-0000-4000-8000-000000000604",
        published_at: "2026-10-16T08:00:00Z",
        observed_at: "2026-10-16T08:01:00Z",
      },
    });
  });
  await panel.getByRole("button", { name: "Refresh daily status" }).click();
  await expect.poll(() => serverRefreshes).toBeGreaterThan(0);
  await expect(panel).toContainText("Current status not verified");
  await expect(panel).not.toContainText("Expected session published");
  await expect(panel).not.toContainText("Oct 16, 2026");
  await expect(report).toContainText("2026-10-15");
  const priorRefreshes = serverRefreshes;
  await panel.getByRole("button", { name: "Refresh daily status" }).click();
  await expect.poll(() => serverRefreshes).toBeGreaterThan(priorRefreshes);
  await expect(panel).toContainText("Current status not verified");
  await expect(panel).not.toContainText("Expected session published");
  await expect(report).toContainText("2026-10-15");
});

test("daily pending and failed runs retain a prior result across paginated history", async ({
  page,
  request,
}) => {
  for (const state of ["queued", "failed"] as const) {
    await setScenario(request, {
      ...OWNER_DAILY,
      dailyEnabled: "true",
      dailyHistory: "paged",
      dailyRuntime: "enabled",
      dailyState: state,
    });
    const pendingId = "00000000-0000-4000-8000-000000000603";
    const runPath = "/api/v1/recommendations/owner-beta/price-only/runs";
    const response = await request.get(`${syntheticApiOrigin}${runPath}/${pendingId}`);
    expect(response.status()).toBe(200);
    const fixture = ownerBetaRunSchema.parse(await response.json());
    expect(fixture.status).toBe(state === "queued" ? "PENDING" : "FAILED");
    expect(fixture.items).toEqual([]);
    if (state === "failed") {
      expect(fixture.error_code).toBe("OWNER_BETA_COMPUTATION_FAILED");
      const withoutError = { ...fixture, error_code: undefined };
      expect(ownerBetaRunSchema.safeParse(withoutError).success).toBe(false);
    } else {
      expect(fixture.error_code).toBeUndefined();
      const withError = { ...fixture, error_code: "OWNER_BETA_COMPUTATION_FAILED" };
      expect(ownerBetaRunSchema.safeParse(withError).success).toBe(false);
    }
    await page.goto("/recommendations");
    const panel = page.getByRole("region", { name: "Daily recommendation status" });
    await expect(panel).toContainText(state === "queued" ? "Queued" : "Run failed");
    await expect(
      page.getByRole("main").getByText("Previous successful result", { exact: true }),
    ).toBeVisible();
    const report = page.getByRole("region", { name: "Owner-only recommendation", exact: true });
    await expect(report).toContainText("2026-10-15");
    await expect(report.getByText("069500.KRX")).toBeVisible();
  }
  await setScenario(request, {
    ...OWNER_DAILY,
    dailyEnabled: "true",
    dailyHistory: "manual",
    dailyRuntime: "enabled",
    dailyState: "queued",
  });
  await page.goto("/recommendations");
  const report = page.getByRole("region", { name: "Owner-only recommendation", exact: true });
  await expect(report).toContainText("Manual historical run");
  const panel = page.getByRole("region", { name: "Daily recommendation status" });
  await expect(panel).toContainText("Queued");
  await expect(panel).not.toContainText("Expected session published");
  await expect(panel).not.toContainText("Aug 19, 2026");
});

test("daily configuration switch isolates dates and late client observations", async ({
  page,
  request,
}) => {
  const stepOptions = { timeout: 5_000 };
  const panel = page.getByRole("region", { name: "Daily recommendation status" });
  await test.step(
    "R2_DAILY_SWITCH_SETUP",
    async () => {
      await setScenario(request, {
        ...OWNER_DAILY,
        dailyConfigs: "two",
        dailyEnabled: "true",
        dailyRuntime: "enabled",
        dailyState: "current",
      });
      await page.goto("/recommendations", { timeout: 5_000 });
      await expect(panel).toContainText("Expected session published");
    },
    stepOptions,
  );
  let release: (() => void) | undefined;
  const gate = new Promise<void>((resolve) => {
    release = resolve;
  });
  let intercepted = false;
  let delivered = false;
  let deliveryRejected = false;
  let oldRequest: import("@playwright/test").Request | undefined;
  const origin = new URL(page.url()).origin;
  const matchDaily = (url: URL): boolean =>
    url.origin === origin &&
    url.pathname === DAILY_PATH &&
    url.searchParams.get("strategy_config_id") === DAILY_CONFIG_ID;
  const holdDaily = async (route: import("@playwright/test").Route): Promise<void> => {
    oldRequest = route.request();
    const response = await route.fetch({ timeout: 5_000 });
    expect(response.status()).toBe(200);
    intercepted = true;
    await gate;
    try {
      await route.fulfill({ response });
    } catch {
      deliveryRejected = true;
    } finally {
      delivered = true;
    }
  };
  try {
    await test.step(
      "R2_DAILY_SWITCH_HOLD",
      async () => {
        await page.route(matchDaily, holdDaily, { times: 1 });
        await panel.getByRole("button", { name: "Refresh daily status" }).click({
          noWaitAfter: true,
          timeout: 5_000,
        });
        await expect
          .poll(() => intercepted, {
            message: "old configuration response intercepted",
            timeout: 5_000,
          })
          .toBe(true);
      },
      stepOptions,
    );
    await test.step(
      "R2_DAILY_SWITCH_SELECT",
      async () => {
        // The wrapping label also contains the option text. Match its fixed
        // prompt, then require the exact form control before changing its value.
        const selector = page.getByLabel(/^Select a strategy configuration\./);
        await expect(selector).toHaveAttribute("id", "daily-config-id");
        await expect(selector).toHaveAttribute("name", "daily_config_id");
        const configIds = await selector
          .locator("option")
          .evaluateAll((options) => options.map((option) => option.getAttribute("value")));
        expect(new Set(configIds).size).toBe(configIds.length);
        await selector.selectOption(SECOND_DAILY_CONFIG_ID, { timeout: 5_000 });
        await expect(selector).toHaveValue(SECOND_DAILY_CONFIG_ID);
      },
      stepOptions,
    );
    await test.step(
      "R2_DAILY_SWITCH_NAVIGATE",
      async () => {
        await page.getByRole("button", { name: "View this configuration" }).click({
          noWaitAfter: true,
          timeout: 5_000,
        });
        await expect(page).toHaveURL(new RegExp(`daily_config_id=${SECOND_DAILY_CONFIG_ID}`));
      },
      stepOptions,
    );
    await test.step(
      "R2_DAILY_SWITCH_RELEASE",
      async () => {
        release?.();
        await expect
          .poll(() => delivered, {
            message: "old configuration response completed",
            timeout: 5_000,
          })
          .toBe(true);
        if (deliveryRejected) {
          await expect
            .poll(() => oldRequest !== undefined && oldRequest.failure() !== null, {
              message: "navigation canceled the old configuration request",
              timeout: 5_000,
            })
            .toBe(true);
        }
      },
      stepOptions,
    );
    await test.step(
      "R2_DAILY_SWITCH_VERIFY",
      async () => {
        await test.step("R2_DAILY_SWITCH_VERIFY_STATUS", async () => {
          await expect(panel).toContainText("Automatic updates off");
        });
        // Observation time is not a recommendation date. The second config
        // has no session, coverage, publication or due date, but was observed.
        for (const [stepTitle, label] of [
          ["R2_DAILY_SWITCH_VERIFY_EXPECTED_SESSION", "Expected trading session"],
          ["R2_DAILY_SWITCH_VERIFY_COVERAGE", "Daily input coverage ends"],
          ["R2_DAILY_SWITCH_VERIFY_RESULT_DATE", "Latest daily result as-of"],
          ["R2_DAILY_SWITCH_VERIFY_PUBLISHED_AT", "Published at (KST)"],
          ["R2_DAILY_SWITCH_VERIFY_DUE_AT", "Update due (KST)"],
        ] as const) {
          await test.step(stepTitle, async () => {
            const value = panel.getByText(label, { exact: true }).locator("..").locator("dd");
            await expect(value).toHaveText("Not reported");
          });
        }
        await test.step("R2_DAILY_SWITCH_VERIFY_OBSERVED_DATE", async () => {
          const observed = panel
            .getByText("Observed at (KST)", { exact: true })
            .locator("..")
            .locator("dd");
          await expect(observed).toContainText("Oct 15, 2026");
        });
        await test.step("R2_DAILY_SWITCH_VERIFY_OBSERVED_TIME", async () => {
          const observed = panel
            .getByText("Observed at (KST)", { exact: true })
            .locator("..")
            .locator("dd");
          await expect(observed).toContainText("5:01 PM KST");
        });
        await test.step("R2_DAILY_SWITCH_VERIFY_TOGGLE", async () => {
          await expect(page.getByRole("switch")).toHaveAttribute("aria-checked", "false");
        });
        await test.step("R2_DAILY_SWITCH_VERIFY_HISTORY_ABSENT", async () => {
          await expect(
            page.getByRole("region", { name: "Owner-only recommendation", exact: true }),
          ).toHaveCount(0);
        });
      },
      stepOptions,
    );
  } finally {
    release?.();
    await test.step(
      "R2_DAILY_SWITCH_CLEANUP",
      async () => {
        await page.unroute(matchDaily, holdDaily);
      },
      stepOptions,
    );
  }
});

test("daily status session expiry returns to login without inventing a fresh result", async ({
  page,
  request,
}) => {
  await setScenario(request, {
    ...OWNER_DAILY,
    dailyEnabled: "true",
    dailyRuntime: "enabled",
    dailyState: "current",
  });
  await page.goto("/recommendations");
  const panel = page.getByRole("region", { name: "Daily recommendation status" });
  await expect(panel).toContainText("Expected session published");
  await setScenario(request, { ...OWNER_DAILY, authSession: "expired" });
  await panel.getByRole("button", { name: "Refresh daily status" }).click();
  await expect(page).toHaveURL(/\/auth\/login$/);
});
