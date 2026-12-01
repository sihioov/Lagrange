import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";
import RecommendationsPage from "@/app/(authenticated)/recommendations/page";
import { submitOwnerBetaRun } from "@/components/recommendations/owner-beta-run-form";
import { pollOwnerBetaRun } from "@/components/recommendations/owner-beta-run-status";
import { apiErrorEnvelopeSchema } from "@/lib/api/contracts";
import {
  OWNER_BETA_PRICE_ONLY_RUNS_PATH,
  ownerBetaRunSchema,
} from "@/lib/products/owner-beta-contracts";

vi.mock("server-only", () => ({}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ refresh: () => undefined }),
}));

vi.mock("next/headers", () => ({
  cookies: async () => ({
    get: (name: string) =>
      name === "__Host-lagrange_session" ? { name, value: "owner-opaque" } : undefined,
  }),
}));

const CONFIG_ID = "00000000-0000-4000-8000-000000000101";
const SECOND_CONFIG_ID = "00000000-0000-4000-8000-000000000102";
const RUN_ID = "00000000-0000-4000-8000-000000000201";
const DAILY_RUN_ID = "00000000-0000-4000-8000-000000000202";
const FAILED_DAILY_RUN_ID = "00000000-0000-4000-8000-000000000203";
const PENDING_DAILY_RUN_ID = "00000000-0000-4000-8000-000000000204";
const JOB_ID = "00000000-0000-4000-8000-000000000301";
const SHA = `sha256:${"a".repeat(64)}`;
const ETF_IDS = [
  "069500.KRX",
  "102110.KRX",
  "114260.KRX",
  "132030.KRX",
  "133690.KRX",
  "143850.KRX",
  "148070.KRX",
  "153130.KRX",
  "192090.KRX",
  "195930.KRX",
  "229200.KRX",
] as const;

function ownerRun(overrides: Record<string, unknown> = {}) {
  return {
    id: RUN_ID,
    job_id: JOB_ID,
    strategy_config_id: CONFIG_ID,
    strategy_id: "relative_momentum",
    strategy_version: "1.0.0",
    as_of: "2026-08-19",
    status: "SUCCEEDED",
    input_kind: "owner_beta_historical_price_only_v1",
    capability: "PRICE_RETURN_ONLY",
    audience: "OWNER_ONLY",
    vendor_snapshot: true,
    strict_pit: false,
    strategy_config_sha256: SHA,
    candidate_content_sha256: SHA,
    artifact_manifest_sha256: SHA,
    stage5_manifest_sha256: SHA,
    action_manifest_sha256: SHA,
    approval_registry_sha256: SHA,
    factor_snapshot_sha256: SHA,
    target_snapshot_sha256: SHA,
    cash_weight: "0.200000",
    created_at: "2026-08-19T06:30:00Z",
    started_at: "2026-08-19T06:30:01Z",
    finished_at: "2026-08-19T06:30:02Z",
    updated_at: "2026-08-19T06:30:02Z",
    items: ETF_IDS.map((instrument_id, index) => ({
      instrument_id,
      instrument: {
        asset_class: index === 0 ? "ETF" : null,
        exposure_group: null,
        id: instrument_id,
        name: index === 0 ? "Core ETF" : null,
        tracking_index: null,
      },
      rank: index === 0 ? 1 : null,
      target_weight: index === 0 ? "0.800000" : null,
      excluded: index !== 0,
      exclusion_reason: index === 0 ? undefined : "NOT_SELECTED_BY_STRATEGY",
      reason_codes: index === 0 ? ["SELECTED_TOP_N"] : ["NOT_SELECTED_BY_STRATEGY"],
      factors: { momentum_12_1: index === 0 ? "0.912300" : "0.000000" },
    })),
    ...overrides,
  };
}

function dailyOwnerRun(
  overrides: Record<string, unknown> = {},
  configId = CONFIG_ID,
  runId = DAILY_RUN_ID,
) {
  const {
    action_manifest_sha256,
    approval_registry_sha256,
    artifact_manifest_sha256,
    candidate_content_sha256,
    stage5_manifest_sha256,
    ...base
  } = ownerRun({ strategy_config_id: configId });
  return {
    ...base,
    as_of: "2026-10-15",
    created_at: "2026-10-15T07:40:00Z",
    finished_at: "2026-10-15T08:00:00Z",
    id: runId,
    input: {
      admission_sha256: SHA,
      base: {
        action_manifest_sha256,
        approval_registry_sha256,
        artifact_manifest_sha256,
        candidate_content_sha256,
        stage5_manifest_sha256,
      },
      content_sha256: SHA,
      kind: "daily",
      manifest_sha256: SHA,
      policy_sha256: SHA,
    },
    input_kind: "owner_beta_daily_etf11_price_only_v1",
    published_at: "2026-10-15T08:00:00Z",
    started_at: "2026-10-15T07:50:00Z",
    status: "SUCCEEDED",
    strategy_config_id: configId,
    trigger_kind: "DAILY",
    updated_at: "2026-10-15T08:00:00Z",
    ...overrides,
  };
}

function failedDailyOwnerRun(configId = CONFIG_ID) {
  return dailyOwnerRun(
    {
      as_of: "2026-10-16",
      cash_weight: null,
      error_code: "OWNER_BETA_COMPUTATION_FAILED",
      factor_snapshot_sha256: null,
      finished_at: "2026-10-16T08:00:00Z",
      id: FAILED_DAILY_RUN_ID,
      items: [],
      published_at: undefined,
      status: "FAILED",
      target_snapshot_sha256: null,
      updated_at: "2026-10-16T08:00:00Z",
    },
    configId,
    FAILED_DAILY_RUN_ID,
  );
}

function pendingDailyOwnerRun(configId = CONFIG_ID) {
  return dailyOwnerRun(
    {
      as_of: "2026-10-16",
      cash_weight: null,
      factor_snapshot_sha256: null,
      finished_at: undefined,
      id: PENDING_DAILY_RUN_ID,
      items: [],
      published_at: undefined,
      started_at: undefined,
      status: "PENDING",
      target_snapshot_sha256: null,
      updated_at: "2026-10-16T07:50:00Z",
    },
    configId,
    PENDING_DAILY_RUN_ID,
  );
}

type FixtureRun = ReturnType<typeof ownerRun> | ReturnType<typeof dailyOwnerRun>;

function listItem(run: FixtureRun) {
  const { items: _items, ...item } = run;
  return item;
}

function dailyState(overrides: Record<string, unknown> = {}) {
  return {
    current_reservation_run_id: DAILY_RUN_ID,
    data_due_at: "2026-10-15T09:30:00Z",
    data_support_end: "2026-10-15",
    enabled: true,
    expected_session: "2026-10-15",
    input_kind: "owner_beta_daily_etf11_price_only_v1",
    observed_at: "2026-10-15T08:01:00Z",
    published_at: "2026-10-15T08:00:00Z",
    published_run_id: DAILY_RUN_ID,
    reason_code: null,
    recommendation_as_of: "2026-10-15",
    runtime_enabled: true,
    state: "CURRENT",
    trigger_kind: "DAILY",
    ...overrides,
  };
}

function unpublishedDailyState() {
  return {
    current_reservation_run_id: null,
    data_due_at: null,
    data_support_end: null,
    enabled: false,
    expected_session: null,
    input_kind: null,
    observed_at: "2026-08-19T08:01:00Z",
    published_at: null,
    published_run_id: null,
    reason_code: "CONFIG_DISABLED",
    recommendation_as_of: null,
    runtime_enabled: false,
    state: "DISABLED",
    trigger_kind: null,
  };
}

function strategyConfig(
  id: string,
  options: { readonly dailyEnabled: boolean; readonly createdAt: string },
) {
  return {
    config: {},
    created_at: options.createdAt,
    id,
    is_active: true,
    owner_beta_daily_enabled: options.dailyEnabled,
    strategy_id: "relative_momentum",
    strategy_version: "1.0.0",
    updated_at: options.createdAt,
  };
}

type HistoryPage = {
  readonly has_more: boolean;
  readonly items: readonly Record<string, unknown>[];
  readonly next_cursor: string | null;
};

type OwnerApiScenario = {
  readonly configs?: readonly Record<string, unknown>[];
  readonly dailyStates?: ReadonlyMap<string, Record<string, unknown>>;
  readonly historyPages?: ReadonlyMap<string, HistoryPage>;
  readonly runDetails?: ReadonlyMap<string, FixtureRun>;
};

function ownerApi(
  entitlementState: "ACTIVE" | "REVOKED" = "ACTIVE",
  licensingAsOf = "2026-08-01",
  discoveryStatus = 200,
  discoveryBody: unknown = {
    default_as_of: "2026-08-19",
    supported_as_of: ["2026-08-15", "2026-08-18", "2026-08-19"],
  },
  scenario: OwnerApiScenario = {},
): {
  readonly dailyStateConfigs: string[];
  readonly paths: string[];
  readonly fetcher: typeof fetch;
} {
  const paths: string[] = [];
  const dailyStateConfigs: string[] = [];
  const fetcher: typeof fetch = async (input, init) => {
    const request = new Request(input, init);
    const url = new URL(request.url);
    const pathname = url.pathname;
    paths.push(pathname);
    if (pathname === "/api/v1/auth/session") {
      return Response.json({
        expires_at_secs: 2_000_000_000,
        owner_beta_access_mode: "owner_only",
        owner_beta_paper_mode: "disabled",
        role: "owner",
        user_id: "00000000-0000-4000-8000-000000000001",
      });
    }
    if (pathname === "/api/v1/licensing-status") {
      return Response.json({
        as_of: licensingAsOf,
        datasets: [
          {
            covered: true,
            dataset_id: "owner-beta-price-only",
            state: entitlementState,
            use_kind: "recommendation",
          },
        ],
      });
    }
    if (pathname === "/api/v1/recommendations/owner-beta/price-only/supported-as-of") {
      return Response.json(discoveryBody, { status: discoveryStatus });
    }
    if (pathname === "/api/v1/strategy-configs") {
      return Response.json({
        has_more: false,
        items: scenario.configs ?? [
          {
            config: {},
            created_at: "2026-08-19T06:00:00Z",
            id: CONFIG_ID,
            is_active: true,
            strategy_id: "relative_momentum",
            strategy_version: "1.0.0",
            updated_at: "2026-08-19T06:00:00Z",
          },
        ],
        next_cursor: null,
      });
    }
    if (pathname === "/api/v1/recommendations/owner-beta/price-only/daily-state") {
      const configId = url.searchParams.get("strategy_config_id") ?? "";
      dailyStateConfigs.push(configId);
      const value =
        scenario.dailyStates?.get(configId) ??
        (configId === CONFIG_ID ? unpublishedDailyState() : undefined);
      if (value === undefined) {
        throw new Error(`unexpected daily state config: ${configId}`);
      }
      return Response.json(value);
    }
    if (pathname === OWNER_BETA_PRICE_ONLY_RUNS_PATH) {
      const cursor = url.searchParams.get("cursor") ?? "";
      const page = scenario.historyPages?.get(cursor);
      if (page !== undefined) {
        return Response.json(page);
      }
      const { items: _items, ...listItem } = ownerRun();
      return Response.json({ has_more: false, items: [listItem], next_cursor: null });
    }
    if (pathname.startsWith(`${OWNER_BETA_PRICE_ONLY_RUNS_PATH}/`)) {
      const runId = pathname.slice(`${OWNER_BETA_PRICE_ONLY_RUNS_PATH}/`.length);
      const detail = scenario.runDetails?.get(runId) ?? (runId === RUN_ID ? ownerRun() : undefined);
      if (detail === undefined) {
        throw new Error(`unexpected owner-beta run id: ${runId}`);
      }
      return Response.json(detail);
    }
    throw new Error(`unexpected request path: ${pathname}`);
  };
  return { dailyStateConfigs, fetcher, paths };
}

function normalApi(): { readonly paths: string[]; readonly fetcher: typeof fetch } {
  const paths: string[] = [];
  const run = {
    as_of: "2026-08-19",
    created_at: "2026-08-19T06:30:00Z",
    id: RUN_ID,
    items: [
      {
        excluded: false,
        factors: { momentum: "0.912300" },
        instrument_id: "069500.KRX",
        rank: 1,
        reason_codes: ["SELECTED_TOP_N"],
        target_weight: "0.800000",
      },
    ],
    job_id: JOB_ID,
    provenance: {
      dataset_manifest_sha256: "b".repeat(64),
      dataset_version_id: CONFIG_ID,
    },
    status: "SUCCEEDED",
    strategy_config_id: CONFIG_ID,
    summary: {},
    trigger_kind: "MANUAL",
  };
  const fetcher: typeof fetch = async (input, init) => {
    const request = new Request(input, init);
    const pathname = new URL(request.url).pathname;
    paths.push(pathname);
    if (pathname === "/api/v1/auth/session") {
      return Response.json({
        expires_at_secs: 2_000_000_000,
        owner_beta_access_mode: "disabled",
        owner_beta_paper_mode: "disabled",
        role: "owner",
        user_id: "00000000-0000-4000-8000-000000000001",
      });
    }
    if (pathname === "/api/v1/licensing-status") {
      return Response.json({
        as_of: "2026-08-19",
        datasets: [
          {
            covered: true,
            dataset_id: "kr-etf-daily",
            state: "ACTIVE",
            use_kind: "recommendation",
          },
        ],
      });
    }
    if (pathname === "/api/v1/strategy-configs") {
      return Response.json({
        has_more: false,
        items: [
          {
            config: {},
            created_at: "2026-08-19T06:00:00Z",
            id: CONFIG_ID,
            is_active: true,
            strategy_id: "buy_and_hold",
            strategy_version: "1.0.0",
            updated_at: "2026-08-19T06:00:00Z",
          },
        ],
        next_cursor: null,
      });
    }
    if (pathname === "/api/v1/recommendations/latest") {
      return Response.json({ latest_run: run, run });
    }
    if (pathname === "/api/v1/recommendations/runs") {
      return Response.json({ has_more: false, items: [run], next_cursor: null });
    }
    throw new Error(`unexpected normal-mode request path: ${pathname}`);
  };
  return { fetcher, paths };
}

afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("owner-beta recommendation surface", () => {
  it("uses only dedicated owner-beta list/detail paths and renders the fixed contract", async () => {
    const api = ownerApi();
    vi.stubGlobal("fetch", api.fetcher);
    vi.stubEnv("API_INTERNAL_URL", "https://api.internal");

    const markup = renderToStaticMarkup(await RecommendationsPage({}));

    expect(markup).toContain("Owner-only");
    expect(markup).toContain("Price-return only");
    expect(markup).toContain("Vendor snapshot");
    expect(markup).toContain("Non-strict PIT");
    expect(markup).toContain("Sealed input as-of date");
    expect(markup).toContain('value="2026-08-19" selected=""');
    expect(markup).not.toContain("2026-08-01");
    for (const instrumentId of ETF_IDS) {
      expect(markup).toContain(instrumentId);
    }
    expect(markup).toContain("+91.23%");
    expect(markup).toContain("Selected under the selection criteria. Rank is shown separately.");
    expect(markup).not.toContain("SELECTED_TOP_N");
    expect(api.paths).toContain(OWNER_BETA_PRICE_ONLY_RUNS_PATH);
    expect(api.paths).toContain(`${OWNER_BETA_PRICE_ONLY_RUNS_PATH}/${RUN_ID}`);
    expect(api.paths).not.toContain("/api/v1/recommendations/latest");
    expect(api.paths).not.toContain("/api/v1/recommendations/runs");
  });

  it("shows the exact Daily publication for CURRENT despite newer manual history", async () => {
    const manual = ownerRun({
      as_of: "2026-08-19",
      created_at: "2026-10-15T08:30:00Z",
      id: RUN_ID,
      strategy_config_id: CONFIG_ID,
      trigger_kind: "MANUAL",
      updated_at: "2026-10-15T08:30:00Z",
    });
    const daily = dailyOwnerRun();
    const dailyStateValue = dailyState();
    const api = ownerApi("ACTIVE", "2026-08-01", 200, undefined, {
      configs: [
        strategyConfig(CONFIG_ID, { dailyEnabled: true, createdAt: "2026-01-01T00:00:00Z" }),
      ],
      dailyStates: new Map([[CONFIG_ID, dailyStateValue]]),
      historyPages: new Map([
        ["", { has_more: false, items: [listItem(manual)], next_cursor: null }],
      ]),
      runDetails: new Map<string, FixtureRun>([
        [RUN_ID, manual],
        [DAILY_RUN_ID, daily],
      ]),
    });
    vi.stubGlobal("fetch", api.fetcher);
    vi.stubEnv("API_INTERNAL_URL", "https://api.internal");

    const markup = renderToStaticMarkup(await RecommendationsPage({}));

    expect(api.dailyStateConfigs).toEqual([CONFIG_ID]);
    expect(api.paths).toContain(`${OWNER_BETA_PRICE_ONLY_RUNS_PATH}/${DAILY_RUN_ID}`);
    expect(markup).toContain("Automatic daily run");
    expect(markup).toContain("2026-10-15");
  });

  it("does not let an unused manual detail failure hide the Daily publication", async () => {
    const manual = ownerRun({
      id: RUN_ID,
      strategy_config_id: CONFIG_ID,
      trigger_kind: "MANUAL",
    });
    const daily = dailyOwnerRun();
    const api = ownerApi("ACTIVE", "2026-08-01", 200, undefined, {
      configs: [
        strategyConfig(CONFIG_ID, { dailyEnabled: true, createdAt: "2026-01-01T00:00:00Z" }),
      ],
      dailyStates: new Map([[CONFIG_ID, dailyState()]]),
      historyPages: new Map([
        ["", { has_more: false, items: [listItem(manual)], next_cursor: null }],
      ]),
      runDetails: new Map<string, FixtureRun>([[DAILY_RUN_ID, daily]]),
    });
    vi.stubGlobal("fetch", api.fetcher);
    vi.stubEnv("API_INTERNAL_URL", "https://api.internal");

    const markup = renderToStaticMarkup(await RecommendationsPage({}));

    expect(api.paths).toContain(`${OWNER_BETA_PRICE_ONLY_RUNS_PATH}/${DAILY_RUN_ID}`);
    expect(api.paths).not.toContain(`${OWNER_BETA_PRICE_ONLY_RUNS_PATH}/${RUN_ID}`);
    expect(markup).toContain("Automatic daily run");
  });

  it("keeps the failed Daily reservation visible while showing its prior publication", async () => {
    const manual = ownerRun({
      as_of: "2026-08-19",
      created_at: "2026-10-16T08:30:00Z",
      id: RUN_ID,
      strategy_config_id: CONFIG_ID,
      trigger_kind: "MANUAL",
      updated_at: "2026-10-16T08:30:00Z",
    });
    const failed = failedDailyOwnerRun();
    const daily = dailyOwnerRun();
    const dailyStateValue = dailyState({
      current_reservation_run_id: FAILED_DAILY_RUN_ID,
      data_support_end: "2026-10-15",
      expected_session: "2026-10-16",
      observed_at: "2026-10-16T09:31:00Z",
      reason_code: "JOB_FAILED",
      state: "FAILED",
    });
    const api = ownerApi("ACTIVE", "2026-08-01", 200, undefined, {
      configs: [
        strategyConfig(CONFIG_ID, { dailyEnabled: true, createdAt: "2026-01-01T00:00:00Z" }),
      ],
      dailyStates: new Map([[CONFIG_ID, dailyStateValue]]),
      historyPages: new Map([
        ["", { has_more: false, items: [listItem(manual), listItem(failed)], next_cursor: null }],
      ]),
      runDetails: new Map<string, FixtureRun>([
        [RUN_ID, manual],
        [DAILY_RUN_ID, daily],
        [FAILED_DAILY_RUN_ID, failed],
      ]),
    });
    vi.stubGlobal("fetch", api.fetcher);
    vi.stubEnv("API_INTERNAL_URL", "https://api.internal");

    const markup = renderToStaticMarkup(await RecommendationsPage({}));

    expect(api.paths).toContain(`${OWNER_BETA_PRICE_ONLY_RUNS_PATH}/${DAILY_RUN_ID}`);
    expect(api.paths).toContain(`${OWNER_BETA_PRICE_ONLY_RUNS_PATH}/${FAILED_DAILY_RUN_ID}`);
    expect(markup).toContain(`run_id=${FAILED_DAILY_RUN_ID}`);
    expect(markup).toContain("Recommendation failed");
    expect(markup).toContain("Automatic daily run");
  });

  it("keeps a pending Daily reservation visible while showing its prior publication", async () => {
    const manual = ownerRun({
      as_of: "2026-08-19",
      created_at: "2026-10-16T08:30:00Z",
      id: RUN_ID,
      strategy_config_id: CONFIG_ID,
      trigger_kind: "MANUAL",
      updated_at: "2026-10-16T08:30:00Z",
    });
    const pending = pendingDailyOwnerRun();
    const daily = dailyOwnerRun();
    const dailyStateValue = dailyState({
      current_reservation_run_id: PENDING_DAILY_RUN_ID,
      expected_session: "2026-10-16",
      observed_at: "2026-10-16T07:50:00Z",
      reason_code: "JOB_QUEUED",
      state: "QUEUED",
    });
    const api = ownerApi("ACTIVE", "2026-08-01", 200, undefined, {
      configs: [
        strategyConfig(CONFIG_ID, { dailyEnabled: true, createdAt: "2026-01-01T00:00:00Z" }),
      ],
      dailyStates: new Map([[CONFIG_ID, dailyStateValue]]),
      historyPages: new Map([
        ["", { has_more: false, items: [listItem(manual), listItem(pending)], next_cursor: null }],
      ]),
      runDetails: new Map<string, FixtureRun>([
        [RUN_ID, manual],
        [DAILY_RUN_ID, daily],
        [PENDING_DAILY_RUN_ID, pending],
      ]),
    });
    vi.stubGlobal("fetch", api.fetcher);
    vi.stubEnv("API_INTERNAL_URL", "https://api.internal");

    const markup = renderToStaticMarkup(await RecommendationsPage({}));

    expect(api.paths).toContain(`${OWNER_BETA_PRICE_ONLY_RUNS_PATH}/${DAILY_RUN_ID}`);
    expect(api.paths).toContain(`${OWNER_BETA_PRICE_ONLY_RUNS_PATH}/${PENDING_DAILY_RUN_ID}`);
    expect(markup).toContain(`run_id=${PENDING_DAILY_RUN_ID}`);
    expect(markup).toContain("Recommendation is in progress");
    expect(markup).toContain("Automatic daily run");
  });

  it("defaults to the sole active Daily-enabled config when newer history belongs elsewhere", async () => {
    const manualOnSecond = ownerRun({
      as_of: "2026-10-16",
      created_at: "2026-10-16T08:30:00Z",
      id: RUN_ID,
      strategy_config_id: SECOND_CONFIG_ID,
      trigger_kind: "MANUAL",
      updated_at: "2026-10-16T08:30:00Z",
    });
    const daily = dailyOwnerRun({}, CONFIG_ID);
    const api = ownerApi("ACTIVE", "2026-08-01", 200, undefined, {
      configs: [
        strategyConfig(SECOND_CONFIG_ID, {
          dailyEnabled: false,
          createdAt: "2026-02-01T00:00:00Z",
        }),
        strategyConfig(CONFIG_ID, { dailyEnabled: true, createdAt: "2026-01-01T00:00:00Z" }),
      ],
      dailyStates: new Map([[CONFIG_ID, dailyState()]]),
      // The authoritative Daily publication is intentionally absent from this first page.
      historyPages: new Map([
        ["", { has_more: false, items: [listItem(manualOnSecond)], next_cursor: null }],
      ]),
      runDetails: new Map<string, FixtureRun>([
        [RUN_ID, manualOnSecond],
        [DAILY_RUN_ID, daily],
      ]),
    });
    vi.stubGlobal("fetch", api.fetcher);
    vi.stubEnv("API_INTERNAL_URL", "https://api.internal");

    const markup = renderToStaticMarkup(await RecommendationsPage({}));

    expect(api.dailyStateConfigs).toEqual([CONFIG_ID]);
    expect(api.paths).toContain(`${OWNER_BETA_PRICE_ONLY_RUNS_PATH}/${DAILY_RUN_ID}`);
    expect(markup).toContain('value="00000000-0000-4000-8000-000000000101" selected=""');
    expect(markup).toContain("Automatic daily run");
    expect(markup).not.toContain("No recommendation available");
    expect(markup).not.toContain("No owner-only recommendation runs are available.");
  });

  it("keeps history ordering when multiple configs are active and Daily-enabled", async () => {
    const manualOnSecond = ownerRun({
      id: RUN_ID,
      strategy_config_id: SECOND_CONFIG_ID,
      trigger_kind: "MANUAL",
    });
    const api = ownerApi("ACTIVE", "2026-08-01", 200, undefined, {
      configs: [
        strategyConfig(SECOND_CONFIG_ID, { dailyEnabled: true, createdAt: "2026-02-01T00:00:00Z" }),
        strategyConfig(CONFIG_ID, { dailyEnabled: true, createdAt: "2026-01-01T00:00:00Z" }),
      ],
      dailyStates: new Map([[SECOND_CONFIG_ID, unpublishedDailyState()]]),
      historyPages: new Map([
        ["", { has_more: false, items: [listItem(manualOnSecond)], next_cursor: null }],
      ]),
      runDetails: new Map<string, FixtureRun>([[RUN_ID, manualOnSecond]]),
    });
    vi.stubGlobal("fetch", api.fetcher);
    vi.stubEnv("API_INTERNAL_URL", "https://api.internal");

    const markup = renderToStaticMarkup(await RecommendationsPage({}));

    expect(api.dailyStateConfigs).toEqual([SECOND_CONFIG_ID]);
    expect(markup).toContain(`value="${SECOND_CONFIG_ID}" selected=""`);
    expect(markup).toContain("Manual historical run");
  });

  it("keeps an explicitly selected config ahead of the unique Daily default", async () => {
    const manualOnSecond = ownerRun({
      id: RUN_ID,
      strategy_config_id: SECOND_CONFIG_ID,
      trigger_kind: "MANUAL",
    });
    const api = ownerApi("ACTIVE", "2026-08-01", 200, undefined, {
      configs: [
        strategyConfig(SECOND_CONFIG_ID, {
          dailyEnabled: false,
          createdAt: "2026-02-01T00:00:00Z",
        }),
        strategyConfig(CONFIG_ID, { dailyEnabled: true, createdAt: "2026-01-01T00:00:00Z" }),
      ],
      dailyStates: new Map([[SECOND_CONFIG_ID, unpublishedDailyState()]]),
      historyPages: new Map([
        ["", { has_more: false, items: [listItem(manualOnSecond)], next_cursor: null }],
      ]),
      runDetails: new Map<string, FixtureRun>([[RUN_ID, manualOnSecond]]),
    });
    vi.stubGlobal("fetch", api.fetcher);
    vi.stubEnv("API_INTERNAL_URL", "https://api.internal");

    const markup = renderToStaticMarkup(
      await RecommendationsPage({
        searchParams: Promise.resolve({ daily_config_id: SECOND_CONFIG_ID }),
      }),
    );

    expect(api.dailyStateConfigs).toEqual([SECOND_CONFIG_ID]);
    expect(api.paths).not.toContain(`${OWNER_BETA_PRICE_ONLY_RUNS_PATH}/${DAILY_RUN_ID}`);
    expect(markup).toContain(`value="${SECOND_CONFIG_ID}" selected=""`);
    expect(markup).toContain("Manual historical run");
  });

  it("does not replace an explicitly selected manual run with a Daily publication", async () => {
    const manual = ownerRun({
      as_of: "2026-08-19",
      id: RUN_ID,
      strategy_config_id: CONFIG_ID,
      trigger_kind: "MANUAL",
    });
    const daily = dailyOwnerRun();
    const api = ownerApi("ACTIVE", "2026-08-01", 200, undefined, {
      configs: [
        strategyConfig(CONFIG_ID, { dailyEnabled: true, createdAt: "2026-01-01T00:00:00Z" }),
      ],
      dailyStates: new Map([[CONFIG_ID, dailyState()]]),
      historyPages: new Map([
        ["", { has_more: false, items: [listItem(manual)], next_cursor: null }],
      ]),
      runDetails: new Map<string, FixtureRun>([
        [RUN_ID, manual],
        [DAILY_RUN_ID, daily],
      ]),
    });
    vi.stubGlobal("fetch", api.fetcher);
    vi.stubEnv("API_INTERNAL_URL", "https://api.internal");

    const markup = renderToStaticMarkup(
      await RecommendationsPage({ searchParams: Promise.resolve({ run_id: RUN_ID }) }),
    );

    expect(api.paths).toContain(`${OWNER_BETA_PRICE_ONLY_RUNS_PATH}/${RUN_ID}`);
    expect(api.paths).not.toContain(`${OWNER_BETA_PRICE_ONLY_RUNS_PATH}/${DAILY_RUN_ID}`);
    expect(markup).toContain("Manual");
  });

  it("fails closed when the published Daily detail disagrees with the state snapshot", async () => {
    const manual = ownerRun({
      id: RUN_ID,
      strategy_config_id: CONFIG_ID,
      trigger_kind: "MANUAL",
    });
    const mismatchedDaily = dailyOwnerRun({ as_of: "2026-10-14" });
    const api = ownerApi("ACTIVE", "2026-08-01", 200, undefined, {
      configs: [
        strategyConfig(CONFIG_ID, { dailyEnabled: true, createdAt: "2026-01-01T00:00:00Z" }),
      ],
      dailyStates: new Map([[CONFIG_ID, dailyState()]]),
      historyPages: new Map([
        ["", { has_more: false, items: [listItem(manual)], next_cursor: null }],
      ]),
      runDetails: new Map<string, FixtureRun>([
        [RUN_ID, manual],
        [DAILY_RUN_ID, mismatchedDaily],
      ]),
    });
    vi.stubGlobal("fetch", api.fetcher);
    vi.stubEnv("API_INTERNAL_URL", "https://api.internal");

    const markup = renderToStaticMarkup(await RecommendationsPage({}));

    expect(api.paths).toContain(`${OWNER_BETA_PRICE_ONLY_RUNS_PATH}/${DAILY_RUN_ID}`);
    expect(markup).toContain("Recommendations unavailable");
    expect(markup).not.toContain("Automatic daily run");
  });

  it("does not fall back to manual history when the Daily API omits publication identity", async () => {
    const manual = ownerRun({ id: RUN_ID, strategy_config_id: CONFIG_ID, trigger_kind: "MANUAL" });
    const legacyState = Object.fromEntries(
      Object.entries(dailyState()).filter(([key]) => key !== "published_run_id"),
    );
    const api = ownerApi("ACTIVE", "2026-08-01", 200, undefined, {
      configs: [
        strategyConfig(CONFIG_ID, { dailyEnabled: true, createdAt: "2026-01-01T00:00:00Z" }),
      ],
      dailyStates: new Map([[CONFIG_ID, legacyState]]),
      historyPages: new Map([
        ["", { has_more: false, items: [listItem(manual)], next_cursor: null }],
      ]),
      runDetails: new Map<string, FixtureRun>([[RUN_ID, manual]]),
    });
    vi.stubGlobal("fetch", api.fetcher);
    vi.stubEnv("API_INTERNAL_URL", "https://api.internal");

    const markup = renderToStaticMarkup(await RecommendationsPage({}));

    expect(markup).toContain("Recommendations unavailable");
    expect(markup).not.toContain("Run provenance");
  });

  it("keeps the strict schema closed to provider or path fields", () => {
    const parsed = ownerBetaRunSchema.safeParse({
      ...ownerRun(),
      provider: "kis",
      path: "/var/lib/provider-output",
    });

    expect(parsed.success).toBe(false);
  });

  it("rejects semantically invalid nested owner-beta result items", () => {
    const valid = ownerRun();
    const items = valid.items;
    const invalidItems = [
      items.map((item, index) => (index === 0 ? { ...item, instrument_id: "000000.KRX" } : item)),
      items.map((item, index) => (index === 0 ? { ...item, rank: 12 } : item)),
      items.map((item, index) => (index === 0 ? { ...item, target_weight: "1.000001" } : item)),
      items.map((item, index) =>
        index === 0 ? { ...item, reason_codes: ["SELECTED_TOP_N", "SELECTED_TOP_N"] } : item,
      ),
      items.map((item, index) =>
        index === 0 ? { ...item, excluded: true, exclusion_reason: null } : item,
      ),
      items.map((item, index) =>
        index === 0
          ? {
              ...item,
              factors: Object.fromEntries(
                Array.from({ length: 65 }, (_, factorIndex) => [
                  `factor_${factorIndex}`,
                  "0.100000",
                ]),
              ),
            }
          : item,
      ),
    ];

    expect(ownerBetaRunSchema.safeParse(valid).success).toBe(true);
    for (const candidate of invalidItems) {
      expect(ownerBetaRunSchema.safeParse({ ...valid, items: candidate }).success).toBe(false);
    }
    expect(ownerBetaRunSchema.safeParse({ ...valid, items: undefined }).success).toBe(false);
  });

  it("accepts every documented owner-beta error envelope code", () => {
    for (const code of [
      "RECOMMENDATION_CAPACITY_EXCEEDED",
      "OWNER_BETA_PRICE_INPUT_UNAVAILABLE",
      "OWNER_BETA_STRATEGY_UNSUPPORTED",
    ]) {
      expect(
        apiErrorEnvelopeSchema.safeParse({
          error: { code, message: "static public message", request_id: "request-1" },
        }).success,
      ).toBe(true);
    }
  });

  it("keeps the owner-beta contract labels on entitlement refusal", async () => {
    const api = ownerApi("REVOKED");
    vi.stubGlobal("fetch", api.fetcher);
    vi.stubEnv("API_INTERNAL_URL", "https://api.internal");

    const markup = renderToStaticMarkup(await RecommendationsPage({}));

    expect(markup).toContain("Owner-only");
    expect(markup).toContain("Price-return only");
    expect(markup).toContain("Vendor snapshot");
    expect(markup).toContain("Non-strict PIT");
    expect(api.paths).not.toContain(OWNER_BETA_PRICE_ONLY_RUNS_PATH);
  });

  it("uses supported-as-of discovery instead of licensing.as_of", async () => {
    const api = ownerApi("ACTIVE", "2026-08-28");
    vi.stubGlobal("fetch", api.fetcher);
    vi.stubEnv("API_INTERNAL_URL", "https://api.internal");

    const markup = renderToStaticMarkup(await RecommendationsPage({}));

    expect(markup).toContain('value="2026-08-19" selected=""');
    expect(markup).toContain("Latest supported as-of date: 2026-08-19");
    expect(markup).not.toContain("2026-08-28");
    expect(api.paths).toContain("/api/v1/recommendations/owner-beta/price-only/supported-as-of");
  });

  it("hides submission when supported-as-of discovery is unavailable or malformed", async () => {
    for (const [status, body] of [
      [
        503,
        {
          error: {
            code: "OWNER_BETA_PRICE_INPUT_UNAVAILABLE",
            message: "unavailable",
            request_id: "r",
          },
        },
      ],
      [200, { default_as_of: "2026-08-19", supported_as_of: [] }],
    ] as const) {
      const api = ownerApi("ACTIVE", "2026-08-28", status, body);
      vi.stubGlobal("fetch", api.fetcher);
      vi.stubEnv("API_INTERNAL_URL", "https://api.internal");

      const markup = renderToStaticMarkup(await RecommendationsPage({}));

      expect(markup).toContain("Manual historical runs unavailable");
      expect(markup).toContain("069500.KRX");
      expect(markup).toContain("2026-08-19");
      expect(markup).not.toContain("Generate owner-only recommendation");
      vi.unstubAllGlobals();
      vi.unstubAllEnvs();
    }
  });

  it("fails closed on a duplicated owner-beta run query", async () => {
    const api = ownerApi();
    vi.stubGlobal("fetch", api.fetcher);
    vi.stubEnv("API_INTERNAL_URL", "https://api.internal");

    for (const query of [
      { run_id: [RUN_ID, RUN_ID] },
      { daily_config_id: [CONFIG_ID, CONFIG_ID] },
      { history_cursor: ["next", "next"] },
      { daily_config_id: "../other" },
    ]) {
      const markup = renderToStaticMarkup(
        await RecommendationsPage({ searchParams: Promise.resolve(query) }),
      );

      expect(markup).toContain("Owner-only recommendations");
      expect(markup).toContain("Vendor snapshot");
      expect(markup).toContain("Recommendations unavailable");
      expect(api.paths).not.toContain(OWNER_BETA_PRICE_ONLY_RUNS_PATH);
    }
  });

  it("keeps the exact owner-beta mutation route separate from generic recommendation runs", () => {
    expect(OWNER_BETA_PRICE_ONLY_RUNS_PATH).toBe(
      "/api/v1/recommendations/owner-beta/price-only/runs",
    );
  });

  it("submits the form body to the exact owner-beta POST route", async () => {
    const requests: Array<{
      readonly body: unknown;
      readonly method: string;
      readonly url: string;
    }> = [];
    const fetcher: typeof fetch = async (input, init) => {
      const request = new Request(input, init);
      if (request.url.endsWith("/api/v1/auth/csrf")) {
        return Response.json({ csrf_token: "owner-beta-csrf" });
      }
      requests.push({
        body: await request.json(),
        method: request.method,
        url: request.url,
      });
      return Response.json(
        {
          job_id: JOB_ID,
          run_id: RUN_ID,
          status: "PENDING",
        },
        { status: 202 },
      );
    };

    const response = await submitOwnerBetaRun(
      { as_of: "2026-08-19", strategy_config_id: CONFIG_ID },
      { fetcher, origin: "https://lagrange.test" },
    );

    expect(response.status).toBe("PENDING");
    expect(requests).toEqual([
      {
        body: { as_of: "2026-08-19", strategy_config_id: CONFIG_ID },
        method: "POST",
        url: `https://lagrange.test${OWNER_BETA_PRICE_ONLY_RUNS_PATH}`,
      },
    ]);
  });

  it("refreshes after terminal detail polling on the owner-beta route", async () => {
    const urls: string[] = [];
    const refresh = vi.fn();
    const fetcher: typeof fetch = async (input, init) => {
      const request = new Request(new URL(String(input), "https://lagrange.test"), init);
      urls.push(request.url);
      return Response.json(ownerRun());
    };

    const status = await pollOwnerBetaRun(RUN_ID, { fetcher, refresh });

    expect(status).toBe("SUCCEEDED");
    expect(urls).toEqual([`https://lagrange.test${OWNER_BETA_PRICE_ONLY_RUNS_PATH}/${RUN_ID}`]);
    expect(refresh).toHaveBeenCalledTimes(1);
  });

  it("keeps the existing generic page in disabled mode", async () => {
    const api = normalApi();
    vi.stubGlobal("fetch", api.fetcher);
    vi.stubEnv("API_INTERNAL_URL", "https://api.internal");

    const markup = renderToStaticMarkup(await RecommendationsPage({}));

    expect(markup).toContain("Generate strategy proposal");
    expect(markup).toContain("069500.KRX");
    expect(api.paths).toContain("/api/v1/recommendations/latest");
    expect(api.paths).toContain("/api/v1/recommendations/runs");
    expect(api.paths).not.toContain(OWNER_BETA_PRICE_ONLY_RUNS_PATH);
  });
});
