# Paper account

A member reads simulated holdings, daily performance and the difference between the Paper and backtest fill models.

## Sub-features

Holdings, ledger-derived performance, backtest parity, strategy lineage and notifications.

## How to get to it (user POV)

Choose **Paper account** in navigation or open `/paper`. The case opens the route directly for the synthetic member.

## Driving it with Playwright

Use the [mapped case](README.md#hosted-browser-cases). In **Account and holdings**, require **Paper account 1** and row header `069500.KRX`. Check `10042180.0000` in **Daily performance** with its simulation notice. **Backtest parity** must show **Match** and **Fill model difference**. Require the executed strategy lineage and the February 2 completion notice with successful web delivery.

## Gotchas

This case reads preseeded ledger and delivery data. Switching to a shared account, binding a strategy and applying an Owner preview each have separate [Paper recipes](../../../../../../.claude/skills/verify-lagrange-web/features/paper.md).
