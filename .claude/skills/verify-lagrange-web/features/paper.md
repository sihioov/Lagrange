# Paper account

The Paper page shows a simulated paper-trading account: holdings and orders, ledger-derived daily performance with a simulation disclaimer, a backtest parity panel (Match, Divergent, Not comparable), strategy and target lineage, session notifications with delivery outcomes, a Bind strategy form, and a shared-accounts switcher between invited members. For the Owner it also hosts the Owner-beta Paper control: consent, preview, apply, and session review. A blocked paper entitlement renders no account data.

## Sub-features

- `paper-account-view` holdings, performance, parity, lineage and notifications for a member.
- `paper-parity-alerts` divergent and not-comparable parity raised as alerts.
- `paper-notification-outage` failed notification channel shown on the page.
- `paper-bind-strategy` rebinding branches the account.
- `paper-entitlement-blocked` blocked paper entitlement and the independent recommendation entitlement.
- `paper-shared-accounts` read-only view of another member's account.
- `paper-owner-beta` Owner-beta disabled state, consent, preview, apply and unknown commit.

## How to get to it (user POV)

- Primary navigation link `Paper account` (route `/paper`).
- Direct URL `/paper`.
- In the `Shared paper accounts` navigation, link `Paper account 1 · Shared` opens another member's account.

## Driving it with verify-web

Preconditions:

- Instance is healthy: `verify-web doctor`.
- Member baseline: `verify-web scenario '{"notification":"delivered","paperAccount":"present","paperEntitlement":"active","parity":"match","user":"u1"}'`. Owner-beta flows add `"ownerBetaAccessMode":"disabled","role":"owner"` and a `paperBeta` value.

- **Account view.** Run `await page.goto("/paper")`. Heading `page.getByRole("heading", { level: 1, name: "Paper account" })` is visible. Region `Account and holdings` contains `Paper account 1`, `KRX_ETF_DEFAULT`, `paper-2026-02-02-069500`, and has rowheader `069500.KRX`. Region `Daily performance` contains `Simulated results from a paper account`, `not a guarantee of future returns`, `10042180.0000`, `8047860.0000`, `0.004218`.
- **Parity match.** Region `Backtest parity`: `getByRole("status")` contains `Match`, text `Fill model difference` and `modeled at the next session's raw open` are present, and `getByRole("alert")` has count 0. Region `Strategy and target lineage` contains `dual_momentum`, `2.3.1`, `buy_and_hold`, `Branched`, `2026-01-30`, `2026-02-02`, `EXECUTED`. Region `Session notifications` contains `Paper session 2026-02-02 completed` and `web: SUCCESS`.
- **Divergent.** Post `{"parity":"divergent"}` plus the baseline keys and reload. `parity.getByRole("alert", { name: "Paper parity Divergent" })` contains `different target weights for 2 instrument(s)`; the parity region shows rowheader `069500.KRX`, `0.900000`, `0.600000`; Session notifications contains `diverged from its backtest`.
- **Not comparable.** Post `"parity":"incomparable"`. Alert named `Paper parity Not comparable` contains `different inputs (dataset_version)`; rowheader `dataset_version` is visible and the region contains `krx-eod.2026-01-29`.
- **Notification outage.** Post `"notification":"outage"`. Session notifications contains `email: FAILED` and `web: SUCCESS`; its alert contains `email delivery not configured in this release`.
- **Bind strategy.** Run `const form = page.getByRole("form", { name: "Bind strategy" })`; it contains `Currently bound to dual_momentum@2.3.1` and `execution history never mixes strategy versions`. Run `await form.getByLabel("Strategy configuration").selectOption({ label: "buy_and_hold@1.0.0" })` and `await form.getByRole("button", { name: "Bind strategy" }).click()`. `form.getByRole("status")` contains `Bound buy_and_hold@1.0.0` and `earlier sessions keep theirs`.
- **Blocked paper.** Post `"paperEntitlement":"blocked"`. Heading `Paper data is blocked` is visible; regions `Daily performance` and `Backtest parity` have count 0. With `"entitlement":"blocked","role":"owner"` and `paperEntitlement` active, the page still renders; region `Preview a rebalance` contains `No completed recommendation run is available to preview yet.` and has no form.
- **Shared accounts.** Post `"user":"u2"`, go to `/paper`: `Account and holdings` contains `Paper account 2`. Click `page.getByRole("navigation", { name: "Shared paper accounts" }).getByRole("link", { name: "Paper account 1 · Shared" })`; the region then contains `Paper account 1` and `Shared account · 00000000`, and form `Bind strategy` has count 0.
- **Owner-beta disabled.** Post `"paperBeta":"disabled"` with owner. Region `const beta = page.getByRole("region", { name: "Owner-beta Paper control and session review" })` contains `Owner-beta Paper is disabled` and `Protected runtime and Paper ledger requests were not made.`; button `Record consent` has count 0.
- **Owner-beta consent.** Post `"paperBeta":"off"` with owner. Run `await beta.getByLabel("I understand that consent is not activation and that Paper uses delayed EOD simulation.").check()` then click `Record consent`. `beta` contains `Consent was recorded`, `Control state: Off`, `No manual/automatic mode switch is exposed.`; button `Withdraw consent` is visible; `Create Paper preview` has count 0.
- **Owner-beta preview and apply.** Post `"paperBeta":"enabled"` with owner. Click `Create Paper preview`. URL hash matches `#paper:` (no 64-hex string). Region `Preview details` contains `Signal date T`, `2026-01-31`, `Economic session E`, `2026-02-02`, `not a fill at 09:00`, `T close → indicative price`. Click `Apply this preview`; it then contains `Preview is applied to the pending target`; region `Session detail` contains `NO_MATCHED_BACKTEST_EXECUTION_CONTRACT` and `Waiting for price data`; `beta` contains `Backtest performance is not Paper performance.`
- **Unknown commit.** Add `"paperBetaUnknownCommit":"true"`. After Apply, `beta.getByRole("alert")` contains `apply result is uncertain`, `Apply this preview` and `Create Paper preview` are disabled, and stay so after `Refresh state` and after `page.reload()`.
- **Proof.** Call `capture("paper-account")` for the baseline, `capture("paper-parity-divergent", page.getByRole("region", { name: "Backtest parity" }))`, `capture("paper-blocked")`, and `capture("paper-owner-beta", beta)` after preview and apply. Artifacts must show the strings asserted above.
- **Side effect.** Bind shows `POST /api/v1/paper/accounts/<account-id>/bind-strategy` (200). Owner-beta flows show `POST /api/v1/paper/owner-beta/consent`, `POST /api/v1/paper/owner-beta/previews`, and `POST /api/v1/paper/owner-beta/previews/<preview-id>/apply` (200, or 409 `PAPER_COMMIT_UNKNOWN` in the unknown-commit case). The disabled state must show no `/api/v1/paper/accounts` request.

## Gotchas

- Owner-beta flows need `role: "owner"` and a `paperBeta` value; `paperBeta` unset behaves as unbound, and consent only works with `paperBeta: "off"`, preview and apply only with `"enabled"`.
- The fixture keeps consent and apply state only for the current scenario; each scenario post resets it. The spec only asserts the bind status text, not a changed lineage after bind.
- `paperEntitlement` and `entitlement` are independent keys: blocking `entitlement` degrades only `Preview a rebalance`; blocking `paperEntitlement` blocks the whole page.
- Bind strategy is hidden on a shared account, and the `Create Paper preview` button is disabled after an uncertain commit, so a retry must not be attempted.
- Match is a `status`, divergence and incomparability are `alert` regions named `Paper parity Divergent` / `Paper parity Not comparable`.
- Proof here is UI behaviour against the synthetic API contract. It does not prove Rust API or database behaviour.
