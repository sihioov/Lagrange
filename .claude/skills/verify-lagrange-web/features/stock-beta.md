# Stock signal beta

An Owner-only research terminal at `/stock-beta` shows the V2 equity universe: membership cards (add, retry, disable an instrument by six-digit KRX code), a snapshot strip, a ranked price-and-volume signal table, a condition matrix, and a selected-signal profile with an EOD price chart (1M/3M/6M/1Y ranges, tooltip, freshness notice) plus Returns, Volatility and Activity tabs. Each instrument also has a detail page at `/stock-beta/<code>.KRX`. With no rows the page shows explicit empty states instead of signal widgets.

## Sub-features

- `stock-beta-dashboard` ranked table, snapshot strip and membership cards for 31 or 100 rows.
- `stock-beta-empty` zero memberships and zero-row snapshot empty states.
- `stock-beta-membership` add with validation, poll to READY, retry a failure, disable a row.
- `stock-beta-chart` EOD price chart, ranges, latest-price strip and freshness.
- `stock-beta-chart-failure` chart fails closed without stale data.
- `stock-beta-detail` open an instrument detail and the not-found state.
- `stock-beta-owner-gate` member sees `Owner access required`; expired session goes to `/auth/login`.

## How to get to it (user POV)

- Primary navigation link `Stock signal beta` (Owner role only), route `/stock-beta`.
- In the ranked table, row link `Open detail` goes to `/stock-beta/<code>.KRX`; link `Back to stock signal beta` returns.
- Direct URLs `/stock-beta` and `/stock-beta/000001.KRX`.

## Driving it with verify-web

Preconditions:

- Instance is healthy: `verify-web doctor`.
- Owner with a ready universe: `verify-web scenario '{"authSession":"valid","role":"owner","stockBetaRows":31,"stockBetaSeed":"ready"}'`. Use `"stockBetaRows":1` for the chart flow, `0` with `"stockBetaSeed":"empty"` for the empty state.

- **Dashboard.** Run `await page.goto("/stock-beta")`. `page.getByRole("region", { name: "Membership status" }).getByTestId("stock-beta-membership-card")` has count 31; `page.getByRole("region", { name: "Ranked signals" }).getByRole("table", { name: /V2 ranked price-and-volume signal table/ }).locator("tbody tr")` has count 31; `getByTestId("stock-beta-row-000031.KRX")` is visible; `stock-beta-row-000001.KRX` has `data-top-five="true"` and `page.locator('[data-top-five="true"]')` has count 5; the snapshot strip `page.getByRole("region", { name: "Stock signal beta" }).getByTestId("stock-beta-snapshot-strip")` contains `31` in `getByTestId("stock-beta-snapshot-universe")`.
- **Capacity.** With `"stockBetaRows":100`, 100 cards and rows render and `page.getByRole("button", { name: "Add instrument" })` is disabled.
- **Empty state.** Post `{"authSession":"valid","role":"owner","stockBetaRows":0,"stockBetaSeed":"empty"}` and go to `/stock-beta`. `page.getByRole("region", { name: "Membership status" }).getByText(/No research instruments are configured\./)` is visible, heading `Signal snapshot unavailable` is visible, `page.getByLabel("KRX code")` is visible, and test ids `stock-beta-snapshot-strip`, `stock-beta-rank-table`, `stock-beta-signal-preview`, `stock-beta-signal-decomposition`, `stock-beta-condition-matrix`, `stock-beta-snapshot-tape` each have count 0.
- **Zero-row snapshot.** Add `"stockBetaSnapshot":"empty"`. Strip universe shows `0`; `page.getByRole("region", { name: "Ranked signals" }).getByText("The current V2 snapshot has no signal rows.")` is visible; `stock-beta-rank-table` has count 0.
- **Invalid code.** With the empty scenario run `await page.getByLabel("KRX code").fill("12345")` (also `1234567`, `123456X`, `ABCDEF`) then `await page.getByRole("button", { name: "Add instrument" }).click()`. An element `[role="alert"]` contains `Enter exactly six ASCII digits.`, the input keeps its value, and no `POST` to `/api/v1/research/owner-beta/equity-universe-v2/memberships` is sent.
- **Add instrument.** Run `await page.getByLabel("KRX code").fill("005930")`, click `Add instrument`. The card `membershipCards.filter({ hasText: "005930.KRX" })` reaches `data-lifecycle="READY"` (use `{ timeout: 20_000 }`), row `stock-beta-row-005930.KRX` appears, and the snapshot universe shows `1`.
- **Open detail.** Run `await row.getByRole("link", { name: "Open detail" }).click()`. URL matches `/\/stock-beta\/005930\.KRX$/` and `page.getByRole("region", { name: "005930.KRX", exact: true })` is visible. `/stock-beta/999999.KRX` shows heading `Instrument signal not found` and `stock-beta-detail-board` has count 0.
- **Disable.** On a card for `000001.KRX` click `getByRole("button", { name: "Disable" })`, then `getByRole("button", { name: "Confirm disable" })` (focused). The ranked row disappears, then the card reaches `data-lifecycle="DISABLED"` and the universe count shows `30`.
- **Chart.** With `{"authSession":"valid","role":"owner","stockBetaRows":1,"stockBetaSeed":"ready","stockBetaChartFreshness":"CURRENT"}` go to `/stock-beta`. Locate `page.getByRole("tabpanel").and(page.getByTestId("stock-beta-signal-profile")).getByTestId("stock-beta-price-chart")`. It is visible and reaches `data-renderer-status="ready"`; `stock-beta-price-chart-reset` has accessible name `Reset zoom`; the legend lists `20-session moving average` and `60-session moving average`; the `Price` tabpanel text contains `Latest EOD close`, `12120`, `+75`, `0.62%`, `106000`, `2026-08-28`. Click `page.getByRole("button", { name: "3M", exact: true })` (also `1M`, `6M`, `1Y`) and expect `aria-pressed="true"`. With the surface focused, `Home` selects `2025-08-29` and `End` selects `2026-08-28` in `stock-beta-price-chart-summary`.
- **Profile tabs.** Click `page.getByRole("tab", { name: "Returns", exact: true })` and expect `aria-selected="true"` and the `Returns` panel to contain `20-session return`; `Volatility` shows `20-session volatility`; `Activity` shows `20-session average volume`.
- **Freshness.** `stockBetaChartFreshness` `STALE` shows `EOD data is stale: as of 2026-08-28; expected 2026-08-31.`; `UNVERIFIABLE` shows `The latest EOD close cannot be verified against the expected market date.`
- **Chart failure.** `stockBetaChartState` `unavailable` shows `The EOD chart is being prepared or is unavailable.`; `integrity` shows `Chart integrity could not be verified. No price data is shown.`; `not_found` or `forbidden` shows `The EOD chart could not be loaded. No previous price data is shown.` In all four, `getByTestId("stock-beta-price-chart")` has count 0.
- **Owner gate.** With `"role":"member"`, `/stock-beta` shows `page.getByRole("alert", { name: "Owner access required" })` and `stock-beta-rank-table` has count 0. With `"authSession":"expired"` and role `owner`, the URL path becomes `/auth/login`.
- **Proof.** Call `capture("stock-beta-dashboard")` for the 31-row dashboard, `capture("stock-beta-empty")` for the empty state, `capture("stock-beta-chart", priceChart)` for the chart, and `capture("stock-beta-detail")` on the detail page. Artifacts must show the counts, headings and strings asserted above.
- **Side effect.** Add must show `POST /api/v1/research/owner-beta/equity-universe-v2/memberships` (202); retry shows a `POST` ending `/retry` (202); disable shows a `POST` ending `/disable` (202). Invalid codes must show no membership POST.

## Gotchas

- Membership state is held in synthetic API memory: add, retry and disable do persist until the next scenario post, and READY is reached by polling `GET .../memberships` (the fixture advances one lifecycle step per poll), so allow 20 seconds.
- Next may keep a hidden streamed copy of the profile; always scope the chart through the `tabpanel` plus `stock-beta-signal-profile` locator above to avoid strict-mode duplicates.
- Seed codes are generated as `000001.KRX` upward; `stockBetaSeed: "failed"` seeds a `FAILED` card with `OWNER_EQUITY_BACKFILL_RETRYABLE` that `Retry` clears. The Retry button is disabled until React hydrates.
- Chart bar counts per range are 24, 67, 130, 261 for 1M, 3M, 6M, 1Y; the spec reads them from the response payload, which the journey can do with `page.waitForResponse` on a `GET` ending `/chart` with `range=<range>`.
- The spec also asserts that no account, order, balance or live route is requested (provider-free guard); journeys should check network.jsonl for none.
- Locale: cookie `locale=ko` renders Korean labels (`KRX 코드`, `종목 추가`); the harness pins English.
- Proof here is UI behaviour against the synthetic API contract. It does not prove Rust API or database behaviour.
