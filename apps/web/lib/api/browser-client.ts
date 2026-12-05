import ky from "ky";
import { z } from "zod";
import { notifyBrowserLogout } from "./browser-lifecycle";
import type { BrowserResponseOptions } from "./browser-response";
import { parseBrowserApiResponse } from "./browser-response";
import type { ApiPath, ProductMutationPath } from "./contracts";
import { AUTH_API_PATHS, csrfTokenSchema } from "./contracts";
import { withCsrfMutationLock } from "./csrf-mutation-lock";

export type MutationMethod = "DELETE" | "PATCH" | "POST" | "PUT";

export type BrowserClientOptions = BrowserResponseOptions & {
  readonly fetcher?: typeof fetch;
  readonly origin?: string;
};

export type MutationOptions = BrowserClientOptions & {
  readonly idempotencyKey?: string;
  readonly json?: unknown;
  readonly method: MutationMethod;
  readonly requestTimeoutMs?: number;
  readonly transportSignal?: AbortSignal;
  readonly timeoutMs?: number;
};

function requestUrl(path: ApiPath | ProductMutationPath, origin: string | undefined): string {
  return origin === undefined ? path : new URL(path, origin).toString();
}

function browserClient(fetcher: typeof fetch | undefined): typeof ky {
  return fetcher === undefined ? ky : ky.create({ fetch: fetcher });
}

async function csrfToken(options: BrowserClientOptions, signal: AbortSignal): Promise<string> {
  const response = await browserClient(options.fetcher).get(
    requestUrl(AUTH_API_PATHS.csrf, options.origin),
    {
      cache: "no-store",
      credentials: "same-origin",
      retry: 0,
      throwHttpErrors: false,
      timeout: 10_000,
      signal,
    },
  );
  // The caller's lifetime controls UI recovery, not the dispatched mutation's transport.
  const parsed = await parseBrowserApiResponse(response, csrfTokenSchema, options);
  return parsed.csrf_token;
}

export async function mutateWithCsrf(
  path: ApiPath | ProductMutationPath,
  options: MutationOptions,
): Promise<Response> {
  const abort = new AbortController();
  const timeoutMs = options.timeoutMs ?? 20_000;
  const requestTimeoutMs = options.requestTimeoutMs ?? 10_000;
  const transportSignal = options.transportSignal;
  const abortFromTransport = (): void => abort.abort(transportSignal?.reason);
  if (transportSignal?.aborted) {
    abortFromTransport();
  } else {
    transportSignal?.addEventListener("abort", abortFromTransport, { once: true });
  }
  const timer = setTimeout(() => abort.abort(), timeoutMs);
  try {
    return await withCsrfMutationLock(abort.signal, async () => {
      const token = await csrfToken(options, abort.signal);
      abort.signal.throwIfAborted();
      return browserClient(options.fetcher)(requestUrl(path, options.origin), {
        cache: "no-store",
        credentials: "same-origin",
        headers: {
          "Idempotency-Key": options.idempotencyKey ?? crypto.randomUUID(),
          "X-CSRF-Token": token,
        },
        ...(options.json === undefined ? {} : { json: options.json }),
        method: options.method,
        retry: 0,
        throwHttpErrors: false,
        timeout: requestTimeoutMs,
        signal: abort.signal,
      });
    });
  } finally {
    clearTimeout(timer);
    transportSignal?.removeEventListener("abort", abortFromTransport);
  }
}

export async function logout(options: BrowserClientOptions = {}): Promise<Response> {
  notifyBrowserLogout();
  const response = await mutateWithCsrf(AUTH_API_PATHS.logout, {
    ...options,
    json: {},
    method: "POST",
  });
  if (!response.ok) {
    // Logout has no success body (204), so its caller cannot use the normal
    // generated payload parser. Parse only non-success responses from a
    // clone, preserving the response for callers while still recovering from
    // a session that expired between the CSRF preflight and the mutation.
    await parseBrowserApiResponse(response.clone(), z.unknown(), {
      ...(options.navigate === undefined ? {} : { navigate: options.navigate }),
    });
  }
  return response;
}
