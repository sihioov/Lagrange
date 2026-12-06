# Lagrange Station browser journeys

## Hosted browser cases

Pick the user action you need to prove. Pass the spec filename and full test title to the [receipt command](../SKILL.md#evidence). All five cases run in the `off` lane. Each feature file identifies the entry points the case exercises and the observable result.

| Feature | Spec under `apps/web/tests/e2e` | Playwright test title |
| --- | --- | --- |
| [Member recommendations](recommendations.md) | `recommendations.spec.ts` | member selects relative momentum, polls only its submitted run, and retains the prior report |
| [Session recovery](session-recovery.md) | `session-recovery.spec.ts` | reloads an expired session into the login handoff |
| [Backtests](backtests.md) | `backtests.spec.ts` | member creates, monitors, cancels, compares, and reads server-produced backtests |
| [Stock signal beta](stock-beta.md) | `stock-beta.spec.ts` | adds, polls to READY, refreshes the rank, and opens V2 detail |
| [Paper account](paper.md) | `paper.spec.ts` | member reads ledger-derived performance, matching parity, and the fill-model difference |

For screenshots, additional entry points and failure scenarios, use the [interactive recipes](../../../../../../.claude/skills/verify-lagrange-web/features/README.md). Report each entry point exercised. Record an unavailable precondition against the entry point that needed it.

On 2026-12-06 all five cases passed once without retries at `ab80ffab`. The runner confirmed process cleanup and port re-reservation. [Hosted Web job](https://github.com/sihioov/Lagrange/actions/runs/47624668427/job/146003320967)
