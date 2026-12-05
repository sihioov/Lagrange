import { afterEach, describe, expect, it, vi } from "vitest";
import { POST } from "@/app/api/v1/recommendations/owner-beta/paper-balance/read/route";

const PUBLIC_PATH = "/api/v1/recommendations/owner-beta/paper-balance/read";

afterEach(() => {
  vi.unstubAllEnvs();
  vi.unstubAllGlobals();
});

describe("same-origin Owner paper balance handler", () => {
  it("forwards only the authenticated bodyless request and marks the response no-store", async () => {
    vi.stubEnv("API_INTERNAL_URL", "http://127.0.0.1:38180/internal-prefix");
    const upstream = vi.fn(async (_input: RequestInfo | URL, _init?: RequestInit) =>
      Response.json({ state: "unavailable", source: "fixture", lastSuccess: null }),
    );
    vi.stubGlobal("fetch", upstream);

    const response = await POST(
      new Request(`http://127.0.0.1:33000${PUBLIC_PATH}`, {
        method: "POST",
        headers: {
          Cookie: "session=synthetic",
          "X-CSRF-Token": "synthetic-csrf",
          "Idempotency-Key": "synthetic-idempotency",
          "X-Request-Id": "synthetic-request-id",
          Origin: "https://untrusted.invalid",
          "X-Unapproved": "must-not-forward",
        },
      }),
    );

    expect(response.status).toBe(200);
    expect(response.headers.get("cache-control")).toBe("no-store");
    expect(upstream).toHaveBeenCalledTimes(1);
    const [input, init] = upstream.mock.calls[0] ?? [];
    expect(new URL(String(input)).href).toBe(`http://127.0.0.1:38180${PUBLIC_PATH}`);
    expect(init?.method).toBe("POST");
    expect(init?.body).toBeUndefined();
    expect(init?.cache).toBe("no-store");
    expect(init?.redirect).toBe("manual");
    const headers = new Headers(init?.headers);
    expect(headers.get("cookie")).toBe("session=synthetic");
    expect(headers.get("x-csrf-token")).toBe("synthetic-csrf");
    expect(headers.get("idempotency-key")).toBe("synthetic-idempotency");
    expect(headers.get("x-request-id")).toBe("synthetic-request-id");
    expect(headers.has("origin")).toBe(false);
    expect(headers.has("x-unapproved")).toBe(false);
    expect(init?.signal).toBeInstanceOf(AbortSignal);
  });

  it("rejects a request body without contacting the API", async () => {
    const upstream = vi.fn();
    vi.stubGlobal("fetch", upstream);

    const response = await POST(
      new Request(`http://127.0.0.1:33000${PUBLIC_PATH}`, {
        method: "POST",
        body: "unexpected",
      }),
    );

    expect(response.status).toBe(400);
    expect(response.headers.get("cache-control")).toBe("no-store");
    expect(upstream).not.toHaveBeenCalled();
  });

  it("returns a typed no-store error when the internal API cannot be reached", async () => {
    vi.stubEnv("API_INTERNAL_URL", "http://127.0.0.1:38180");
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("synthetic transport failure")));

    const response = await POST(
      new Request(`http://127.0.0.1:33000${PUBLIC_PATH}`, { method: "POST" }),
    );

    expect(response.status).toBe(503);
    expect(response.headers.get("cache-control")).toBe("no-store");
    await expect(response.json()).resolves.toMatchObject({
      error: { code: "OWNER_PAPER_BALANCE_UNAVAILABLE" },
    });
  });

  it("aborts its internal API request when the same-origin request is cancelled", async () => {
    vi.stubEnv("API_INTERNAL_URL", "http://127.0.0.1:38180");
    let releaseStarted: (() => void) | undefined;
    const started = new Promise<void>((resolve) => {
      releaseStarted = resolve;
    });
    let upstreamSignal: AbortSignal | undefined;
    const upstream = vi.fn(
      (_input: RequestInfo | URL, init?: RequestInit) =>
        new Promise<Response>((_resolve, reject) => {
          upstreamSignal = init?.signal ?? undefined;
          releaseStarted?.();
          const rejectAborted = (): void => reject(upstreamSignal?.reason);
          if (upstreamSignal?.aborted) {
            rejectAborted();
          } else {
            upstreamSignal?.addEventListener("abort", rejectAborted, { once: true });
          }
        }),
    );
    vi.stubGlobal("fetch", upstream);
    const requestLifetime = new AbortController();

    const responsePromise = POST(
      new Request(`http://127.0.0.1:33000${PUBLIC_PATH}`, {
        method: "POST",
        signal: requestLifetime.signal,
      }),
    );
    await started;
    requestLifetime.abort();
    const response = await responsePromise;

    expect(upstreamSignal?.aborted).toBe(true);
    expect(response.status).toBe(503);
    expect(response.headers.get("cache-control")).toBe("no-store");
  });
});
