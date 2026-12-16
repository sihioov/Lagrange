import { pathToFileURL } from "node:url";
import { beforeEach, describe, expect, it } from "vitest";
import { CurrentQuoteClient } from "@/components/stock-beta/quote/current-quote-client";
import { CurrentQuoteWidget } from "@/components/stock-beta/quote/current-quote-widget";
import { stockBetaDictionary } from "@/lib/i18n/dictionaries/stock-beta";
import {
  OWNER_EQUITY_V2_OVERLAP_DETAILS_PREFERENCE,
  ownerEquityV2ChartSchema,
  ownerEquityV2LatestSignalsSchema,
  ownerEquityV2MembershipListSchema,
  ownerEquityV2MembershipSchema,
  ownerEquityV2MembershipStatusSchema,
  ownerEquityV2SignalDetailSchema,
} from "@/lib/products/equity-signals-contracts";
import {
  OWNER_EQUITY_DAILY_PUBLICATIONS_PATH,
  OWNER_EQUITY_DAILY_SETTINGS_PATH,
  OWNER_EQUITY_DAILY_STATE_PATH,
  ownerEquityDailyPublicationDetailSchema,
  ownerEquityDailyPublicationPageSchema,
  ownerEquityDailySettingsResponseSchema,
  ownerEquityDailyStateSchema,
} from "@/lib/products/owner-equity-daily-contracts";

// The production-shaped browser fixture is ESM JavaScript, executed unchanged here.
const fixtureUrl = pathToFileURL(`${process.cwd()}/tests/e2e/support/stock-beta-fixture.mjs`);
const {
  DAILY_PUB_BCF_ID,
  DAILY_PUB_PRIOR_ID,
  DAILY_PUB_RACE_A_ID,
  DAILY_PUB_RACE_B_ID,
  DAILY_PUB_SCALE_1_ID,
  DAILY_PUB_SCALE_100_ID,
  DAILY_PUB_ZERO_ID,
  resetStockBetaFixture,
  stockBetaDailyTestState,
  stockBetaMembershipForIntraday,
  stockBetaResponse,
} = await import(fixtureUrl.href);
const intradayFixtureUrl = pathToFileURL(
  `${process.cwd()}/tests/e2e/support/stock-beta-intraday-fixture.mjs`,
);
const { resetStockBetaIntradayFixture, stockBetaIntradayResponse } = await import(
  intradayFixtureUrl.href
);
const path = "/api/v1/research/owner-beta/equity-universe-v2/memberships";
const advancePath = "/__test/stock-beta/membership-advance";
const intradayDemandPath = "/api/v1/research/owner-beta/equity-universe-v2/quote-demands";
const intradayQuotePath =
  "/api/v1/research/owner-beta/equity-universe-v2/instruments/000001.KRX/quote";
const scenario = { role: "owner", stockBetaSeed: "empty", stockBetaRows: 0 };
const controlledScenario = { ...scenario, stockBetaLifecycle: "controlled" };
const headers = { "x-csrf-token": "synthetic", "idempotency-key": "synthetic" };

type FixtureMembership = {
  readonly generation: number;
  readonly id: string;
  readonly instrument_id: string;
  readonly lifecycle: string;
};

function request(
  method: string,
  pathname: string,
  body: unknown = {},
  requestScenario: typeof scenario = scenario,
) {
  return stockBetaResponse({
    method,
    pathname,
    body,
    scenario: requestScenario,
    headers,
    query: "",
  });
}

function advanceMembership(
  membershipId: string,
  lifecycle: string,
  generation: number,
  requestScenario: typeof scenario = controlledScenario,
) {
  return request(
    "POST",
    advancePath,
    {
      membership_id: membershipId,
      expected_generation: generation,
      expected_lifecycle: lifecycle,
    },
    requestScenario,
  );
}

function membershipStatus(
  membershipId: string,
  requestScenario: typeof scenario = controlledScenario,
) {
  const response = request("GET", `${path}/${membershipId}`, {}, requestScenario);
  expect(response.status).toBe(200);
  return ownerEquityV2MembershipStatusSchema.parse(response.body).membership;
}

describe("Stock Beta browser membership fixture", () => {
  beforeEach(() => resetStockBetaFixture(scenario));

  it("publishes a READY membership with the same generation as its signal", () => {
    expect(request("POST", path, { instrument_code: "005930" }).status).toBe(202);
    for (let index = 0; index < 4; index += 1) request("GET", path);
    const membership = request("GET", path).body.memberships[0];
    const signals = request(
      "GET",
      "/api/v1/research/owner-beta/equity-universe-v2/signals/latest",
    ).body;
    expect(membership.lifecycle).toBe("READY");
    expect(membership.generation).toBeGreaterThan(0);
    expect(signals.rows[0].generation).toBe(membership.generation);
  });

  it("keeps the disabled identity rejected while re-registration gets a fresh UUID", () => {
    resetStockBetaFixture({ role: "owner", stockBetaSeed: "ready", stockBetaRows: 1 });
    resetStockBetaIntradayFixture();
    const initial = request("GET", path).body.memberships[0];
    expect(initial.lifecycle).toBe("READY");
    expect(initial.id).toBe("00000000-0000-4000-8000-000000000601");
    expect(stockBetaMembershipForIntraday(initial.id)).toEqual({
      generation: 1,
      instrument_id: "000001.KRX",
      membership_id: initial.id,
    });
    expect(
      stockBetaIntradayResponse({
        body: {},
        headers: {},
        method: "GET",
        pathname: intradayQuotePath,
        query: `membership_id=${initial.id}&generation=${initial.generation}`,
        scenario: { role: "owner", stockBetaIntradayState: "open" },
      }).status,
    ).toBe(200);

    expect(request("POST", `${path}/${initial.id}/disable`).status).toBe(202);
    expect(stockBetaMembershipForIntraday(initial.id)).toBeNull();
    const oldDemand = stockBetaIntradayResponse({
      body: {
        consumer_id: "00000000-0000-4000-8000-000000000703",
        generation: initial.generation,
        membership_id: initial.id,
        renewal_sequence: 0,
        schema_version: 1,
      },
      headers,
      method: "POST",
      pathname: intradayDemandPath,
      query: "",
      scenario: { role: "owner", stockBetaIntradayState: "open" },
    });
    expect(oldDemand.status).toBe(404);

    expect(request("POST", path, { instrument_code: "000001" }).status).toBe(202);
    for (let index = 0; index < 4; index += 1) request("GET", path);
    const memberships = request("GET", path).body.memberships as readonly FixtureMembership[];
    const replacement = memberships.find(
      (membership) => membership.instrument_id === "000001.KRX" && membership.id !== initial.id,
    );
    const disabled = memberships.find((membership) => membership.id === initial.id);
    if (replacement === undefined || disabled === undefined) {
      throw new Error("replacement membership was not READY");
    }
    expect(disabled.lifecycle).toBe("DISABLED");
    expect(replacement.lifecycle).toBe("READY");
    expect(replacement.id).not.toBe(initial.id);
    expect(replacement.generation).toBe(initial.generation);
    expect(stockBetaMembershipForIntraday(replacement.id)).toEqual({
      generation: replacement.generation,
      instrument_id: replacement.instrument_id,
      membership_id: replacement.id,
    });

    const newDemand = stockBetaIntradayResponse({
      body: {
        consumer_id: "00000000-0000-4000-8000-000000000704",
        generation: replacement.generation,
        membership_id: replacement.id,
        renewal_sequence: 0,
        schema_version: 1,
      },
      headers,
      method: "POST",
      pathname: intradayDemandPath,
      query: "",
      scenario: { role: "owner", stockBetaIntradayState: "open" },
    });
    expect(newDemand.status).toBe(200);
    expect(newDemand.body.instrument_id).toBe("000001.KRX");
    const oldQuote = stockBetaIntradayResponse({
      body: {},
      headers: {},
      method: "GET",
      pathname: intradayQuotePath,
      query: `membership_id=${initial.id}&generation=${initial.generation}`,
      scenario: { role: "owner", stockBetaIntradayState: "open" },
    });
    expect(oldQuote.status).toBe(404);
  });

  it("holds controlled lifecycle stages across list and status reads", () => {
    resetStockBetaFixture(controlledScenario);
    const admission = request("POST", path, { instrument_code: "005930" }, controlledScenario);
    expect(admission.status).toBe(202);
    const requested = ownerEquityV2MembershipSchema.parse(admission.body.resource);
    expect(requested.lifecycle).toBe("REQUESTED");
    expect(requested.generation).toBe(0);

    const stages = [
      { expected: "REQUESTED", lifecycle: "VALIDATING", observed: 20, generation: 0 },
      { expected: "VALIDATING", lifecycle: "BACKFILLING", observed: 80, generation: 0 },
      { expected: "BACKFILLING", lifecycle: "MATERIALIZING", observed: 200, generation: 0 },
      { expected: "MATERIALIZING", lifecycle: "READY", observed: 261, generation: 1 },
    ] as const;
    let current = requested;

    for (const stage of stages) {
      for (let read = 0; read < 3; read += 1) {
        const list = ownerEquityV2MembershipListSchema.parse(
          request("GET", path, {}, controlledScenario).body,
        );
        const status = membershipStatus(requested.id);
        expect(list.memberships.find((item) => item.id === requested.id)).toEqual(current);
        expect(status).toEqual(current);
      }

      expect(current.lifecycle).toBe(stage.expected);
      const response = advanceMembership(requested.id, current.lifecycle, current.generation);
      expect(response.status).toBe(200);
      const advanced = ownerEquityV2MembershipStatusSchema.parse(response.body).membership;
      expect(advanced.id).toBe(requested.id);
      expect(advanced.instrument_id).toBe(requested.instrument_id);
      expect(advanced.requested_at).toBe(requested.requested_at);
      expect(advanced.lifecycle).toBe(stage.lifecycle);
      expect(advanced.generation).toBe(stage.generation);
      expect(advanced.coverage).toMatchObject({
        minimum_observed_sessions: 121,
        observed_sessions: stage.observed,
        target_observed_sessions: 261,
      });
      current = advanced;
    }
    for (let read = 0; read < 3; read += 1) {
      const list = ownerEquityV2MembershipListSchema.parse(
        request("GET", path, {}, controlledScenario).body,
      );
      expect(list.memberships.find((item) => item.id === requested.id)).toEqual(current);
      expect(membershipStatus(requested.id)).toEqual(current);
    }
  });

  it("advances only the selected identity after same-instrument re-registration", () => {
    resetStockBetaFixture(controlledScenario);
    const firstResponse = request("POST", path, { instrument_code: "005930" }, controlledScenario);
    const first = ownerEquityV2MembershipSchema.parse(firstResponse.body.resource);
    let firstCurrent = first;
    for (const lifecycle of ["VALIDATING", "BACKFILLING", "MATERIALIZING", "READY"]) {
      const response = advanceMembership(first.id, firstCurrent.lifecycle, firstCurrent.generation);
      expect(response.status).toBe(200);
      firstCurrent = ownerEquityV2MembershipStatusSchema.parse(response.body).membership;
      expect(firstCurrent.lifecycle).toBe(lifecycle);
    }

    expect(request("POST", `${path}/${first.id}/disable`).status).toBe(202);
    const disabled = membershipStatus(first.id);
    expect(disabled.lifecycle).toBe("DISABLED");
    const disabledBefore = structuredClone(disabled);
    const disabledControl = advanceMembership(first.id, "DISABLED", disabled.generation);
    expect(disabledControl.status).toBe(409);
    expect(membershipStatus(first.id)).toEqual(disabledBefore);
    expect(stockBetaMembershipForIntraday(first.id)).toBeNull();

    const replacementResponse = request(
      "POST",
      path,
      { instrument_code: "005930" },
      controlledScenario,
    );
    expect(replacementResponse.status).toBe(202);
    expect(replacementResponse.body.duplicate_active).toBe(false);
    let replacement = ownerEquityV2MembershipSchema.parse(replacementResponse.body.resource);
    expect(replacement.id).not.toBe(first.id);
    expect(replacement.instrument_id).toBe(first.instrument_id);
    expect(replacement.generation).toBe(0);
    expect(membershipStatus(first.id)).toEqual(disabledBefore);

    for (const lifecycle of ["VALIDATING", "BACKFILLING", "MATERIALIZING", "READY"]) {
      const response = advanceMembership(
        replacement.id,
        replacement.lifecycle,
        replacement.generation,
      );
      expect(response.status).toBe(200);
      replacement = ownerEquityV2MembershipStatusSchema.parse(response.body).membership;
      expect(replacement.lifecycle).toBe(lifecycle);
      expect(membershipStatus(first.id)).toEqual(disabledBefore);
    }
    expect(replacement.generation).toBe(1);
    expect(stockBetaMembershipForIntraday(first.id)).toBeNull();
    expect(stockBetaMembershipForIntraday(replacement.id)).toEqual({
      generation: 1,
      instrument_id: first.instrument_id,
      membership_id: replacement.id,
    });
  });

  it("rejects invalid and terminal controlled advances without changing membership state", () => {
    resetStockBetaFixture(controlledScenario);
    const admission = request("POST", path, { instrument_code: "005930" }, controlledScenario);
    const requested = ownerEquityV2MembershipSchema.parse(admission.body.resource);
    const before = structuredClone(membershipStatus(requested.id));
    const validBody = {
      membership_id: requested.id,
      expected_generation: requested.generation,
      expected_lifecycle: requested.lifecycle,
    };
    const invalidBodies: unknown[] = [
      null,
      [],
      {},
      { ...validBody, extra: true },
      { ...validBody, membership_id: 7 },
      { ...validBody, expected_generation: -1 },
      { ...validBody, expected_generation: Number.MAX_SAFE_INTEGER + 1 },
      { ...validBody, expected_lifecycle: "NOT_A_LIFECYCLE" },
    ];
    for (const body of invalidBodies) {
      const response = request("POST", advancePath, body, controlledScenario);
      expect(response.status).toBe(422);
      expect(response.body.error.code).toBe("INVALID_PARAMETER");
      expect(membershipStatus(requested.id)).toEqual(before);
    }

    const nonOwner = request("POST", advancePath, validBody, {
      ...controlledScenario,
      role: "member",
    });
    expect(nonOwner.status).toBe(403);
    expect(membershipStatus(requested.id)).toEqual(before);

    const unknown = advanceMembership("00000000-0000-4000-8000-000000000999", "REQUESTED", 0);
    expect(unknown.status).toBe(404);
    expect(membershipStatus(requested.id)).toEqual(before);
    for (const staleBody of [
      { ...validBody, expected_generation: 1 },
      { ...validBody, expected_lifecycle: "VALIDATING" },
      { ...validBody, expected_lifecycle: "BACKFILLING" },
    ]) {
      const stale = request("POST", advancePath, staleBody, controlledScenario);
      expect(stale.status).toBe(409);
      expect(membershipStatus(requested.id)).toEqual(before);
    }

    resetStockBetaFixture({ ...controlledScenario, stockBetaSeed: "failed", stockBetaRows: 1 });
    const failed = ownerEquityV2MembershipListSchema.parse(
      request("GET", path, {}, controlledScenario).body,
    ).memberships[0];
    if (failed === undefined) throw new Error("failed seed missing");
    const failedBefore = structuredClone(failed);
    expect(advanceMembership(failed.id, "FAILED", failed.generation).status).toBe(409);
    expect(membershipStatus(failed.id)).toEqual(failedBefore);

    resetStockBetaFixture({ ...controlledScenario, stockBetaSeed: "ready", stockBetaRows: 1 });
    const ready = ownerEquityV2MembershipListSchema.parse(
      request("GET", path, {}, controlledScenario).body,
    ).memberships[0];
    if (ready === undefined) throw new Error("ready seed missing");
    const readyBefore = structuredClone(ready);
    expect(advanceMembership(ready.id, "READY", ready.generation).status).toBe(409);
    expect(membershipStatus(ready.id)).toEqual(readyBefore);
  });

  it("enables read-driven advancement again after reset without controlled mode", () => {
    resetStockBetaFixture(controlledScenario);
    const held = request("POST", path, { instrument_code: "005930" }, controlledScenario);
    const requested = ownerEquityV2MembershipSchema.parse(held.body.resource);
    const controlled = advanceMembership(requested.id, "REQUESTED", 0);
    expect(controlled.status).toBe(200);
    expect(membershipStatus(requested.id).lifecycle).toBe("VALIDATING");

    resetStockBetaFixture({ role: "owner", stockBetaSeed: "empty", stockBetaRows: 0 });
    const admission = request("POST", path, { instrument_code: "005930" });
    expect(admission.status).toBe(202);
    const resetRequest = ownerEquityV2MembershipSchema.parse(admission.body.resource);
    expect(advanceMembership(resetRequest.id, "REQUESTED", 0, scenario)).toBeNull();
    const list = ownerEquityV2MembershipListSchema.parse(request("GET", path).body);
    expect(list.memberships.find((item) => item.id === resetRequest.id)?.lifecycle).toBe(
      "VALIDATING",
    );
  });

  it.each(["en", "ko"] as const)("passes only cloneable detail quote props for %s", (locale) => {
    resetStockBetaFixture({ stockBetaRows: 1, stockBetaSeed: "ready" });
    const membership = ownerEquityV2MembershipSchema.parse(
      request("GET", path).body.memberships[0],
    );
    const detail = ownerEquityV2SignalDetailSchema.parse(
      request(
        "GET",
        "/api/v1/research/owner-beta/equity-universe-v2/signals/instruments/000001.KRX",
      ).body,
    );
    const copy = stockBetaDictionary[locale];
    expect(() => structuredClone(copy)).toThrow();
    const element = CurrentQuoteWidget({
      placementVisibility: { desktop: true, tablet: false, mobile: true },
      viewModel: {
        backHref: "/stock-beta",
        copy,
        detail,
        intradayEnabled: true,
        intradayMembership: membership,
        locale,
      },
    });
    expect(element.type).toBe(CurrentQuoteClient);
    expect(structuredClone(element.props)).toEqual(element.props);
    expect(element.props).not.toHaveProperty("viewModel");
    expect(element.props.copy).not.toHaveProperty("requestFailure");
    expect(element.props.copy.intradayQuoteHeading).toBe(copy.intradayQuoteHeading);
    expect(element.props.identity).toEqual({
      generation: membership.generation,
      instrument_id: membership.instrument_id,
      membership_id: membership.id,
    });
    expect(element.props.placementVisibility).toEqual({
      desktop: true,
      tablet: false,
      mobile: true,
    });
  });

  it("seeds overlap-isolated READY memberships with healthy snapshot rows and 404 isolated detail", () => {
    const isolatedScenario = {
      role: "owner",
      stockBetaRows: 2,
      stockBetaSeed: "overlap-isolated",
    };
    resetStockBetaFixture(isolatedScenario);

    const membershipsResponse = stockBetaResponse({
      body: {},
      headers: { prefer: OWNER_EQUITY_V2_OVERLAP_DETAILS_PREFERENCE },
      method: "GET",
      pathname: path,
      query: "",
      scenario: isolatedScenario,
    });
    expect(membershipsResponse.status).toBe(200);
    const parsedMemberships = ownerEquityV2MembershipListSchema.parse(membershipsResponse.body);
    expect(parsedMemberships.memberships.map((item) => item.instrument_id)).toEqual([
      "005380.KRX",
      "005930.KRX",
    ]);
    const isolated = parsedMemberships.memberships.find(
      (item) => item.instrument_id === "005930.KRX",
    );
    expect(isolated?.lifecycle).toBe("READY");
    expect(isolated?.coverage.last_session).toBe("2026-12-14");
    expect(isolated?.refresh_failure).toMatchObject({
      code: "INCREMENTAL_OVERLAP_CHANGED",
      requested_through: "2026-12-15",
      overlap_failure_count: 2,
      first_conflict: { session_date: "2026-12-14", changed_fields: ["close", "volume"] },
    });

    const latestResponse = request(
      "GET",
      "/api/v1/research/owner-beta/equity-universe-v2/signals/latest",
      {},
      isolatedScenario,
    );
    expect(latestResponse.status).toBe(200);
    const parsedSignals = ownerEquityV2LatestSignalsSchema.parse(latestResponse.body);
    expect(parsedSignals.snapshot.as_of).toBe("2026-12-15");
    expect(parsedSignals.rows.map((row) => row.instrument_id)).toEqual(["005380.KRX"]);

    const healthyChart = stockBetaResponse({
      body: {},
      headers: {},
      method: "GET",
      pathname:
        "/api/v1/research/owner-beta/equity-universe-v2/signals/instruments/005380.KRX/chart",
      query: `snapshot_id=${parsedSignals.snapshot.snapshot_id}&range=1y`,
      scenario: isolatedScenario,
    });
    expect(healthyChart.status).toBe(200);
    expect(ownerEquityV2ChartSchema.parse(healthyChart.body).as_of).toBe("2026-12-15");

    const isolatedDetail = request(
      "GET",
      "/api/v1/research/owner-beta/equity-universe-v2/signals/instruments/005930.KRX",
      {},
      isolatedScenario,
    );
    expect(isolatedDetail).toMatchObject({
      body: { error: { code: "RESOURCE_NOT_FOUND" } },
      status: 404,
    });
  });
});

describe("Stock Beta Daily browser fixture (D-08)", () => {
  function dailyReq(
    method: string,
    pathname: string,
    options: {
      readonly body?: unknown;
      readonly headers?: Record<string, string>;
      readonly query?: string;
      readonly scenario?: Record<string, unknown>;
    } = {},
  ) {
    return stockBetaResponse({
      body: options.body ?? {},
      headers: options.headers ?? headers,
      method,
      pathname,
      query: options.query ?? "",
      scenario: { role: "owner", stockBetaRows: 6, stockBetaSeed: "ready", ...options.scenario },
    });
  }

  it("defaults to off with empty publications and satisfies strict Zod contracts", () => {
    resetStockBetaFixture({ stockBetaRows: 6, stockBetaSeed: "ready" });
    const state = ownerEquityDailyStateSchema.parse(
      dailyReq("GET", OWNER_EQUITY_DAILY_STATE_PATH).body,
    );
    expect(state.enabled).toBe(false);
    expect(state.status).toBe("off");
    expect(state.waiting_reason).toBeNull();
    expect(state.latest_publication).toBeNull();
    expect(state.active_count).toBe(6);
    expect(state.ready_count).toBe(6);

    const page = ownerEquityDailyPublicationPageSchema.parse(
      dailyReq("GET", OWNER_EQUITY_DAILY_PUBLICATIONS_PATH, { query: "limit=20" }).body,
    );
    expect(page).toEqual({ has_more: false, items: [], next_cursor: null });

    expect(
      dailyReq("GET", `${OWNER_EQUITY_DAILY_PUBLICATIONS_PATH}/${DAILY_PUB_BCF_ID}`).status,
    ).toBe(404);
    expect(
      dailyReq("GET", OWNER_EQUITY_DAILY_STATE_PATH, { scenario: { role: "member" } }).status,
    ).toBe(403);
  });

  it("publishes B/C/F on enable and enforces CSRF, idempotency replay, and 409 mismatch", () => {
    const enableScenario = {
      role: "owner",
      stockBetaDaily: "off_then_publish_bcf",
      stockBetaRows: 6,
      stockBetaSeed: "ready",
    };
    resetStockBetaFixture(enableScenario);

    expect(
      dailyReq("PUT", OWNER_EQUITY_DAILY_SETTINGS_PATH, {
        body: { enabled: true },
        headers: { "idempotency-key": "k-no-csrf" },
        scenario: enableScenario,
      }).status,
    ).toBe(403);
    expect(
      dailyReq("PUT", OWNER_EQUITY_DAILY_SETTINGS_PATH, {
        body: { enabled: true },
        headers: { "x-csrf-token": "synthetic" },
        scenario: enableScenario,
      }).status,
    ).toBe(400);

    const enabled = dailyReq("PUT", OWNER_EQUITY_DAILY_SETTINGS_PATH, {
      body: { enabled: true },
      headers: { "idempotency-key": "k-enable", "x-csrf-token": "synthetic" },
      scenario: enableScenario,
    });
    expect(enabled.status).toBe(200);
    expect(ownerEquityDailySettingsResponseSchema.parse(enabled.body)).toEqual({ enabled: true });

    expect(
      dailyReq("PUT", OWNER_EQUITY_DAILY_SETTINGS_PATH, {
        body: { enabled: true },
        headers: { "idempotency-key": "k-enable", "x-csrf-token": "synthetic" },
        scenario: enableScenario,
      }),
    ).toEqual({ body: { enabled: true }, status: 200 });
    expect(
      dailyReq("PUT", OWNER_EQUITY_DAILY_SETTINGS_PATH, {
        body: { enabled: false },
        headers: { "idempotency-key": "k-enable", "x-csrf-token": "synthetic" },
        scenario: enableScenario,
      }),
    ).toMatchObject({
      body: { error: { code: "IDEMPOTENCY_KEY_MISMATCH" } },
      status: 409,
    });

    const state = ownerEquityDailyStateSchema.parse(
      dailyReq("GET", OWNER_EQUITY_DAILY_STATE_PATH, { scenario: enableScenario }).body,
    );
    expect(state.status).toBe("published");
    expect(state.latest_publication?.publication_id).toBe(DAILY_PUB_BCF_ID);

    const detail = ownerEquityDailyPublicationDetailSchema.parse(
      dailyReq("GET", `${OWNER_EQUITY_DAILY_PUBLICATIONS_PATH}/${DAILY_PUB_BCF_ID}`, {
        scenario: enableScenario,
      }).body,
    );
    expect(detail.cash_weight_bps).toBe(4_000);
    expect(
      detail.items.filter((item) => item.reason === "SELECTED").map((item) => item.instrument_id),
    ).toEqual(["000002.KRX", "000003.KRX", "000006.KRX"]);
  });

  it("blocks expired reads before 404, blocks enabled=true, and still permits enabled=false", () => {
    const expiredScenario = {
      role: "owner",
      stockBetaDaily: "bcf_published",
      stockBetaDailyEntitlement: "expired",
      stockBetaRows: 6,
      stockBetaSeed: "ready",
    };
    resetStockBetaFixture(expiredScenario);

    const expiredStateRes = dailyReq("GET", OWNER_EQUITY_DAILY_STATE_PATH, {
      scenario: expiredScenario,
    });
    expect(expiredStateRes.status).toBe(200);
    expect(ownerEquityDailyStateSchema.parse(expiredStateRes.body)).toMatchObject({
      latest_publication: null,
      status: "rights_unavailable",
      waiting_reason: null,
    });
    expect(
      dailyReq("GET", OWNER_EQUITY_DAILY_PUBLICATIONS_PATH, { scenario: expiredScenario }),
    ).toMatchObject({ body: { error: { code: "DATA_ENTITLEMENT_REQUIRED" } }, status: 403 });
    expect(
      dailyReq(
        "GET",
        `${OWNER_EQUITY_DAILY_PUBLICATIONS_PATH}/00000000-0000-4000-8000-000000009999`,
        { scenario: expiredScenario },
      ),
    ).toMatchObject({ body: { error: { code: "DATA_ENTITLEMENT_REQUIRED" } }, status: 403 });
    expect(
      dailyReq("PUT", OWNER_EQUITY_DAILY_SETTINGS_PATH, {
        body: { enabled: true },
        headers: { "idempotency-key": "k-on-expired", "x-csrf-token": "synthetic" },
        scenario: expiredScenario,
      }),
    ).toMatchObject({ body: { error: { code: "DATA_ENTITLEMENT_REQUIRED" } }, status: 403 });

    const disableRes = dailyReq("PUT", OWNER_EQUITY_DAILY_SETTINGS_PATH, {
      body: { enabled: false },
      headers: { "idempotency-key": "k-off-expired", "x-csrf-token": "synthetic" },
      scenario: expiredScenario,
    });
    expect(disableRes.status).toBe(200);
    expect(disableRes.body).toEqual({ enabled: false });
    expect(stockBetaDailyTestState().enabled).toBe(false);
  });

  it("validates zero-selected, waiting-with-prior, cursor pagination, detail delay, and 1 vs 100 scale fixtures", () => {
    resetStockBetaFixture({ stockBetaDaily: "zero_selected", stockBetaRows: 2 });
    const zeroDetail = ownerEquityDailyPublicationDetailSchema.parse(
      dailyReq("GET", `${OWNER_EQUITY_DAILY_PUBLICATIONS_PATH}/${DAILY_PUB_ZERO_ID}`).body,
    );
    expect(zeroDetail.selected_count).toBe(0);
    expect(zeroDetail.cash_weight_bps).toBe(10_000);

    resetStockBetaFixture({
      stockBetaDaily: "waiting_with_prior",
      stockBetaDailyWaitingReason: "snapshot_generation_mismatch",
      stockBetaRows: 2,
    });
    const waitingState = ownerEquityDailyStateSchema.parse(
      dailyReq("GET", OWNER_EQUITY_DAILY_STATE_PATH).body,
    );
    expect(waitingState.status).toBe("waiting_for_inputs");
    expect(waitingState.waiting_reason).toBe("snapshot_generation_mismatch");
    expect(waitingState.latest_publication?.publication_id).toBe(DAILY_PUB_PRIOR_ID);
    expect(waitingState.latest_publication?.session_date).toBe("2026-12-15");

    const raceScenario = {
      role: "owner",
      stockBetaDaily: "race_history",
      stockBetaDailyDetailDelays: { [DAILY_PUB_RACE_A_ID]: 350 },
      stockBetaRows: 3,
      stockBetaSeed: "ready",
    };
    resetStockBetaFixture(raceScenario);
    const page1 = ownerEquityDailyPublicationPageSchema.parse(
      dailyReq("GET", OWNER_EQUITY_DAILY_PUBLICATIONS_PATH, {
        query: "limit=1",
        scenario: raceScenario,
      }).body,
    );
    expect(page1.has_more).toBe(true);
    expect(page1.items.map((item) => item.publication_id)).toEqual([DAILY_PUB_RACE_A_ID]);
    const page2 = ownerEquityDailyPublicationPageSchema.parse(
      dailyReq("GET", OWNER_EQUITY_DAILY_PUBLICATIONS_PATH, {
        query: `limit=1&cursor=${encodeURIComponent(page1.next_cursor ?? "")}`,
        scenario: raceScenario,
      }).body,
    );
    expect(page2.has_more).toBe(false);
    expect(page2.items.map((item) => item.publication_id)).toEqual([DAILY_PUB_RACE_B_ID]);
    expect(
      dailyReq("GET", OWNER_EQUITY_DAILY_PUBLICATIONS_PATH, {
        query: "cursor=bad-cursor",
        scenario: raceScenario,
      }).status,
    ).toBe(400);

    const delayedA = dailyReq(
      "GET",
      `${OWNER_EQUITY_DAILY_PUBLICATIONS_PATH}/${DAILY_PUB_RACE_A_ID}`,
      { scenario: raceScenario },
    );
    expect(delayedA.delayMs).toBe(350);
    ownerEquityDailyPublicationDetailSchema.parse(delayedA.body);

    for (const [mode, id, count, selected, cash] of [
      ["scale_1", DAILY_PUB_SCALE_1_ID, 1, 1, 8_000],
      ["scale_100", DAILY_PUB_SCALE_100_ID, 100, 5, 0],
    ] as const) {
      resetStockBetaFixture({ stockBetaDaily: mode, stockBetaRows: count });
      const detail = ownerEquityDailyPublicationDetailSchema.parse(
        dailyReq("GET", `${OWNER_EQUITY_DAILY_PUBLICATIONS_PATH}/${id}`).body,
      );
      expect(detail.evaluated_count).toBe(count);
      expect(detail.selected_count).toBe(selected);
      expect(detail.cash_weight_bps).toBe(cash);
      expect(stockBetaDailyTestState().detail_gets).toBe(1);
    }
  });
});
