import { createServer } from "node:http";
import { backtestResponse } from "./backtest-fixture.mjs";
import { candidateResponse } from "./candidate-fixture.mjs";
import { liveResponse } from "./live-fixture.mjs";
import {
  ownerBetaSimulationConfig,
  ownerBetaSimulationResponse,
  resetOwnerBetaSimulationFixture,
} from "./owner-beta-simulation-fixture.mjs";
import { paperResponse, paperStrategyConfigs } from "./paper-fixture.mjs";
import {
  additionalDailyConfigs,
  ownerBetaRecommendationResponse,
  ownerBetaVtsHandoffTestState,
  ownerPaperBalanceResponse,
  ownerPaperBalanceTestState,
  recommendationConfig,
  recommendationResponse,
  resetOwnerBetaDailyFixture,
} from "./recommendation-fixture.mjs";
import {
  resetStockBetaFixture,
  stockBetaDailyTestState,
  stockBetaResponse,
} from "./stock-beta-fixture.mjs";
import {
  resetStockBetaIntradayFixture,
  stockBetaIntradayResponse,
  stockBetaIntradayTestState,
} from "./stock-beta-intraday-fixture.mjs";

const port = Number.parseInt(process.env.SYNTHETIC_API_PORT ?? "38180", 10);
const readinessToken = process.env.CANDIDATE_E2E_READINESS_TOKEN;
const readinessLane = process.env.CANDIDATE_E2E_READINESS_LANE;
if (
  (readinessToken === undefined) !== (readinessLane === undefined) ||
  (readinessToken !== undefined && !/^[a-f0-9]{32}$/.test(readinessToken)) ||
  (readinessLane !== undefined && !["off", "market-stream"].includes(readinessLane))
) {
  throw new Error("Invalid candidate E2E readiness configuration");
}
const defaultScenario = Object.freeze({
  backtest: "running",
  candidateState: "ready",
  authSession: "valid",
  entitlement: "active",
  exclusions: "present",
  notification: "delivered",
  paperAccount: "present",
  paperEntitlement: "active",
  liveMfa: "fresh",
  // Never reconciled by default, matching `Readiness::NeverReconciled`: a
  // fresh install, a restored backup and a crashed-before-first-run process
  // all land there, and all of them must block. A test that wants Live
  // re-enabled has to say so, which is the same order of events an operator
  // faces.
  //
  // There is deliberately no `killSwitch` key: the page has no read route for
  // the state yet and renders ENGAGED unconditionally, so a scenario key would
  // imply a capability the product does not have.
  reconciliation: "never",
  parity: "match",
  recommendation: "fresh",
  tradePagination: "normal",
  user: "u1",
  role: "member",
  ownerBetaAccessMode: "disabled",
  ownerBalance: "off",
  ownerBetaRuns: "present",
  stockBeta: "available",
  stockBetaDaily: "off",
  stockBetaDailyEntitlement: "active",
});
let scenario = { ...defaultScenario };

// Five invited identities: u1..u5 map to deterministic distinct user ids.
function userIndex(scenario) {
  const match = /^u(\d)$/.exec(scenario.user ?? "u1");
  return match ? Number(match[1]) : 1;
}

function userIdFor(scenario) {
  const idx = userIndex(scenario);
  return `00000000-0000-4000-8000-${"00000000000"}${idx}`;
}

function authSessionFailure(scenario) {
  switch (scenario.authSession) {
    case "unknown":
      return {
        status: 401,
        body: {
          error: {
            code: "SESSION_UNKNOWN",
            message: "no session",
            request_id: "request-synthetic-session-unknown",
          },
        },
      };
    case "expired":
      return {
        status: 401,
        body: {
          error: {
            code: "SESSION_EXPIRED",
            message: "session expired",
            request_id: "request-synthetic-session-expired",
          },
        },
      };
    case "internal":
      return {
        status: 500,
        body: {
          error: {
            code: "INTERNAL",
            message: "session store unavailable",
            request_id: "request-synthetic-session-internal",
          },
        },
      };
    default:
      return null;
  }
}

function json(response, status, body) {
  response.writeHead(status, {
    "Cache-Control": "no-store",
    "Content-Type": "application/json; charset=utf-8",
  });
  response.end(JSON.stringify(body));
}

function delayUntilTimeoutOrDisconnect(response, delayMs) {
  return new Promise((resolve) => {
    let timer;
    const finish = (disconnected) => {
      clearTimeout(timer);
      response.off("close", onClose);
      resolve(disconnected);
    };
    const onClose = () => finish(true);
    timer = setTimeout(() => finish(false), delayMs);
    response.once("close", onClose);
  });
}

async function requestBody(request) {
  const chunks = [];
  for await (const chunk of request) {
    chunks.push(chunk);
  }
  if (chunks.length === 0) {
    return {};
  }
  return JSON.parse(Buffer.concat(chunks).toString("utf8"));
}

const server = createServer(async (request, response) => {
  const url = new URL(request.url ?? "/", `http://127.0.0.1:${port}`);
  if (
    request.method === "GET" &&
    url.pathname === "/api/v1/__test/candidate-e2e-ready" &&
    url.search === ""
  ) {
    if (readinessToken === undefined || readinessLane === undefined) {
      response.writeHead(404, { "Cache-Control": "no-store" });
      response.end();
      return;
    }
    json(response, 200, {
      schema_version: 1,
      fixture: "candidate-synthetic-api",
      run_id: readinessToken,
      lane: readinessLane,
      pid: process.pid,
    });
    return;
  }
  const body = ["POST", "PATCH", "PUT"].includes(request.method ?? "")
    ? await requestBody(request)
    : {};
  if (request.method === "POST" && url.pathname === "/__test/scenario") {
    // Reset to defaults, THEN apply. Merging into the previous scenario let
    // state outlive the test that set it: a key no later spec mentions kept
    // whatever the last one left. `role` made that dangerous rather than
    // merely untidy — `no-member-live.spec.ts` is the only spec that sets
    // `role: "owner"`, and under merge semantics it stayed owner for every
    // spec that ran afterwards. A suite asserting a Member cannot reach
    // something would then be asserting it about an Owner, and passing for the
    // wrong reason.
    //
    // Every call site is unaffected: each states the keys it varies and wants
    // documented defaults for the rest, which is now what it gets.
    scenario = { ...defaultScenario, ...body };
    resetOwnerBetaDailyFixture(scenario);
    resetOwnerBetaSimulationFixture();
    resetStockBetaFixture(scenario);
    resetStockBetaIntradayFixture();
    json(response, 200, { scenario });
    return;
  }
  if (request.method === "GET" && url.pathname === "/__test/stock-beta/intraday-state") {
    json(response, 200, stockBetaIntradayTestState());
    return;
  }
  if (request.method === "GET" && url.pathname === "/__test/stock-beta/daily-state") {
    json(response, 200, stockBetaDailyTestState());
    return;
  }
  if (request.method === "GET" && url.pathname === "/__test/owner-beta/vts-handoff-state") {
    json(response, 200, { calls: ownerBetaVtsHandoffTestState() });
    return;
  }
  if (request.method === "GET" && url.pathname === "/__test/owner-paper-balance-state") {
    json(response, 200, { calls: ownerPaperBalanceTestState() });
    return;
  }
  const sessionFailure = authSessionFailure(scenario);
  if (sessionFailure !== null && url.pathname.startsWith("/api/v1/")) {
    // Keep every protected fixture endpoint behind the same typed session
    // boundary. This makes page loads, polling, CSRF preflights, and
    // mutations exercise the browser's auth recovery instead of accidentally
    // succeeding through a fixture-specific branch.
    json(response, sessionFailure.status, sessionFailure.body);
    return;
  }
  if (request.method === "GET" && url.pathname === "/api/v1/strategy-configs") {
    // This is one shared production endpoint, not a recommendation-only or
    // Paper-only route. Keep the synthetic response equally coherent: every
    // saved config must have a unique identity and all product surfaces must
    // observe the same list regardless of fixture dispatch order.
    json(response, 200, {
      has_more: false,
      items: [
        ...(scenario.ownerBetaSimulation === "empty" ? [] : [recommendationConfig()]),
        ...([
          "enabled",
          "pages",
          "no_runs",
          "invalid_pair",
          "partial_pair",
          "wrong_label",
          "wrong_window",
          "wrong_pair_id",
          "not_ready",
          "unavailable",
          "foreign",
          "integrity_failed",
          "pending",
        ].includes(scenario.ownerBetaSimulation)
          ? [ownerBetaSimulationConfig()]
          : []),
        ...additionalDailyConfigs(scenario),
        ...paperStrategyConfigs(scenario),
      ],
      next_cursor: null,
    });
    return;
  }
  const product = recommendationResponse({
    body,
    headers: request.headers,
    method: request.method ?? "GET",
    pathname: url.pathname,
    scenario,
  });
  if (product !== null) {
    json(response, product.status, product.body);
    return;
  }
  const balance = ownerPaperBalanceResponse({
    body,
    headers: request.headers,
    method: request.method ?? "GET",
    pathname: url.pathname,
    scenario,
  });
  if (balance !== null) {
    if (balance.delayMs !== undefined) {
      const disconnected = await delayUntilTimeoutOrDisconnect(response, balance.delayMs);
      if (disconnected) return;
    }
    json(response, balance.status, balance.body);
    return;
  }
  const ownerBetaRecommendation = ownerBetaRecommendationResponse({
    body,
    query: url.search,
    headers: request.headers,
    method: request.method ?? "GET",
    pathname: url.pathname,
    scenario,
  });
  if (ownerBetaRecommendation !== null) {
    json(response, ownerBetaRecommendation.status, ownerBetaRecommendation.body);
    return;
  }
  const ownerBetaSimulation = ownerBetaSimulationResponse({
    body,
    headers: request.headers,
    method: request.method ?? "GET",
    pathname: url.pathname,
    query: url.search,
    scenario,
  });
  if (ownerBetaSimulation !== null) {
    json(response, ownerBetaSimulation.status, ownerBetaSimulation.body);
    return;
  }
  const stockBeta = stockBetaResponse({
    body,
    headers: request.headers,
    method: request.method ?? "GET",
    pathname: url.pathname,
    query: url.search,
    scenario,
  });
  if (stockBeta !== null) {
    const { delayMs = 0, ...stockBetaResponseData } = stockBeta;
    if (delayMs > 0) await new Promise((resolve) => setTimeout(resolve, delayMs));
    json(response, stockBetaResponseData.status, stockBetaResponseData.body);
    return;
  }
  const stockBetaIntraday = stockBetaIntradayResponse({
    body,
    headers: request.headers,
    method: request.method ?? "GET",
    pathname: url.pathname,
    query: url.search,
    scenario,
  });
  if (stockBetaIntraday !== null) {
    const { delayMs = 0, ...stockBetaIntradayResponseData } = stockBetaIntraday;
    if (delayMs > 0) await new Promise((resolve) => setTimeout(resolve, delayMs));
    json(response, stockBetaIntradayResponseData.status, stockBetaIntradayResponseData.body);
    return;
  }
  const backtest = backtestResponse({
    body,
    headers: request.headers,
    method: request.method ?? "GET",
    pathname: url.pathname,
    scenario,
  });
  if (backtest !== null) {
    json(response, backtest.status, backtest.body);
    return;
  }
  const candidate = candidateResponse({
    body,
    headers: request.headers,
    method: request.method ?? "GET",
    pathname: url.pathname,
    scenario,
  });
  if (candidate !== null) {
    json(response, candidate.status, candidate.body);
    return;
  }
  const live = liveResponse({
    body,
    headers: request.headers,
    method: request.method ?? "GET",
    pathname: url.pathname,
    scenario,
  });
  if (live !== null) {
    json(response, live.status, live.body);
    return;
  }
  const paper = paperResponse({
    body,
    headers: request.headers,
    method: request.method ?? "GET",
    pathname: url.pathname,
    scenario,
  });
  if (paper !== null) {
    json(response, paper.status, paper.body);
    return;
  }
  if (request.method === "GET" && url.pathname === "/api/v1/auth/session") {
    json(response, 200, {
      expires_at_secs: 2_000_000_000,
      owner_beta_access_mode:
        scenario.ownerBetaAccessMode === "owner_only" ? "owner_only" : "disabled",
      owner_beta_paper_mode: "disabled",
      owner_vts_paper_balance_enabled:
        scenario.ownerBalance !== "off" &&
        scenario.role === "owner" &&
        scenario.ownerBetaAccessMode === "owner_only",
      role: scenario.role === "owner" ? "owner" : "member",
      user_id: userIdFor(scenario),
    });
    return;
  }
  json(response, 501, {
    error: {
      code: "NOT_IMPLEMENTED",
      message: `Synthetic endpoint ${request.method} ${url.pathname} is not implemented`,
      request_id: "request-synthetic-red",
    },
  });
});

server.listen(port, "127.0.0.1", () => {
  process.stdout.write(`SYNTHETIC_API_READY http://127.0.0.1:${port}\n`);
});

function shutdown() {
  server.close(() => process.exit(0));
}

process.on("SIGINT", shutdown);
process.on("SIGTERM", shutdown);
