# Stock signal beta

An Owner adds an instrument to the ranked universe and opens its detail page.

## Sub-features

Membership submission, readiness polling, ranked snapshot refresh and instrument detail.

## How to get to it (user POV)

Choose **Stock signal beta** in Owner navigation or open `/stock-beta`. The case starts at that route and follows **Open detail** on the new row.

## Driving it with Playwright

Use the [mapped case](README.md#hosted-browser-cases) with a valid Owner session and an empty stock universe. Enter `005930` in **KRX code** and click **Add instrument**. Require the membership to reach `READY`, the ranked row to appear and the snapshot universe count to reach one. Follow its detail link. Require `/stock-beta/005930.KRX` and the matching instrument region. The spec also checks the observed browser requests for provider traffic.

## Gotchas

Use the empty universe fixture for the add journey. A full or prepopulated universe exercises different behavior. See the [stock beta recipe](../../../../../../.claude/skills/verify-lagrange-web/features/stock-beta.md) for retry, disable, direct detail and chart paths.
