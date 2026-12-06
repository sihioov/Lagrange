# Session recovery

A member whose session expires while a protected page is open reaches the login handoff on reload.

## Sub-features

Authenticated page load, expired-session reload and login redirect.

## How to get to it (user POV)

Open `/strategies` while signed in. Reload the same tab after the session expires.

## Driving it with Playwright

Use the [mapped case](README.md#hosted-browser-cases). Start with the valid synthetic session and require the **Strategies** heading. Set the fixture session to `expired`, then reload. The browser must land at `/auth/login`. A separate read of `/login` with redirects disabled must return HTTP 307 with the same destination.

## Gotchas

The observed journey ends at the login handoff. An `internal` session error keeps the user on the protected route and has its own [recovery recipe](../../../../../../.claude/skills/verify-lagrange-web/features/session-recovery.md).
