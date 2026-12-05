import { randomUUID } from "node:crypto";

const API_PATH = "/api/v1/recommendations/owner-beta/paper-balance/read";
const API_TIMEOUT_MS = 59_000;

function responseError(status: number, code: string, message: string, requestId: string): Response {
  return Response.json(
    { error: { code, message, request_id: requestId } },
    { status, headers: { "Cache-Control": "no-store" } },
  );
}

function apiUrl(): URL | null {
  try {
    const configured = new URL(process.env["API_INTERNAL_URL"] ?? "http://127.0.0.1:8080");
    if (configured.protocol !== "http:" && configured.protocol !== "https:") return null;
    return new URL(API_PATH, configured.origin);
  } catch {
    return null;
  }
}

async function hasBody(request: Request): Promise<boolean> {
  if (request.body === null) return false;
  const reader = request.body.getReader();
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) return false;
      if (value.byteLength > 0) {
        await reader.cancel();
        return true;
      }
    }
  } catch {
    return true;
  } finally {
    reader.releaseLock();
  }
}

export async function POST(request: Request): Promise<Response> {
  const requestId = request.headers.get("x-request-id") ?? randomUUID();
  if (await hasBody(request)) {
    return responseError(400, "INVALID_PARAMETER", "request body must be empty", requestId);
  }
  const upstream = apiUrl();
  if (upstream === null) {
    return responseError(
      503,
      "OWNER_PAPER_BALANCE_UNAVAILABLE",
      "paper balance is unavailable",
      requestId,
    );
  }

  const headers = new Headers({ accept: "application/json", "x-request-id": requestId });
  for (const name of ["cookie", "x-csrf-token", "idempotency-key"] as const) {
    const value = request.headers.get(name);
    if (value !== null) headers.set(name, value);
  }

  try {
    const response = await fetch(upstream, {
      method: "POST",
      headers,
      cache: "no-store",
      redirect: "manual",
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(API_TIMEOUT_MS)]),
    });
    const responseHeaders = new Headers({ "Cache-Control": "no-store" });
    const contentType = response.headers.get("content-type");
    const returnedRequestId = response.headers.get("x-request-id");
    if (contentType !== null) responseHeaders.set("Content-Type", contentType);
    if (returnedRequestId !== null) responseHeaders.set("X-Request-Id", returnedRequestId);
    return new Response(response.body, {
      status: response.status,
      headers: responseHeaders,
    });
  } catch {
    return responseError(
      503,
      "OWNER_PAPER_BALANCE_UNAVAILABLE",
      "paper balance is unavailable",
      requestId,
    );
  }
}
