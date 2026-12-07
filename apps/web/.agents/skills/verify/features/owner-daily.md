# Owner Daily recommendations and VTS

An Owner can enable automatic Daily recommendations for a strategy configuration, read its published report and send a one-time preview for `069500.KRX`. The same page offers a manual KIS paper balance read when the session has that capability.

## How to get there

Use the synthetic Owner session with active entitlement and `owner_beta_access_mode=owner_only`. Open `/strategies` to save a configuration. Its ID links to `/recommendations?daily_config_id=<id>`. The preference and preview cases open that URL directly. The report and balance cases start at `/recommendations`.

## Driving it with Playwright

Use `owner-beta-recommendations.spec.ts` in the hosted `off` lane. Pass the literal title from the table to the [receipt command](../SKILL.md#evidence).

| Action and observable result | Playwright test title |
| --- | --- |
| On **Configure Relative momentum**, save once with the Daily checkbox clear, then again with it checked. Check the submitted preference and the resulting switch state each time. | daily configuration creation requires an explicit unchecked opt-in |
| Turn on **Automatic daily recommendations** for the selected configuration and reload. The preference stays on while the panel still reports that execution is disabled. | daily toggle persists only the selected preference and keeps runtime-off distinct |
| When the browser status response carries a newer publication ID than the server report, click **Refresh daily status**. Check **Current status not verified**, the prior report date, and another server refresh request on retry. | daily overview waits for the matching server report and retries an unacknowledged refresh |
| With a current publication, click **Send 069500.KRX preview to VTS**. Check the acceptance message and exactly one preview request in the synthetic API log for the selected configuration, published run and instrument. | owner sends only the current 069500.KRX Daily target to the synthetic VTS recipient |
| With a stale publication, open the same configuration. Check **Update overdue** and the absence of the preview button. | daily handoff stays hidden when the latest publication is stale |
| With the balance capability enabled, open the page and submit a recommendation. Reload with a populated run history and check that the balance read count is still zero. Click **Read balance** twice. Check the first snapshot, then **Last read balance · stale** and a total of two reads. | paper balance is manual, independent of recommendations, and retains stale data |

## Evidence scope

The browser sends the preview to a synthetic recipient and reads a fixture balance. Broker orders, fills and unattended execution require separate evidence.
