import { expect, type Page, test } from "@playwright/test";
import {
  type InvitedEtfRunInput,
  invitedEtfRunInputSchema,
  invitedEtfRunSchema,
  invitedEtfTodaySchema,
} from "@/lib/products/invited-etf-contracts";

type MemberKey = "u1" | "u2";
type MemberFixture = {
  readonly runId: string;
  readonly runReturn: number;
  readonly runDrawdown: number;
};

const syntheticApiOrigin = process.env["INVITED_ETF_E2E_API_ORIGIN"] ?? "http://127.0.0.1:38240";
const publicationId = "00000000-0000-4000-8000-000000000101";
const memberFixtures: Record<MemberKey, MemberFixture> = {
  u1: {
    runId: "00000000-0000-4000-8000-000000000201",
    runReturn: 1.25,
    runDrawdown: -0.75,
  },
  u2: {
    runId: "00000000-0000-4000-8000-000000000202",
    runReturn: 2.75,
    runDrawdown: -1.35,
  },
};

function todayFixture() {
  return invitedEtfTodaySchema.parse({
    publication: {
      as_of: "2026-12-03",
      baseline: {
        end_date: "2026-12-03",
        max_drawdown_pct: -1.75,
        start_date: "2025-12-12",
        total_return_pct: 4.25,
      },
      benchmark: "equal_weight_buy_and_hold_synthetic_universe_v1",
      cost_assumption: {
        commission_rate: 0.00015,
        min_commission_krw: 1000,
        profile_id: "KRX_ETF_DEFAULT",
        sell_tax_rate: 0,
        slippage_bps: 10,
        version: "1",
      },
      dataset_version: "invited-synthetic-etf-v1",
      earliest_start: "2024-01-02",
      id: publicationId,
      strategy_version: "inverse_volatility@1.0.0",
      targets: [
        {
          reason: "Lower synthetic volatility favored this allocation.",
          symbol: "SIM001.KRX",
          weight_pct: 30,
        },
        {
          reason: "Inverse synthetic volatility weighting.",
          symbol: "SIM002.KRX",
          weight_pct: 28.57,
        },
        {
          reason: "Inverse synthetic volatility weighting.",
          symbol: "SIM003.KRX",
          weight_pct: 14.29,
        },
      ],
    },
    status: "current",
  });
}

async function setMemberScenario(
  request: import("@playwright/test").APIRequestContext,
  user: MemberKey,
): Promise<void> {
  const response = await request.post(`${syntheticApiOrigin}/__test/scenario`, {
    data: { role: "member", user },
  });
  expect(response.ok()).toBe(true);
}

async function installMockRoutes(page: Page) {
  let member: MemberKey = "u1";
  let submittedPeriod: InvitedEtfRunInput | null = null;
  let todayFailure = false;
  let todayUnavailable = false;

  await page.route("**/*", async (route) => {
    const url = new URL(route.request().url());
    if (url.protocol === "http:" && ["127.0.0.1", "localhost"].includes(url.hostname)) {
      await route.fallback();
    } else {
      await route.abort();
    }
  });

  await page.route("**/api/v1/invited-etf/today", async (route) => {
    if (todayFailure) {
      await route.fulfill({
        body: JSON.stringify({
          error: {
            code: "INTERNAL",
            message: "mock read failure",
            request_id: "request-invited-browser-read-failure",
          },
        }),
        contentType: "application/json",
        status: 503,
      });
      return;
    }
    if (todayUnavailable) {
      await route.fulfill({
        body: JSON.stringify({ publication: null, status: "unavailable" }),
        contentType: "application/json",
        status: 200,
      });
      return;
    }
    await route.fulfill({
      body: JSON.stringify(todayFixture()),
      contentType: "application/json",
      status: 200,
    });
  });
  await page.route("**/api/v1/auth/csrf", async (route) => {
    await route.fulfill({
      body: JSON.stringify({ csrf_token: "mock-invited-browser-csrf" }),
      contentType: "application/json",
      status: 200,
    });
  });
  await page.route("**/api/v1/invited-etf/publications/*/runs", async (route) => {
    if (route.request().method() !== "POST") {
      await route.fulfill({ status: 405, body: "" });
      return;
    }
    submittedPeriod = invitedEtfRunInputSchema.parse(route.request().postDataJSON());
    await route.fulfill({
      body: JSON.stringify(
        invitedEtfRunSchema.parse({
          id: memberFixtures[member].runId,
          result: null,
          status: "queued",
        }),
      ),
      contentType: "application/json",
      status: 200,
    });
  });
  await page.route("**/api/v1/invited-etf/runs/*", async (route) => {
    if (route.request().method() !== "GET" || submittedPeriod === null) {
      await route.fulfill({ status: 404, body: "" });
      return;
    }
    await route.fulfill({
      body: JSON.stringify(
        invitedEtfRunSchema.parse({
          id: memberFixtures[member].runId,
          result: {
            end_date: submittedPeriod.end_date,
            max_drawdown_pct: memberFixtures[member].runDrawdown,
            start_date: submittedPeriod.start_date,
            total_return_pct: memberFixtures[member].runReturn,
          },
          status: "completed",
        }),
      ),
      contentType: "application/json",
      status: 200,
    });
  });

  return {
    setTodayFailure(next: boolean) {
      todayFailure = next;
      todayUnavailable = false;
    },
    setTodayUnavailable(next: boolean) {
      todayUnavailable = next;
      todayFailure = false;
    },
    switchMember(next: MemberKey) {
      member = next;
      submittedPeriod = null;
    },
  };
}

test("login landing shows today's synthetic recommendation and compares a date-only rerun", async ({
  page,
  request,
}) => {
  await setMemberScenario(request, "u1");
  const fixtures = await installMockRoutes(page);

  await page.goto("/");

  await expect(page).toHaveURL(/\/invited-etf$/);
  await expect(
    page.getByRole("navigation", { name: "Primary" }).getByRole("link", { name: "Invited ETF" }),
  ).toHaveAttribute("aria-current", "page");
  const navigation = page.getByRole("navigation", { name: "Primary" });
  await expect(navigation.getByRole("link")).toHaveCount(1);
  await expect(navigation.getByRole("link")).toHaveAttribute("href", "/invited-etf");
  await expect(page.getByText("Synthetic · test data").first()).toBeVisible();
  await expect(page.getByText("Today's recommendation status")).toBeVisible();
  await expect(page.getByText("2026-12-03").first()).toBeVisible();
  await expect(page.getByText("SIM001.KRX")).toBeVisible();
  await expect(page.getByText("SIM002.KRX")).toBeVisible();
  await expect(page.getByText("SIM003.KRX")).toBeVisible();
  await expect(page.getByText("Lower synthetic volatility favored this allocation.")).toBeVisible();
  await expect(page.getByText("KRX_ETF_DEFAULT@1")).toBeVisible();
  await expect(page.getByText("1.50 bps")).toBeVisible();
  await expect(page.getByText("10 bps")).toBeVisible();

  const form = page.getByRole("form", { name: "Run this period" });
  await expect(form.locator("input")).toHaveCount(2);
  await form.getByLabel("Start date").fill("2026-11-10");
  await form.getByLabel("End date").fill("2026-11-20");
  const mutationRequest = page.waitForRequest(
    (browserRequest) =>
      browserRequest.method() === "POST" &&
      new URL(browserRequest.url()).pathname ===
        `/api/v1/invited-etf/publications/${publicationId}/runs`,
  );
  await form.getByRole("button", { name: "Run this period" }).click();
  const mutation = await mutationRequest;
  expect(mutation.postDataJSON()).toEqual({ start_date: "2026-11-10", end_date: "2026-11-20" });
  expect(mutation.headers()["x-csrf-token"]).toBe("mock-invited-browser-csrf");
  expect(mutation.headers()["idempotency-key"]).toBeTruthy();

  const results = page.getByTestId("invited-etf-results");
  await expect(results.getByRole("row")).toHaveCount(3);
  await expect(results).toContainText("+4.25%");
  await expect(results).toContainText("-1.75%");
  await expect(results).toContainText("+1.25%");
  await expect(results).toContainText("-0.75%");
  await expect(results).toContainText("2026-11-10 – 2026-11-20");
  await expect(page.getByText(memberFixtures.u1.runId)).toHaveCount(0);
  expect(page.url()).not.toContain(memberFixtures.u1.runId);

  await setMemberScenario(request, "u2");
  fixtures.switchMember("u2");
  await page.goto("/");
  await expect(page).toHaveURL(/\/invited-etf$/);
  await expect(page.getByText("SIM001.KRX")).toBeVisible();
  await expect(page.getByText("SIM002.KRX")).toBeVisible();
  await expect(page.getByText("SIM003.KRX")).toBeVisible();
  await expect(page.getByText("+4.25%")).toBeVisible();
  await expect(page.getByText("-1.75%")).toBeVisible();
  await expect(page.getByText(memberFixtures.u1.runId)).toHaveCount(0);
  await expect(page.getByTestId("invited-etf-results").getByRole("row")).toHaveCount(2);

  const secondForm = page.getByRole("form", { name: "Run this period" });
  await secondForm.getByLabel("Start date").fill("2026-11-23");
  await secondForm.getByLabel("End date").fill("2026-12-02");
  const secondMutationRequest = page.waitForRequest(
    (browserRequest) =>
      browserRequest.method() === "POST" &&
      new URL(browserRequest.url()).pathname ===
        `/api/v1/invited-etf/publications/${publicationId}/runs`,
  );
  await secondForm.getByRole("button", { name: "Run this period" }).click();
  const secondMutation = await secondMutationRequest;
  expect(secondMutation.postDataJSON()).toEqual({
    start_date: "2026-11-23",
    end_date: "2026-12-02",
  });
  const secondResults = page.getByTestId("invited-etf-results");
  await expect(secondResults.getByRole("row")).toHaveCount(3);
  await expect(secondResults).toContainText("+2.75%");
  await expect(secondResults).toContainText("-1.35%");
  await expect(secondResults).toContainText("2026-11-23 – 2026-12-02");
  await expect(page.getByText(memberFixtures.u1.runId)).toHaveCount(0);
  await expect(page.getByText(memberFixtures.u2.runId)).toHaveCount(0);
  expect(page.url()).not.toContain(memberFixtures.u1.runId);
  expect(page.url()).not.toContain(memberFixtures.u2.runId);
});

test("does not reuse a prior publication after an API error and exposes a retry", async ({
  page,
  request,
}) => {
  await setMemberScenario(request, "u1");
  const fixtures = await installMockRoutes(page);
  fixtures.setTodayFailure(true);

  await page.goto("/");

  await expect(
    page.getByRole("alert").filter({ hasText: "We could not load this result." }),
  ).toBeVisible();
  await expect(page.getByText("SIM001.KRX")).toHaveCount(0);
  await expect(page.getByTestId("invited-etf-results")).toHaveCount(0);

  fixtures.setTodayFailure(false);
  await page.getByRole("button", { name: "Check status" }).click();
  await expect(page.getByText("SIM001.KRX")).toBeVisible();
  await expect(page.getByText("Today's recommendation status")).toBeVisible();
});

test("an unavailable status shows no current recommendation or rerun controls", async ({
  page,
  request,
}) => {
  await setMemberScenario(request, "u1");
  const fixtures = await installMockRoutes(page);
  fixtures.setTodayUnavailable(true);

  await page.goto("/");

  await expect(page.getByRole("status", { name: "Today's recommendation status" })).toContainText(
    "Unavailable",
  );
  await expect(page.getByText("No successful publication date was returned.")).toBeVisible();
  await expect(page.getByTestId("invited-etf-results")).toHaveCount(0);
  await expect(page.getByRole("form", { name: "Run this period" })).toHaveCount(0);
});
