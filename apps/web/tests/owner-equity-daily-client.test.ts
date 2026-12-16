import { describe, expect, it } from "vitest";
import { ApiContractError, ApiProblem } from "@/lib/api/response";
import {
  getOwnerEquityDailyPublication,
  getOwnerEquityDailyPublications,
  getOwnerEquityDailyState,
  putOwnerEquityDailySettings,
} from "@/lib/products/owner-equity-daily-client";
import {
  OWNER_EQUITY_DAILY_PUBLICATIONS_PATH,
  OWNER_EQUITY_DAILY_SETTINGS_PATH,
  OWNER_EQUITY_DAILY_STATE_PATH,
} from "@/lib/products/owner-equity-daily-contracts";

const ORIGIN = "https://app.example";
const PUBLICATION_ID = "00000000-0000-4000-8000-000000008001";
const SNAPSHOT_ID = "00000000-0000-4000-8000-000000008099";

type RecordedCall = {
  readonly bodyText: string;
  readonly cache: RequestCache | undefined;
  readonly credentials: RequestCredentials | undefined;
  readonly headers: Headers;
  readonly method: string;
  readonly signal: AbortSignal | null | undefined;
  readonly url: string;
};

function validState(overrides: Record<string, unknown> = {}) {
  return {
    session_date: "2026-12-16",
    enabled: true,
    status: "published",
    waiting_reason: null,
    active_count: 6,
    ready_count: 6,
    cutoff_at: "2026-12-16T09:30:00Z",
    latest_publication: {
      publication_id: PUBLICATION_ID,
      session_date: "2026-12-16",
      published_at: "2026-12-16T07:45:00Z",
      evaluated_count: 2,
      selected_count: 1,
      cash_weight_bps: 8_000,
    },
    ...overrides,
  };
}

function validDetail(overrides: Record<string, unknown> = {}) {
  return {
    publication_id: PUBLICATION_ID,
    session_date: "2026-12-16",
    published_at: "2026-12-16T07:45:00Z",
    evaluated_count: 2,
    selected_count: 1,
    cash_weight_bps: 8_000,
    signal_snapshot_id: SNAPSHOT_ID,
    factor_version: "owner-equity-v2-price-volume-factors-v1",
    rule_version: "owner-equity-daily-v1",
    items: [
      {
        instrument_id: "000001.KRX",
        display_name: "Synthetic Stock A",
        rank: 1,
        condition: "Neutral",
        reason: "CONDITION_NOT_BULLISH",
        recommendation_order: null,
        target_weight_bps: 0,
        return_20: 0.01,
        sma_20: 100,
        sma_60: 101,
        volatility_120: 0.25,
        membership_id: "00000000-0000-4000-8000-000000001001",
        generation_id: "00000000-0000-4000-8000-000000002001",
        generation: 1,
      },
      {
        instrument_id: "000002.KRX",
        display_name: "Synthetic Stock B",
        rank: 2,
        condition: "Bullish",
        reason: "SELECTED",
        recommendation_order: 1,
        target_weight_bps: 2_000,
        return_20: 0.09,
        sma_20: 110,
        sma_60: 102,
        volatility_120: 0.2,
        membership_id: "00000000-0000-4000-8000-000000001002",
        generation_id: "00000000-0000-4000-8000-000000002002",
        generation: 1,
      },
    ],
    ...overrides,
  };
}

function errorResponse(status: number, code: string): Response {
  return Response.json(
    {
      error: {
        code,
        message: code,
        request_id: `req-${code.toLowerCase()}`,
      },
    },
    { status },
  );
}

function recordingFetcher(handler: (call: RecordedCall) => Response | Promise<Response>): {
  readonly calls: RecordedCall[];
  readonly fetcher: typeof fetch;
} {
  const calls: RecordedCall[] = [];
  const fetcher: typeof fetch = async (input, init = {}) => {
    const request = input instanceof Request ? input : null;
    const url =
      typeof input === "string" ? input : input instanceof URL ? input.toString() : input.url;
    const method = (request?.method ?? init.method ?? "GET").toUpperCase();
    const bodyText =
      request === null
        ? typeof init.body === "string"
          ? init.body
          : ""
        : await request.clone().text();
    const call: RecordedCall = {
      bodyText,
      cache: request?.cache ?? init.cache,
      credentials: request?.credentials ?? init.credentials,
      headers: new Headers(request?.headers ?? init.headers),
      method,
      signal: request?.signal ?? init.signal,
      url,
    };
    calls.push(call);
    return handler(call);
  };
  return { calls, fetcher };
}

describe("Owner equity daily browser client (D-08)", () => {
  it("sends no-store, same-origin credentials, and AbortSignal across GET endpoints", async () => {
    const controller = new AbortController();
    const { calls, fetcher } = recordingFetcher((call) => {
      if (call.url === `${ORIGIN}${OWNER_EQUITY_DAILY_STATE_PATH}`) {
        return Response.json(validState());
      }
      if (call.url.startsWith(`${ORIGIN}${OWNER_EQUITY_DAILY_PUBLICATIONS_PATH}?`)) {
        return Response.json({
          items: [validState().latest_publication],
          next_cursor: "cursor-page-2",
          has_more: true,
        });
      }
      if (call.url === `${ORIGIN}${OWNER_EQUITY_DAILY_PUBLICATIONS_PATH}/${PUBLICATION_ID}`) {
        return Response.json(validDetail());
      }
      throw new Error(`unexpected URL: ${call.url}`);
    });

    const state = await getOwnerEquityDailyState({
      fetcher,
      origin: ORIGIN,
      signal: controller.signal,
    });
    const firstPage = await getOwnerEquityDailyPublications(null, {
      fetcher,
      origin: ORIGIN,
      signal: controller.signal,
    });
    const nextPage = await getOwnerEquityDailyPublications("2026-12-15|page+2", {
      fetcher,
      origin: ORIGIN,
      signal: controller.signal,
    });
    const detail = await getOwnerEquityDailyPublication(PUBLICATION_ID, {
      fetcher,
      origin: ORIGIN,
      signal: controller.signal,
    });

    expect(state.status).toBe("published");
    expect(firstPage.has_more).toBe(true);
    expect(nextPage.next_cursor).toBe("cursor-page-2");
    expect(detail.publication_id).toBe(PUBLICATION_ID);
    expect(calls).toHaveLength(4);
    for (const call of calls) {
      expect(call.method).toBe("GET");
      expect(call.cache).toBe("no-store");
      expect(call.credentials).toBe("same-origin");
      expect(call.signal).toBe(controller.signal);
    }
    expect(calls[1]?.url).toBe(`${ORIGIN}${OWNER_EQUITY_DAILY_PUBLICATIONS_PATH}?limit=20`);
    expect(calls[2]?.url).toBe(
      `${ORIGIN}${OWNER_EQUITY_DAILY_PUBLICATIONS_PATH}?limit=20&cursor=2026-12-15%7Cpage%2B2`,
    );
  });

  it("rejects non-UUID publication ids before issuing a network request", async () => {
    const { calls, fetcher } = recordingFetcher(() => Response.json(validDetail()));
    await expect(
      getOwnerEquityDailyPublication("../settings", { fetcher, origin: ORIGIN }),
    ).rejects.toThrow();
    expect(calls).toHaveLength(0);
  });

  it("fetches CSRF first and sends X-CSRF-Token and Idempotency-Key on PUT /settings", async () => {
    const { calls, fetcher } = recordingFetcher((call) => {
      if (call.method === "GET" && call.url === `${ORIGIN}/api/v1/auth/csrf`) {
        return Response.json({ csrf_token: "csrf-daily-token" });
      }
      if (call.method === "PUT" && call.url === `${ORIGIN}${OWNER_EQUITY_DAILY_SETTINGS_PATH}`) {
        return Response.json({ enabled: true });
      }
      throw new Error(`unexpected ${call.method} ${call.url}`);
    });

    const result = await putOwnerEquityDailySettings(true, "idem-daily-enable-1", {
      fetcher,
      origin: ORIGIN,
    });

    expect(result).toEqual({ enabled: true });
    expect(calls).toHaveLength(2);
    expect(calls[0]?.method).toBe("GET");
    expect(calls[0]?.cache).toBe("no-store");
    expect(calls[0]?.credentials).toBe("same-origin");
    expect(calls[1]?.method).toBe("PUT");
    expect(calls[1]?.cache).toBe("no-store");
    expect(calls[1]?.credentials).toBe("same-origin");
    expect(calls[1]?.headers.get("x-csrf-token")).toBe("csrf-daily-token");
    expect(calls[1]?.headers.get("idempotency-key")).toBe("idem-daily-enable-1");
    expect(JSON.parse(calls[1]?.bodyText ?? "{}")).toEqual({ enabled: true });
  });

  it("rejects when PUT /settings echoes a different enabled value than requested", async () => {
    const { fetcher } = recordingFetcher((call) => {
      if (call.method === "GET" && call.url.endsWith("/api/v1/auth/csrf")) {
        return Response.json({ csrf_token: "csrf-token" });
      }
      return Response.json({ enabled: false });
    });

    await expect(
      putOwnerEquityDailySettings(true, "idem-mismatch-echo", { fetcher, origin: ORIGIN }),
    ).rejects.toThrow("Daily setting response did not match the requested value.");
  });

  it("surfaces typed ApiProblem on 403 DATA_ENTITLEMENT_REQUIRED and 409 IDEMPOTENCY_KEY_MISMATCH without login redirect", async () => {
    const navigations: string[] = [];
    const { fetcher: entitlementFetcher } = recordingFetcher(() =>
      errorResponse(403, "DATA_ENTITLEMENT_REQUIRED"),
    );

    const stateError = await getOwnerEquityDailyState({
      fetcher: entitlementFetcher,
      navigate: (href) => navigations.push(href),
      origin: ORIGIN,
    }).catch((error: unknown) => error);
    expect(stateError).toBeInstanceOf(ApiProblem);
    expect(stateError).toMatchObject({
      code: "DATA_ENTITLEMENT_REQUIRED",
      status: 403,
    });

    const { fetcher: conflictFetcher } = recordingFetcher((call) => {
      if (call.method === "GET" && call.url.endsWith("/api/v1/auth/csrf")) {
        return Response.json({ csrf_token: "csrf-token" });
      }
      return errorResponse(409, "IDEMPOTENCY_KEY_MISMATCH");
    });

    const settingsError = await putOwnerEquityDailySettings(false, "reused-key", {
      fetcher: conflictFetcher,
      navigate: (href) => navigations.push(href),
      origin: ORIGIN,
    }).catch((error: unknown) => error);
    expect(settingsError).toBeInstanceOf(ApiProblem);
    expect(settingsError).toMatchObject({
      code: "IDEMPOTENCY_KEY_MISMATCH",
      status: 409,
    });
    expect(navigations).toEqual([]);
  });

  it("navigates to /login on 401 session failure and suppresses redirect when aborted", async () => {
    const activeNavigations: string[] = [];
    const { fetcher } = recordingFetcher(() => errorResponse(401, "SESSION_EXPIRED"));

    await expect(
      getOwnerEquityDailyState({
        fetcher,
        navigate: (href) => activeNavigations.push(href),
        origin: ORIGIN,
      }),
    ).rejects.toMatchObject({ code: "SESSION_EXPIRED", name: "ApiProblem", status: 401 });
    expect(activeNavigations).toEqual(["/login"]);

    const abortedController = new AbortController();
    const abortedNavigations: string[] = [];
    const { fetcher: lateFetcher } = recordingFetcher(() => {
      abortedController.abort();
      return errorResponse(401, "SESSION_UNKNOWN");
    });

    await expect(
      getOwnerEquityDailyPublication(PUBLICATION_ID, {
        fetcher: lateFetcher,
        navigate: (href) => abortedNavigations.push(href),
        origin: ORIGIN,
        signal: abortedController.signal,
      }),
    ).rejects.toMatchObject({ code: "SESSION_UNKNOWN", name: "ApiProblem", status: 401 });
    expect(abortedNavigations).toEqual([]);
  });

  it("throws ApiContractError when the server returns an inconsistent or malformed payload", async () => {
    const { fetcher: invalidWaitingFetcher } = recordingFetcher(() =>
      Response.json(
        validState({
          status: "waiting_for_inputs",
          waiting_reason: null,
          latest_publication: null,
        }),
      ),
    );
    await expect(
      getOwnerEquityDailyState({ fetcher: invalidWaitingFetcher, origin: ORIGIN }),
    ).rejects.toBeInstanceOf(ApiContractError);

    const { fetcher: invalidWeightsFetcher } = recordingFetcher(() =>
      Response.json(validDetail({ cash_weight_bps: 7_500 })),
    );
    await expect(
      getOwnerEquityDailyPublication(PUBLICATION_ID, {
        fetcher: invalidWeightsFetcher,
        origin: ORIGIN,
      }),
    ).rejects.toBeInstanceOf(ApiContractError);

    const { fetcher: malformedJsonFetcher } = recordingFetcher(
      () => new Response("{not-json", { status: 200 }),
    );
    await expect(
      getOwnerEquityDailyPublications(null, { fetcher: malformedJsonFetcher, origin: ORIGIN }),
    ).rejects.toBeInstanceOf(ApiContractError);
  });
});
