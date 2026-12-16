import type { ComponentProps } from "react";
import { afterEach, describe, expect, it, vi } from "vitest";
import StockBetaDetailPage from "@/app/(authenticated)/stock-beta/[instrument]/page";
import StockBetaPage from "@/app/(authenticated)/stock-beta/page";
import type { IntradayStreamProvider } from "@/components/stock-beta/quote/intraday-stream-provider";
import { type ApiSession, apiErrorEnvelopeSchema } from "@/lib/api/contracts";
import { ApiProblem } from "@/lib/api/response";
import { stockBetaDictionary } from "@/lib/i18n/dictionaries/stock-beta";
import {
  type OwnerEquityV2ChartModel,
  type OwnerEquityV2ChartRange,
  ownerEquityV2ChartSchema,
  ownerEquityV2LatestSignalsSchema,
  ownerEquityV2MembershipListSchema,
  ownerEquityV2SignalDetailSchema,
  ownerEquityV2SignalSchema,
} from "@/lib/products/equity-signals-contracts";
import { streamMembership } from "./fixtures/market-stream";
import { renderAsyncPage } from "./support/render-async-page";

const mocks = vi.hoisted(() => ({
  getLocale: vi.fn(async (): Promise<"en" | "ko"> => "en"),
  getProductApi: vi.fn(),
  getServerSession: vi.fn(),
  streamProviderProps: vi.fn<(props: ComponentProps<typeof IntradayStreamProvider>) => void>(),
  redirect: vi.fn((destination: string) => {
    throw Object.assign(new Error("NEXT_REDIRECT"), { destination });
  }),
}));

vi.mock("server-only", () => ({}));
vi.mock("@/lib/api/server-products", () => ({ getProductApi: mocks.getProductApi }));
vi.mock("@/lib/api/server-session", () => ({ getServerSession: mocks.getServerSession }));
vi.mock("@/lib/i18n/server", () => ({ getLocale: mocks.getLocale }));
vi.mock("@/components/stock-beta/quote/intraday-stream-provider", async (importOriginal) => {
  const actual =
    await importOriginal<typeof import("@/components/stock-beta/quote/intraday-stream-provider")>();
  return {
    ...actual,
    IntradayStreamProvider: (props: ComponentProps<typeof actual.IntradayStreamProvider>) => {
      mocks.streamProviderProps(props);
      return <actual.IntradayStreamProvider {...props} />;
    },
  };
});
vi.mock("next/navigation", () => ({
  redirect: mocks.redirect,
  usePathname: () => "/stock-beta",
  useRouter: () => ({ refresh: () => undefined }),
}));

const OWNER_SESSION = {
  expires_at_secs: 2_000_000_000,
  owner_beta_access_mode: "disabled",
  owner_beta_paper_mode: "disabled",
  role: "owner",
  user_id: "00000000-0000-4000-8000-000000000001",
} as const satisfies ApiSession;
const SIGNAL = ownerEquityV2SignalSchema.parse({
  average_trading_value_20: 1_000_000,
  average_volume_20: 25_000,
  condition: "BULLISH",
  generation: 7,
  instrument_id: "069500.KRX",
  max_drawdown_120: -0.3,
  rank: 1,
  return_120: 0.4,
  return_20: 0.1,
  return_60: 0.2,
  score: 1.2,
  sma_20: 101,
  sma_60: 99,
  volatility_120: 0.3,
  volatility_20: 0.1,
  volatility_60: 0.2,
  volume_ratio_20_60: 1.1,
});
const SNAPSHOT = {
  as_of: "2026-09-07",
  published_at: "2026-09-08T00:00:00Z",
  row_count: 1,
  snapshot_id: "00000000-0000-4000-8000-000000000010",
  universe_sha256: "sha256:fixture",
};
const SIGNALS = ownerEquityV2LatestSignalsSchema.parse({
  rows: [SIGNAL],
  snapshot: SNAPSHOT,
  top5: [SIGNAL],
});
const DETAIL = ownerEquityV2SignalDetailSchema.parse({ signal: SIGNAL, snapshot: SNAPSHOT });
const CHART = ownerEquityV2ChartSchema.parse({
  as_of: SNAPSHOT.as_of,
  bars: [
    {
      close: 100,
      high: 102,
      low: 98,
      open: 99,
      session_date: "2026-09-06",
      sma_20: null,
      sma_60: null,
      volume: 10_000,
    },
    {
      close: 101,
      high: 103,
      low: 99,
      open: 100,
      session_date: SNAPSHOT.as_of,
      sma_20: null,
      sma_60: null,
      volume: 11_000,
    },
  ],
  expected_as_of: SNAPSHOT.as_of,
  freshness: "CURRENT",
  generation: SIGNAL.generation,
  instrument_id: SIGNAL.instrument_id,
  latest: {
    change: 1,
    change_rate: 0.01,
    close: 101,
    session_date: SNAPSHOT.as_of,
    volume: 11_000,
  },
  price_semantics: "ORIGINAL_UNADJUSTED",
  range: "1m",
  snapshot_id: SNAPSHOT.snapshot_id,
  warnings: ["NOT_REALTIME", "CORPORATE_ACTIONS_NOT_ADJUSTED", "RESEARCH_ONLY"],
});

function chartFor(overrides: Partial<OwnerEquityV2ChartModel> = {}) {
  return ownerEquityV2ChartSchema.parse({ ...CHART, ...overrides });
}
const MEMBERSHIPS = ownerEquityV2MembershipListSchema.parse({
  memberships: [
    {
      coverage: {
        first_session: "2025-01-01",
        last_session: "2026-09-07",
        minimum_observed_sessions: 121,
        observed_sessions: 261,
        target_observed_sessions: 261,
      },
      generation: 7,
      id: "00000000-0000-4000-8000-000000000020",
      instrument_id: "069500.KRX",
      lifecycle: "READY",
      requested_at: "2026-09-01T00:00:00Z",
      updated_at: "2026-09-08T00:00:00Z",
    },
  ],
  policy: {
    active_instruments: 1,
    max_active_instruments: 100,
    minimum_observed_sessions: 121,
    remaining_capacity: 99,
    target_observed_sessions: 261,
  },
});
const READY_MEMBERSHIP = MEMBERSHIPS.memberships.find(
  (membership) => membership.instrument_id === SIGNAL.instrument_id,
);
if (READY_MEMBERSHIP === undefined) throw new Error("ready membership fixture is missing");

function apiFor(membershipsError?: unknown, chartError?: unknown) {
  return {
    getOwnerEquityV2LatestSignals: vi.fn(async () => SIGNALS),
    getOwnerEquityV2Memberships: vi.fn(async () => {
      if (membershipsError !== undefined) throw membershipsError;
      return MEMBERSHIPS;
    }),
    getOwnerEquityV2SignalDetail: vi.fn(async () => DETAIL),
    getOwnerEquityV2Chart: vi.fn(
      async (_instrumentId: string, _snapshotId: string, range: OwnerEquityV2ChartRange) => {
        if (chartError !== undefined) throw chartError;
        return chartFor({ range });
      },
    ),
  };
}

afterEach(() => {
  vi.unstubAllEnvs();
  vi.clearAllMocks();
  mocks.getLocale.mockResolvedValue("en");
});

describe("Stock Beta intraday page seams", () => {
  // Observe props at the real page -> detail/workspace -> provider boundary.
  // SSR drives rendering only; membership assertions do not inspect its HTML.
  it.each([0, 1])(
    "passes only selected READY membership %s to the detail provider",
    async (index) => {
      vi.stubEnv("OWNER_INTRADAY_QUOTES_MODE", "owner_only");
      vi.stubEnv("OWNER_INTRADAY_QUOTE_TRANSPORT", "market_ws");
      mocks.getServerSession.mockResolvedValue(OWNER_SESSION);
      const memberships = [streamMembership(0), streamMembership(1)];
      const selected = streamMembership(index);
      const api = apiFor();
      api.getOwnerEquityV2Memberships.mockResolvedValue({ ...MEMBERSHIPS, memberships });
      api.getOwnerEquityV2SignalDetail.mockResolvedValue({
        ...DETAIL,
        signal: {
          ...SIGNAL,
          instrument_id: selected.instrument_id,
          generation: selected.generation,
        },
      });
      mocks.getProductApi.mockResolvedValue(api);

      await renderAsyncPage(
        await StockBetaDetailPage({
          params: Promise.resolve({ instrument: selected.instrument_id }),
        }),
      );

      expect(mocks.streamProviderProps).toHaveBeenCalledExactlyOnceWith(
        expect.objectContaining({
          enabled: true,
          sessionKey: `${OWNER_SESSION.user_id}:${OWNER_SESSION.expires_at_secs}`,
          memberships: [selected],
        }),
      );
      expect(api.getOwnerEquityV2SignalDetail).toHaveBeenCalledExactlyOnceWith(
        selected.instrument_id,
      );
      expect(api.getOwnerEquityV2Memberships).toHaveBeenCalledOnce();
    },
  );

  it.each(["generation mismatch", "not READY"])(
    "passes no detail demand for %s even with another READY membership",
    async (reason) => {
      vi.stubEnv("OWNER_INTRADAY_QUOTES_MODE", "owner_only");
      vi.stubEnv("OWNER_INTRADAY_QUOTE_TRANSPORT", "market_ws");
      mocks.getServerSession.mockResolvedValue(OWNER_SESSION);
      const selected = streamMembership(0);
      const api = apiFor();
      api.getOwnerEquityV2Memberships.mockResolvedValue({
        ...MEMBERSHIPS,
        memberships: [
          {
            ...selected,
            generation:
              reason === "generation mismatch" ? selected.generation + 1 : selected.generation,
            lifecycle: reason === "not READY" ? "BACKFILLING" : "READY",
          },
          streamMembership(1),
        ],
      });
      api.getOwnerEquityV2SignalDetail.mockResolvedValue({
        ...DETAIL,
        signal: {
          ...SIGNAL,
          instrument_id: selected.instrument_id,
          generation: selected.generation,
        },
      });
      mocks.getProductApi.mockResolvedValue(api);

      await renderAsyncPage(
        await StockBetaDetailPage({
          params: Promise.resolve({ instrument: selected.instrument_id }),
        }),
      );

      expect(mocks.streamProviderProps).toHaveBeenCalledExactlyOnceWith(
        expect.objectContaining({ enabled: true, memberships: [] }),
      );
    },
  );

  it("preserves both READY memberships at the board provider", async () => {
    vi.stubEnv("OWNER_INTRADAY_QUOTES_MODE", "owner_only");
    vi.stubEnv("OWNER_INTRADAY_QUOTE_TRANSPORT", "market_ws");
    mocks.getServerSession.mockResolvedValue(OWNER_SESSION);
    const memberships = [streamMembership(0), streamMembership(1)];
    const api = apiFor();
    api.getOwnerEquityV2Memberships.mockResolvedValue({ ...MEMBERSHIPS, memberships });
    mocks.getProductApi.mockResolvedValue(api);

    await renderAsyncPage(await StockBetaPage());

    expect(mocks.streamProviderProps).toHaveBeenCalledExactlyOnceWith(
      expect.objectContaining({ enabled: true, memberships }),
    );
    expect(api.getOwnerEquityV2Memberships).toHaveBeenCalledOnce();
  });

  it("disables both providers when quotes are off while preserving the board server read", async () => {
    vi.stubEnv("OWNER_INTRADAY_QUOTES_MODE", "off");
    vi.stubEnv("OWNER_INTRADAY_QUOTE_TRANSPORT", "market_ws");
    mocks.getServerSession.mockResolvedValue(OWNER_SESSION);
    const memberships = MEMBERSHIPS.memberships;
    const api = apiFor();
    api.getOwnerEquityV2Memberships.mockResolvedValue({ ...MEMBERSHIPS, memberships });
    mocks.getProductApi.mockResolvedValue(api);

    await renderAsyncPage(
      await StockBetaDetailPage({ params: Promise.resolve({ instrument: SIGNAL.instrument_id }) }),
    );
    expect(api.getOwnerEquityV2Memberships).toHaveBeenCalledOnce();
    expect(api.getOwnerEquityV2Chart).toHaveBeenCalledExactlyOnceWith(
      SIGNAL.instrument_id,
      SNAPSHOT.snapshot_id,
      "1m",
    );
    expect(mocks.streamProviderProps).toHaveBeenCalledExactlyOnceWith(
      expect.objectContaining({ enabled: false, memberships: [] }),
    );
    mocks.streamProviderProps.mockClear();
    api.getOwnerEquityV2Memberships.mockClear();

    await renderAsyncPage(await StockBetaPage());
    expect(api.getOwnerEquityV2Memberships).toHaveBeenCalledOnce();
    expect(mocks.streamProviderProps).toHaveBeenCalledExactlyOnceWith(
      expect.objectContaining({ enabled: false, memberships }),
    );
  });

  it("shows the WS board and its selected READY instrument even without EOD signals", async () => {
    vi.stubEnv("OWNER_INTRADAY_QUOTES_MODE", "owner_only");
    vi.stubEnv("OWNER_INTRADAY_QUOTE_TRANSPORT", "market_ws");
    mocks.getServerSession.mockResolvedValue(OWNER_SESSION);
    const api = apiFor();
    api.getOwnerEquityV2Memberships.mockResolvedValue({
      ...MEMBERSHIPS,
      memberships: [streamMembership(0)],
    });
    api.getOwnerEquityV2LatestSignals.mockRejectedValue(
      new ApiProblem(
        503,
        apiErrorEnvelopeSchema.parse({
          error: {
            code: "OWNER_EQUITY_SNAPSHOT_UNAVAILABLE",
            message: "fixture unavailable",
            request_id: "stream-fixture",
          },
        }),
      ),
    );
    mocks.getProductApi.mockResolvedValue(api);
    const markup = await renderAsyncPage(await StockBetaPage());
    expect(markup.match(/data-stream-instrument=/g)).toHaveLength(30);
    expect(markup).toContain('data-testid="stock-beta-stream-selected"');
    expect(markup.replaceAll("<!-- -->", "")).toContain(`${streamMembership(0).instrument_id} ·`);
    expect(markup).not.toContain("periodic refresh");
    expect(api.getOwnerEquityV2Memberships).toHaveBeenCalledOnce();
  });

  it("uses the stream detail and never renders the REST widget in WS mode", async () => {
    vi.stubEnv("OWNER_INTRADAY_QUOTES_MODE", "owner_only");
    vi.stubEnv("OWNER_INTRADAY_QUOTE_TRANSPORT", "market_ws");
    mocks.getServerSession.mockResolvedValue(OWNER_SESSION);
    const api = apiFor();
    mocks.getProductApi.mockResolvedValue(api);
    const markup = await renderAsyncPage(
      await StockBetaDetailPage({ params: Promise.resolve({ instrument: SIGNAL.instrument_id }) }),
    );
    expect(markup).toContain('data-testid="stock-beta-stream-selected"');
    expect(markup).not.toContain("periodic refresh");
    expect(markup).toContain("Returns");
  });

  it("refuses a Member before constructing any product client in WS mode", async () => {
    vi.stubEnv("OWNER_INTRADAY_QUOTES_MODE", "owner_only");
    vi.stubEnv("OWNER_INTRADAY_QUOTE_TRANSPORT", "market_ws");
    mocks.getServerSession.mockResolvedValue({ ...OWNER_SESSION, role: "member" });
    mocks.getProductApi.mockImplementation(() => {
      throw new Error("must remain lazy");
    });
    for (const page of [
      () => StockBetaPage(),
      () => StockBetaDetailPage({ params: Promise.resolve({ instrument: SIGNAL.instrument_id }) }),
    ]) {
      const markup = await renderAsyncPage(await page());
      expect(markup).toContain("Owner access required");
      expect(markup).not.toContain("stock-beta-stream");
    }
    expect(mocks.getProductApi).not.toHaveBeenCalled();
    expect(mocks.streamProviderProps).not.toHaveBeenCalled();
  });

  it("loads detail freshness while default-off intraday remains unsubscribed", async () => {
    mocks.getServerSession.mockResolvedValue(OWNER_SESSION);
    const api = apiFor();
    mocks.getProductApi.mockResolvedValue(api);

    const markup = await renderAsyncPage(
      await StockBetaDetailPage({ params: Promise.resolve({ instrument: SIGNAL.instrument_id }) }),
    );

    expect(markup).not.toContain("장중 현재가");
    expect(markup).not.toContain("Intraday price");
    expect(api.getOwnerEquityV2Memberships).toHaveBeenCalledOnce();
    expect(api.getOwnerEquityV2Chart).toHaveBeenCalledExactlyOnceWith(
      SIGNAL.instrument_id,
      SNAPSHOT.snapshot_id,
      "1m",
    );
    expect(api.getOwnerEquityV2SignalDetail).toHaveBeenCalledExactlyOnceWith(SIGNAL.instrument_id);
    expect(mocks.streamProviderProps).toHaveBeenCalledExactlyOnceWith(
      expect.objectContaining({ enabled: false, memberships: [] }),
    );
    expect(markup).toContain("Returns");
  });

  it.each([
    [
      "CURRENT",
      SNAPSHOT.as_of,
      `EOD data is current: as of ${SNAPSHOT.as_of}; latest confirmed trading date ${SNAPSHOT.as_of}.`,
    ],
    [
      "STALE",
      "2026-09-08",
      "EOD data is stale: as of 2026-09-07; latest confirmed trading date 2026-09-08.",
    ],
    [
      "UNVERIFIABLE",
      null,
      "The latest EOD close cannot be verified against the expected market date.",
    ],
  ] as const)(
    "shows %s detail freshness from the verified 1m chart",
    async (freshness, expected, message) => {
      mocks.getServerSession.mockResolvedValue(OWNER_SESSION);
      const api = apiFor();
      api.getOwnerEquityV2Chart.mockResolvedValue(
        chartFor({ freshness, expected_as_of: expected }),
      );
      mocks.getProductApi.mockResolvedValue(api);

      const markup = await renderAsyncPage(
        await StockBetaDetailPage({
          params: Promise.resolve({ instrument: SIGNAL.instrument_id }),
        }),
      );

      expect(markup).toContain('data-testid="stock-beta-detail-as-of">2026-09-07</dd>');
      expect(markup).toContain(
        `data-testid="stock-beta-detail-expected-as-of">${expected ?? stockBetaDictionary.en.notAvailableLabel}</dd>`,
      );
      expect(markup).toContain(message);
      expect(api.getOwnerEquityV2SignalDetail).toHaveBeenCalledExactlyOnceWith(
        SIGNAL.instrument_id,
      );
      expect(api.getOwnerEquityV2Memberships).toHaveBeenCalledOnce();
      expect(api.getOwnerEquityV2Chart).toHaveBeenCalledExactlyOnceWith(
        SIGNAL.instrument_id,
        SNAPSHOT.snapshot_id,
        "1m",
      );
    },
  );

  it("keeps matched freshness when a different membership has a refresh failure", async () => {
    mocks.getServerSession.mockResolvedValue(OWNER_SESSION);
    const unrelatedFailure = {
      ...streamMembership(1),
      refresh_failure: {
        code: "INCREMENTAL_OVERLAP_CHANGED",
        failed_at: "2026-09-08T06:00:00Z",
        requested_through: "2026-09-06",
      },
    };
    const api = apiFor();
    api.getOwnerEquityV2Memberships.mockResolvedValue({
      ...MEMBERSHIPS,
      memberships: [...MEMBERSHIPS.memberships, unrelatedFailure],
    });
    mocks.getProductApi.mockResolvedValue(api);

    const markup = await renderAsyncPage(
      await StockBetaDetailPage({ params: Promise.resolve({ instrument: SIGNAL.instrument_id }) }),
    );

    expect(markup).toContain(
      `EOD data is current: as of ${SNAPSHOT.as_of}; latest confirmed trading date ${SNAPSHOT.as_of}.`,
    );
    expect(markup).not.toContain('data-testid="stock-beta-detail-refresh-failure"');
    expect(api.getOwnerEquityV2Chart).toHaveBeenCalledOnce();
  });

  it("shows a READY membership refresh failure separately from the verified expected date", async () => {
    mocks.getServerSession.mockResolvedValue(OWNER_SESSION);
    const api = apiFor();
    api.getOwnerEquityV2Memberships.mockResolvedValue({
      ...MEMBERSHIPS,
      memberships: [
        {
          ...READY_MEMBERSHIP,
          refresh_failure: {
            code: "INCREMENTAL_OVERLAP_CHANGED",
            failed_at: "2026-09-08T06:00:00Z",
            requested_through: "2026-09-06",
          },
        },
      ],
    });
    api.getOwnerEquityV2Chart.mockResolvedValue(
      chartFor({ freshness: "STALE", expected_as_of: "2026-09-08" }),
    );
    mocks.getProductApi.mockResolvedValue(api);

    const markup = await renderAsyncPage(
      await StockBetaDetailPage({ params: Promise.resolve({ instrument: SIGNAL.instrument_id }) }),
    );

    expect(markup).toContain('data-testid="stock-beta-detail-as-of">2026-09-07</dd>');
    expect(markup).toContain('data-testid="stock-beta-detail-expected-as-of">2026-09-08</dd>');
    expect(markup).toContain("2026-09-06.");
    expect(markup).toContain("The new daily bars differ from the approved data.");
    expect(markup).toContain("INCREMENTAL_OVERLAP_CHANGED");
  });

  it.each(["membership", "chart"] as const)(
    "fails chart freshness closed on a %s generation mismatch",
    async (mismatch) => {
      mocks.getServerSession.mockResolvedValue(OWNER_SESSION);
      const api = apiFor();
      if (mismatch === "membership") {
        api.getOwnerEquityV2Memberships.mockResolvedValue({
          ...MEMBERSHIPS,
          memberships: [
            {
              ...READY_MEMBERSHIP,
              generation: SIGNAL.generation + 1,
              refresh_failure: {
                code: "INCREMENTAL_OVERLAP_CHANGED",
                failed_at: "2026-09-08T06:00:00Z",
                requested_through: "2026-09-06",
              },
            },
          ],
        });
      } else {
        api.getOwnerEquityV2Chart.mockResolvedValue(
          chartFor({
            generation: SIGNAL.generation + 1,
            freshness: "STALE",
            expected_as_of: "2026-09-08",
          }),
        );
      }
      mocks.getProductApi.mockResolvedValue(api);

      const markup = await renderAsyncPage(
        await StockBetaDetailPage({
          params: Promise.resolve({ instrument: SIGNAL.instrument_id }),
        }),
      );

      expect(markup).toContain(
        "The latest EOD close cannot be verified against the expected market date.",
      );
      expect(markup).toContain(
        `data-testid="stock-beta-detail-expected-as-of">${stockBetaDictionary.en.notAvailableLabel}</dd>`,
      );
      expect(markup).toContain('data-testid="stock-beta-detail-board"');
      if (mismatch === "membership") {
        expect(markup).not.toContain('data-testid="stock-beta-detail-refresh-failure"');
        expect(api.getOwnerEquityV2Chart).not.toHaveBeenCalled();
      } else {
        expect(api.getOwnerEquityV2Chart).toHaveBeenCalledExactlyOnceWith(
          SIGNAL.instrument_id,
          SNAPSHOT.snapshot_id,
          "1m",
        );
      }
    },
  );

  it("keeps valid signal detail when the optional freshness chart read fails", async () => {
    mocks.getServerSession.mockResolvedValue(OWNER_SESSION);
    const api = apiFor(undefined, new Error("chart read failed"));
    mocks.getProductApi.mockResolvedValue(api);

    const markup = await renderAsyncPage(
      await StockBetaDetailPage({ params: Promise.resolve({ instrument: SIGNAL.instrument_id }) }),
    );

    expect(markup).toContain('data-testid="stock-beta-detail-board"');
    expect(markup).toContain(
      "The latest EOD close cannot be verified against the expected market date.",
    );
  });

  it("passes only an exact READY membership when enabled and tolerates a quote-only membership failure", async () => {
    vi.stubEnv("OWNER_INTRADAY_QUOTES_MODE", "owner_only");
    vi.stubEnv("OWNER_INTRADAY_QUOTE_TRANSPORT", "market_ws");
    mocks.getServerSession.mockResolvedValue(OWNER_SESSION);
    const api = apiFor();
    mocks.getProductApi.mockResolvedValue(api);

    const detailMarkup = await renderAsyncPage(
      await StockBetaDetailPage({ params: Promise.resolve({ instrument: SIGNAL.instrument_id }) }),
    );
    expect(api.getOwnerEquityV2Memberships).toHaveBeenCalledOnce();
    expect(detailMarkup).toContain('data-testid="stock-beta-stream-selected"');
    expect(detailMarkup).not.toContain("periodic refresh");
    expect(detailMarkup).toContain("Returns");

    const unavailableApi = apiFor(
      new ApiProblem(
        503,
        apiErrorEnvelopeSchema.parse({
          error: {
            code: "OWNER_EQUITY_MEMBERSHIP_NOT_FOUND",
            message: "typed fixture error",
            request_id: "request-fixture",
          },
        }),
      ),
    );
    mocks.getProductApi.mockResolvedValue(unavailableApi);
    const failureMarkup = await renderAsyncPage(
      await StockBetaDetailPage({ params: Promise.resolve({ instrument: SIGNAL.instrument_id }) }),
    );
    expect(failureMarkup).toContain("Returns");
    expect(failureMarkup).toContain('data-testid="stock-beta-stream-selected"');
    expect(failureMarkup).not.toContain("periodic refresh");
    expect(failureMarkup).toContain(
      "The latest EOD close cannot be verified against the expected market date.",
    );
    expect(unavailableApi.getOwnerEquityV2Chart).not.toHaveBeenCalled();

    const authFailure = new ApiProblem(
      401,
      apiErrorEnvelopeSchema.parse({
        error: {
          code: "SESSION_EXPIRED",
          message: "session expired",
          request_id: "request-auth",
        },
      }),
    );
    const authFailureApi = apiFor(authFailure);
    mocks.getProductApi.mockResolvedValue(authFailureApi);
    await expect(
      StockBetaDetailPage({ params: Promise.resolve({ instrument: SIGNAL.instrument_id }) }),
    ).rejects.toMatchObject({ destination: "/login" });

    mocks.getProductApi.mockResolvedValue(apiFor(undefined, authFailure));
    await expect(
      StockBetaDetailPage({ params: Promise.resolve({ instrument: SIGNAL.instrument_id }) }),
    ).rejects.toMatchObject({ destination: "/login" });
  });

  it("keeps the dashboard READY membership lookup on the existing server read", async () => {
    vi.stubEnv("OWNER_INTRADAY_QUOTES_MODE", "owner_only");
    vi.stubEnv("OWNER_INTRADAY_QUOTE_TRANSPORT", "market_ws");
    mocks.getServerSession.mockResolvedValue(OWNER_SESSION);
    const api = apiFor();
    mocks.getProductApi.mockResolvedValue(api);

    const markup = await renderAsyncPage(await StockBetaPage());
    expect(api.getOwnerEquityV2Memberships).toHaveBeenCalledOnce();
    expect(markup).toContain('data-testid="stock-beta-stream-board"');
    expect(markup).not.toContain("periodic refresh");
    expect(markup).toContain(SIGNAL.instrument_id);
  });

  it.each([undefined, "rest"])(
    "never enables quote polling with transport %s",
    async (transport) => {
      vi.stubEnv("OWNER_INTRADAY_QUOTES_MODE", "owner_only");
      vi.stubEnv("OWNER_INTRADAY_QUOTE_TRANSPORT", transport);
      mocks.getServerSession.mockResolvedValue(OWNER_SESSION);
      const api = apiFor();
      mocks.getProductApi.mockResolvedValue(api);

      const detail = await renderAsyncPage(
        await StockBetaDetailPage({
          params: Promise.resolve({ instrument: SIGNAL.instrument_id }),
        }),
      );
      expect(api.getOwnerEquityV2Memberships).toHaveBeenCalledOnce();
      expect(api.getOwnerEquityV2Chart).toHaveBeenCalledOnce();
      expect(detail).not.toContain("periodic refresh");
      expect(detail).not.toContain("stock-beta-stream-selected");
      expect(detail).toContain("Returns");
      expect(mocks.streamProviderProps).toHaveBeenCalledExactlyOnceWith(
        expect.objectContaining({ enabled: false, memberships: [] }),
      );
      mocks.streamProviderProps.mockClear();
      api.getOwnerEquityV2Chart.mockClear();

      const dashboard = await renderAsyncPage(await StockBetaPage());
      expect(dashboard).not.toContain("periodic refresh");
      expect(dashboard).not.toContain("stock-beta-stream-board");
      expect(dashboard).toContain(SIGNAL.instrument_id);
      expect(dashboard).toContain('data-testid="stock-beta-widget-signal-profile"');
      expect(api.getOwnerEquityV2Chart).toHaveBeenCalledExactlyOnceWith(
        SIGNAL.instrument_id,
        SNAPSHOT.snapshot_id,
        "1y",
      );
      expect(mocks.streamProviderProps).toHaveBeenCalledExactlyOnceWith(
        expect.objectContaining({ enabled: false }),
      );
    },
  );
});

describe("Stock Beta detail overlap-isolated fallback", () => {
  const notFoundError = () =>
    new ApiProblem(
      404,
      apiErrorEnvelopeSchema.parse({
        error: {
          code: "RESOURCE_NOT_FOUND",
          message: "instrument signal missing from snapshot",
          request_id: "request-not-found",
        },
      }),
    );

  it.each(["en", "ko"] as const)(
    "renders a blocked isolated-conflict notice in %s when detail 404s for a READY overlap-conflicted membership",
    async (locale) => {
      mocks.getLocale.mockResolvedValue(locale);
      mocks.getServerSession.mockResolvedValue(OWNER_SESSION);
      const t = stockBetaDictionary[locale];
      const isolatedMembership = {
        ...READY_MEMBERSHIP,
        instrument_id: "005930.KRX",
        coverage: {
          ...READY_MEMBERSHIP.coverage,
          last_session: "2026-12-14",
        },
        refresh_failure: {
          code: "INCREMENTAL_OVERLAP_CHANGED",
          failed_at: "2026-12-16T06:00:00Z",
          requested_through: "2026-12-15",
          overlap_failure_count: 2,
          first_conflict: {
            session_date: "2026-12-14",
            changed_fields: ["close", "volume"] as ("close" | "volume")[],
          },
        },
      };
      const api = apiFor();
      api.getOwnerEquityV2SignalDetail.mockRejectedValue(notFoundError());
      api.getOwnerEquityV2Memberships.mockResolvedValue({
        ...MEMBERSHIPS,
        memberships: [READY_MEMBERSHIP, isolatedMembership],
      });
      mocks.getProductApi.mockResolvedValue(api);

      const markup = await renderAsyncPage(
        await StockBetaDetailPage({
          params: Promise.resolve({ instrument: "005930.KRX" }),
        }),
      );

      expect(api.getOwnerEquityV2SignalDetail).toHaveBeenCalledExactlyOnceWith("005930.KRX");
      expect(api.getOwnerEquityV2Memberships).toHaveBeenCalledOnce();
      expect(markup).toContain('data-kind="blocked"');
      expect(markup).toContain('role="alert"');
      expect(markup).toContain(t.isolatedConflictTitle);
      expect(markup).toContain("2026-12-14");
      expect(markup).toContain("2026-12-15");
      expect(markup).toContain("close, volume");
      expect(markup).toContain('href="/stock-beta"');
      expect(markup).not.toContain(t.instrumentNotFoundTitle);
    },
  );

  it("renders the isolated-conflict notice even when first_conflict details are omitted", async () => {
    mocks.getServerSession.mockResolvedValue(OWNER_SESSION);
    const isolatedWithoutConflict = {
      ...READY_MEMBERSHIP,
      instrument_id: "005930.KRX",
      coverage: {
        ...READY_MEMBERSHIP.coverage,
        last_session: "2026-12-14",
      },
      refresh_failure: {
        code: "INCREMENTAL_OVERLAP_CHANGED",
        failed_at: "2026-12-16T06:00:00Z",
        requested_through: "2026-12-15",
      },
    };
    const api = apiFor();
    api.getOwnerEquityV2SignalDetail.mockRejectedValue(notFoundError());
    api.getOwnerEquityV2Memberships.mockResolvedValue({
      ...MEMBERSHIPS,
      memberships: [isolatedWithoutConflict],
    });
    mocks.getProductApi.mockResolvedValue(api);

    const markup = await renderAsyncPage(
      await StockBetaDetailPage({
        params: Promise.resolve({ instrument: "005930.KRX" }),
      }),
    );

    expect(markup).toContain('data-kind="blocked"');
    expect(markup).toContain(stockBetaDictionary.en.isolatedConflictTitle);
    expect(markup).toContain("2026-12-14");
    expect(markup).toContain("2026-12-15");
    expect(markup).not.toContain(stockBetaDictionary.en.instrumentNotFoundTitle);
  });

  it("keeps instrumentNotFoundTitle when the 404 instrument is absent or membership lookup fails with a non-auth error", async () => {
    mocks.getServerSession.mockResolvedValue(OWNER_SESSION);
    const missingApi = apiFor();
    missingApi.getOwnerEquityV2SignalDetail.mockRejectedValue(notFoundError());
    mocks.getProductApi.mockResolvedValue(missingApi);

    const missingMarkup = await renderAsyncPage(
      await StockBetaDetailPage({
        params: Promise.resolve({ instrument: "999999.KRX" }),
      }),
    );
    expect(missingMarkup).toContain('data-kind="empty"');
    expect(missingMarkup).toContain(stockBetaDictionary.en.instrumentNotFoundTitle);
    expect(missingMarkup).not.toContain(stockBetaDictionary.en.isolatedConflictTitle);

    const membershipsFailApi = apiFor(new Error("memberships unavailable"));
    membershipsFailApi.getOwnerEquityV2SignalDetail.mockRejectedValue(notFoundError());
    mocks.getProductApi.mockResolvedValue(membershipsFailApi);

    const failMarkup = await renderAsyncPage(
      await StockBetaDetailPage({
        params: Promise.resolve({ instrument: "005930.KRX" }),
      }),
    );
    expect(failMarkup).toContain('data-kind="empty"');
    expect(failMarkup).toContain(stockBetaDictionary.en.instrumentNotFoundTitle);
    expect(failMarkup).not.toContain(stockBetaDictionary.en.isolatedConflictTitle);
  });

  it("redirects to /login when the 404 memberships fallback receives an auth error", async () => {
    mocks.getServerSession.mockResolvedValue(OWNER_SESSION);
    const authError = new ApiProblem(
      401,
      apiErrorEnvelopeSchema.parse({
        error: {
          code: "SESSION_EXPIRED",
          message: "session expired",
          request_id: "request-auth-fallback",
        },
      }),
    );
    const api = apiFor(authError);
    api.getOwnerEquityV2SignalDetail.mockRejectedValue(notFoundError());
    mocks.getProductApi.mockResolvedValue(api);

    await expect(
      StockBetaDetailPage({
        params: Promise.resolve({ instrument: "005930.KRX" }),
      }),
    ).rejects.toMatchObject({ destination: "/login" });
  });
});
