# Session recovery

When the signed-in session is no longer valid, a protected page reload ends at the login handoff (`/auth/login`) instead of a generic error page. An internal session-store failure is not treated as an expired login: the user stays on the same URL and sees a "This page couldn’t load" error heading.

## Sub-features

- `session-expired-reload` an expired session reloads into the login handoff.
- `session-unknown-reload` an unknown session reloads into the login handoff.
- `session-internal-error` an internal session failure stays on the page with an error heading and no login redirect.
- `session-login-route` `/login` answers with a 307 redirect to `/auth/login`.
- `session-callback-route` `/callback` forwards `code` and `state` to `/auth/callback`, or bounces to `/login?reason=callback-invalid` (grounded in `app/callback/route.ts`, not in a spec).

## How to get to it (user POV)

- Open any protected page while signed in, for example `/strategies` (primary navigation link `Strategies`), then reload it after the session changes.
- Open `/login` directly; it hands off to `/auth/login`.
- Arrive at `/callback?code=<code>&state=<state>` from the identity provider redirect.

## Driving it with verify-web

Preconditions:

- Instance is healthy: `verify-web doctor`.
- Start from a valid session: `verify-web scenario '{"authSession":"valid"}'`.
- The page is loaded first, then the scenario is switched, then the page is reloaded.

- **Load a protected page.** Run `await page.goto("/strategies")` and `await expect(page.getByRole("heading", { level: 1, name: "Strategies" })).toBeVisible()`. The Strategies heading is visible.
- **Expire the session.** Run `await scenario({ authSession: "expired" })` then `await page.reload({ waitUntil: "commit" })`. The URL matches `/\/auth\/login$/` and `page.getByText("We could not load this workspace")` has count 0.
- **Unknown session.** Run `await scenario({ authSession: "valid" })`, `await page.goto("/strategies")`, `await scenario({ authSession: "unknown" })`, `await page.reload({ waitUntil: "commit" })`. Same result: URL ends `/auth/login`, no "We could not load this workspace" text.
- **Internal failure.** Run `await scenario({ authSession: "valid" })`, `await page.goto("/strategies")`, `await scenario({ authSession: "internal" })`, `await page.reload({ waitUntil: "domcontentloaded" })`. The URL still matches `/\/strategies$/`, the heading `page.getByRole("heading", { level: 1, name: "This page couldn’t load" })` is visible (note the curly apostrophe), and the URL contains neither `/login` nor `/auth/login`.
- **Login redirect.** Run `const res = await page.request.get("/login", { maxRedirects: 0 })`. `res.status()` is 307 and `new URL(res.headers()["location"], res.url()).pathname` is `/auth/login`.
- **Callback without parameters.** Run `const res = await page.request.get("/callback", { maxRedirects: 0 })`. Per `app/callback/route.ts` the 307 location is `/login?reason=callback-invalid`. With `?code=a&state=b` the location is `/auth/callback?code=a&state=b`.
- **Proof.** Call `capture("strategies-before-expiry")` after the first load, `capture("expired-login-handoff")` after the expired reload, and `capture("internal-error")` after the internal reload. The artifacts must show the Strategies heading, then the `/auth/login` page, then the "This page couldn’t load" heading on `/strategies`.
- **Side effect.** None. This feature mutates nothing, so no mutation request is expected in network.jsonl.

## Gotchas

- Reload with `waitUntil: "commit"` for the redirect cases and `"domcontentloaded"` for the internal case, as the spec does; the redirect can finish before a later load state.
- `scenario` resets to defaults on every call, so always send `authSession` explicitly. Leaving it `expired` makes every later journey fail at login.
- Assert the absence of "We could not load this workspace" to distinguish a clean login handoff from a generic error page.
- The spec also asserts that the synthetic API returns typed errors (`SESSION_UNKNOWN` 401, `SESSION_EXPIRED` 401, `INTERNAL` 500) for `/api/v1/auth/session`, `/api/v1/auth/csrf`, `/api/v1/strategy-configs`, `/api/v1/recommendations/latest`. That is a direct API check, not a UI step, and is not driven here.
- The spec only checks the URL path `/auth/login`; what is rendered there depends on the instance, so do not assert page content on it.
- Proof here is UI behaviour against the synthetic API contract. It does not prove Rust API or database behaviour.
