# Member recommendations

A member saves a strategy, requests a proposal and can still read an earlier report.

## Sub-features

Relative momentum configuration, proposal generation, run polling and history.

## How to get to it (user POV)

Start at `/strategies`. Follow **Recommendations** in the navigation. An earlier run opens from its link under **Recommendation history**.

## Driving it with Playwright

Use the [mapped case](README.md#hosted-browser-cases) with the active member entitlement, fresh recommendation and populated exclusions. In **Configure Relative momentum**, set the lookback to 12 months and the holdings to 3. Save and expect **Configuration saved**. Generate a proposal for `2026-01-31`. The previous holding stays visible during the request. Only the submitted run is polled, first `PENDING`, then `SUCCEEDED`. Its table shows `132030.KRX`. Opening the earlier run restores `069500.KRX` and changes the URL's `run_id`.

## Gotchas

The fixture echoes the configuration save. Reload persistence for the submitted run is a separate check in the [interactive journey](../../../../../../.claude/skills/verify-lagrange-web/features/recommendations.md). The [Owner Daily and VTS cases](owner-daily.md) use an Owner session at the same URL.
