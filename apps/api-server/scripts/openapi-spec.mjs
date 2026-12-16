// Lagrange Station API: OpenAPI 3.1 spec generator.
//
// The route table below mirrors `crates/api-server/src/contract.rs`
// (CONTRACT_ROUTES) 1:1 — the Rust integration test
// `openapi_contract_routes_match_router_inventory` asserts spec == inventory,
// so any drift fails `cargo test -p api-server`.
//
// `npm run openapi:check` (scripts/openapi-check.mjs) regenerates this spec,
// fails on drift against the committed `openapi.json`, lints the required
// per-operation metadata, and emits TypeScript types.

import { STREAM_PREFIX, STREAM_ROUTES, STREAM_ERRORS, STREAM_SCHEMAS } from "./openapi-market-stream.mjs";
import {
  SERVICE_STATUS_ROUTE,
  SERVICE_STATUS_SCHEMAS,
  SERVICE_STATUS_SUCCESS,
} from "./openapi-service-status.mjs";
import {
  SIMULATION_ROUTES,
  SIMULATION_SCHEMAS,
} from "./openapi-owner-beta-simulations.mjs";

const PHASE3 = "phase3";
const INTRADAY_BIGINT_MAXIMUM = JSON.rawJSON("9223372036854775807");
const OWNER_INTRADAY_QUOTE_CACHE_PATH =
  "/api/v1/research/owner-beta/equity-universe-v2/instruments/{instrument_id}/quote";

/** Mirror of api-server CONTRACT_ROUTES. [method, path, flags] */
const ROUTES = [
  ...STREAM_ROUTES,
  SERVICE_STATUS_ROUTE,
  // auth / session
  ["GET", "/api/v1/auth/session", {}],
  ["POST", "/api/v1/auth/logout", { mutating: true, natural: true, audit: true }],
  ["GET", "/api/v1/auth/csrf", { mutating: true, natural: true }],
  ["GET", "/api/v1/auth/step-up-check", { audit: true }],
  // strategies
  ["GET", "/api/v1/strategies", {}],
  ["GET", "/api/v1/strategies/{strategy_id}", {}],
  ["POST", "/api/v1/strategies/{strategy_id}/configs", { mutating: true, idem: true, audit: true }],
  ["GET", "/api/v1/strategy-configs", {}],
  ["GET", "/api/v1/strategy-configs/{config_id}", {}],
  ["PATCH", "/api/v1/strategy-configs/{config_id}", { mutating: true, idem: true, audit: true }],
  ["GET", "/api/v1/recommendations/owner-beta/price-only/daily-state", { owner: true, entitlement: "recommendation", ownerBetaDaily: true }],
  ["POST", "/api/v1/recommendations/owner-beta/price-only/vts-handoff", {
    mutating: true,
    idem: true,
    owner: true,
    entitlement: "recommendation",
    audit: true,
    ownerBetaVtsHandoff: true,
  }],
  ["POST", "/api/v1/recommendations/owner-beta/paper-balance/read", {
    mutating: true,
    natural: true,
    owner: true,
    noBody: true,
    ownerVtsPaperBalance: true,
  }],
  // recommendations
  ["POST", "/api/v1/recommendations/runs", { mutating: true, idem: true, entitlement: "recommendation", audit: true }],
  ["GET", "/api/v1/recommendations/owner-beta/price-only/supported-as-of", {
    owner: true,
    entitlement: "recommendation",
    ownerBetaSupportedAsOf: true,
  }],
  ["POST", "/api/v1/recommendations/owner-beta/price-only/runs", {
    mutating: true,
    idem: true,
    owner: true,
    entitlement: "recommendation",
    audit: true,
    ownerBetaPrice: true,
  }],
  ["GET", "/api/v1/recommendations/owner-beta/price-only/runs", {
    owner: true,
    entitlement: "recommendation",
    ownerBetaPriceRead: true,
  }],
  ["GET", "/api/v1/recommendations/owner-beta/price-only/runs/{run_id}", {
    owner: true,
    entitlement: "recommendation",
    ownerBetaPriceRead: true,
  }],
  ["GET", "/api/v1/recommendations/runs/{run_id}", { entitlement: "recommendation" }],
  ["GET", "/api/v1/recommendations/runs", { entitlement: "recommendation" }],
  ["GET", "/api/v1/recommendations/latest", { entitlement: "recommendation" }],
  // sealed owner-beta fixed-equity research
  ["GET", "/api/v1/research/owner-beta/equity-price-signals/latest", {
    owner: true,
    ownerBetaEquitySignals: true,
  }],
  ["POST", "/api/v1/research/owner-beta/equity-price-signals/screen", {
    owner: true,
    body: true,
    ownerBetaEquitySignals: true,
  }],
  ["GET", "/api/v1/research/owner-beta/equity-price-signals/instruments/{instrument_id}", {
    owner: true,
    ownerBetaEquitySignals: true,
  }],
  // owner-managed individual-equity universe V2 (separate from sealed V1)
  ["GET", "/api/v1/research/owner-beta/equity-universe-v2/memberships", {
    owner: true,
    ownerEquityV2: true,
    preference: 'include="overlap-details"',
  }],
  ["POST", "/api/v1/research/owner-beta/equity-universe-v2/memberships", {
    owner: true,
    ownerEquityV2: true,
    mutating: true,
    idem: true,
    audit: true,
  }],
  ["GET", "/api/v1/research/owner-beta/equity-universe-v2/memberships/{membership_id}", {
    owner: true,
    ownerEquityV2: true,
    preference: 'include="overlap-details"',
  }],
  ["POST", "/api/v1/research/owner-beta/equity-universe-v2/memberships/{membership_id}/retry", {
    owner: true,
    ownerEquityV2: true,
    mutating: true,
    idem: true,
    audit: true,
  }],
  ["POST", "/api/v1/research/owner-beta/equity-universe-v2/memberships/{membership_id}/disable", {
    owner: true,
    ownerEquityV2: true,
    mutating: true,
    idem: true,
    audit: true,
  }],
  ["POST", "/api/v1/research/owner-beta/equity-universe-v2/quote-demands", {
    owner: true,
    ownerIntradayQuotes: true,
    mutating: true,
    idem: true,
  }],
  ["DELETE", "/api/v1/research/owner-beta/equity-universe-v2/quote-demands/{demand_id}", {
    owner: true,
    ownerIntradayQuotes: true,
    mutating: true,
    idem: true,
  }],
  ["GET", OWNER_INTRADAY_QUOTE_CACHE_PATH, {
    owner: true,
    ownerIntradayQuotes: true,
  }],
  ["GET", "/api/v1/research/owner-beta/equity-universe-v2/signals/latest", {
    owner: true,
    ownerEquityV2: true,
  }],
  ["POST", "/api/v1/research/owner-beta/equity-universe-v2/signals/screen", {
    owner: true,
    ownerEquityV2: true,
    body: true,
  }],
  ["GET", "/api/v1/research/owner-beta/equity-universe-v2/signals/instruments/{instrument_id}", {
    owner: true,
    ownerEquityV2: true,
  }],
  ["GET", "/api/v1/research/owner-beta/equity-universe-v2/signals/instruments/{instrument_id}/chart", {
    owner: true,
    ownerEquityV2: true,
    ownerEquityV2Chart: true,
  }],
  ["GET", "/api/v1/research/owner-beta/equity-universe-v2/daily/state", {
    owner: true,
    ownerEquityDaily: true,
    entitlement: "recommendation",
  }],
  ["PUT", "/api/v1/research/owner-beta/equity-universe-v2/daily/settings", {
    owner: true,
    ownerEquityDaily: true,
    entitlement: "recommendation",
    mutating: true,
    idem: true,
    audit: true,
    body: true,
  }],
  ["GET", "/api/v1/research/owner-beta/equity-universe-v2/daily/publications", {
    owner: true,
    ownerEquityDaily: true,
    entitlement: "recommendation",
  }],
  ["GET", "/api/v1/research/owner-beta/equity-universe-v2/daily/publications/{publication_id}", {
    owner: true,
    ownerEquityDaily: true,
    entitlement: "recommendation",
  }],
  // common individual-stock research (separate from ETF recommendations)
  ["GET", "/api/v1/candidates/feed/latest", { entitlement: "candidate" }],
  ["GET", "/api/v1/candidates/feed/{date}", { entitlement: "candidate" }],
  ["GET", "/api/v1/stocks/{instrument_id}/analysis", { entitlement: "candidate" }],
  ["POST", "/api/v1/screener/query", { body: true, entitlement: "candidate" }],
  ["GET", "/api/v1/screener/screens", {}],
  ["POST", "/api/v1/screener/screens", { mutating: true, idem: true, audit: true }],
  ["GET", "/api/v1/screener/screens/{id}", {}],
  ["PUT", "/api/v1/screener/screens/{id}", { mutating: true, idem: true, audit: true }],
  ["DELETE", "/api/v1/screener/screens/{id}", { mutating: true, noBody: true, idem: true, audit: true }],
  // backtests
  ["POST", "/api/v1/backtests", { mutating: true, idem: true, entitlement: "backtest", audit: true }],
  ...SIMULATION_ROUTES,
  ["GET", "/api/v1/backtests", { entitlement: "backtest", shared: true }],
  ["GET", "/api/v1/backtests/{run_id}", { entitlement: "backtest", shared: true }],
  ["POST", "/api/v1/backtests/{run_id}/cancel", { mutating: true, idem: true, entitlement: "backtest", audit: true }],
  ["GET", "/api/v1/backtests/{run_id}/metrics", { entitlement: "backtest", shared: true }],
  ["GET", "/api/v1/backtests/{run_id}/equity", { entitlement: "backtest", shared: true }],
  ["GET", "/api/v1/backtests/{run_id}/trades", { entitlement: "backtest", shared: true }],
  ["POST", "/api/v1/backtests/{run_id}/robustness", { mutating: true, idem: true, entitlement: "backtest", audit: true }],
  ["POST", "/api/v1/backtests/compare", { entitlement: "backtest", shared: true }],
  // paper
  ["GET", "/api/v1/paper/owner-beta/state", { owner: true, ownerBetaPaper: true }],
  ["POST", "/api/v1/paper/owner-beta/consent", {
    owner: true,
    ownerBetaPaper: true,
    mutating: true,
    idem: true,
    audit: true,
  }],
  ["POST", "/api/v1/paper/owner-beta/previews", {
    owner: true,
    ownerBetaPaper: true,
    mutating: true,
    idem: true,
    entitlement: "recommendation",
    audit: true,
  }],
  ["GET", "/api/v1/paper/owner-beta/previews/{preview_id}", {
    owner: true,
    ownerBetaPaper: true,
    entitlement: "paper_view",
  }],
  ["POST", "/api/v1/paper/owner-beta/previews/{preview_id}/apply", {
    owner: true,
    ownerBetaPaper: true,
    mutating: true,
    idem: true,
    entitlement: "recommendation",
    audit: true,
  }],
  ["GET", "/api/v1/paper/owner-beta/sessions/{pending_target_id}", {
    owner: true,
    ownerBetaPaper: true,
    entitlement: "paper_view",
  }],
  ["GET", "/api/v1/paper/accounts", { entitlement: "paper_view", shared: true }],
  ["POST", "/api/v1/paper/accounts", { mutating: true, idem: true, entitlement: "paper_view", audit: true }],
  ["GET", "/api/v1/paper/accounts/{account_id}", { entitlement: "paper_view", shared: true }],
  ["POST", "/api/v1/paper/accounts/{account_id}/bind-strategy", { mutating: true, idem: true, entitlement: "paper_view", audit: true }],
  ["POST", "/api/v1/paper/accounts/{account_id}/recommendation-previews", { mutating: true, idem: true, owner: true, entitlement: "recommendation", audit: true }],
  ["GET", "/api/v1/paper/accounts/{account_id}/recommendation-previews/{preview_id}", { owner: true, entitlement: "paper_view" }],
  ["POST", "/api/v1/paper/accounts/{account_id}/recommendation-previews/{preview_id}/apply", { mutating: true, idem: true, owner: true, entitlement: "recommendation", audit: true }],
  ["GET", "/api/v1/paper/accounts/{account_id}/orders", { entitlement: "paper_view", shared: true }],
  ["GET", "/api/v1/paper/accounts/{account_id}/positions", { entitlement: "paper_view", shared: true }],
  ["GET", "/api/v1/paper/accounts/{account_id}/equity", { entitlement: "paper_view", shared: true }],
  ["GET", "/api/v1/paper/accounts/{account_id}/performance", { entitlement: "paper_view", shared: true }],
  ["GET", "/api/v1/paper/accounts/{account_id}/lineage", { entitlement: "paper_view", shared: true }],
  ["GET", "/api/v1/paper/accounts/{account_id}/parity", { entitlement: "paper_view", shared: true }],
  // admin (Owner-only, audited)
  ["GET", "/api/v1/admin/datasets", { owner: true, audit: true }],
  ["POST", "/api/v1/admin/datasets/{dataset_id}/approve", { mutating: true, idem: true, owner: true, audit: true }],
  ["POST", "/api/v1/admin/datasets/{dataset_id}/block", { mutating: true, idem: true, owner: true, audit: true }],
  ["GET", "/api/v1/admin/jobs", { owner: true, audit: true }],
  ["POST", "/api/v1/admin/jobs/{job_id}/retry", { mutating: true, idem: true, owner: true, audit: true }],
  ["GET", "/api/v1/admin/workers", { owner: true, audit: true }],
  ["GET", "/api/v1/admin/users", { owner: true, audit: true }],
  ["GET", "/api/v1/admin/audit-logs", { owner: true, audit: true }],
  ["GET", "/api/v1/admin/notifications/deliveries", { owner: true, audit: true }],
  // notifications
  ["GET", "/api/v1/notifications", {}],
  ["GET", "/api/v1/notifications/subscriptions", {}],
  ["PUT", "/api/v1/notifications/subscriptions", { mutating: true, idem: true, audit: true }],
  ["POST", "/api/v1/notifications/test", { mutating: true, idem: true, audit: true }],
  // Live (Phase 3, Owner-only)
  ["GET", "/api/v1/admin/live/connections", { owner: true, audit: true, phase: PHASE3 }],
  ["POST", "/api/v1/admin/live/connections", { mutating: true, idem: true, owner: true, audit: true, phase: PHASE3 }],
  // The Idempotency-Key is not bookkeeping on this route: it is the identity a
  // retransmission repeats, and the only thing stopping a timed-out retry from
  // placing a second real order (FR-LIVE-003).
  ["POST", "/api/v1/admin/live/orders", { mutating: true, idem: true, owner: true, audit: true, phase: PHASE3 }],
  ["POST", "/api/v1/admin/live/connections/{connection_id}/start", { mutating: true, idem: true, owner: true, audit: true, phase: PHASE3 }],
  ["POST", "/api/v1/admin/live/nodes/{node_id}/stop", { mutating: true, idem: true, owner: true, audit: true, phase: PHASE3 }],
  ["POST", "/api/v1/admin/live/kill-switch/enable", { mutating: true, idem: true, owner: true, audit: true, phase: PHASE3 }],
  ["POST", "/api/v1/admin/live/kill-switch/disable", { mutating: true, idem: true, owner: true, audit: true, phase: PHASE3 }],
  ["GET", "/api/v1/admin/live/reconciliation", { owner: true, audit: true, phase: PHASE3 }],
  // licensing / artifacts / metrics
  ["GET", "/api/v1/licensing-status", {}],
  ["GET", "/api/v1/metrics", {}],
  ["GET", "/api/v1/artifacts/{artifact_id}", { entitlement: "download" }],
  ["GET", "/api/v1/artifacts/{artifact_id}/download", { entitlement: "download" }],
];

/** Stable error codes (mirror of contract::ERROR_CODES). */
const ERROR_CODES = [
  ...STREAM_ERRORS,
  ["SERVICE_STATUS_RATE_LIMITED", 429], ["SERVICE_STATUS_UNAVAILABLE", 503],
  ["SESSION_UNKNOWN", 401], ["SESSION_EXPIRED", 401],
  ["FORBIDDEN", 403], ["DATA_ENTITLEMENT_REQUIRED", 403],
  ["OWNER_ONLY_DEVELOPMENT_PATH", 403], ["CSRF_DENIED", 403],
  ["STEP_UP_NOT_OWNER", 403], ["STEP_UP_MFA_REQUIRED", 403],
  ["STEP_UP_AUTH_TIME_ABSENT", 403], ["STEP_UP_AUTH_TIME_STALE", 403],
  ["RESOURCE_NOT_FOUND", 404],
  ["INVALID_PARAMETER", 400], ["INVALID_DATE", 400], ["INVALID_DECIMAL", 400],
  ["INVALID_CURSOR", 400], ["IDEMPOTENCY_KEY_REQUIRED", 400],
  ["IDEMPOTENCY_KEY_MISMATCH", 409], ["DUPLICATE_RESOURCE", 409],
  ["PAYLOAD_TOO_LARGE", 413],
  ["DATASET_BLOCKED", 422], ["DATA_STALE", 422],
  ["INVALID_STRATEGY_PARAMETER", 422], ["UNSUPPORTED_MARKET_CURRENCY", 422],
  ["BACKTEST_CAPACITY_EXCEEDED", 429], ["ROBUSTNESS_CAPACITY_EXCEEDED", 429],
  ["SIMULATION_RESULT_NOT_READY", 409],
  ["RECOMMENDATION_CAPACITY_EXCEEDED", 429],
  ["OWNER_BETA_PRICE_INPUT_UNAVAILABLE", 503],
  ["OWNER_BETA_VTS_HANDOFF_UNAVAILABLE", 503],
  ["OWNER_PAPER_BALANCE_DISABLED", 403],
  ["OWNER_PAPER_BALANCE_UNAVAILABLE", 503],
  ["OWNER_BETA_VTS_HANDOFF_REJECTED", 502],
  ["OWNER_BETA_VTS_TARGET_EXCLUDED", 409],
  ["OWNER_BETA_DAILY_NOT_CURRENT", 409],
  ["OWNER_BETA_STRATEGY_UNSUPPORTED", 422],
  ["OWNER_BETA_EQUITY_SIGNALS_UNAVAILABLE", 503],
  ["OWNER_BETA_EQUITY_SIGNALS_INTEGRITY_FAILED", 503],
  ["OWNER_EQUITY_POLICY_UNAVAILABLE", 503],
  ["OWNER_EQUITY_CAPACITY_EXCEEDED", 429],
  ["OWNER_EQUITY_MEMBERSHIP_NOT_FOUND", 404],
  ["OWNER_EQUITY_INVALID_STATE", 409],
  ["OWNER_EQUITY_ENTITLEMENT_UNAVAILABLE", 503],
  ["OWNER_EQUITY_INTEGRITY_FAILED", 503],
  ["OWNER_EQUITY_CHART_UNAVAILABLE", 503],
  ["OWNER_EQUITY_SNAPSHOT_UNAVAILABLE", 503],
  ["IDEMPOTENCY_MISMATCH", 409],
  ["QUOTE_DEMAND_SEQUENCE_CONFLICT", 409],
  ["QUOTE_DEMAND_CAPACITY", 429],
  ["QUOTE_CACHE_UNAVAILABLE", 503],
  ["REBALANCE_PREVIEW_CAPACITY_EXCEEDED", 429],
  ["REBALANCE_PREVIEW_BINDING_REQUIRED", 409],
  ["REBALANCE_PREVIEW_NOT_READY", 409],
  ["REBALANCE_PREVIEW_DATA_BLOCKED", 422],
  ["REBALANCE_PREVIEW_ENTITLEMENT_REQUIRED", 403],
  ["REBALANCE_PREVIEW_STALE", 409],
  ["REBALANCE_PREVIEW_FAILED", 422],
  ["REBALANCE_PREVIEW_CONFLICT", 409],
  ["PAPER_DISABLED", 403],
  ["PAPER_UNBOUND", 409],
  ["PAPER_STALE", 409],
  ["PAPER_CONFLICT", 409],
  ["PAPER_NOT_READY", 409],
  ["PAPER_RIGHTS_BLOCKED", 403],
  ["PAPER_SOURCE_BLOCKED", 422],
  ["PAPER_COMMIT_UNKNOWN", 503],
  ["RESULT_INTEGRITY_FAILED", 422],
  ["LIVE_RECONCILIATION_REQUIRED", 409], ["LIVE_KILL_SWITCH_ENGAGED", 409],
  ["LIVE_CONNECTION_NOT_CONFIGURED", 409],
  ["RISK_LIMIT_EXCEEDED", 422],
  ["ORDER_STATE_UNKNOWN", 409],
  ["NOT_IMPLEMENTED", 501], ["INTERNAL", 500],
];

const ERROR_CODES_SET = new Set(ERROR_CODES.map(([c]) => c));
if (ERROR_CODES_SET.size !== ERROR_CODES.length) {
  throw new Error("duplicate error codes");
}

const ENVELOPE = { $ref: "#/components/schemas/ErrorEnvelope" };

function errorResponses(route) {
  if (route?.[2]?.ownerBetaSimulation) {
    const method = route[0];
    const path = route[1];
    const codes = method === "GET" && path.endsWith("/pair")
      ? [400, 401, 403, 404, 409, 422, 500]
      : method === "POST" && path.endsWith("/cancel")
        ? [400, 401, 403, 404, 409, 413, 422, 500]
        : method === "POST"
          ? [400, 401, 403, 404, 409, 413, 422, 429, 500, 503]
          : path.endsWith("/runs")
            ? [400, 401, 403, 422, 500]
            : [400, 401, 403, 404, 422, 500];
    return Object.fromEntries(codes.map((code) => [code, { $ref: `#/components/responses/Error${code}` }]));
  }
  if (route?.[2]?.serviceStatus) {
    return {
      "400": { $ref: "#/components/responses/Error400" },
      "401": { $ref: "#/components/responses/Error401" },
      "403": { $ref: "#/components/responses/Error403" },
      "429": { $ref: "#/components/responses/Error429" },
      "503": { $ref: "#/components/responses/Error503" },
    };
  }
  if (route?.[2]?.ownerMarketStream) {
    const codes = route[0] === "GET" ? [400, 401, 403, 404, 409, 500, 503] : [400, 401, 403, 404, 409, 413, 500, 503];
    return Object.fromEntries(codes.map((code) => [code, { $ref: `#/components/responses/Error${code}` }]));
  }
  if (isOwnerIntradayQuoteCache(route)) {
    return {
      "400": { $ref: "#/components/responses/Error400" },
      "401": { $ref: "#/components/responses/Error401" },
      "403": { $ref: "#/components/responses/Error403" },
      "404": { $ref: "#/components/responses/Error404" },
      "503": { $ref: "#/components/responses/Error503" },
    };
  }
  if (route?.[2]?.ownerIntradayQuotes) {
    return {
      "400": { $ref: "#/components/responses/Error400" },
      "401": { $ref: "#/components/responses/Error401" },
      "403": { $ref: "#/components/responses/Error403" },
      "404": { $ref: "#/components/responses/Error404" },
      "409": { $ref: "#/components/responses/Error409" },
      "413": { $ref: "#/components/responses/Error413" },
      "429": { $ref: "#/components/responses/Error429" },
      "500": { $ref: "#/components/responses/Error500" },
      "503": { $ref: "#/components/responses/Error503" },
    };
  }
  if (route?.[2]?.ownerBetaSupportedAsOf) {
    return {
      "401": { $ref: "#/components/responses/Error401" },
      "403": { $ref: "#/components/responses/Error403" },
      "500": { $ref: "#/components/responses/Error500" },
      "503": { $ref: "#/components/responses/Error503" },
    };
  }
  const responses = {
    "400": { $ref: "#/components/responses/Error400" },
    "401": { $ref: "#/components/responses/Error401" },
    "403": { $ref: "#/components/responses/Error403" },
    "404": { $ref: "#/components/responses/Error404" },
    "409": { $ref: "#/components/responses/Error409" },
    "413": { $ref: "#/components/responses/Error413" },
    "422": { $ref: "#/components/responses/Error422" },
    "429": { $ref: "#/components/responses/Error429" },
    "500": { $ref: "#/components/responses/Error500" },
    "501": { $ref: "#/components/responses/Error501" },
    "503": { $ref: "#/components/responses/Error503" },
  };
  return responses;
}

function param(name, inKind, schema, required = false) {
  const p = {
    name,
    in: inKind,
    schema,
    required,
  };
  return p;
}

function operation(route) {
  const [, path, flags] = route;
  const method = route[0].toLowerCase();
  const owner = flags.owner === true;
  const phase = flags.phase === PHASE3 ? "3" : "current";
  const entitlement = flags.entitlement || null;
  const mutating = flags.mutating === true;
  const idemRequired = flags.idem === true;
  const natural = flags.natural === true;
  const audit = flags.audit === true;
  const shared = flags.shared === true;
  const cacheGet = isOwnerIntradayQuoteCache(route);
  const simulation = flags.ownerBetaSimulation === true;

  const op = {
    operationId: `${method}_${path.replace(/[\/{}\-]/g, "_")}`,
    summary: `${method.toUpperCase()} ${path}`,
    tags: [path.split("/")[2] || "root"],
    parameters: [],
    responses: {
      ...successResponsesFor(method, path),
      ...errorResponses(route),
    },
    "x-lagrange": {
      auth: { required: true, session: "opaque __Host-lagrange_session cookie" },
      ownership: {
        owner_only: owner,
        scope: simulation
          ? "Owner role; actor-owned simulation rows and a complete checked result pair; foreign run IDs match missing IDs"
          : flags.ownerBetaPaper
          ? "Owner role and current owner-scoped Paper account/lineage; economic submit/apply also requires the live protected API runtime and current binding"
          : flags.ownerMarketStream
          ? "Owner role and exact canonical session; current actor RLS, grant, date and membership generation"
          : flags.ownerBetaSupportedAsOf
          ? "Owner role; approved sealed historical price-only artifact"
          : flags.ownerBetaEquitySignals
          ? "Owner role; sealed fixed-equity price/volume research"
          : flags.ownerEquityDaily
          ? "Owner role; actor-scoped immutable Owner registered-equity Daily publications and setting"
          : flags.ownerEquityV2Chart
          ? "Owner role; exact published V2 snapshot and verified read-only candidate artifact"
          : flags.ownerEquityV2
          ? "Owner role; actor-scoped owner-managed equity universe V2"
          : flags.ownerBetaPrice
          ? "Owner role; sealed historical price-only input"
          : flags.ownerBetaDaily
          ? "Owner role; actor-scoped daily control, admission, reservation and publication metadata"
          : flags.ownerBetaVtsHandoff
          ? "Owner role with fresh MFA; current Daily publication and one selected ETF target revalidated before dispatch"
          : flags.ownerVtsPaperBalance
          ? "Configured Owner user ID, verified Owner session, recent MFA, CSRF and Owner-only access mode"
          : flags.ownerBetaPriceRead
          ? "Owner role; actor-scoped historical or daily price-only read model"
          : cacheGet
          ? "Owner role; actor-scoped current intraday quote cache"
          : flags.ownerIntradayQuotes
          ? "Owner role; actor-scoped durable intraday quote demand lease"
          : owner
          ? "Owner role; all admin operations are audited"
          : shared
            ? "authenticated invite-group read via SELECT-only admin role; mutations remain actor-scoped"
            : "actor-scoped via RLS (foreign resources are indistinguishable from missing)",
      },
      entitlement: entitlement
        ? flags.ownerBetaPaper
          ? {
              use: entitlement,
              fail_closed: true,
              current_requirements: path.endsWith("/consent")
                ? "grant requires paper_view and recommendation; revocation remains available after rights withdrawal"
                : path.endsWith("/apply") || path.endsWith("/previews")
                ? ["paper_view", "recommendation"]
                : [entitlement],
              input: "owner_beta_paper_v1",
            }
          : flags.ownerBetaDaily
          ? { use: entitlement, fail_closed: true, input: "owner_beta_daily_etf11_price_only_v1" }
          : flags.ownerEquityDaily
          ? {
              use: entitlement,
              fail_closed: true,
              dataset: "krx_eod_bars",
              current_requirements: method === "put"
                ? "enable requires current owner-managed recommendation rights; disable remains available after withdrawal"
                : "current KST date and each publication date require current source-bound owner-managed recommendation rights",
              input: "owner_equity_daily_publications",
            }
          : flags.ownerBetaVtsHandoff
          ? { use: entitlement, fail_closed: true, input: "current owner_beta_daily_etf11_price_only_v1 publication" }
          : flags.ownerBetaPriceRead
          ? { use: entitlement, fail_closed: true, input: ["owner_beta_historical_price_only_v1", "owner_beta_daily_etf11_price_only_v1"] }
          : flags.ownerBetaPrice || flags.ownerBetaSupportedAsOf
          ? { use: entitlement, fail_closed: true, input: "owner_beta_historical_price_only_v1" }
          : { use: entitlement, fail_closed: true, dataset: entitlement === "candidate" ? "every exact pinned candidate source dataset" : "krx_eod_bars" }
        : { use: null, fail_closed: true },
      idempotency: mutating
        ? natural
          ? { required: false, natural: true, note: "idempotent by nature; no key required" }
          : flags.ownerMarketStream
          ? { required: true, header: "Idempotency-Key", replay: "Durable session/consumer lease result or released tombstone; replay rechecks authorization. Different body for a retained key is 409 IDEMPOTENCY_KEY_MISMATCH." }
          : flags.ownerIntradayQuotes && !cacheGet
          ? {
              required: idemRequired,
              header: "Idempotency-Key",
              replay: "same key + same body + renewal sequence returns the durable demand result; mismatch is 409 IDEMPOTENCY_MISMATCH",
            }
          : simulation
          ? {
              required: true,
              header: "Idempotency-Key",
              replay: path.endsWith("/cancel")
                ? "same key + POST + canonical run route + empty body is an acknowledgement only; ownership is rechecked before replay"
                : "same key + canonical simulation intent replays the original durable PENDING envelope even after the run becomes terminal; mismatch is 409 IDEMPOTENCY_KEY_MISMATCH",
            }
          : flags.ownerBetaPaper
          ? {
              required: true,
              header: "Idempotency-Key",
              replay: path.endsWith("/apply")
                ? "current runtime, rights, account and epoch are revalidated; the durable replay identity is preview_id + preview_token + account_id + epoch and resolves through the persisted pending_target after restart. This required header is compatibility input; no separate key/body map is persisted for apply."
                : "durable SQL request key; consent and preview replay compare their stored input and recheck current authorization",
            }
          : flags.ownerBetaVtsHandoff
          ? {
              required: true,
              header: "Idempotency-Key",
              replay: "Owner session, fresh MFA and recommendation entitlement are rechecked before replay; the same UUID + body returns the original response without a second recipient delivery.",
            }
          : flags.ownerEquityDaily
          ? {
              required: true,
              header: "Idempotency-Key",
              replay: "Durable SQL receipt returns the original effective enabled value for the same key and request; same key with a different enabled value is 409 IDEMPOTENCY_KEY_MISMATCH.",
            }
          : {
              required: idemRequired,
              header: "Idempotency-Key",
              replay: flags.ownerBetaPrice
                ? "same key + same body + current server-selected approval pins returns the durable result; mismatch is 409 IDEMPOTENCY_KEY_MISMATCH"
                : method === "patch" && path === "/api/v1/strategy-configs/{config_id}"
                ? "same key + method + resource ID + body returns the cached result; mismatch is 409 IDEMPOTENCY_KEY_MISMATCH"
                : "same key + same body returns the cached result; mismatch is 409 IDEMPOTENCY_KEY_MISMATCH",
            }
        : { required: false, note: "read-only" },
      audit: audit
        ? {
            writer: "audit_writer (append-only)",
            fields: simulation
              ? "bounded run/job/config IDs and evaluation dates or cancellation status with request correlation; no input or result body"
              : flags.ownerBetaPrice
              ? "fixed action + run/job/config IDs + as_of"
              : flags.ownerBetaPaper
              ? "actor/time/action/resource/control epoch/request correlation; no raw source or calculation payload"
              : flags.ownerBetaVtsHandoff
              ? "actor/time/request/config/run/as-of/purpose/fixed target; no target weight, input, response, or session material"
              : flags.ownerEquityDaily
              ? "actor/time/action/settings target and effective enabled value; no publication inputs or item payload"
              : "actor/time/target/before-after/reason/correlation_id",
          }
        : { writer: null },
      cache: {
        policy: "no-store",
        reason: shared
          ? "authenticated invite-group data is never stored in a shared cache"
          : "authenticated per-user data is never shared",
      },
      errors: errorCodesFor(route),
      phase,
    },
  };

  for (const [n, k] of Object.entries(pathParams(path))) {
    const schema = flags.ownerMarketStream && n === "lease_id"
      ? STREAM_SCHEMAS.OwnerMarketStreamLease.properties.lease_id
        : flags.ownerBetaPaper && (n === "preview_id" || n === "pending_target_id")
        ? { type: "string", format: "uuid", pattern: "^(?!00000000-0000-0000-0000-000000000000$)[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$" }
        : n === "membership_id" || n === "demand_id" || n === "lease_id" || n === "publication_id" || simulation && n === "run_id"
        ? { type: "string", format: "uuid" }
        : n === "instrument_id" && (flags.ownerEquityV2 || cacheGet)
          ? { type: "string", pattern: "^[0-9]{6}\\.KRX$" }
          : { type: "string" };
    op.parameters.push(param(n, "path", schema, true));
  }
  if (flags.ownerBetaDaily) {
    op.parameters.push(param("strategy_config_id", "query", { type: "string", format: "uuid" }, true));
  }
  if (flags.ownerEquityDaily && path.endsWith("/publications")) {
    op.parameters.push(param("cursor", "query", { type: "string", maxLength: 512, description: "Opaque signed owner-scoped keyset cursor." }, false));
    op.parameters.push(param("limit", "query", { type: "integer", minimum: 1, maximum: 50, default: 20 }, false));
  }
  if (path === "/api/v1/recommendations/latest") {
    op.parameters.push(param("strategy_config_id", "query", { type: "string", format: "uuid" }, false));
  }
  if (path === "/api/v1/stocks/{instrument_id}/analysis") {
    op.parameters.push(param("date", "query", dateStr, false));
    op.parameters.push(param("universe", "query", { $ref: "#/components/schemas/UniverseKey" }, false));
  }
  if (path === "/api/v1/candidates/feed/latest" || path === "/api/v1/candidates/feed/{date}") {
    op.parameters.push(param("universe", "query", { $ref: "#/components/schemas/UniverseKey" }, false));
  }
  if ((path.endsWith("/runs") && method === "get") || (path === "/api/v1/backtests" && method === "get")) {
    op.parameters.push(param("cursor", "query", simulation
      ? { type: "string", description: "Signed owner-scoped keyset cursor returned by the prior page." }
      : { type: "string" }, false));
    op.parameters.push(param("limit", "query", {
      type: "integer",
      minimum: 1,
      maximum: 100,
      ...(simulation ? { default: 20 } : {}),
    }, false));
  }
  if (flags.preference) {
    op.parameters.push(param("Prefer", "header", { type: "string", const: flags.preference }));
  }
  if (flags.ownerEquityV2Chart) {
    op.parameters.push(param("snapshot_id", "query", { type: "string", format: "uuid" }, true));
    op.parameters.push(param("range", "query", { $ref: "#/components/schemas/OwnerEquityV2ChartRange" }, true));
  }
  if (flags.ownerMarketStream) {
    op.description = "Schema 2 only. Configured same origin, Owner cookie session and current database authorization are required. Authentication precedes semantic parsing. Legacy schema-1 quote routes are unchanged.";
    if (mutating) {
      op.parameters.push(param("Idempotency-Key", "header", { type: "string", minLength: 1, maxLength: method === "post" ? 128 : 200, description: method === "post" ? "Visible ASCII excluding colon and backslash." : "Visible ASCII; the released lease tombstone remains the durable replay authority." }, true));
      op.parameters.push(param("X-CSRF-Token", "header", { type: "string", minLength: 1 }, true));
    } else {
      op.parameters.push(param("lease_id", "query", { type: "string", format: "uuid", description: "Exactly one canonical non-nil UUID; no other query parameter is accepted." }, true));
      op.parameters.push(param("Last-Event-ID", "header", { type: "string", maxLength: 80, pattern: "^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}:[1-9][0-9]{0,18}$", description: "Bounded UUID:positive-i64 cursor. Every reconnect resets and reads the current snapshot; no history replay." }, false));
    }
  }
  if (flags.ownerBetaPaper && mutating) {
    op.parameters.push(param("Idempotency-Key", "header", {
      type: "string",
      minLength: 1,
      maxLength: 96,
      pattern: "^[\\x20-\\x7E]{1,96}$",
      description: "1-96 printable ASCII bytes. The shared helper trims surrounding whitespace before durable use.",
    }, true));
    op.parameters.push(param("X-CSRF-Token", "header", { type: "string", minLength: 1 }, true));
  }
  if (flags.ownerBetaVtsHandoff && mutating) {
    op.parameters.push(param("Idempotency-Key", "header", {
      type: "string",
      format: "uuid",
      description: "A fresh non-nil UUID for this single handoff request; the same key and body replay the accepted response without a second delivery.",
    }, true));
    op.parameters.push(param("X-CSRF-Token", "header", { type: "string", minLength: 1 }, true));
  }
  if (flags.ownerVtsPaperBalance && mutating) {
    op.parameters.push(param("X-CSRF-Token", "header", { type: "string", minLength: 1 }, true));
  }
  if (simulation && mutating) {
    op.parameters.push(param("Idempotency-Key", "header", {
      type: "string",
      minLength: 1,
      maxLength: 200,
      pattern: "^[!-~]{1,200}$",
      description: "Visible ASCII intent key; the durable queue namespace is actor-owned.",
    }, true));
    op.parameters.push(param("X-CSRF-Token", "header", { type: "string", minLength: 1 }, true));
  }
  if (flags.ownerEquityDaily && mutating) {
    op.parameters.push(param("Idempotency-Key", "header", {
      type: "string",
      minLength: 1,
      maxLength: 128,
      description: "Visible ASCII idempotency key; persisted as a durable settings receipt.",
    }, true));
    op.parameters.push(param("X-CSRF-Token", "header", { type: "string", minLength: 1 }, true));
  }
  if (cacheGet) {
    op.parameters.push(param("membership_id", "query", { type: "string", format: "uuid" }, true));
    op.parameters.push(param("generation", "query", {
      type: "integer",
      minimum: 1,
      maximum: INTRADAY_BIGINT_MAXIMUM,
    }, true));
  }
  if (flags.ownerIntradayQuotes && !cacheGet) {
    op.parameters.push(param(
      "Idempotency-Key",
      "header",
      {
        type: "string",
        minLength: 1,
        maxLength: 128,
        description: "Visible ASCII, excluding colon and backslash; only a digest is stored.",
      },
      true,
    ));
  }

  if ((mutating && flags.noBody !== true) || flags.body === true) {
    op.requestBody = {
      required: true,
      content: { "application/json": { schema: { $ref: bodySchemaRef(path) } } },
    };
    if (flags.ownerBetaPaper) op.requestBody.description = "Closed JSON body; requests are limited to 256 KiB.";
  }
  if (flags.ownerVtsPaperBalance) {
    op.description = "Bodyless manual read from the fixed private IPv4 loopback VTS service. No broker request is made by Lagrange; the service token is server-only. Responses are private and no-store.";
  }
  if (flags.ownerBetaPaper) {
    op.description = path.endsWith("/state")
      ? "Owner-only state read. When Owner-beta Paper is disabled, returns a typed DISABLED state without reading the database or runtime config. An ENABLED control is projected as BLOCKED if the protected API runtime and Current binding do not match its Owner, account, strategy, epoch, cohort, and process-config digest; this read does not mutate control state."
      : path.endsWith("/consent")
      ? "Owner-only explicit consent event. Consent grants recheck Paper and recommendation rights; revocation remains possible after rights withdrawal. Consent does not activate Paper."
      : path.endsWith("/previews")
      ? "Queues a Daily T-close preview for the bound Owner account. The API selects all runtime and source pins; clients cannot submit them."
      : path.endsWith("/apply")
      ? "Applies a computed MANUAL preview only after current protected runtime, rights, account, source, token and epoch checks. No fill is created here."
      : path.includes("/sessions/")
      ? "Owner-scoped Paper session detail with actual processing and valuation observations; incomparable backtest results are not copied into Paper."
      : "Owner-scoped computed Paper preview with strict Daily lineage and persisted calculation output.";
  }
  return op;
}

function successResponsesFor(method, path) {
  const json = (description, schema) => ({
    description,
    content: { "application/json": { schema: { $ref: schema } } },
  });
  if (path.startsWith("/api/v1/backtests/owner-beta/price-only/")) {
    if (path.endsWith("/cancel") && method === "post") {
      return { "200": json("Cancellation request acknowledgement; GET reports current queue/run state", "#/components/schemas/OwnerBetaSimulationCancel") };
    }
    if (path.endsWith("/pair") && method === "get") {
      return { "200": json("Complete checked illustrative and zero-cost canonical SimulationResult pair", "#/components/schemas/OwnerBetaSimulationPair") };
    }
    if (path.endsWith("/runs") && method === "post") {
      return { "202": json("Owner-beta price-only simulation accepted", "#/components/schemas/OwnerBetaSimulationEnqueued") };
    }
    if (path.endsWith("/runs") && method === "get") {
      return { "200": json("Actor-owned simulation metadata page; every successful pair is checked before status is served", "#/components/schemas/OwnerBetaSimulationPage") };
    }
    if (path.endsWith("/runs/{run_id}") && method === "get") {
      return { "200": json("Actor-owned simulation metadata; successful results require a complete checked pair", "#/components/schemas/OwnerBetaSimulationRun") };
    }
  }
  if (path === "/api/v1/strategy-configs/{config_id}" && method === "patch") {
    return { "200": json("Actor-owned strategy configuration updated", "#/components/schemas/StrategyConfig") };
  }
  if (path === "/api/v1/research/owner-beta/equity-universe-v2/daily/state" && method === "get") {
    return { "200": json("Owner's current registered-equity Daily setting and publication state", "#/components/schemas/OwnerEquityDailyState") };
  }
  if (path === "/api/v1/research/owner-beta/equity-universe-v2/daily/settings" && method === "put") {
    return { "200": json("Original effective Daily setting value for this durable settings receipt", "#/components/schemas/OwnerEquityDailySettingsResponse") };
  }
  if (path === "/api/v1/research/owner-beta/equity-universe-v2/daily/publications" && method === "get") {
    return { "200": json("Owner-scoped, rights-filtered immutable Daily publication history", "#/components/schemas/OwnerEquityDailyPublicationPage") };
  }
  if (path === "/api/v1/research/owner-beta/equity-universe-v2/daily/publications/{publication_id}" && method === "get") {
    return { "200": json("One Owner-scoped immutable Daily publication with every evaluated ranked row", "#/components/schemas/OwnerEquityDailyPublicationDetail") };
  }
  if (path === "/api/v1/recommendations/owner-beta/price-only/daily-state" && method === "get") {
    return { "200": json("Owner daily input and recommendation state with independent dates", "#/components/schemas/OwnerBetaDailyState") };
  }
  if (path === "/api/v1/recommendations/owner-beta/price-only/vts-handoff" && method === "post") {
    return { "202": json("One-time private read-only handoff accepted by the fixed VTS recipient", "#/components/schemas/OwnerBetaVtsHandoffAccepted") };
  }
  if (path === "/api/v1/recommendations/owner-beta/paper-balance/read" && method === "post") {
    return { "200": json("Latest VTS-owned paper balance snapshot, explicitly read by the bound Owner", "#/components/schemas/OwnerVtsPaperBalance") };
  }
  if (path === "/api/v1/admin/service-status" && method === "get") {
    return { "200": SERVICE_STATUS_SUCCESS };
  }
  if (path === `${STREAM_PREFIX}/stream-leases` && method === "post") {
    return { "200": json("Current durable consumer lease and complete replaced identity set", "#/components/schemas/OwnerMarketStreamLease") };
  }
  if (path === `${STREAM_PREFIX}/stream-leases/{lease_id}` && method === "delete") {
    return { "200": json("Consumer-bound durable release or authorized tombstone replay", "#/components/schemas/OwnerMarketStreamRelease") };
  }
  if (path === `${STREAM_PREFIX}/market-stream` && method === "get") {
    return { "200": {
      description: "Read-only SSE. Each connection starts with reset followed by the full current snapshot. Complete replacement deltas and revalidated status at least once per second; comment heartbeat every 15 seconds. No demand renewal or provider calls. Each emitted batch is authorized again. Access loss purges queued data and closes after a typed status; bytes already in flight cannot be recalled. At most 20 consumers per Owner; 5 seconds without delivery progress closes the consumer. No shared caching or buffered proxy delivery.",
      headers: { "Cache-Control": { schema: { type: "string", const: "no-store" } }, "X-Accel-Buffering": { schema: { type: "string", const: "no" } } },
      content: { "text/event-stream": { schema: { type: "string" } } },
      "x-sse-events": Object.fromEntries(["Snapshot", "Delta", "Status", "Reset"].map((kind) => [kind.toLowerCase(), { $ref: `#/components/schemas/OwnerMarketStream${kind}Event` }])),
    } };
  }
  if (path === "/api/v1/recommendations/runs" && method === "post") {
    return { "201": json("Recommendation run accepted", "#/components/schemas/RecommendationRun") };
  }
  if (path === "/api/v1/recommendations/owner-beta/price-only/runs" && method === "post") {
    return { "202": json("Owner-beta price-only recommendation accepted", "#/components/schemas/OwnerBetaPriceOnlyRun") };
  }
  if (path === "/api/v1/recommendations/owner-beta/price-only/supported-as-of" && method === "get") {
    return { "200": json("Supported owner-beta price-only artifact sessions", "#/components/schemas/OwnerBetaPriceOnlySupportedAsOf") };
  }
  if (path === "/api/v1/paper/owner-beta/state" && method === "get") {
    return { "200": json("Owner-beta Paper state. An explicitly selected OFF installation exposes only the configured Owner consent state, with no sessions.", "#/components/schemas/OwnerBetaPaperState") };
  }
  if (path === "/api/v1/paper/owner-beta/consent" && method === "post") {
    return { "200": json("Durable Owner consent grant or revocation. An explicitly selected OFF installation limits the action to the original configured account. A grant requires current Paper view and recommendation rights.", "#/components/schemas/OwnerBetaPaperConsent") };
  }
  if (path === "/api/v1/paper/owner-beta/previews" && method === "post") {
    return {
      "200": json("Durable replay of the same Owner-beta Paper preview request", "#/components/schemas/OwnerBetaPaperPreview"),
      "202": json("Owner-beta Paper preview accepted for the dedicated worker", "#/components/schemas/OwnerBetaPaperPreview"),
    };
  }
  if (path === "/api/v1/paper/owner-beta/previews/{preview_id}" && method === "get") {
    return { "200": json("Owner-scoped computed Owner-beta Paper preview", "#/components/schemas/OwnerBetaPaperPreview") };
  }
  if (path === "/api/v1/paper/owner-beta/previews/{preview_id}/apply" && method === "post") {
    return { "200": json("Computed MANUAL preview applied as a pending target", "#/components/schemas/OwnerBetaPaperApply") };
  }
  if (path === "/api/v1/paper/owner-beta/sessions/{pending_target_id}" && method === "get") {
    return { "200": json("Owner-scoped Paper session settlement and valuation detail", "#/components/schemas/OwnerBetaPaperSessionDetail") };
  }
  if (path === "/api/v1/research/owner-beta/equity-price-signals/latest" && method === "get") {
    return { "200": json("Latest owner-beta equity price/volume signals", "#/components/schemas/OwnerBetaEquitySignalsLatest") };
  }
  if (path === "/api/v1/research/owner-beta/equity-price-signals/screen" && method === "post") {
    return { "200": json("Owner-beta equity price/volume signal screen", "#/components/schemas/OwnerBetaEquitySignalsScreen") };
  }
  if (path === "/api/v1/research/owner-beta/equity-price-signals/instruments/{instrument_id}" && method === "get") {
    return { "200": json("Owner-beta equity price/volume signal detail", "#/components/schemas/OwnerBetaEquitySignalsDetail") };
  }
  if (path === "/api/v1/research/owner-beta/equity-universe-v2/memberships" && method === "get") {
    return { "200": json("Owner equity memberships and runtime policy", "#/components/schemas/OwnerEquityV2MembershipList") };
  }
  if (path === "/api/v1/research/owner-beta/equity-universe-v2/memberships" && method === "post") {
    return { "202": json("Owner equity membership request accepted", "#/components/schemas/OwnerEquityV2Mutation") };
  }
  if (path === "/api/v1/research/owner-beta/equity-universe-v2/memberships/{membership_id}" && method === "get") {
    return { "200": json("Owner equity membership lifecycle status", "#/components/schemas/OwnerEquityV2MembershipStatus") };
  }
  if (path.endsWith("/{membership_id}/retry") && method === "post" || path.endsWith("/{membership_id}/disable") && method === "post") {
    return { "202": json("Owner equity lifecycle transition accepted", "#/components/schemas/OwnerEquityV2Mutation") };
  }
  if (path === "/api/v1/research/owner-beta/equity-universe-v2/signals/latest" && method === "get") {
    return { "200": json("Latest admitted owner equity signal snapshot", "#/components/schemas/OwnerEquityV2LatestSignals") };
  }
  if (path === "/api/v1/research/owner-beta/equity-universe-v2/signals/screen" && method === "post") {
    return { "200": json("Filtered latest admitted owner equity signal snapshot", "#/components/schemas/OwnerEquityV2ScreenSignals") };
  }
  if (path === "/api/v1/research/owner-beta/equity-universe-v2/signals/instruments/{instrument_id}" && method === "get") {
    return { "200": json("Owner equity signal detail from the latest admitted snapshot", "#/components/schemas/OwnerEquityV2SignalDetail") };
  }
  if (path === "/api/v1/research/owner-beta/equity-universe-v2/signals/instruments/{instrument_id}/chart" && method === "get") {
    return { "200": json("Snapshot-pinned owner equity EOD chart from a verified admitted artifact", "#/components/schemas/OwnerEquityV2Chart") };
  }
  if (path === "/api/v1/research/owner-beta/equity-universe-v2/quote-demands" && method === "post") {
    return { "200": json("Owner intraday quote demand lease", "#/components/schemas/OwnerIntradayQuoteDemand") };
  }
  if (path === "/api/v1/research/owner-beta/equity-universe-v2/quote-demands/{demand_id}" && method === "delete") {
    return { "204": { description: "Owner intraday quote demand lease released; exact replay is also empty" } };
  }
  if (path === OWNER_INTRADAY_QUOTE_CACHE_PATH && method === "get") {
    return { "200": json("Current owner intraday quote cache state", "#/components/schemas/OwnerIntradayQuote") };
  }
  if (path === "/api/v1/recommendations/owner-beta/price-only/runs" && method === "get") {
    return { "200": json("Owner-beta price-only recommendation history", "#/components/schemas/OwnerBetaPriceOnlyReadPage") };
  }
  if (path === "/api/v1/recommendations/owner-beta/price-only/runs/{run_id}" && method === "get") {
    return { "200": json("Owner-beta price-only recommendation", "#/components/schemas/OwnerBetaPriceOnlyReadRun") };
  }
  if (path === "/api/v1/recommendations/runs" && method === "get") {
    return { "200": json("Recommendation run history", "#/components/schemas/RecommendationRunPage") };
  }
  if (path === "/api/v1/recommendations/runs/{run_id}" && method === "get") {
    return { "200": json("Recommendation run", "#/components/schemas/RecommendationRun") };
  }
  if (path === "/api/v1/recommendations/latest" && method === "get") {
    return { "200": json("Latest recommendation snapshot", "#/components/schemas/RecommendationLatest") };
  }
  if (path === "/api/v1/candidates/feed/latest" && method === "get" || path === "/api/v1/candidates/feed/{date}" && method === "get") {
    return { "200": json("Immutable daily stock-research Top-5 feed", "#/components/schemas/CandidateFeed") };
  }
  if (path === "/api/v1/stocks/{instrument_id}/analysis" && method === "get") {
    return { "200": json("Point-in-time deep stock analysis", "#/components/schemas/StockAnalysisResponse") };
  }
  if (path === "/api/v1/screener/query" && method === "post") {
    return { "200": json("Point-in-time candidate screen result", "#/components/schemas/ScreenerResult") };
  }
  if (path === "/api/v1/screener/screens" && method === "get") {
    return { "200": json("Actor-owned saved screens", "#/components/schemas/SavedScreenList") };
  }
  if (path === "/api/v1/screener/screens" && method === "post") {
    return { "201": json("Saved screen created", "#/components/schemas/SavedScreen") };
  }
  if (path === "/api/v1/screener/screens/{id}" && method === "get" || path === "/api/v1/screener/screens/{id}" && method === "put") {
    return { "200": json("Actor-owned saved screen", "#/components/schemas/SavedScreen") };
  }
  if (path === "/api/v1/screener/screens/{id}" && method === "delete") {
    return { "200": json("Saved screen deleted", "#/components/schemas/DeleteSavedScreenResult") };
  }
  if (path === "/api/v1/paper/accounts/{account_id}/recommendation-previews" && method === "post") {
    return {
      "200": json("Existing rebalance preview replayed", "#/components/schemas/RebalancePreview"),
      "202": json("Rebalance preview accepted", "#/components/schemas/RebalancePreview"),
    };
  }
  if (path === "/api/v1/paper/accounts/{account_id}/recommendation-previews/{preview_id}" && method === "get") {
    return { "200": json("Paper rebalance preview", "#/components/schemas/RebalancePreview") };
  }
  if (path === "/api/v1/paper/accounts/{account_id}/recommendation-previews/{preview_id}/apply" && method === "post") {
    return { "200": json("Rebalance preview queued for Paper execution", "#/components/schemas/AppliedRebalancePreview") };
  }
  return {};
}

function pathParams(path) {
  const out = {};
  for (const m of path.matchAll(/\{(\w+)\}/g)) {
    out[m[1]] = true;
  }
  return out;
}

function isOwnerIntradayQuoteCache(route) {
  return route?.[0] === "GET" && route?.[1] === OWNER_INTRADAY_QUOTE_CACHE_PATH;
}

function bodySchemaRef(path) {
  if (path === "/api/v1/research/owner-beta/equity-universe-v2/daily/settings") {
    return "#/components/schemas/OwnerEquityDailySettingsBody";
  }
  if (path === "/api/v1/recommendations/owner-beta/price-only/vts-handoff") {
    return "#/components/schemas/OwnerBetaVtsHandoffBody";
  }
  if (path === "/api/v1/paper/owner-beta/consent") return "#/components/schemas/OwnerBetaPaperConsentBody";
  if (path === "/api/v1/paper/owner-beta/previews") return "#/components/schemas/OwnerBetaPaperPreviewBody";
  if (path === "/api/v1/paper/owner-beta/previews/{preview_id}/apply") return "#/components/schemas/OwnerBetaPaperApplyBody";
  if (path === "/api/v1/backtests/owner-beta/price-only/runs") {
    return "#/components/schemas/OwnerBetaSimulationRunBody";
  }
  if (path === "/api/v1/strategy-configs/{config_id}") return "#/components/schemas/UpdateStrategyConfigBody";
  if (path === `${STREAM_PREFIX}/stream-leases`) return "#/components/schemas/OwnerMarketStreamLeaseBody";
  if (path === `${STREAM_PREFIX}/stream-leases/{lease_id}`) return "#/components/schemas/OwnerMarketStreamReleaseBody";
  if (path.endsWith("/configs")) return "#/components/schemas/NewStrategyConfigBody";
  if (path === "/api/v1/research/owner-beta/equity-price-signals/screen") {
    return "#/components/schemas/OwnerBetaEquitySignalsScreenBody";
  }
  if (path === "/api/v1/research/owner-beta/equity-universe-v2/memberships") {
    return "#/components/schemas/OwnerEquityV2AddBody";
  }
  if (path === "/api/v1/research/owner-beta/equity-universe-v2/quote-demands") {
    return "#/components/schemas/OwnerIntradayQuoteDemandBody";
  }
  if (path === "/api/v1/research/owner-beta/equity-universe-v2/quote-demands/{demand_id}") {
    return "#/components/schemas/OwnerIntradayQuoteReleaseBody";
  }
  if (path === "/api/v1/research/owner-beta/equity-universe-v2/signals/screen") {
    return "#/components/schemas/OwnerEquityV2ScreenBody";
  }
  if (path === "/api/v1/recommendations/owner-beta/price-only/runs") {
    return "#/components/schemas/OwnerBetaPriceOnlyRunBody";
  }
  if (path.endsWith("/recommendations/runs")) return "#/components/schemas/RecommendationRunBody";
  if (path === "/api/v1/backtests") return "#/components/schemas/BacktestBody";
  if (path === "/api/v1/backtests/compare") return "#/components/schemas/CompareBody";
  if (path === "/api/v1/screener/query") return "#/components/schemas/ScreenerQueryBody";
  if (path === "/api/v1/screener/screens" || path === "/api/v1/screener/screens/{id}") return "#/components/schemas/SavedScreenBody";
  if (path.endsWith("/robustness")) return "#/components/schemas/RobustnessSuiteBody";
  if (path === "/api/v1/paper/accounts") return "#/components/schemas/NewAccountBody";
  if (path.endsWith("/bind-strategy")) return "#/components/schemas/BindStrategyBody";
  if (path.endsWith("/recommendation-previews")) return "#/components/schemas/RebalancePreviewBody";
  if (path.endsWith("/recommendation-previews/{preview_id}/apply")) return "#/components/schemas/ApplyRebalancePreviewBody";
  return "#/components/schemas/EmptyBody";
}

function errorCodesFor(route) {
  const path = route[1];
  const flags = route[2];
  if (flags.ownerVtsPaperBalance) {
    return ["SESSION_UNKNOWN", "SESSION_EXPIRED", "FORBIDDEN", "OWNER_PAPER_BALANCE_DISABLED", "CSRF_DENIED", "STEP_UP_MFA_REQUIRED", "STEP_UP_AUTH_TIME_ABSENT", "STEP_UP_AUTH_TIME_STALE", "INVALID_PARAMETER", "OWNER_PAPER_BALANCE_UNAVAILABLE", "INTERNAL"];
  }
  if (flags.ownerBetaPaper) {
    const codes = ["SESSION_UNKNOWN", "SESSION_EXPIRED", "FORBIDDEN", "INTERNAL"];
    codes.push("DATA_ENTITLEMENT_REQUIRED");
    if (!path.endsWith("/state")) codes.push("PAPER_DISABLED");
    if (path.endsWith("/consent") || path.endsWith("/previews") || path.endsWith("/apply")) {
      codes.push("CSRF_DENIED", "IDEMPOTENCY_KEY_REQUIRED", "IDEMPOTENCY_KEY_MISMATCH", "INVALID_PARAMETER", "PAYLOAD_TOO_LARGE");
    }
    if (path.endsWith("/previews")) codes.push("PAPER_UNBOUND", "PAPER_NOT_READY", "PAPER_RIGHTS_BLOCKED", "PAPER_SOURCE_BLOCKED", "PAPER_CONFLICT");
    if (path.endsWith("/consent")) codes.push("PAPER_UNBOUND", "PAPER_STALE", "PAPER_CONFLICT", "PAPER_RIGHTS_BLOCKED");
    if (path.endsWith("/apply")) codes.push("RESOURCE_NOT_FOUND", "PAPER_UNBOUND", "PAPER_STALE", "PAPER_CONFLICT", "PAPER_NOT_READY", "PAPER_RIGHTS_BLOCKED", "PAPER_SOURCE_BLOCKED", "PAPER_COMMIT_UNKNOWN");
    if (path.endsWith("/previews/{preview_id}") || path.includes("/sessions/")) {
      codes.push("RESOURCE_NOT_FOUND", "PAPER_UNBOUND", "PAPER_SOURCE_BLOCKED");
    }
    if (path.endsWith("/previews") || path.endsWith("/apply")) codes.push("PAPER_COMMIT_UNKNOWN");
    return [...new Set(codes)];
  }
  if (flags.ownerBetaSimulation) {
    const codes = ["SESSION_UNKNOWN", "SESSION_EXPIRED", "FORBIDDEN", "INTERNAL"];
    if (flags.entitlement) codes.push("DATA_ENTITLEMENT_REQUIRED");
    if (route[0] === "POST" && path.endsWith("/runs")) {
      codes.push(
        "CSRF_DENIED", "IDEMPOTENCY_KEY_REQUIRED", "IDEMPOTENCY_KEY_MISMATCH",
        "INVALID_PARAMETER", "INVALID_DATE", "RESOURCE_NOT_FOUND", "OWNER_BETA_STRATEGY_UNSUPPORTED",
        "OWNER_BETA_PRICE_INPUT_UNAVAILABLE", "BACKTEST_CAPACITY_EXCEEDED", "RESULT_INTEGRITY_FAILED",
        "PAYLOAD_TOO_LARGE",
      );
    } else if (route[0] === "POST") {
      codes.push(
        "CSRF_DENIED", "IDEMPOTENCY_KEY_REQUIRED", "IDEMPOTENCY_KEY_MISMATCH",
        "INVALID_PARAMETER", "RESOURCE_NOT_FOUND", "RESULT_INTEGRITY_FAILED", "PAYLOAD_TOO_LARGE",
      );
    } else if (path.endsWith("/runs")) {
      codes.push("INVALID_CURSOR", "DATA_ENTITLEMENT_REQUIRED", "RESULT_INTEGRITY_FAILED");
    } else {
      codes.push("RESOURCE_NOT_FOUND", "RESULT_INTEGRITY_FAILED");
      if (path.endsWith("/pair")) codes.push("SIMULATION_RESULT_NOT_READY");
    }
    return [...new Set(codes)];
  }
  if (flags.serviceStatus) {
    return [
      "SESSION_UNKNOWN",
      "SESSION_EXPIRED",
      "FORBIDDEN",
      "INVALID_PARAMETER",
      "SERVICE_STATUS_RATE_LIMITED",
      "SERVICE_STATUS_UNAVAILABLE",
    ];
  }
  if (flags.ownerMarketStream) {
    return ["SESSION_UNKNOWN", "SESSION_EXPIRED", "FORBIDDEN", "INVALID_PARAMETER", "RESOURCE_NOT_FOUND", "FEATURE_DISABLED", "MARKET_STREAM_UNAVAILABLE", "INTERNAL", ...(route[0] === "GET" ? ["STREAM_CONSUMER_CAPACITY"] : ["CSRF_DENIED", "IDEMPOTENCY_KEY_MISMATCH", "STREAM_LEASE_SEQUENCE_CONFLICT", "STREAM_LEASE_CAPACITY", "PAYLOAD_TOO_LARGE"])];
  }
  if (isOwnerIntradayQuoteCache(route)) {
    return [
      "SESSION_UNKNOWN",
      "SESSION_EXPIRED",
      "FORBIDDEN",
      "INVALID_PARAMETER",
      "RESOURCE_NOT_FOUND",
      "QUOTE_CACHE_UNAVAILABLE",
    ];
  }
  if (flags.ownerIntradayQuotes) {
    return [
      "SESSION_UNKNOWN",
      "SESSION_EXPIRED",
      "FORBIDDEN",
      "CSRF_DENIED",
      "INVALID_PARAMETER",
      "RESOURCE_NOT_FOUND",
      "IDEMPOTENCY_MISMATCH",
      "QUOTE_DEMAND_SEQUENCE_CONFLICT",
      "QUOTE_DEMAND_CAPACITY",
      "QUOTE_CACHE_UNAVAILABLE",
      "PAYLOAD_TOO_LARGE",
      "INTERNAL",
    ];
  }
  if (flags.ownerBetaEquitySignals) {
    const codes = [
      "SESSION_UNKNOWN",
      "SESSION_EXPIRED",
      "FORBIDDEN",
      "OWNER_BETA_EQUITY_SIGNALS_UNAVAILABLE",
      "OWNER_BETA_EQUITY_SIGNALS_INTEGRITY_FAILED",
      "INTERNAL",
    ];
    if (path === "/api/v1/research/owner-beta/equity-price-signals/screen") {
      codes.push("INVALID_PARAMETER");
    }
    if (path === "/api/v1/research/owner-beta/equity-price-signals/instruments/{instrument_id}") {
      codes.push("RESOURCE_NOT_FOUND");
    }
    return codes;
  }
  if (flags.ownerEquityDaily) {
    const codes = [
      "SESSION_UNKNOWN",
      "SESSION_EXPIRED",
      "FORBIDDEN",
      "DATA_ENTITLEMENT_REQUIRED",
      "OWNER_EQUITY_INTEGRITY_FAILED",
      "INTERNAL",
    ];
    if (route[0] === "PUT") {
      codes.push(
        "CSRF_DENIED",
        "IDEMPOTENCY_KEY_REQUIRED",
        "IDEMPOTENCY_KEY_MISMATCH",
        "INVALID_PARAMETER",
        "PAYLOAD_TOO_LARGE",
      );
    }
    if (path.endsWith("/publications")) codes.push("INVALID_CURSOR", "INVALID_PARAMETER");
    if (path.includes("{publication_id}")) codes.push("RESOURCE_NOT_FOUND");
    return [...new Set(codes)];
  }
  if (flags.ownerEquityV2Chart) {
    return [
      "SESSION_UNKNOWN",
      "SESSION_EXPIRED",
      "FORBIDDEN",
      "INVALID_PARAMETER",
      "RESOURCE_NOT_FOUND",
      "OWNER_EQUITY_CHART_UNAVAILABLE",
      "OWNER_EQUITY_INTEGRITY_FAILED",
      "INTERNAL",
    ];
  }
  if (flags.ownerEquityV2) {
    const codes = [
      "SESSION_UNKNOWN",
      "SESSION_EXPIRED",
      "FORBIDDEN",
      "OWNER_EQUITY_INTEGRITY_FAILED",
      "INTERNAL",
    ];
    if (path.includes("/memberships")) codes.push("OWNER_EQUITY_POLICY_UNAVAILABLE");
    if (path.includes("{membership_id}")) codes.push("OWNER_EQUITY_MEMBERSHIP_NOT_FOUND");
    if (path.includes("/signals/")) codes.push("OWNER_EQUITY_SNAPSHOT_UNAVAILABLE");
    if (path.includes("/signals/instruments/")) codes.push("RESOURCE_NOT_FOUND");
    if (flags.idem) {
      codes.push(
        "CSRF_DENIED",
        "IDEMPOTENCY_KEY_REQUIRED",
        "IDEMPOTENCY_KEY_MISMATCH",
        "INVALID_PARAMETER",
        "PAYLOAD_TOO_LARGE",
        "OWNER_EQUITY_ENTITLEMENT_UNAVAILABLE",
      );
      if (path.endsWith("/memberships")) codes.push("OWNER_EQUITY_CAPACITY_EXCEEDED");
      if (path.endsWith("/retry") || path.endsWith("/disable")) {
        codes.push("OWNER_EQUITY_INVALID_STATE");
      }
    }
    if (path.endsWith("/signals/screen")) codes.push("INVALID_PARAMETER", "PAYLOAD_TOO_LARGE");
    return [...new Set(codes)];
  }
  if (flags.ownerBetaSupportedAsOf) {
    return [
      "SESSION_UNKNOWN",
      "SESSION_EXPIRED",
      "FORBIDDEN",
      "DATA_ENTITLEMENT_REQUIRED",
      "OWNER_BETA_PRICE_INPUT_UNAVAILABLE",
      "INTERNAL",
    ];
  }
  const codes = ["SESSION_UNKNOWN", "SESSION_EXPIRED", "INTERNAL"];
  if (flags.entitlement) codes.push("DATA_ENTITLEMENT_REQUIRED", "INVALID_DATE");
  if (flags.owner) codes.push("FORBIDDEN");
  if (flags.idem) codes.push("IDEMPOTENCY_KEY_REQUIRED", "IDEMPOTENCY_KEY_MISMATCH");
  if (flags.mutating) codes.push("CSRF_DENIED", "INVALID_PARAMETER", "PAYLOAD_TOO_LARGE");
  if (path === "/api/v1/screener/query") codes.push("INVALID_PARAMETER", "INVALID_DATE", "INVALID_CURSOR");
  if (path === "/api/v1/candidates/feed/latest" || path === "/api/v1/candidates/feed/{date}" || path === "/api/v1/stocks/{instrument_id}/analysis") {
    codes.push("INVALID_PARAMETER");
  }
  if (flags.phase === PHASE3) codes.push("NOT_IMPLEMENTED", "FORBIDDEN");
  if (path.includes("/backtests")) {
    codes.push("DATASET_BLOCKED", "DATA_STALE", "BACKTEST_CAPACITY_EXCEEDED", "RESULT_INTEGRITY_FAILED", "UNSUPPORTED_MARKET_CURRENCY", "INVALID_DECIMAL", "DUPLICATE_RESOURCE");
  }
  if (path === "/api/v1/recommendations/runs" && route[0] === "POST") {
    codes.push("RECOMMENDATION_CAPACITY_EXCEEDED");
  }
  if (flags.ownerBetaPrice) {
    codes.push(
      "RESOURCE_NOT_FOUND",
      "RECOMMENDATION_CAPACITY_EXCEEDED",
      "OWNER_BETA_PRICE_INPUT_UNAVAILABLE",
      "OWNER_BETA_STRATEGY_UNSUPPORTED",
    );
  }
  if (flags.ownerBetaPriceRead) {
    codes.push("RESOURCE_NOT_FOUND", "RESULT_INTEGRITY_FAILED");
  }
  if (flags.ownerBetaDaily) codes.push("INVALID_PARAMETER", "RESOURCE_NOT_FOUND", "RESULT_INTEGRITY_FAILED");
  if (flags.ownerBetaVtsHandoff) {
    codes.push(
      "CSRF_DENIED",
      "IDEMPOTENCY_KEY_REQUIRED",
      "IDEMPOTENCY_KEY_MISMATCH",
      "INVALID_PARAMETER",
      "RESOURCE_NOT_FOUND",
      "STEP_UP_NOT_OWNER",
      "STEP_UP_MFA_REQUIRED",
      "STEP_UP_AUTH_TIME_ABSENT",
      "STEP_UP_AUTH_TIME_STALE",
      "OWNER_BETA_DAILY_NOT_CURRENT",
      "OWNER_BETA_VTS_TARGET_EXCLUDED",
      "OWNER_BETA_VTS_HANDOFF_UNAVAILABLE",
      "OWNER_BETA_VTS_HANDOFF_REJECTED",
    );
  }
  if (path === "/api/v1/strategies/{strategy_id}/configs" && route[0] === "POST") {
    codes.push("FORBIDDEN");
  }
  if (path === "/api/v1/strategy-configs/{config_id}" && route[0] === "PATCH") {
    codes.push("FORBIDDEN", "RESOURCE_NOT_FOUND", "INVALID_STRATEGY_PARAMETER");
  }
  if (path.includes("/paper/accounts")) {
    codes.push("UNSUPPORTED_MARKET_CURRENCY", "DUPLICATE_RESOURCE");
  }
  if (path.includes("/recommendation-previews")) {
    codes.push(
      "REBALANCE_PREVIEW_BINDING_REQUIRED",
      "REBALANCE_PREVIEW_NOT_READY",
      "REBALANCE_PREVIEW_DATA_BLOCKED",
      "REBALANCE_PREVIEW_ENTITLEMENT_REQUIRED",
      "REBALANCE_PREVIEW_STALE",
      "REBALANCE_PREVIEW_FAILED",
      "REBALANCE_PREVIEW_CONFLICT",
      "RESULT_INTEGRITY_FAILED",
    );
  }
  if (path.endsWith("/recommendation-previews")) {
    codes.push("REBALANCE_PREVIEW_CAPACITY_EXCEEDED");
  }
  return [...new Set(codes)];
}

const dateStr = { type: "string", pattern: "^\\d{4}-\\d{2}-\\d{2}$", example: "2026-01-31" };
const decimalStr = { type: "string", pattern: "^-?\\d+(\\.\\d+)?$", example: "100000000" };
const ts = { type: "string", format: "date-time" };
const uuid = { type: "string", format: "uuid" };

const SCHEMAS = {
  ...SERVICE_STATUS_SCHEMAS,
  ...SIMULATION_SCHEMAS,
  Error: {
    type: "object",
    required: ["code", "message", "request_id"],
    properties: {
      code: { $ref: "#/components/schemas/ErrorCode" },
      message: { type: "string" },
      request_id: { type: "string", description: "X-Request-Id echoed into the envelope" },
      details: { type: "object", additionalProperties: true },
    },
  },
  ErrorEnvelope: {
    type: "object",
    required: ["error"],
    properties: { error: { $ref: "#/components/schemas/Error" } },
  },
  ErrorCode: {
    type: "string",
    enum: ERROR_CODES.map(([c]) => c),
  },
  Page: {
    type: "object",
    required: ["items", "next_cursor", "has_more"],
    properties: {
      items: { type: "array", items: { type: "object" } },
      next_cursor: { type: ["string", "null"], description: "opaque signed cursor; null when the last page" },
      has_more: { type: "boolean" },
    },
  },
  Strategy: {
    type: "object",
    required: ["id", "display_name", "state"],
    properties: {
      id: { type: "string" },
      display_name: { type: "string" },
      description: { type: "string" },
      risk_description: { type: "string" },
      state: { type: "string", enum: ["Draft", "Validated", "Paper", "LiveCandidate", "Retired"] },
      latest_version: { type: ["string", "null"] },
      parameter_schema: {
        type: "object",
        additionalProperties: true,
        description: "JSON Schema constraining this version's configurable parameters",
      },
      default_parameters: {
        type: "object",
        additionalProperties: true,
        description: "Defaults from the exact embedded baseline package when its schema matches",
      },
    },
  },
  StrategyConfig: {
    "type": "object",
    "required": [
      "id",
      "strategy_id",
      "strategy_version",
      "config",
      "is_active",
      "owner_beta_daily_enabled",
      "owner_beta_daily_epoch"
    ],
    "properties": {
      "id": {
        "type": "string",
        "format": "uuid"
      },
      "strategy_id": {
        "type": "string"
      },
      "strategy_version": {
        "type": "string"
      },
      "config": {
        "type": "object",
        "additionalProperties": true,
        "description": "schema-bound parameters only; code is never accepted"
      },
      "is_active": {
        "type": "boolean"
      },
      "owner_beta_daily_enabled": {
        "type": "boolean"
      },
      "owner_beta_daily_epoch": {
        "type": "integer",
        "minimum": 0,
        "readOnly": true
      },
      "created_at": {
        "type": "string",
        "format": "date-time"
      },
      "updated_at": {
        "type": "string",
        "format": "date-time"
      }
    }
  },
  NewStrategyConfigBody: {
    "type": "object",
    "required": [
      "strategy_version",
      "config"
    ],
    "additionalProperties": false,
    "properties": {
      "strategy_version": {
        "type": "string"
      },
      "config": {
        "type": "object",
        "additionalProperties": true
      },
      "is_active": {
        "type": "boolean",
        "default": true
      },
      "owner_beta_daily_enabled": {
        "type": "boolean",
        "default": false
      }
    }
  },
  UpdateStrategyConfigBody: {
    "type": "object",
    "minProperties": 1,
    "additionalProperties": false,
    "properties": {
      "config": {
        "type": "object",
        "additionalProperties": true
      },
      "is_active": {
        "type": "boolean"
      },
      "owner_beta_daily_enabled": {
        "type": "boolean"
      }
    }
  },
  OwnerBetaHistoricalPins: {
    "type": "object",
    "required": [
      "candidate_content_sha256",
      "artifact_manifest_sha256",
      "stage5_manifest_sha256",
      "action_manifest_sha256",
      "approval_registry_sha256"
    ],
    "additionalProperties": false,
    "properties": {
      "candidate_content_sha256": {
        "type": "string",
        "pattern": "^sha256:[0-9a-f]{64}$"
      },
      "artifact_manifest_sha256": {
        "type": "string",
        "pattern": "^sha256:[0-9a-f]{64}$"
      },
      "stage5_manifest_sha256": {
        "type": "string",
        "pattern": "^sha256:[0-9a-f]{64}$"
      },
      "action_manifest_sha256": {
        "type": "string",
        "pattern": "^sha256:[0-9a-f]{64}$"
      },
      "approval_registry_sha256": {
        "type": "string",
        "pattern": "^sha256:[0-9a-f]{64}$"
      }
    }
  },
  OwnerBetaHistoricalReadInput: {
    "type": "object",
    "required": [
      "kind",
      "candidate_content_sha256",
      "artifact_manifest_sha256",
      "stage5_manifest_sha256",
      "action_manifest_sha256",
      "approval_registry_sha256"
    ],
    "additionalProperties": false,
    "properties": {
      "kind": {
        "type": "string",
        "const": "historical"
      },
      "candidate_content_sha256": {
        "type": "string",
        "pattern": "^sha256:[0-9a-f]{64}$"
      },
      "artifact_manifest_sha256": {
        "type": "string",
        "pattern": "^sha256:[0-9a-f]{64}$"
      },
      "stage5_manifest_sha256": {
        "type": "string",
        "pattern": "^sha256:[0-9a-f]{64}$"
      },
      "action_manifest_sha256": {
        "type": "string",
        "pattern": "^sha256:[0-9a-f]{64}$"
      },
      "approval_registry_sha256": {
        "type": "string",
        "pattern": "^sha256:[0-9a-f]{64}$"
      }
    }
  },
  OwnerBetaDailyReadInput: {
    "type": "object",
    "required": [
      "kind",
      "content_sha256",
      "manifest_sha256",
      "admission_sha256",
      "policy_sha256",
      "base"
    ],
    "additionalProperties": false,
    "properties": {
      "kind": {
        "type": "string",
        "const": "daily"
      },
      "content_sha256": {
        "type": "string",
        "pattern": "^sha256:[0-9a-f]{64}$"
      },
      "manifest_sha256": {
        "type": "string",
        "pattern": "^sha256:[0-9a-f]{64}$"
      },
      "admission_sha256": {
        "type": "string",
        "pattern": "^sha256:[0-9a-f]{64}$"
      },
      "policy_sha256": {
        "type": "string",
        "pattern": "^sha256:[0-9a-f]{64}$"
      },
      "base": {
        "$ref": "#/components/schemas/OwnerBetaHistoricalPins"
      }
    }
  },
  OwnerBetaDailyState: {
    "type": "object",
    "required": [
      "enabled",
      "runtime_enabled",
      "expected_session",
      "data_support_end",
      "recommendation_as_of",
      "published_run_id",
      "published_at",
      "input_kind",
      "trigger_kind",
      "current_reservation_run_id",
      "state",
      "reason_code",
      "data_due_at",
      "observed_at"
    ],
    "additionalProperties": false,
    "properties": {
      "enabled": {
        "type": "boolean"
      },
      "runtime_enabled": {
        "type": "boolean"
      },
      "expected_session": {
        "type": [
          "string",
          "null"
        ],
        "format": "date"
      },
      "data_support_end": {
        "type": [
          "string",
          "null"
        ],
        "format": "date"
      },
      "recommendation_as_of": {
        "type": [
          "string",
          "null"
        ],
        "format": "date"
      },
      "published_run_id": {
        "type": [
          "string",
          "null"
        ],
        "format": "uuid",
        "not": {
          "const": "00000000-0000-0000-0000-000000000000"
        }
      },
      "published_at": {
        "type": [
          "string",
          "null"
        ],
        "format": "date-time"
      },
      "input_kind": {
        "type": [
          "string",
          "null"
        ],
        "enum": [
          "owner_beta_daily_etf11_price_only_v1",
          null
        ]
      },
      "trigger_kind": {
        "type": [
          "string",
          "null"
        ],
        "enum": [
          "DAILY",
          null
        ]
      },
      "current_reservation_run_id": {
        "type": [
          "string",
          "null"
        ],
        "format": "uuid"
      },
      "state": {
        "type": "string",
        "enum": [
          "DISABLED",
          "UNVERIFIABLE",
          "INPUT_PENDING",
          "INPUT_BLOCKED",
          "QUEUED",
          "RUNNING",
          "RETRYING",
          "FAILED",
          "CURRENT",
          "STALE"
        ]
      },
      "reason_code": {
        "type": [
          "string",
          "null"
        ],
        "enum": [
          "RUNTIME_DISABLED",
          "CONFIG_DISABLED",
          "CONFIG_INACTIVE",
          "CONTROL_UNAVAILABLE",
          "CALENDAR_COVERAGE_GAP",
          "VERIFICATION_EXPIRED",
          "INPUT_UNAVAILABLE",
          "INPUT_NOT_READY",
          "BEFORE_ACTIVATION",
          "AWAITING_SCHEDULE",
          "JOB_QUEUED",
          "JOB_RUNNING",
          "JOB_RETRYING",
          "JOB_FAILED",
          "CAPACITY_EXCEEDED",
          "SUPERSEDED",
          "CONFIGURATION_CHANGED",
          "FUTURE_EVIDENCE",
          "SOURCE_CONFLICT",
          "SEALED_SOURCE_CHANGED",
          "SOURCE_REVOKED",
          "SOURCE_INTEGRITY",
          "CALENDAR_CONFLICT",
          "NONCASH_ACTION",
          null
        ]
      },
      "data_due_at": {
        "type": [
          "string",
          "null"
        ],
        "format": "date-time"
      },
      "observed_at": {
        "type": "string",
        "format": "date-time"
      }
    }
  },
  OwnerBetaVtsHandoffPurpose: {
    oneOf: [
      {
        type: "object",
        required: ["kind"],
        additionalProperties: false,
        properties: { kind: { type: "string", const: "preview" } },
      },
      {
        type: "object",
        required: ["kind", "order_intent_id", "order_intent_version"],
        additionalProperties: false,
        properties: {
          kind: { type: "string", const: "final_intent" },
          order_intent_id: uuid,
          order_intent_version: { type: "integer", minimum: 1 },
        },
      },
    ],
  },
  OwnerBetaVtsHandoffBody: {
    type: "object",
    required: [
      "strategy_config_id",
      "published_run_id",
      "recommendation_as_of",
      "published_at",
      "target_instrument_id",
      "purpose",
    ],
    additionalProperties: false,
    properties: {
      strategy_config_id: uuid,
      published_run_id: uuid,
      recommendation_as_of: dateStr,
      published_at: ts,
      target_instrument_id: { type: "string", const: "069500.KRX" },
      purpose: { $ref: "#/components/schemas/OwnerBetaVtsHandoffPurpose" },
    },
  },
  OwnerBetaVtsHandoffAccepted: {
    type: "object",
    required: ["request_id", "expires_at", "status"],
    additionalProperties: false,
    properties: {
      request_id: uuid,
      expires_at: ts,
      status: { type: "string", const: "accepted" },
    },
  },
  RecommendationItem: {
    type: "object",
    required: ["instrument_id", "excluded"],
    properties: {
      instrument_id: { type: "string", example: "069500.KRX" },
      rank: { type: ["integer", "null"] },
      target_weight: { type: ["string", "null"], description: "decimal string (scale 6)" },
      excluded: { type: "boolean" },
      exclusion_reason: { type: ["string", "null"] },
      reason_codes: { type: "array", items: { type: "string" } },
      factors: { type: "object", additionalProperties: true },
    },
  },
  RecommendationRun: {
    type: "object",
    required: ["id", "strategy_config_id", "as_of", "status", "summary", "created_at", "trigger_kind", "provenance"],
    properties: {
      id: uuid,
      strategy_config_id: { type: ["string", "null"], format: "uuid" },
      as_of: dateStr,
      status: { type: "string", enum: ["PENDING", "SUCCEEDED", "FAILED", "BLOCKED"] },
      summary: { type: "object", additionalProperties: true },
      created_at: ts,
      trigger_kind: { type: "string", enum: ["MANUAL", "SCHEDULED"] },
      provenance: { $ref: "#/components/schemas/RecommendationProvenance" },
      job_id: { type: ["string", "null"], format: "uuid" },
      items: { type: "array", items: { $ref: "#/components/schemas/RecommendationItem" } },
    },
  },
  RecommendationProvenance: {
    type: "object",
    properties: {
      dataset_version_id: { type: "string", format: "uuid" },
      dataset_manifest_sha256: { type: "string", pattern: "^[0-9a-f]{64}$" },
    },
  },
  RecommendationRunPage: {
    type: "object",
    required: ["items", "next_cursor", "has_more"],
    properties: {
      items: { type: "array", items: { $ref: "#/components/schemas/RecommendationRun" } },
      next_cursor: { type: ["string", "null"] },
      has_more: { type: "boolean" },
    },
  },
  RecommendationLatest: {
    type: "object",
    required: ["run", "latest_run"],
    properties: {
      run: { oneOf: [{ $ref: "#/components/schemas/RecommendationRun" }, { type: "null" }] },
      latest_run: { $ref: "#/components/schemas/RecommendationRun" },
    },
  },
  RecommendationRunBody: {
    type: "object",
    required: ["strategy_config_id", "as_of"],
    additionalProperties: false,
    properties: {
      strategy_config_id: uuid,
      as_of: dateStr,
    },
  },
  OwnerBetaPriceOnlyRun: {
    type: "object",
    required: ["run_id", "job_id", "status"],
    additionalProperties: false,
    properties: {
      run_id: uuid,
      job_id: uuid,
      status: { type: "string", enum: ["PENDING"] },
    },
  },
  OwnerBetaPriceOnlyRunBody: {
    type: "object",
    required: ["strategy_config_id", "as_of"],
    additionalProperties: false,
    properties: {
      strategy_config_id: uuid,
      as_of: dateStr,
    },
  },
  OwnerBetaPriceOnlySupportedAsOf: {
    type: "object",
    required: ["default_as_of", "supported_as_of"],
    additionalProperties: false,
    properties: {
      default_as_of: { type: "string", pattern: "^\\d{4}-\\d{2}-\\d{2}$", example: "2026-08-19" },
      supported_as_of: {
        type: "array",
        minItems: 1,
        items: { type: "string", pattern: "^\\d{4}-\\d{2}-\\d{2}$" },
      },
    },
  },
  OwnerBetaPriceOnlyReadItem: {
    type: "object",
    required: ["instrument_id", "instrument", "excluded", "reason_codes", "factors"],
    additionalProperties: false,
    properties: {
      instrument_id: {
        type: "string",
        enum: [
          "069500.KRX", "102110.KRX", "229200.KRX", "143850.KRX", "133690.KRX",
          "195930.KRX", "192090.KRX", "148070.KRX", "114260.KRX", "153130.KRX",
          "132030.KRX",
        ],
      },
      instrument: {
        type: "object",
        required: ["id", "name", "asset_class", "tracking_index", "exposure_group"],
        additionalProperties: false,
        properties: {
          id: {
            type: "string",
            enum: [
              "069500.KRX", "102110.KRX", "229200.KRX", "143850.KRX", "133690.KRX",
              "195930.KRX", "192090.KRX", "148070.KRX", "114260.KRX", "153130.KRX",
              "132030.KRX",
            ],
          },
          name: { type: ["string", "null"] },
          asset_class: { type: ["string", "null"] },
          tracking_index: { type: "null" },
          exposure_group: { type: "null" },
        },
      },
      rank: { type: ["integer", "null"], minimum: 1, maximum: 11 },
      target_weight: { type: ["string", "null"], pattern: "^(?:0\\.\\d{6}|1\\.000000)$" },
      excluded: { type: "boolean" },
      exclusion_reason: {
        type: ["string", "null"],
        enum: [
          "SELECTED_TOP_N",
          "NOT_SELECTED_BEYOND_TOP_N",
          "EXCLUDED_MANDATORY_FACTOR_NULL",
          "ALL_CASH_NO_ELIGIBLE",
          "WEIGHT_CAPPED_AT_MAX",
          "WEIGHT_ROUNDING_RESIDUE_TO_CASH",
          "CASH_FLOOR_APPLIED",
          "BENCHMARK_HELD",
          "TREND_POSITIVE",
          "TREND_NEGATIVE_CASH",
          "ABSOLUTE_MOMENTUM_PASSED",
          "DEFENSIVE_CASH_SELECTED",
          "INVERSE_VOL_WEIGHTED",
          "NOT_SELECTED_BY_STRATEGY",
          null,
        ],
      },
      reason_codes: {
        type: "array",
        minItems: 1,
        maxItems: 16,
        uniqueItems: true,
        items: {
          type: "string",
          enum: [
            "SELECTED_TOP_N",
            "NOT_SELECTED_BEYOND_TOP_N",
            "EXCLUDED_MANDATORY_FACTOR_NULL",
            "ALL_CASH_NO_ELIGIBLE",
            "WEIGHT_CAPPED_AT_MAX",
            "WEIGHT_ROUNDING_RESIDUE_TO_CASH",
            "CASH_FLOOR_APPLIED",
            "BENCHMARK_HELD",
            "TREND_POSITIVE",
            "TREND_NEGATIVE_CASH",
            "ABSOLUTE_MOMENTUM_PASSED",
            "DEFENSIVE_CASH_SELECTED",
            "INVERSE_VOL_WEIGHTED",
            "NOT_SELECTED_BY_STRATEGY",
          ],
        },
      },
      factors: {
        type: "object",
        maxProperties: 64,
        propertyNames: { minLength: 1, maxLength: 64 },
        additionalProperties: { type: "string", minLength: 1, maxLength: 64 },
      },
    },
  },
  OwnerBetaPriceOnlyReadRun: {
    "type": "object",
    "required": [
      "id",
      "job_id",
      "strategy_config_id",
      "strategy_id",
      "strategy_version",
      "as_of",
      "status",
      "input_kind",
      "capability",
      "audience",
      "vendor_snapshot",
      "strict_pit",
      "strategy_config_sha256",
      "created_at",
      "updated_at",
      "items",
      "trigger_kind",
      "input"
    ],
    "additionalProperties": false,
    "properties": {
      "id": {
        "type": "string",
        "format": "uuid"
      },
      "job_id": {
        "type": "string",
        "format": "uuid"
      },
      "strategy_config_id": {
        "type": "string",
        "format": "uuid"
      },
      "strategy_id": {
        "type": "string",
        "minLength": 1
      },
      "strategy_version": {
        "type": "string",
        "minLength": 1
      },
      "as_of": {
        "type": "string",
        "pattern": "^\\d{4}-\\d{2}-\\d{2}$",
        "example": "2026-01-31"
      },
      "status": {
        "type": "string",
        "enum": [
          "PENDING",
          "RUNNING",
          "SUCCEEDED",
          "FAILED",
          "CANCELED"
        ]
      },
      "input_kind": {
        "type": "string",
        "enum": [
          "owner_beta_historical_price_only_v1",
          "owner_beta_daily_etf11_price_only_v1"
        ]
      },
      "trigger_kind": {
        "type": "string",
        "enum": [
          "MANUAL",
          "DAILY"
        ]
      },
      "input": {
        "oneOf": [
          {
            "$ref": "#/components/schemas/OwnerBetaHistoricalReadInput"
          },
          {
            "$ref": "#/components/schemas/OwnerBetaDailyReadInput"
          }
        ]
      },
      "capability": {
        "type": "string",
        "const": "PRICE_RETURN_ONLY"
      },
      "audience": {
        "type": "string",
        "const": "OWNER_ONLY"
      },
      "vendor_snapshot": {
        "type": "boolean",
        "const": true
      },
      "strict_pit": {
        "type": "boolean",
        "const": false
      },
      "strategy_config_sha256": {
        "type": "string",
        "pattern": "^sha256:[0-9a-f]{64}$"
      },
      "candidate_content_sha256": {
        "type": "string",
        "pattern": "^sha256:[0-9a-f]{64}$"
      },
      "artifact_manifest_sha256": {
        "type": "string",
        "pattern": "^sha256:[0-9a-f]{64}$"
      },
      "stage5_manifest_sha256": {
        "type": "string",
        "pattern": "^sha256:[0-9a-f]{64}$"
      },
      "action_manifest_sha256": {
        "type": "string",
        "pattern": "^sha256:[0-9a-f]{64}$"
      },
      "approval_registry_sha256": {
        "type": "string",
        "pattern": "^sha256:[0-9a-f]{64}$"
      },
      "factor_snapshot_sha256": {
        "type": [
          "string",
          "null"
        ],
        "pattern": "^sha256:[0-9a-f]{64}$"
      },
      "target_snapshot_sha256": {
        "type": [
          "string",
          "null"
        ],
        "pattern": "^sha256:[0-9a-f]{64}$"
      },
      "cash_weight": {
        "type": [
          "string",
          "null"
        ],
        "pattern": "^(?:0\\.\\d{6}|1\\.000000)$"
      },
      "error_code": {
        "type": [
          "string",
          "null"
        ],
        "pattern": "^[A-Z][A-Z0-9_]{0,63}$"
      },
      "created_at": {
        "type": "string",
        "format": "date-time"
      },
      "started_at": {
        "type": [
          "string",
          "null"
        ],
        "format": "date-time"
      },
      "finished_at": {
        "type": [
          "string",
          "null"
        ],
        "format": "date-time"
      },
      "published_at": {
        "type": "string",
        "format": "date-time",
        "description": "Present only for SUCCEEDED, equal to finished_at."
      },
      "updated_at": {
        "type": "string",
        "format": "date-time"
      },
      "items": {
        "type": "array",
        "items": {
          "$ref": "#/components/schemas/OwnerBetaPriceOnlyReadItem"
        }
      }
    },
    "oneOf": [
      {
        "required": [
          "candidate_content_sha256",
          "artifact_manifest_sha256",
          "stage5_manifest_sha256",
          "action_manifest_sha256",
          "approval_registry_sha256"
        ],
        "properties": {
          "input_kind": {
            "const": "owner_beta_historical_price_only_v1"
          },
          "trigger_kind": {
            "const": "MANUAL"
          },
          "input": {
            "$ref": "#/components/schemas/OwnerBetaHistoricalReadInput"
          }
        }
      },
      {
        "properties": {
          "input_kind": {
            "const": "owner_beta_daily_etf11_price_only_v1"
          },
          "trigger_kind": {
            "const": "DAILY"
          },
          "input": {
            "$ref": "#/components/schemas/OwnerBetaDailyReadInput"
          }
        },
        "not": {
          "anyOf": [
            {
              "required": [
                "candidate_content_sha256"
              ]
            },
            {
              "required": [
                "artifact_manifest_sha256"
              ]
            },
            {
              "required": [
                "stage5_manifest_sha256"
              ]
            },
            {
              "required": [
                "action_manifest_sha256"
              ]
            },
            {
              "required": [
                "approval_registry_sha256"
              ]
            }
          ]
        }
      }
    ],
    "allOf": [
      {
        "if": {
          "properties": {
            "status": {
              "const": "SUCCEEDED"
            }
          }
        },
        "then": {
          "required": [
            "published_at"
          ]
        },
        "else": {
          "not": {
            "required": [
              "published_at"
            ]
          }
        }
      }
    ]
  },
  OwnerBetaPriceOnlyReadListItem: {
    "type": "object",
    "required": [
      "id",
      "job_id",
      "strategy_config_id",
      "strategy_id",
      "strategy_version",
      "as_of",
      "status",
      "input_kind",
      "capability",
      "audience",
      "vendor_snapshot",
      "strict_pit",
      "strategy_config_sha256",
      "created_at",
      "updated_at",
      "trigger_kind",
      "input"
    ],
    "additionalProperties": false,
    "properties": {
      "id": {
        "type": "string",
        "format": "uuid"
      },
      "job_id": {
        "type": "string",
        "format": "uuid"
      },
      "strategy_config_id": {
        "type": "string",
        "format": "uuid"
      },
      "strategy_id": {
        "type": "string",
        "minLength": 1
      },
      "strategy_version": {
        "type": "string",
        "minLength": 1
      },
      "as_of": {
        "type": "string",
        "pattern": "^\\d{4}-\\d{2}-\\d{2}$",
        "example": "2026-01-31"
      },
      "status": {
        "type": "string",
        "enum": [
          "PENDING",
          "RUNNING",
          "SUCCEEDED",
          "FAILED",
          "CANCELED"
        ]
      },
      "input_kind": {
        "type": "string",
        "enum": [
          "owner_beta_historical_price_only_v1",
          "owner_beta_daily_etf11_price_only_v1"
        ]
      },
      "trigger_kind": {
        "type": "string",
        "enum": [
          "MANUAL",
          "DAILY"
        ]
      },
      "input": {
        "oneOf": [
          {
            "$ref": "#/components/schemas/OwnerBetaHistoricalReadInput"
          },
          {
            "$ref": "#/components/schemas/OwnerBetaDailyReadInput"
          }
        ]
      },
      "capability": {
        "type": "string",
        "const": "PRICE_RETURN_ONLY"
      },
      "audience": {
        "type": "string",
        "const": "OWNER_ONLY"
      },
      "vendor_snapshot": {
        "type": "boolean",
        "const": true
      },
      "strict_pit": {
        "type": "boolean",
        "const": false
      },
      "strategy_config_sha256": {
        "type": "string",
        "pattern": "^sha256:[0-9a-f]{64}$"
      },
      "candidate_content_sha256": {
        "type": "string",
        "pattern": "^sha256:[0-9a-f]{64}$"
      },
      "artifact_manifest_sha256": {
        "type": "string",
        "pattern": "^sha256:[0-9a-f]{64}$"
      },
      "stage5_manifest_sha256": {
        "type": "string",
        "pattern": "^sha256:[0-9a-f]{64}$"
      },
      "action_manifest_sha256": {
        "type": "string",
        "pattern": "^sha256:[0-9a-f]{64}$"
      },
      "approval_registry_sha256": {
        "type": "string",
        "pattern": "^sha256:[0-9a-f]{64}$"
      },
      "factor_snapshot_sha256": {
        "type": [
          "string",
          "null"
        ],
        "pattern": "^sha256:[0-9a-f]{64}$"
      },
      "target_snapshot_sha256": {
        "type": [
          "string",
          "null"
        ],
        "pattern": "^sha256:[0-9a-f]{64}$"
      },
      "cash_weight": {
        "type": [
          "string",
          "null"
        ],
        "pattern": "^(?:0\\.\\d{6}|1\\.000000)$"
      },
      "error_code": {
        "type": [
          "string",
          "null"
        ],
        "pattern": "^[A-Z][A-Z0-9_]{0,63}$"
      },
      "created_at": {
        "type": "string",
        "format": "date-time"
      },
      "started_at": {
        "type": [
          "string",
          "null"
        ],
        "format": "date-time"
      },
      "finished_at": {
        "type": [
          "string",
          "null"
        ],
        "format": "date-time"
      },
      "published_at": {
        "type": "string",
        "format": "date-time",
        "description": "Present only for SUCCEEDED, equal to finished_at."
      },
      "updated_at": {
        "type": "string",
        "format": "date-time"
      }
    },
    "oneOf": [
      {
        "required": [
          "candidate_content_sha256",
          "artifact_manifest_sha256",
          "stage5_manifest_sha256",
          "action_manifest_sha256",
          "approval_registry_sha256"
        ],
        "properties": {
          "input_kind": {
            "const": "owner_beta_historical_price_only_v1"
          },
          "trigger_kind": {
            "const": "MANUAL"
          },
          "input": {
            "$ref": "#/components/schemas/OwnerBetaHistoricalReadInput"
          }
        }
      },
      {
        "properties": {
          "input_kind": {
            "const": "owner_beta_daily_etf11_price_only_v1"
          },
          "trigger_kind": {
            "const": "DAILY"
          },
          "input": {
            "$ref": "#/components/schemas/OwnerBetaDailyReadInput"
          }
        },
        "not": {
          "anyOf": [
            {
              "required": [
                "candidate_content_sha256"
              ]
            },
            {
              "required": [
                "artifact_manifest_sha256"
              ]
            },
            {
              "required": [
                "stage5_manifest_sha256"
              ]
            },
            {
              "required": [
                "action_manifest_sha256"
              ]
            },
            {
              "required": [
                "approval_registry_sha256"
              ]
            }
          ]
        }
      }
    ],
    "allOf": [
      {
        "if": {
          "properties": {
            "status": {
              "const": "SUCCEEDED"
            }
          }
        },
        "then": {
          "required": [
            "published_at"
          ]
        },
        "else": {
          "not": {
            "required": [
              "published_at"
            ]
          }
        }
      }
    ]
  },
  OwnerBetaPriceOnlyReadPage: {
    type: "object",
    required: ["items", "next_cursor", "has_more"],
    additionalProperties: false,
    properties: {
      items: { type: "array", items: { $ref: "#/components/schemas/OwnerBetaPriceOnlyReadListItem" } },
      next_cursor: { type: ["string", "null"], description: "opaque signed cursor; null when the last page" },
      has_more: { type: "boolean" },
    },
  },
  OwnerEquityDailyStatus: {
    type: "string",
    enum: [
      "off",
      "no_instruments",
      "no_ready_instruments",
      "market_holiday",
      "calendar_unverified",
      "outside_window",
      "waiting_for_inputs",
      "rights_unavailable",
      "published",
      "missed",
    ],
  },
  OwnerEquityDailyPublicationSummary: {
    type: "object",
    required: ["publication_id", "session_date", "published_at", "evaluated_count", "selected_count", "cash_weight_bps"],
    additionalProperties: false,
    properties: {
      publication_id: { ...uuid },
      session_date: { ...dateStr },
      published_at: { ...ts },
      evaluated_count: { type: "integer", minimum: 1 },
      selected_count: { type: "integer", minimum: 0, maximum: 5 },
      cash_weight_bps: { type: "integer", minimum: 0, maximum: 10000 },
    },
  },
  OwnerEquityDailyWaitingReason: {
    type: "string",
    enum: [
      "evaluation_pending",
      "ready_bars_pending",
      "snapshot_missing",
      "snapshot_generation_mismatch",
      "snapshot_version_unsupported",
      "snapshot_verification_failed",
    ],
  },
  OwnerEquityDailyState: {
    type: "object",
    required: ["session_date", "enabled", "status", "waiting_reason", "active_count", "ready_count", "cutoff_at", "latest_publication"],
    additionalProperties: false,
    properties: {
      session_date: { ...dateStr },
      enabled: { type: "boolean" },
      status: { $ref: "#/components/schemas/OwnerEquityDailyStatus" },
      waiting_reason: {
        oneOf: [
          { $ref: "#/components/schemas/OwnerEquityDailyWaitingReason" },
          { type: "null" },
        ],
      },
      active_count: { type: "integer", minimum: 0 },
      ready_count: { type: "integer", minimum: 0 },
      cutoff_at: { ...ts },
      latest_publication: {
        oneOf: [
          { $ref: "#/components/schemas/OwnerEquityDailyPublicationSummary" },
          { type: "null" },
        ],
      },
    },
  },
  OwnerEquityDailySettingsBody: {
    type: "object",
    required: ["enabled"],
    additionalProperties: false,
    properties: { enabled: { type: "boolean" } },
  },
  OwnerEquityDailySettingsResponse: {
    type: "object",
    required: ["enabled"],
    additionalProperties: false,
    properties: { enabled: { type: "boolean" } },
  },
  OwnerEquityDailyPublicationPage: {
    type: "object",
    required: ["items", "next_cursor", "has_more"],
    additionalProperties: false,
    properties: {
      items: {
        type: "array",
        items: { $ref: "#/components/schemas/OwnerEquityDailyPublicationSummary" },
      },
      next_cursor: { type: ["string", "null"], maxLength: 512 },
      has_more: { type: "boolean" },
    },
  },
  OwnerEquityDailyCondition: {
    type: "string",
    enum: ["Bullish", "Neutral", "Bearish"],
  },
  OwnerEquityDailySelectionReason: {
    type: "string",
    enum: ["SELECTED", "CONDITION_NOT_BULLISH", "SELECTION_LIMIT_REACHED"],
  },
  OwnerEquityDailyItem: {
    type: "object",
    required: [
      "instrument_id", "display_name", "rank", "condition", "reason",
      "recommendation_order", "target_weight_bps", "return_20", "sma_20",
      "sma_60", "volatility_120", "membership_id", "generation_id", "generation",
    ],
    additionalProperties: false,
    properties: {
      instrument_id: { type: "string", pattern: "^[0-9]{6}\\.KRX$" },
      display_name: { type: ["string", "null"], maxLength: 256 },
      rank: { type: "integer", minimum: 1 },
      condition: { $ref: "#/components/schemas/OwnerEquityDailyCondition" },
      reason: { $ref: "#/components/schemas/OwnerEquityDailySelectionReason" },
      recommendation_order: { type: ["integer", "null"], minimum: 1, maximum: 5 },
      target_weight_bps: { type: "integer", minimum: 0, maximum: 2000 },
      return_20: { type: "number" },
      sma_20: { type: "number" },
      sma_60: { type: "number" },
      volatility_120: { type: "number", minimum: 0 },
      membership_id: { ...uuid },
      generation_id: { ...uuid },
      generation: { type: "integer", minimum: 1 },
    },
  },
  OwnerEquityDailyPublicationDetail: {
    type: "object",
    required: [
      "publication_id", "session_date", "published_at", "evaluated_count",
      "selected_count", "cash_weight_bps", "signal_snapshot_id", "factor_version",
      "rule_version", "items",
    ],
    additionalProperties: false,
    properties: {
      publication_id: { ...uuid },
      session_date: { ...dateStr },
      published_at: { ...ts },
      evaluated_count: { type: "integer", minimum: 1 },
      selected_count: { type: "integer", minimum: 0, maximum: 5 },
      cash_weight_bps: { type: "integer", minimum: 0, maximum: 10000 },
      signal_snapshot_id: { ...uuid },
      factor_version: { type: "string", minLength: 1 },
      rule_version: { type: "string", minLength: 1 },
      items: {
        type: "array",
        items: { $ref: "#/components/schemas/OwnerEquityDailyItem" },
      },
    },
  },
  OwnerBetaEquitySignalsLatest: {
    type: "object",
    required: ["provenance", "rows", "top5"],
    additionalProperties: false,
    properties: {
      provenance: { $ref: "#/components/schemas/OwnerBetaEquitySignalsProvenance" },
      rows: {
        type: "array",
        items: { $ref: "#/components/schemas/OwnerBetaEquitySignalRow" },
      },
      top5: {
        type: "array",
        maxItems: 5,
        items: { $ref: "#/components/schemas/OwnerBetaEquitySignalRow" },
      },
    },
  },
  OwnerBetaEquitySignalsScreen: {
    type: "object",
    required: ["provenance", "rows"],
    additionalProperties: false,
    properties: {
      provenance: { $ref: "#/components/schemas/OwnerBetaEquitySignalsProvenance" },
      rows: {
        type: "array",
        items: { $ref: "#/components/schemas/OwnerBetaEquitySignalRow" },
      },
    },
  },
  OwnerBetaEquitySignalsDetail: {
    type: "object",
    required: ["provenance", "signal", "factor_explanations", "condition_reasons"],
    additionalProperties: false,
    properties: {
      provenance: { $ref: "#/components/schemas/OwnerBetaEquitySignalsProvenance" },
      signal: { $ref: "#/components/schemas/OwnerBetaEquitySignalRow" },
      factor_explanations: {
        type: "array",
        items: { $ref: "#/components/schemas/OwnerBetaEquitySignalFactor" },
      },
      condition_reasons: {
        type: "array",
        items: { $ref: "#/components/schemas/OwnerBetaEquitySignalReasonClause" },
      },
    },
  },
  OwnerBetaEquitySignalsProvenance: {
    type: "object",
    required: [
      "audience",
      "capability",
      "selection_basis",
      "index_membership",
      "redistribution",
      "publication_status",
      "materialization_status",
      "registration_status",
      "universe_sha256",
      "entitlement_sha256",
      "registry_sha256",
      "artifact_content_sha256",
      "snapshot_content_sha256",
      "batch_id",
      "as_of",
      "factor_version",
      "vendor_snapshot",
      "strict_pit",
      "original_price",
      "warning",
      "activity_proxy",
    ],
    additionalProperties: false,
    properties: {
      audience: { type: "string" },
      capability: { type: "string" },
      selection_basis: { type: "string" },
      index_membership: { type: "string" },
      redistribution: { type: "string" },
      publication_status: { type: "string" },
      materialization_status: { type: "string" },
      registration_status: { type: "string" },
      universe_sha256: { type: "string" },
      entitlement_sha256: { type: "string" },
      registry_sha256: { type: "string" },
      artifact_content_sha256: { type: "string" },
      snapshot_content_sha256: { type: "string" },
      batch_id: { type: "string" },
      as_of: { type: "string" },
      factor_version: { type: "string" },
      vendor_snapshot: { type: "boolean" },
      strict_pit: { type: "boolean" },
      original_price: { type: "boolean" },
      warning: { $ref: "#/components/schemas/OwnerBetaEquitySignalWarning" },
      activity_proxy: { type: "string" },
    },
  },
  OwnerBetaEquitySignalRow: {
    type: "object",
    required: [
      "instrument_id",
      "instrument_name",
      "rank",
      "score",
      "condition",
      "return_20",
      "return_60",
      "return_120",
      "volatility_20",
      "volatility_60",
      "volatility_120",
      "max_drawdown_120",
      "sma_20",
      "sma_60",
      "average_volume_20",
      "volume_ratio_20_60",
      "average_trading_value_20",
    ],
    additionalProperties: false,
    properties: {
      instrument_id: { type: "string" },
      instrument_name: { type: "string" },
      rank: { type: "integer" },
      score: { type: "number" },
      condition: { $ref: "#/components/schemas/OwnerBetaEquitySignalCondition" },
      return_20: { type: "number" },
      return_60: { type: "number" },
      return_120: { type: "number" },
      volatility_20: { type: "number" },
      volatility_60: { type: "number" },
      volatility_120: { type: "number" },
      max_drawdown_120: { type: "number" },
      sma_20: { type: "number" },
      sma_60: { type: "number" },
      average_volume_20: { type: "number" },
      volume_ratio_20_60: { type: "number" },
      average_trading_value_20: { type: "number" },
    },
  },
  OwnerBetaEquitySignalFactor: {
    type: "object",
    required: ["factor", "value", "interpretation"],
    additionalProperties: false,
    properties: {
      factor: { type: "string" },
      value: { type: "number" },
      interpretation: { type: "string" },
    },
  },
  OwnerBetaEquitySignalWarning: {
    type: "string",
  },
  OwnerBetaEquitySignalReasonClause: {
    type: "string",
  },
  OwnerBetaEquitySignalCondition: {
    type: "string",
    enum: ["BULLISH", "NEUTRAL", "BEARISH"],
  },
  OwnerBetaEquitySignalsScreenBody: {
    type: "object",
    additionalProperties: false,
    properties: {
      instrument_ids: {
        type: ["array", "null"],
        maxItems: 30,
        uniqueItems: true,
        items: { type: "string" },
      },
      conditions: { $ref: "#/components/schemas/OwnerBetaEquitySignalsScreenConditions" },
      condition: {
        type: ["array", "null"],
        minItems: 1,
        uniqueItems: true,
        items: { $ref: "#/components/schemas/OwnerBetaEquitySignalCondition" },
      },
    },
  },
  OwnerBetaEquitySignalsScreenConditions: {
    type: "object",
    additionalProperties: false,
    properties: {
      score: { anyOf: [{ $ref: "#/components/schemas/OwnerBetaEquitySignalsFiniteRange" }, { type: "null" }] },
      return_20: { anyOf: [{ $ref: "#/components/schemas/OwnerBetaEquitySignalsFiniteRange" }, { type: "null" }] },
      return_60: { anyOf: [{ $ref: "#/components/schemas/OwnerBetaEquitySignalsFiniteRange" }, { type: "null" }] },
      return_120: { anyOf: [{ $ref: "#/components/schemas/OwnerBetaEquitySignalsFiniteRange" }, { type: "null" }] },
      volatility_20: { anyOf: [{ $ref: "#/components/schemas/OwnerBetaEquitySignalsFiniteRange" }, { type: "null" }] },
      volatility_60: { anyOf: [{ $ref: "#/components/schemas/OwnerBetaEquitySignalsFiniteRange" }, { type: "null" }] },
      volatility_120: { anyOf: [{ $ref: "#/components/schemas/OwnerBetaEquitySignalsFiniteRange" }, { type: "null" }] },
      max_drawdown_120: { anyOf: [{ $ref: "#/components/schemas/OwnerBetaEquitySignalsFiniteRange" }, { type: "null" }] },
      average_trading_value_20: { anyOf: [{ $ref: "#/components/schemas/OwnerBetaEquitySignalsFiniteRange" }, { type: "null" }] },
      trend_up: { type: ["boolean", "null"] },
    },
  },
  OwnerBetaEquitySignalsFiniteRange: {
    type: "object",
    additionalProperties: false,
    properties: {
      min: { type: ["number", "null"] },
      max: { type: ["number", "null"] },
    },
  },
  OwnerEquityV2AddBody: {
    type: "object",
    required: ["instrument_code"],
    additionalProperties: false,
    properties: {
      instrument_code: { type: "string", pattern: "^[0-9]{6}$", example: "005930" },
    },
  },
  ...STREAM_SCHEMAS,
  OwnerIntradayQuoteDemandBody: {
    type: "object",
    required: ["schema_version", "consumer_id", "membership_id", "generation", "renewal_sequence"],
    additionalProperties: false,
    properties: {
      schema_version: { type: "integer", const: 1 },
      consumer_id: uuid,
      membership_id: uuid,
      generation: { type: "integer", minimum: 1, maximum: INTRADAY_BIGINT_MAXIMUM },
      renewal_sequence: { type: "integer", minimum: 0, maximum: INTRADAY_BIGINT_MAXIMUM },
    },
  },
  OwnerIntradayQuoteReleaseBody: {
    type: "object",
    required: ["schema_version", "consumer_id", "renewal_sequence"],
    additionalProperties: false,
    properties: {
      schema_version: { type: "integer", const: 1 },
      consumer_id: uuid,
      renewal_sequence: { type: "integer", minimum: 0, maximum: INTRADAY_BIGINT_MAXIMUM },
    },
  },
  OwnerIntradayQuoteDemand: {
    type: "object",
    required: [
      "schema_version",
      "demand_id",
      "consumer_id",
      "membership_id",
      "instrument_id",
      "generation",
      "renewal_sequence",
      "lease_expires_at",
      "renew_after_ms",
    ],
    additionalProperties: false,
    properties: {
      schema_version: { type: "integer", const: 1 },
      demand_id: uuid,
      consumer_id: uuid,
      membership_id: uuid,
      instrument_id: { type: "string", pattern: "^[0-9]{6}\\.KRX$" },
      generation: { type: "integer", minimum: 1, maximum: INTRADAY_BIGINT_MAXIMUM },
      renewal_sequence: { type: "integer", minimum: 0, maximum: INTRADAY_BIGINT_MAXIMUM },
      lease_expires_at: ts,
      renew_after_ms: { type: "integer", const: 15000 },
    },
  },
  OwnerIntradayQuoteDirection: {
    type: "string",
    enum: ["UP", "DOWN", "FLAT", "LIMIT_UP", "LIMIT_DOWN"],
  },
  OwnerIntradayQuoteMarketState: {
    type: "string",
    enum: ["OPEN", "CLOSED", "HALTED", "UNKNOWN"],
  },
  OwnerIntradayQuoteFreshness: {
    type: "string",
    enum: ["RECENT", "STALE", "UNAVAILABLE"],
  },
  OwnerIntradayQuoteReasonCode: {
    type: "string",
    enum: [
      "NO_ACTIVE_DEMAND",
      "QUOTE_PENDING",
      "QUOTE_STALE",
      "PROVIDER_TIMEOUT",
      "PROVIDER_RATE_LIMITED",
      "PROVIDER_UNAVAILABLE",
      "PROVIDER_RESPONSE_INVALID",
      "QUOTE_VALUE_INVALID",
      "QUOTE_BUDGET_EXHAUSTED",
      "CALENDAR_UNAVAILABLE",
      "SESSION_WINDOW_UNAVAILABLE",
      "SESSION_CLOSED",
      "INSTRUMENT_HALTED",
      "PRODUCER_UNAVAILABLE",
      "FEATURE_DISABLED",
    ],
  },
  OwnerIntradayQuoteSession: {
    type: "object",
    required: [
      "date",
      "timezone",
      "calendar_source",
      "calendar_source_version",
      "calendar_content_sha256",
      "window_contract_sha256",
    ],
    additionalProperties: false,
    properties: {
      date: dateStr,
      timezone: { type: "string", const: "Asia/Seoul" },
      calendar_source: { type: "string", const: "kis" },
      calendar_source_version: { type: "string", const: "kis-chk-holiday-v1:schema-1" },
      calendar_content_sha256: { type: "string", pattern: "^[0-9a-f]{64}$" },
      window_contract_sha256: { type: "string", pattern: "^sha256:[0-9a-f]{64}$" },
    },
  },
  OwnerIntradayQuotePayload: {
    type: "object",
    required: [
      "price",
      "base_price",
      "change_from_previous_day",
      "change_percent_from_previous_day",
      "direction",
      "received_at",
      "last_success_at",
      "quote_version",
    ],
    additionalProperties: false,
    properties: {
      price: { type: "string", pattern: "^-?(0|[1-9][0-9]*)(\\.[0-9]{1,8})?$" },
      base_price: { type: "string", pattern: "^-?(0|[1-9][0-9]*)(\\.[0-9]{1,8})?$" },
      change_from_previous_day: { type: "string", pattern: "^-?(0|[1-9][0-9]*)(\\.[0-9]{1,8})?$" },
      change_percent_from_previous_day: { type: "string", pattern: "^-?(0|[1-9][0-9]*)(\\.[0-9]{1,8})?$" },
      direction: { $ref: "#/components/schemas/OwnerIntradayQuoteDirection" },
      received_at: ts,
      last_success_at: ts,
      quote_version: { type: "string", pattern: "^[1-9][0-9]*$" },
    },
  },
  OwnerIntradayQuote: {
    type: "object",
    required: [
      "schema_version",
      "membership_id",
      "instrument_id",
      "venue",
      "currency",
      "generation",
      "session",
      "market_state",
      "freshness",
      "reason_code",
      "quote",
      "next_poll_after_ms",
    ],
    additionalProperties: false,
    properties: {
      schema_version: { type: "integer", const: 1 },
      membership_id: uuid,
      instrument_id: { type: "string", pattern: "^[0-9]{6}\\.KRX$" },
      venue: { type: "string", const: "KRX" },
      currency: { type: "string", const: "KRW" },
      generation: { type: "integer", minimum: 1, maximum: INTRADAY_BIGINT_MAXIMUM },
      session: { anyOf: [{ $ref: "#/components/schemas/OwnerIntradayQuoteSession" }, { type: "null" }] },
      market_state: { $ref: "#/components/schemas/OwnerIntradayQuoteMarketState" },
      freshness: { $ref: "#/components/schemas/OwnerIntradayQuoteFreshness" },
      reason_code: { anyOf: [{ $ref: "#/components/schemas/OwnerIntradayQuoteReasonCode" }, { type: "null" }] },
      quote: { anyOf: [{ $ref: "#/components/schemas/OwnerIntradayQuotePayload" }, { type: "null" }] },
      next_poll_after_ms: { type: "integer", const: 5000 },
    },
  },
  OwnerEquityV2Lifecycle: {
    type: "string",
    enum: [
      "REQUESTED",
      "VALIDATING",
      "BACKFILLING",
      "MATERIALIZING",
      "READY",
      "INSUFFICIENT_HISTORY",
      "FAILED",
      "DISABLED",
    ],
  },
  OwnerEquityV2Policy: {
    type: "object",
    required: [
      "max_active_instruments",
      "active_instruments",
      "remaining_capacity",
      "target_observed_sessions",
      "minimum_observed_sessions",
    ],
    additionalProperties: false,
    properties: {
      max_active_instruments: { type: "integer", minimum: 1 },
      active_instruments: { type: "integer", minimum: 0 },
      remaining_capacity: { type: "integer", minimum: 0 },
      target_observed_sessions: { type: "integer", minimum: 1 },
      minimum_observed_sessions: { type: "integer", minimum: 1 },
    },
  },
  OwnerEquityV2Coverage: {
    type: "object",
    required: [
      "observed_sessions",
      "target_observed_sessions",
      "minimum_observed_sessions",
    ],
    additionalProperties: false,
    properties: {
      observed_sessions: { type: "integer", minimum: 0 },
      target_observed_sessions: { type: "integer", minimum: 1 },
      minimum_observed_sessions: { type: "integer", minimum: 1 },
      first_session: dateStr,
      last_session: dateStr,
    },
  },
  OwnerEquityV2Failure: {
    type: "object",
    required: ["code", "retryable"],
    additionalProperties: false,
    properties: {
      code: { type: "string", pattern: "^[A-Z][A-Z0-9_]{0,63}$" },
      retryable: { type: "boolean" },
    },
  },
  OwnerEquityV2OverlapConflict: {
    type: "object",
    description: "Earliest trading date with differing fields in this incremental job, in open, high, low, close, volume order.",
    additionalProperties: false,
    required: ["session_date", "changed_fields"],
    properties: {
      session_date: dateStr,
      changed_fields: {
        type: "array",
        minItems: 1,
        maxItems: 5,
        uniqueItems: true,
        items: { type: "string", enum: ["open", "high", "low", "close", "volume"] },
      },
    },
  },
  OwnerEquityV2RefreshFailure: {
    type: "object",
    description: "Latest incremental attempt for the next admitted generation failed. READY data remains usable. Omitted after a newer non-failed attempt, successful admission or disable; no retry authority is implied.",
    required: ["code", "requested_through", "failed_at"],
    additionalProperties: false,
    properties: {
      code: { type: "string", pattern: "^[A-Z][A-Z0-9_]{0,63}$" },
      requested_through: dateStr,
      failed_at: ts,
      overlap_failure_count: {
        type: "integer", minimum: 1,
        description: "Failed incremental overlap jobs for this Owner, membership, instrument and next generation. Available on a negotiated membership GET when its latest job failed with this code.",
      },
      first_conflict: {
        $ref: "#/components/schemas/OwnerEquityV2OverlapConflict",
        description: "Available when the latest overlap job recorded conflict details and the Owner requested them.",
      },
    },
  },
  OwnerEquityV2Membership: {
    type: "object",
    required: [
      "id",
      "instrument_id",
      "lifecycle",
      "generation",
      "coverage",
      "requested_at",
      "updated_at",
    ],
    additionalProperties: false,
    properties: {
      id: uuid,
      instrument_id: { type: "string", pattern: "^[0-9]{6}\\.KRX$" },
      lifecycle: { $ref: "#/components/schemas/OwnerEquityV2Lifecycle" },
      generation: { type: "integer", minimum: 0 },
      coverage: { $ref: "#/components/schemas/OwnerEquityV2Coverage" },
      failure: { $ref: "#/components/schemas/OwnerEquityV2Failure" },
      refresh_failure: { $ref: "#/components/schemas/OwnerEquityV2RefreshFailure" },
      requested_at: ts,
      disabled_at: ts,
      updated_at: ts,
    },
  },
  OwnerEquityV2MembershipList: {
    type: "object",
    required: ["policy", "memberships"],
    additionalProperties: false,
    properties: {
      policy: { $ref: "#/components/schemas/OwnerEquityV2Policy" },
      memberships: { type: "array", items: { $ref: "#/components/schemas/OwnerEquityV2Membership" } },
    },
  },
  OwnerEquityV2MembershipStatus: {
    type: "object",
    required: ["policy", "membership"],
    additionalProperties: false,
    properties: {
      policy: { $ref: "#/components/schemas/OwnerEquityV2Policy" },
      membership: { $ref: "#/components/schemas/OwnerEquityV2Membership" },
    },
  },
  OwnerEquityV2Mutation: {
    type: "object",
    required: ["resource", "job_id", "duplicate_active"],
    additionalProperties: false,
    properties: {
      resource: { $ref: "#/components/schemas/OwnerEquityV2Membership" },
      job_id: uuid,
      duplicate_active: { type: "boolean" },
    },
  },
  OwnerEquityV2Snapshot: {
    type: "object",
    required: ["snapshot_id", "as_of", "universe_sha256", "row_count", "published_at"],
    additionalProperties: false,
    properties: {
      snapshot_id: uuid,
      as_of: dateStr,
      universe_sha256: { type: "string", pattern: "^sha256:[0-9a-f]{64}$" },
      row_count: { type: "integer", minimum: 0 },
      published_at: ts,
    },
  },
  OwnerEquityV2Signal: {
    type: "object",
    required: [
      "instrument_id", "generation", "rank", "score", "condition",
      "return_20", "return_60", "return_120",
      "volatility_20", "volatility_60", "volatility_120",
      "max_drawdown_120", "sma_20", "sma_60",
      "average_volume_20", "volume_ratio_20_60", "average_trading_value_20",
    ],
    additionalProperties: false,
    properties: {
      instrument_id: { type: "string", pattern: "^[0-9]{6}\\.KRX$" },
      generation: { type: "integer", minimum: 1 },
      rank: { type: "integer", minimum: 1 },
      score: { type: "number" },
      condition: { $ref: "#/components/schemas/OwnerBetaEquitySignalCondition" },
      return_20: { type: "number" },
      return_60: { type: "number" },
      return_120: { type: "number" },
      volatility_20: { type: "number" },
      volatility_60: { type: "number" },
      volatility_120: { type: "number" },
      max_drawdown_120: { type: "number" },
      sma_20: { type: "number" },
      sma_60: { type: "number" },
      average_volume_20: { type: "number" },
      volume_ratio_20_60: { type: "number" },
      average_trading_value_20: { type: "number" },
    },
  },
  OwnerEquityV2LatestSignals: {
    type: "object",
    required: ["snapshot", "rows", "top5"],
    additionalProperties: false,
    properties: {
      snapshot: { $ref: "#/components/schemas/OwnerEquityV2Snapshot" },
      rows: { type: "array", items: { $ref: "#/components/schemas/OwnerEquityV2Signal" } },
      top5: { type: "array", maxItems: 5, items: { $ref: "#/components/schemas/OwnerEquityV2Signal" } },
    },
  },
  OwnerEquityV2ScreenSignals: {
    type: "object",
    required: ["snapshot", "rows"],
    additionalProperties: false,
    properties: {
      snapshot: { $ref: "#/components/schemas/OwnerEquityV2Snapshot" },
      rows: { type: "array", items: { $ref: "#/components/schemas/OwnerEquityV2Signal" } },
    },
  },
  OwnerEquityV2SignalDetail: {
    type: "object",
    required: ["snapshot", "signal"],
    additionalProperties: false,
    properties: {
      snapshot: { $ref: "#/components/schemas/OwnerEquityV2Snapshot" },
      signal: { $ref: "#/components/schemas/OwnerEquityV2Signal" },
    },
  },
  OwnerEquityV2ChartRange: {
    type: "string",
    enum: ["1m", "3m", "6m", "1y"],
  },
  OwnerEquityV2ChartFreshness: {
    type: "string",
    enum: ["CURRENT", "STALE", "UNVERIFIABLE"],
  },
  OwnerEquityV2ChartPriceSemantics: {
    type: "string",
    enum: ["ORIGINAL_UNADJUSTED"],
  },
  OwnerEquityV2ChartLatest: {
    type: "object",
    required: ["session_date", "close", "change", "change_rate", "volume"],
    additionalProperties: false,
    properties: {
      session_date: dateStr,
      close: { type: "integer", minimum: 1 },
      change: { type: "integer" },
      change_rate: { type: "number" },
      volume: { type: "integer", minimum: 0 },
    },
  },
  OwnerEquityV2ChartBar: {
    type: "object",
    required: ["session_date", "open", "high", "low", "close", "volume", "sma_20", "sma_60"],
    additionalProperties: false,
    properties: {
      session_date: dateStr,
      open: { type: "integer", minimum: 1 },
      high: { type: "integer", minimum: 1 },
      low: { type: "integer", minimum: 1 },
      close: { type: "integer", minimum: 1 },
      volume: { type: "integer", minimum: 0 },
      sma_20: { type: ["number", "null"] },
      sma_60: { type: ["number", "null"] },
    },
  },
  OwnerEquityV2Chart: {
    type: "object",
    required: [
      "snapshot_id", "instrument_id", "generation", "range", "as_of",
      "freshness", "expected_as_of", "price_semantics", "latest", "bars", "warnings",
    ],
    additionalProperties: false,
    properties: {
      snapshot_id: uuid,
      instrument_id: { type: "string", pattern: "^[0-9]{6}\\.KRX$" },
      generation: { type: "integer", minimum: 1 },
      range: { $ref: "#/components/schemas/OwnerEquityV2ChartRange" },
      as_of: dateStr,
      freshness: { $ref: "#/components/schemas/OwnerEquityV2ChartFreshness" },
      expected_as_of: { type: ["string", "null"], format: "date" },
      price_semantics: { $ref: "#/components/schemas/OwnerEquityV2ChartPriceSemantics" },
      latest: { $ref: "#/components/schemas/OwnerEquityV2ChartLatest" },
      bars: {
        type: "array",
        minItems: 1,
        maxItems: 261,
        items: { $ref: "#/components/schemas/OwnerEquityV2ChartBar" },
      },
      warnings: {
        type: "array",
        minItems: 3,
        maxItems: 3,
        items: {
          type: "string",
          enum: ["NOT_REALTIME", "CORPORATE_ACTIONS_NOT_ADJUSTED", "RESEARCH_ONLY"],
        },
      },
    },
  },
  OwnerEquityV2ScreenBody: {
    type: "object",
    additionalProperties: false,
    properties: {
      instrument_ids: {
        type: ["array", "null"],
        uniqueItems: true,
        items: { type: "string", pattern: "^[0-9]{6}\\.KRX$" },
      },
      conditions: {
        type: ["array", "null"],
        uniqueItems: true,
        items: { $ref: "#/components/schemas/OwnerBetaEquitySignalCondition" },
      },
    },
  },
  CandidateDatasetPins: {
    type: "object",
    required: ["universe_snapshot_id", "price", "market_status", "flow", "fundamental", "sector_version_id", "input_identity_sha256"],
    properties: {
      universe_snapshot_id: uuid,
      price: {
        type: "object",
        required: ["dataset_version_id", "curated_version", "manifest_sha256"],
        properties: {
          dataset_version_id: uuid,
          curated_version: { type: "integer", minimum: 1 },
          manifest_sha256: { type: "string", pattern: "^[0-9a-f]{64}$" },
        },
      },
      market_status: { $ref: "#/components/schemas/CandidateSourcePin" },
      flow: { $ref: "#/components/schemas/CandidateSourcePin" },
      fundamental: { $ref: "#/components/schemas/CandidateSourcePin" },
      sector_version_id: uuid,
      input_identity_sha256: { type: "string", pattern: "^[0-9a-f]{64}$" },
    },
  },
  UniverseKey: {
    type: "string",
    enum: ["kospi200", "kosdaq150"],
    description: "Point-in-time candidate universe; omitted API queries default to kospi200.",
  },
  CandidateSourcePin: {
    type: "object",
    required: ["dataset_version_id", "manifest_sha256"],
    properties: {
      dataset_version_id: uuid,
      manifest_sha256: { type: "string", pattern: "^[0-9a-f]{64}$" },
    },
  },
  CandidateScores: {
    type: "object",
    required: ["flow", "fundamental", "technical", "total"],
    properties: {
      flow: { type: ["number", "null"], minimum: 0, maximum: 100 },
      fundamental: { type: ["number", "null"], minimum: 0, maximum: 100 },
      technical: { type: ["number", "null"], minimum: 0, maximum: 100 },
      total: { type: ["number", "null"], minimum: 0, maximum: 100 },
    },
  },
  CandidateCoverage: {
    type: "object",
    required: ["flow", "fundamental", "technical"],
    properties: {
      flow: { type: "number", minimum: 0, maximum: 1 },
      fundamental: { type: "number", minimum: 0, maximum: 1 },
      technical: { type: "number", minimum: 0, maximum: 1 },
    },
  },
  CandidateAnalysis: {
    type: "object",
    required: ["analysis_id", "run_id", "universe", "instrument_id", "sector_code", "fundamental_profile", "eligible", "exclusion_codes", "scores", "coverage", "evidence_strength", "normalization_scope", "factors", "scenarios", "provenance", "content_sha256"],
    properties: {
      analysis_id: uuid,
      run_id: uuid,
      universe: { $ref: "#/components/schemas/UniverseKey" },
      instrument_id: { type: "string", example: "005930.KRX" },
      name: { type: ["string", "null"] },
      sector_code: { type: "string" },
      fundamental_profile: {
        type: "string",
        enum: ["candidate-non-financial-v1", "candidate-financial-v1", "unsupported"],
        description: "Versioned fundamental scoring profile selected for the instrument.",
      },
      eligible: { type: "boolean" },
      exclusion_codes: { type: "array", items: { type: "string" } },
      scores: { $ref: "#/components/schemas/CandidateScores" },
      coverage: { $ref: "#/components/schemas/CandidateCoverage" },
      evidence_strength: { type: "string", enum: ["STRONG", "MODERATE", "WEAK"] },
      rank: { type: ["integer", "null"], minimum: 1 },
      normalization_scope: {
        type: "string",
        enum: ["SECTOR", "UNIVERSE_FALLBACK", "UNAVAILABLE"],
      },
      factors: { type: "object", additionalProperties: true },
      scenarios: {
        type: "object",
        description: "Deterministic upside/neutral/downside trigger records; never probabilities or target prices.",
        additionalProperties: true,
      },
      provenance: { type: "object", additionalProperties: true },
      content_sha256: { type: "string", pattern: "^[0-9a-f]{64}$" },
    },
  },
  CandidateResearchEnvelope: {
    type: "object",
    required: ["state", "as_of", "cutoff_at", "scoring_config", "dataset_pins", "license_attributions", "disclaimer"],
    properties: {
      universe: { anyOf: [{ $ref: "#/components/schemas/UniverseKey" }, { type: "null" }] },
      // Candidate success payloads are row-bearing. A blocked source is an
      // entitlement error, never a BLOCKED+rows success variant.
      state: { type: "string", enum: ["READY", "STALE"] },
      as_of: dateStr,
      cutoff_at: ts,
      scoring_config: {
        type: "object",
        required: ["version", "sha256"],
        properties: {
          version: { type: "string" },
          sha256: { type: "string", pattern: "^[0-9a-f]{64}$" },
        },
      },
      dataset_pins: { $ref: "#/components/schemas/CandidateDatasetPins" },
      license_attributions: {
        type: "array",
        minItems: 1,
        items: { $ref: "#/components/schemas/CandidateLicenseAttribution" },
      },
      disclaimer: { type: "string" },
    },
  },
  CandidateLicenseAttribution: {
    type: "object",
    required: ["source", "dataset_id", "license_ref", "entitlement_id", "contract_reference", "contract_document_sha256"],
    additionalProperties: false,
    properties: {
      source: { type: "string", enum: ["price", "universe", "market_status", "flow", "fundamental", "sector"] },
      dataset_id: { type: "string", pattern: "^krx_[a-z0-9_]+$" },
      license_ref: { type: "string", minLength: 1 },
      entitlement_id: uuid,
      contract_reference: { type: "string", minLength: 1 },
      contract_document_sha256: { type: "string", pattern: "^[0-9a-f]{64}$" },
    },
  },
  CandidateFeed: {
    allOf: [
      { $ref: "#/components/schemas/CandidateResearchEnvelope" },
      {
        type: "object",
        required: ["feed_id", "universe", "published_at", "computation_seq", "items"],
        properties: {
          feed_id: uuid,
          universe: { $ref: "#/components/schemas/UniverseKey" },
          published_at: ts,
          computation_seq: { type: "integer", minimum: 1 },
          items: { type: "array", minItems: 5, maxItems: 5, items: { $ref: "#/components/schemas/CandidateAnalysis" } },
        },
      },
    ],
  },
  StockAnalysisResponse: {
    allOf: [
      { $ref: "#/components/schemas/CandidateResearchEnvelope" },
      {
        type: "object",
        required: ["universe", "analysis"],
        properties: {
          universe: { $ref: "#/components/schemas/UniverseKey" },
          analysis: { $ref: "#/components/schemas/CandidateAnalysis" },
        },
      },
    ],
  },
  ScreenCriteria: {
    type: "object",
    additionalProperties: false,
    properties: {
      universes: { type: "array", minItems: 1, maxItems: 2, uniqueItems: true, items: { $ref: "#/components/schemas/UniverseKey" }, description: "One or both universes; omitted defaults to kospi200." },
      sectors: { type: "array", maxItems: 64, items: { type: "string", maxLength: 32 } },
      evidence_strength: { type: "array", items: { type: "string", enum: ["STRONG", "MODERATE", "WEAK"] } },
      min_total_score: { type: ["number", "null"], minimum: 0, maximum: 100 },
      min_flow_score: { type: ["number", "null"], minimum: 0, maximum: 100 },
      min_fundamental_score: { type: ["number", "null"], minimum: 0, maximum: 100 },
      min_technical_score: { type: ["number", "null"], minimum: 0, maximum: 100 },
    },
  },
  ScreenerQueryBody: {
    type: "object",
    required: ["criteria"],
    additionalProperties: false,
    properties: {
      run_id: { type: ["string", "null"], format: "uuid", description: "Legacy exact single-universe run pin; incompatible with both universes." },
      as_of: dateStr,
      criteria: { $ref: "#/components/schemas/ScreenCriteria" },
      cursor: { type: ["string", "null"], description: "opaque HMAC-signed frozen run-set/universe/decimal-score/instrument cursor (v2; legacy v1 is KOSPI-only)" },
      limit: { type: ["integer", "null"], minimum: 1, maximum: 100, default: 25 },
    },
  },
  ScreenerResult: {
    allOf: [
      { $ref: "#/components/schemas/CandidateResearchEnvelope" },
      {
        type: "object",
        required: ["universes", "run_ids", "items", "next_cursor"],
        properties: {
          universe: { anyOf: [{ $ref: "#/components/schemas/UniverseKey" }, { type: "null" }] },
          universes: { type: "array", minItems: 1, items: { $ref: "#/components/schemas/UniverseKey" } },
          run_id: { type: ["string", "null"], format: "uuid" },
          run_ids: { type: "array", minItems: 1, items: { type: "object", required: ["universe", "run_id"], properties: { universe: { $ref: "#/components/schemas/UniverseKey" }, run_id: uuid } } },
          items: { type: "array", items: { $ref: "#/components/schemas/CandidateAnalysis" } },
          next_cursor: { type: ["string", "null"] },
        },
      },
    ],
  },
  SavedScreenBody: {
    type: "object",
    required: ["name", "criteria"],
    additionalProperties: false,
    properties: {
      name: { type: "string", minLength: 1, maxLength: 80 },
      criteria: { $ref: "#/components/schemas/ScreenCriteria" },
    },
  },
  SavedScreen: {
    type: "object",
    required: ["id", "name", "criteria_schema_version", "criteria", "created_at", "updated_at"],
    properties: {
      id: uuid,
      name: { type: "string" },
      criteria_schema_version: { type: "integer", enum: [1, 2] },
      criteria: { $ref: "#/components/schemas/ScreenCriteria" },
      created_at: ts,
      updated_at: ts,
    },
  },
  SavedScreenList: {
    type: "object",
    required: ["items"],
    properties: { items: { type: "array", items: { $ref: "#/components/schemas/SavedScreen" } } },
  },
  DeleteSavedScreenResult: {
    type: "object",
    required: ["id", "deleted"],
    properties: { id: uuid, deleted: { type: "boolean", const: true } },
  },
  BacktestRun: {
    type: "object",
    required: ["id", "owner_user_id", "can_manage", "strategy_id", "strategy_version", "status"],
    properties: {
      id: uuid,
      owner_user_id: uuid,
      can_manage: { type: "boolean", description: "Whether the current actor may mutate or cancel this run" },
      strategy_id: { type: "string" },
      strategy_version: { type: "string" },
      dataset_version: { type: "string" },
      engine: { type: "string" },
      engine_version: { type: "string" },
      status: { type: "string", enum: ["PENDING", "RUNNING", "SUCCEEDED", "FAILED", "CANCELED"] },
      job_id: { type: ["string", "null"], format: "uuid" },
      config_sha256: { type: "string", pattern: "^[0-9a-f]{64}$" },
      benchmark: { type: ["string", "null"] },
      start_date: { type: ["string", "null"], pattern: "^\\d{4}-\\d{2}-\\d{2}$" },
      end_date: { type: ["string", "null"], pattern: "^\\d{4}-\\d{2}-\\d{2}$" },
      started_at: { type: ["string", "null"], format: "date-time" },
      finished_at: { type: ["string", "null"], format: "date-time" },
      created_at: ts,
      summary: { type: "object", additionalProperties: true },
    },
  },
  BacktestBody: {
    type: "object",
    required: ["strategy_config_id", "dataset_version_id", "start_date", "end_date", "initial_cash", "benchmark", "cost_profile_id", "execution_profile"],
    additionalProperties: false,
    properties: {
      strategy_config_id: uuid,
      dataset_version_id: uuid,
      start_date: dateStr,
      end_date: dateStr,
      initial_cash: {
        type: "object",
        required: ["currency", "amount"],
        additionalProperties: false,
        properties: {
          currency: { type: "string", enum: ["KRW"], description: "KRW first; unsupported currencies are 422 UNSUPPORTED_MARKET_CURRENCY" },
          amount: { type: "string", pattern: "^-?\\d+(\\.\\d+)?$", description: "fixed-point decimal string" },
        },
      },
      benchmark: { type: "string", example: "069500.KRX", description: "member of the fixed Korean ETF v1 universe" },
      cost_profile_id: { type: "string", enum: ["KRX_ETF_DEFAULT", "CUSTOM"], description: "Same identities as an account's profile; CUSTOM is not yet selectable and is rejected rather than substituted" },
      execution_profile: { type: "string", example: "daily-close-next-open@1" },
      robustness: { type: "boolean", default: false },
    },
  },
  Metric: {
    type: "object",
    required: ["metric_key", "metric_value"],
    properties: {
      metric_key: { type: "string" },
      metric_value: { type: "string", description: "decimal string" },
    },
  },
  Artifact: {
    type: "object",
    required: ["id", "run_id", "artifact_type", "row_count", "sha256", "size_bytes", "download_path"],
    properties: {
      id: uuid,
      run_id: uuid,
      artifact_type: { type: "string", enum: ["EQUITY_CURVE", "DRAWDOWN_CURVE", "MONTHLY_RETURNS", "ORDERS", "FILLS", "POSITIONS", "CASH_LEDGER", "FEES", "BENCHMARK"] },
      row_count: { type: "integer" },
      sha256: { type: "string", pattern: "^[0-9a-f]{64}$" },
      size_bytes: { type: "integer" },
      summary: { type: "object", additionalProperties: true },
      download_path: { type: "string", description: "versioned API path; never a filesystem URL" },
    },
  },
  Equity: {
    type: "object",
    required: ["run_id", "artifact", "summary"],
    properties: {
      run_id: uuid,
      artifact: { $ref: "#/components/schemas/Artifact" },
      summary: { type: "object", additionalProperties: true },
    },
  },
  Trade: {
    type: "object",
    required: ["run_id", "artifact_type", "artifact"],
    properties: {
      run_id: uuid,
      artifact_type: { type: "string" },
      artifact: { $ref: "#/components/schemas/Artifact" },
    },
  },
  Compare: {
    type: "object",
    required: ["run_ids", "runs", "deltas"],
    properties: {
      run_ids: { type: "array", items: uuid },
      runs: { type: "array", items: { type: "object", properties: { run_id: uuid, strategy_id: { type: "string" }, status: { type: "string" }, summary: { type: "object" } } } },
      deltas: { type: "object", additionalProperties: { type: "string", description: "decimal string difference" } },
    },
  },
  CompareBody: {
    type: "object",
    required: ["run_ids"],
    additionalProperties: false,
    properties: { run_ids: { type: "array", minItems: 2, items: uuid } },
  },
  Cancel: {
    type: "object",
    required: ["run_id", "status"],
    properties: {
      run_id: uuid,
      job_id: { type: ["string", "null"], format: "uuid" },
      status: { type: "string", enum: ["CANCEL_REQUESTED"] },
    },
  },
  RobustnessSuiteBody: {
    type: "object",
    additionalProperties: false,
    description: "One entry per requested derived-run child; each entry changes exactly one axis (design 9.5). Omitting axes runs the standard adverse/extreme cost-stress pair. A canceled parent run cascades to every child job through the existing cancel route.",
    properties: {
      axes: {
        type: "array",
        minItems: 1,
        maxItems: 25,
        items: {
          type: "object",
          required: ["axis"],
          properties: {
            axis: { type: "string", enum: ["parameter_neighborhood", "cost_stress", "period_split", "walk_forward", "execution_delay", "benchmark_comparison"] },
            parameter: { type: "string" },
            delta: {},
            profile_id: { type: "string" },
            profile_version: { type: "integer" },
            train_end: dateStr,
            validation_end: dateStr,
            window_sessions: { type: "integer" },
            step_sessions: { type: "integer" },
            delay_sessions: { type: "integer" },
            benchmark_id: { type: "string" },
          },
        },
      },
      holdout: {
        type: "object",
        description: "The train/validation boundary a period_split child must never read past (FR-ROB-001).",
        required: ["train_end", "validation_end"],
        properties: { train_end: dateStr, validation_end: dateStr },
      },
    },
  },
  Robustness: {
    type: "object",
    required: ["run_id", "suite_id", "children"],
    properties: {
      run_id: uuid,
      suite_id: uuid,
      children: {
        type: "array",
        items: {
          type: "object",
          required: ["run_id", "job_id", "axis", "status"],
          properties: {
            run_id: uuid,
            job_id: uuid,
            axis: { type: "string" },
            status: { type: "string", enum: ["QUEUED", "RUNNING", "SUCCEEDED", "FAILED", "CANCELED"] },
          },
        },
      },
    },
  },
  Account: {
    type: "object",
    required: ["id", "owner_user_id", "can_manage", "account_type", "name", "currency", "status", "cost_profile_id", "cost_profile_version"],
    properties: {
      id: uuid,
      owner_user_id: uuid,
      can_manage: { type: "boolean", description: "Whether the current actor may change this account" },
      account_type: { type: "string", enum: ["PAPER"], description: "LIVE accounts are Phase 3 Owner-only and never creatable via this route" },
      name: { type: "string" },
      currency: { type: "string", enum: ["KRW"] },
      status: { type: "string", enum: ["ACTIVE", "SUSPENDED", "CLOSED"] },
      initial_cash: { type: ["string", "null"], description: "The opening deposit; current cash is derived from cash_ledger, never cached here" },
      cost_profile_id: { type: "string", enum: ["KRX_ETF_DEFAULT", "CUSTOM"] },
      cost_profile_version: { type: "integer" },
      created_at: ts,
      updated_at: ts,
    },
  },
  NewAccountBody: {
    type: "object",
    required: ["name", "currency", "initial_cash"],
    additionalProperties: false,
    properties: {
      name: { type: "string", minLength: 1 },
      currency: { type: "string", enum: ["KRW"] },
      initial_cash: decimalStr,
      cost_profile_id: { type: "string", enum: ["KRX_ETF_DEFAULT", "CUSTOM"], description: "Defaults to KRX_ETF_DEFAULT; CUSTOM is not yet configurable through this route" },
    },
  },
  BindStrategy: {
    type: "object",
    required: ["account_id", "strategy_config_id", "strategy_id", "strategy_version", "bound_at"],
    properties: {
      account_id: uuid,
      strategy_config_id: uuid,
      strategy_id: { type: "string" },
      strategy_version: { type: "string" },
      bound_at: ts,
    },
  },
  PerformancePoint: {
    type: "object",
    required: ["trading_date", "equity", "cash", "positions_value", "currency", "cash_reconciled"],
    properties: {
      trading_date: dateStr,
      equity: decimalStr,
      cash: decimalStr,
      positions_value: decimalStr,
      currency: { type: "string", enum: ["KRW"] },
      return_pct: { type: ["string", "null"], description: "Day-over-day return, computed on read from ledger-derived equity; absent on the first point" },
      cash_reconciled: { type: "boolean", description: "Whether cash agrees with cash_ledger, the authority, as of this date" },
    },
  },
  Performance: {
    type: "object",
    required: ["account_id", "points", "disclaimer"],
    properties: {
      account_id: uuid,
      points: { type: "array", items: { $ref: "#/components/schemas/PerformancePoint" } },
      disclaimer: { type: "string", description: "Rendered verbatim; Paper results are simulated and never a guarantee of future returns" },
    },
  },
  Lineage: {
    type: "object",
    required: ["account_id", "bindings", "targets"],
    properties: {
      account_id: uuid,
      bindings: {
        type: "array",
        description: "Immutable strategy-binding history; a rebind closes the old row and opens a new one (branching lineage)",
        items: {
          type: "object",
          required: ["strategy_config_id", "strategy_id", "strategy_version", "bound_at", "active"],
          properties: {
            strategy_config_id: uuid,
            strategy_id: { type: "string" },
            strategy_version: { type: "string" },
            bound_at: ts,
            unbound_at: { type: ["string", "null"], format: "date-time" },
            active: { type: "boolean" },
          },
        },
      },
      targets: {
        type: "array",
        description: "Each close(T) computation and the session T+1 it executed at",
        items: {
          type: "object",
          required: ["id", "computed_on", "effective_date", "status"],
          properties: {
            id: uuid,
            computed_on: dateStr,
            effective_date: dateStr,
            status: { type: "string", enum: ["PENDING", "EXECUTED", "SKIPPED"] },
            executed_at: { type: ["string", "null"], format: "date-time" },
          },
        },
      },
    },
  },
  Parity: {
    type: "object",
    required: ["account_id", "as_of", "status", "lineage", "divergences", "fill_model_difference", "warrants_alert"],
    description: "Computed on read, never stored, so it cannot go stale against the lineage it describes.",
    properties: {
      account_id: uuid,
      as_of: dateStr,
      status: { type: "string", enum: ["MATCH", "DIVERGENT", "NOT_COMPARABLE"], description: "NOT_COMPARABLE means the two sides came from different strategy/data/as-of inputs, so no parity claim is meaningful" },
      lineage: { type: "object", additionalProperties: true },
      divergences: { type: "array", items: { type: "object", additionalProperties: true } },
      fill_model_difference: { type: "string", description: "Stated on every report: backtest fills come from the NT engine, Paper fills are modeled at the next raw open plus slippage" },
      warrants_alert: { type: "boolean", description: "True for DIVERGENT and NOT_COMPARABLE (design 15.3 grades a Paper divergence WARNING)" },
    },
  },
  Notification: {
    type: "object",
    required: ["id", "kind", "title", "body", "created_at", "deliveries"],
    description: "One feed row plus every attempt made to deliver it, so an outage is visible to the recipient and not only in the Owner's admin view (FR-RPT-002).",
    properties: {
      id: uuid,
      kind: { type: "string", enum: ["job", "recommendation", "backtest", "alert"] },
      title: { type: "string" },
      body: { type: "string" },
      read_at: { type: ["string", "null"], format: "date-time" },
      created_at: ts,
      deliveries: {
        type: "array",
        items: {
          type: "object",
          required: ["channel", "status"],
          properties: {
            channel: { type: "string", enum: ["web", "email", "admin"] },
            status: { type: "string", enum: ["SUCCESS", "FAILED"] },
            error_detail: { type: "string", description: "present only on FAILED; a recorded outage is never silent" },
          },
        },
      },
    },
  },
  BindStrategyBody: {
    type: "object",
    required: ["strategy_config_id"],
    additionalProperties: false,
    properties: { strategy_config_id: uuid },
  },
  OwnerBetaPaperConsentBody: {
    type: "object",
    required: ["opt_in", "expected_epoch"],
    additionalProperties: false,
    properties: {
      opt_in: { type: "boolean" },
      expected_epoch: { type: "integer", format: "int64", minimum: 0, maximum: INTRADAY_BIGINT_MAXIMUM },
    },
  },
  OwnerBetaPaperPreviewBody: {
    type: "object",
    required: ["recommendation_run_id", "expected_epoch"],
    additionalProperties: false,
    properties: {
      recommendation_run_id: {
        type: "string",
        format: "uuid",
        pattern: "^(?!00000000-0000-0000-0000-000000000000$)[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$",
      },
      expected_epoch: { type: "integer", format: "int64", minimum: 0, maximum: INTRADAY_BIGINT_MAXIMUM },
    },
  },
  OwnerBetaPaperApplyBody: {
    type: "object",
    required: ["preview_token", "expected_epoch"],
    additionalProperties: false,
    properties: {
      preview_token: { type: "string", pattern: "^[0-9a-f]{64}$" },
      expected_epoch: { type: "integer", format: "int64", minimum: 0, maximum: INTRADAY_BIGINT_MAXIMUM },
    },
  },
  OwnerBetaPaperDailyPins: {
    type: "object",
    required: ["admission_sha256", "content_sha256", "manifest_sha256", "policy_sha256"],
    additionalProperties: false,
    properties: {
      admission_sha256: { type: "string", pattern: "^sha256:[0-9a-f]{64}$" },
      content_sha256: { type: "string", pattern: "^sha256:[0-9a-f]{64}$" },
      manifest_sha256: { type: "string", pattern: "^sha256:[0-9a-f]{64}$" },
      policy_sha256: { type: "string", pattern: "^sha256:[0-9a-f]{64}$" },
    },
  },
  OwnerBetaPaperTargetWeight: {
    type: "object",
    required: ["instrument_id", "weight"],
    additionalProperties: false,
    properties: { instrument_id: { type: "string" }, weight: decimalStr },
  },
  OwnerBetaPaperLineage: {
    type: "object",
    required: [
      "recommendation_run_id", "strategy_config_id", "signal_date", "effective_session",
      "control_epoch", "config_epoch", "daily_activation_epoch", "cohort_sha256", "daily_pins",
      "factor_snapshot_sha256", "target_snapshot_sha256", "signal_allocation_sha256", "target_weights",
    ],
    additionalProperties: false,
    properties: {
      recommendation_run_id: uuid,
      strategy_config_id: uuid,
      signal_date: dateStr,
      effective_session: dateStr,
      control_epoch: { type: "integer", format: "int64", minimum: 0 },
      config_epoch: { type: "integer", format: "int64", minimum: 0 },
      daily_activation_epoch: { type: "integer", format: "int64", minimum: 0 },
      cohort_sha256: { type: "string", pattern: "^sha256:[0-9a-f]{64}$" },
      daily_pins: { $ref: "#/components/schemas/OwnerBetaPaperDailyPins" },
      factor_snapshot_sha256: { type: "string", pattern: "^sha256:[0-9a-f]{64}$" },
      target_snapshot_sha256: { type: "string", pattern: "^sha256:[0-9a-f]{64}$" },
      signal_allocation_sha256: { type: "string", pattern: "^sha256:[0-9a-f]{64}$" },
      target_weights: { type: "array", items: { $ref: "#/components/schemas/OwnerBetaPaperTargetWeight" } },
    },
  },
  OwnerBetaPaperObservedPrice: {
    type: "object",
    required: ["instrument_id", "session_date", "observed_at"],
    additionalProperties: false,
    properties: { instrument_id: { type: "string" }, session_date: dateStr, observed_at: ts },
  },
  OwnerBetaPaperCalculationResult: {
    type: "object",
    required: [
      "schema", "target_snapshot_sha256", "signal_allocation_sha256", "plan_status", "no_trade_reasons",
      "equity", "cash_before", "available_cash", "leftover_cash", "buy_notional", "sell_notional",
      "explicit_fees", "informational_slippage", "decisions", "orders", "cost_profile_id",
      "cost_profile_version", "price_observations",
    ],
    additionalProperties: false,
    properties: {
      schema: { type: "string", const: "owner-beta-paper-preview-result-v1" },
      target_snapshot_sha256: { type: "string", pattern: "^sha256:[0-9a-f]{64}$" },
      signal_allocation_sha256: { type: "string", pattern: "^sha256:[0-9a-f]{64}$" },
      plan_status: { type: "string", enum: ["REBALANCE", "NO_TRADE"] },
      no_trade_reasons: { type: "array", items: { type: "string", pattern: "^[A-Z][A-Z0-9_]{0,63}$" } },
      equity: decimalStr,
      cash_before: decimalStr,
      available_cash: decimalStr,
      leftover_cash: decimalStr,
      buy_notional: decimalStr,
      sell_notional: decimalStr,
      explicit_fees: decimalStr,
      informational_slippage: decimalStr,
      decisions: { type: "array", items: { $ref: "#/components/schemas/RebalancePreviewDecision" } },
      orders: { type: "array", items: { $ref: "#/components/schemas/RebalancePreviewOrder" } },
      cost_profile_id: { type: "string" },
      cost_profile_version: { type: "integer", minimum: 1 },
      price_observations: { type: "array", items: { $ref: "#/components/schemas/OwnerBetaPaperObservedPrice" } },
    },
  },
  OwnerBetaPaperPreviewError: {
    type: "object",
    required: ["code"],
    additionalProperties: false,
    properties: { code: { type: "string", pattern: "^[A-Z][A-Z0-9_]{0,63}$" } },
  },
  OwnerBetaPaperPreview: {
    type: "object",
    required: [
      "schema", "preview_id", "job_id", "account_id", "status", "signal_date", "effective_session",
      "control_epoch", "config_epoch", "daily_activation_epoch", "lineage", "preview_token",
      "cost_profile_id", "cost_profile_version", "result", "error", "created_at", "started_at",
      "completed_at", "applied_at", "updated_at",
    ],
    additionalProperties: false,
    properties: {
      schema: { type: "string", const: "owner-beta-paper-preview-v1" },
      preview_id: uuid,
      job_id: uuid,
      account_id: uuid,
      status: { type: "string", enum: ["PENDING", "RUNNING", "READY", "FAILED", "APPLIED"] },
      signal_date: dateStr,
      effective_session: dateStr,
      control_epoch: { type: "integer", format: "int64", minimum: 0 },
      config_epoch: { type: "integer", format: "int64", minimum: 0 },
      daily_activation_epoch: { type: "integer", format: "int64", minimum: 0 },
      lineage: { $ref: "#/components/schemas/OwnerBetaPaperLineage" },
      preview_token: { type: ["string", "null"], pattern: "^[0-9a-f]{64}$" },
      cost_profile_id: { type: ["string", "null"] },
      cost_profile_version: { type: ["integer", "null"], minimum: 1 },
      result: { anyOf: [{ $ref: "#/components/schemas/OwnerBetaPaperCalculationResult" }, { type: "null" }] },
      error: { anyOf: [{ $ref: "#/components/schemas/OwnerBetaPaperPreviewError" }, { type: "null" }] },
      created_at: ts,
      started_at: { type: ["string", "null"], format: "date-time" },
      completed_at: { type: ["string", "null"], format: "date-time" },
      applied_at: { type: ["string", "null"], format: "date-time" },
      updated_at: ts,
    },
  },
  OwnerBetaPaperSessionSummary: {
    type: "object",
    required: [
      "pending_target_id", "effective_session", "state", "settlement_kind", "reason_code",
      "source_original_retrieved_at", "input_admitted_at", "usable_at", "settled_at", "valued_at",
    ],
    additionalProperties: false,
    properties: {
      pending_target_id: uuid,
      effective_session: dateStr,
      state: { type: "string", enum: ["PENDING", "WAITING_PRICE", "WAITING_ADMISSION", "HELD", "BLOCKED", "RECOVERY_REQUIRED", "SETTLED_TRADE", "SETTLED_NO_TRADE", "VALUED"] },
      settlement_kind: { type: ["string", "null"], enum: ["TRADE", "NO_TRADE", null] },
      reason_code: { type: ["string", "null"], pattern: "^[A-Z][A-Z0-9_]{0,63}$" },
      source_original_retrieved_at: { type: ["string", "null"], format: "date-time" },
      input_admitted_at: { type: ["string", "null"], format: "date-time" },
      usable_at: { type: ["string", "null"], format: "date-time" },
      settled_at: { type: ["string", "null"], format: "date-time" },
      valued_at: { type: ["string", "null"], format: "date-time" },
    },
  },
  OwnerBetaPaperState: {
    type: "object",
    required: [
      "schema", "state", "account_id", "strategy_config_id", "strategy_id", "strategy_version",
      "control_epoch", "consent_present", "daily_cohort_sha256", "process_binding_sha256", "sessions",
    ],
    additionalProperties: false,
    properties: {
      schema: { type: "string", const: "owner-beta-paper-state-v1" },
      state: { type: "string", enum: ["DISABLED", "UNBOUND", "OFF", "ENABLED", "DRAINING", "RESTORED_OFF", "BLOCKED"] },
      account_id: { type: ["string", "null"], format: "uuid" },
      strategy_config_id: { type: ["string", "null"], format: "uuid" },
      strategy_id: { type: ["string", "null"] },
      strategy_version: { type: ["string", "null"] },
      control_epoch: { type: ["integer", "null"], format: "int64", minimum: 0 },
      consent_present: { type: "boolean" },
      daily_cohort_sha256: { type: ["string", "null"], pattern: "^sha256:[0-9a-f]{64}$" },
      process_binding_sha256: { type: ["string", "null"], pattern: "^sha256:[0-9a-f]{64}$" },
      sessions: { type: "array", maxItems: 20, items: { $ref: "#/components/schemas/OwnerBetaPaperSessionSummary" } },
    },
  },
  OwnerBetaPaperConsent: {
    type: "object",
    required: ["schema", "account_id", "event_id", "control_epoch", "opt_in", "consent_present", "replayed"],
    additionalProperties: false,
    properties: {
      schema: { type: "string", const: "owner-beta-paper-consent-v1" },
      account_id: uuid,
      event_id: uuid,
      control_epoch: { type: "integer", format: "int64", minimum: 0 },
      opt_in: { type: "boolean" },
      consent_present: { type: "boolean" },
      replayed: { type: "boolean" },
    },
  },
  OwnerBetaPaperApply: {
    type: "object",
    required: ["schema", "preview_id", "pending_target_id", "lineage_id", "effective_session", "control_epoch", "status", "replayed"],
    additionalProperties: false,
    properties: {
      schema: { type: "string", const: "owner-beta-paper-apply-v1" },
      preview_id: uuid,
      pending_target_id: uuid,
      lineage_id: uuid,
      effective_session: dateStr,
      control_epoch: { type: "integer", format: "int64", minimum: 0 },
      status: { type: "string", const: "APPLIED" },
      replayed: { type: "boolean" },
    },
  },
  OwnerBetaPaperSessionAmounts: {
    type: "object",
    required: ["cash_after", "valuation_cash", "positions_value", "equity"],
    additionalProperties: false,
    properties: {
      cash_after: { type: ["string", "null"], pattern: "^-?\\d+(\\.\\d+)?$" },
      valuation_cash: { type: ["string", "null"], pattern: "^-?\\d+(\\.\\d+)?$" },
      positions_value: { type: ["string", "null"], pattern: "^-?\\d+(\\.\\d+)?$" },
      equity: { type: ["string", "null"], pattern: "^-?\\d+(\\.\\d+)?$" },
    },
  },
  OwnerBetaPaperOrderReference: {
    type: "object",
    required: ["order_ref", "fill_ref"],
    additionalProperties: false,
    properties: { order_ref: uuid, fill_ref: uuid },
  },
  OwnerBetaPaperComparison: {
    type: "object",
    required: ["disposition", "reason"],
    additionalProperties: false,
    properties: {
      disposition: { type: "string", enum: ["PRICE_RETURN_ONLY", "NOT_COMPARABLE"] },
      reason: { type: "string" },
    },
  },
  OwnerBetaPaperSessionDetail: {
    type: "object",
    required: [
      "schema", "pending_target_id", "signal_date", "effective_session", "state", "processing_origin",
      "lineage", "source_original_retrieved_at", "input_admitted_at", "usable_at", "settled_at", "valued_at",
      "settlement_kind", "reason_code", "amounts", "order_references", "comparison",
    ],
    additionalProperties: false,
    properties: {
      schema: { type: "string", const: "owner-beta-paper-session-v1" },
      pending_target_id: uuid,
      signal_date: dateStr,
      effective_session: dateStr,
      state: { type: "string", enum: ["PENDING", "WAITING_PRICE", "WAITING_ADMISSION", "HELD", "BLOCKED", "RECOVERY_REQUIRED", "SETTLED_TRADE", "SETTLED_NO_TRADE", "VALUED"] },
      processing_origin: { type: "string", enum: ["MANUAL", "AUTO", "RECOVERY"] },
      lineage: { $ref: "#/components/schemas/OwnerBetaPaperLineage" },
      source_original_retrieved_at: { type: ["string", "null"], format: "date-time" },
      input_admitted_at: { type: ["string", "null"], format: "date-time" },
      usable_at: { type: ["string", "null"], format: "date-time" },
      settled_at: { type: ["string", "null"], format: "date-time" },
      valued_at: { type: ["string", "null"], format: "date-time" },
      settlement_kind: { type: ["string", "null"], enum: ["TRADE", "NO_TRADE", null] },
      reason_code: { type: ["string", "null"], pattern: "^[A-Z][A-Z0-9_]{0,63}$" },
      amounts: { $ref: "#/components/schemas/OwnerBetaPaperSessionAmounts" },
      order_references: { type: "array", items: { $ref: "#/components/schemas/OwnerBetaPaperOrderReference" } },
      comparison: { $ref: "#/components/schemas/OwnerBetaPaperComparison" },
    },
  },
  RebalancePreviewBody: {
    type: "object",
    required: ["recommendation_run_id"],
    additionalProperties: false,
    properties: { recommendation_run_id: uuid },
  },
  ApplyRebalancePreviewBody: {
    type: "object",
    required: ["preview_token"],
    additionalProperties: false,
    properties: {
      preview_token: { type: "string", pattern: "^[0-9a-f]{64}$" },
    },
  },
  RebalancePreviewLineage: {
    type: "object",
    required: [
      "account_id",
      "recommendation_run_id",
      "target_portfolio_id",
      "strategy_config_id",
      "dataset_version_id",
      "curated_version",
      "dataset_manifest_sha256",
      "account_state_version",
      "account_state_sha256",
      "target_portfolio_sha256",
    ],
    additionalProperties: false,
    properties: {
      account_id: uuid,
      recommendation_run_id: uuid,
      target_portfolio_id: uuid,
      strategy_config_id: uuid,
      dataset_version_id: uuid,
      curated_version: { type: "integer", minimum: 0 },
      dataset_manifest_sha256: { type: "string", pattern: "^[0-9a-f]{64}$" },
      account_state_version: { type: "integer", format: "int64", minimum: 0 },
      account_state_sha256: { type: "string", pattern: "^[0-9a-f]{64}$" },
      target_portfolio_sha256: { type: "string", pattern: "^[0-9a-f]{64}$" },
    },
  },
  RebalancePreviewDecision: {
    type: "object",
    required: [
      "instrument_id",
      "current_quantity",
      "current_value",
      "current_weight",
      "target_value",
      "target_weight",
      "delta_value",
      "action",
      "skip_reason",
    ],
    additionalProperties: false,
    properties: {
      instrument_id: { type: "string", example: "069500.KRX" },
      current_quantity: decimalStr,
      current_value: decimalStr,
      current_weight: decimalStr,
      target_value: decimalStr,
      target_weight: decimalStr,
      delta_value: decimalStr,
      action: { type: "string", enum: ["BUY", "SELL", "SKIP"] },
      skip_reason: {
        type: ["string", "null"],
        enum: [
          "BELOW_REBALANCE_THRESHOLD",
          "BELOW_MIN_TRADE",
          "NO_AVAILABLE_CASH",
          "NO_AFFORDABLE_LOT",
          null,
        ],
      },
    },
  },
  RebalancePreviewOrder: {
    type: "object",
    required: [
      "instrument_id",
      "side",
      "quantity",
      "raw_price",
      "estimated_execution_price",
      "notional",
      "commission",
      "tax",
      "informational_slippage",
    ],
    additionalProperties: false,
    properties: {
      instrument_id: { type: "string", example: "069500.KRX" },
      side: { type: "string", enum: ["BUY", "SELL"] },
      quantity: decimalStr,
      raw_price: decimalStr,
      estimated_execution_price: decimalStr,
      notional: decimalStr,
      commission: decimalStr,
      tax: decimalStr,
      informational_slippage: decimalStr,
    },
  },
  RebalancePreviewResult: {
    type: "object",
    required: [
      "schema_version",
      "price_basis",
      "price_date",
      "proposed_effective_date",
      "equity",
      "cash_before",
      "available_cash",
      "leftover_cash",
      "buy_notional",
      "sell_notional",
      "explicit_fees",
      "informational_slippage",
      "decisions",
      "orders",
      "warning_code",
      "lineage",
    ],
    additionalProperties: false,
    properties: {
      schema_version: { type: "integer", const: 1 },
      price_basis: { type: "string", const: "RECOMMENDATION_CLOSE" },
      price_date: dateStr,
      proposed_effective_date: dateStr,
      equity: decimalStr,
      cash_before: decimalStr,
      available_cash: decimalStr,
      leftover_cash: decimalStr,
      buy_notional: decimalStr,
      sell_notional: decimalStr,
      explicit_fees: decimalStr,
      informational_slippage: decimalStr,
      decisions: { type: "array", items: { $ref: "#/components/schemas/RebalancePreviewDecision" } },
      orders: { type: "array", items: { $ref: "#/components/schemas/RebalancePreviewOrder" } },
      warning_code: { type: "string", const: "INDICATIVE_NEXT_OPEN_REPLAN_REQUIRED" },
      lineage: { $ref: "#/components/schemas/RebalancePreviewLineage" },
    },
  },
  RebalancePreviewError: {
    type: "object",
    required: ["code", "message"],
    additionalProperties: false,
    properties: {
      code: { type: "string" },
      message: { type: "string" },
    },
  },
  RebalancePreview: {
    type: "object",
    required: [
      "id",
      "account_id",
      "recommendation_run_id",
      "target_portfolio_id",
      "strategy_config_id",
      "job_id",
      "status",
      "price_basis",
      "price_date",
      "proposed_effective_date",
      "dataset_version_id",
      "dataset_manifest_sha256",
      "target_portfolio_sha256",
      "preview_token",
      "created_at",
      "started_at",
      "completed_at",
      "applied_at",
      "updated_at",
    ],
    additionalProperties: false,
    properties: {
      id: uuid,
      account_id: uuid,
      recommendation_run_id: uuid,
      target_portfolio_id: uuid,
      strategy_config_id: uuid,
      job_id: uuid,
      status: { type: "string", enum: ["PENDING", "RUNNING", "READY", "FAILED", "APPLIED"] },
      price_basis: { type: "string", const: "RECOMMENDATION_CLOSE" },
      price_date: dateStr,
      proposed_effective_date: { type: ["string", "null"], pattern: "^\\d{4}-\\d{2}-\\d{2}$" },
      dataset_version_id: uuid,
      dataset_manifest_sha256: { type: "string", pattern: "^[0-9a-f]{64}$" },
      target_portfolio_sha256: { type: "string", pattern: "^[0-9a-f]{64}$" },
      preview_token: { type: ["string", "null"], pattern: "^[0-9a-f]{64}$" },
      result: { $ref: "#/components/schemas/RebalancePreviewResult" },
      error: { $ref: "#/components/schemas/RebalancePreviewError" },
      created_at: ts,
      started_at: { type: ["string", "null"], format: "date-time" },
      completed_at: { type: ["string", "null"], format: "date-time" },
      applied_at: { type: ["string", "null"], format: "date-time" },
      updated_at: ts,
    },
  },
  AppliedRebalancePreview: {
    type: "object",
    required: ["preview_id", "pending_target_id", "effective_date", "source_kind", "status"],
    additionalProperties: false,
    properties: {
      preview_id: uuid,
      pending_target_id: uuid,
      effective_date: dateStr,
      source_kind: { type: "string", const: "MANUAL_RECOMMENDATION" },
      status: { type: "string", const: "APPLIED" },
    },
  },
  Order: {
    type: "object",
    required: ["id", "order_ref", "instrument_id", "side", "quantity", "status"],
    properties: {
      id: uuid,
      order_ref: { type: "string" },
      instrument_id: { type: "string" },
      side: { type: "string", enum: ["BUY", "SELL"] },
      quantity: { type: "string", description: "decimal string (scale 4)" },
      price: { type: ["string", "null"] },
      status: { type: "string" },
      submitted_at: { type: ["string", "null"], format: "date-time" },
      created_at: ts,
    },
  },
  Position: {
    type: "object",
    required: ["instrument_id", "quantity"],
    properties: {
      instrument_id: { type: "string" },
      quantity: { type: "string" },
      avg_price: { type: ["string", "null"] },
      updated_at: ts,
    },
  },
  EquityPoint: {
    type: "object",
    required: ["trading_date", "equity", "cash", "positions_value", "currency", "cash_reconciled"],
    properties: {
      trading_date: dateStr,
      equity: { type: "string" },
      cash: { type: "string" },
      positions_value: { type: "string" },
      currency: { type: "string" },
      cash_reconciled: { type: "boolean", description: "Whether cash agrees with cash_ledger, the authority, as of this date" },
    },
  },
  AdminDataset: {
    type: "object",
    required: ["id", "dataset_id", "version", "status"],
    properties: {
      id: uuid,
      dataset_id: { type: "string" },
      version: { type: "string" },
      status: { type: "string", enum: ["READY", "WARNING", "BLOCKED"] },
      manifest_sha256: { type: "string", pattern: "^[0-9a-f]{64}$" },
      created_at: ts,
      blocking_issues: {
        type: "array",
        items: { type: "object", properties: { issue_code: { type: "string" }, severity: { type: "string" }, detail: { type: "object" } } },
      },
    },
  },
  DatasetVerdict: {
    type: "object",
    required: ["dataset_id", "version", "status", "verdict", "reason"],
    properties: {
      dataset_id: { type: "string" },
      version: { type: "string" },
      status: { type: "string" },
      verdict: { type: "string" },
      reason: { type: "string" },
    },
  },
  Job: {
    type: "object",
    required: ["id", "job_type", "status"],
    properties: {
      id: uuid,
      job_type: { type: "string" },
      status: { type: "string", enum: ["QUEUED", "RUNNING", "SUCCEEDED", "FAILED", "CANCELED"] },
      priority: { type: "integer" },
      idempotency_key: { type: ["string", "null"] },
      attempt_count: { type: "integer" },
      created_at: ts,
      started_at: { type: ["string", "null"], format: "date-time" },
      finished_at: { type: ["string", "null"], format: "date-time" },
      error_code: { type: ["string", "null"] },
      error_message: { type: ["string", "null"] },
    },
  },
  Worker: {
    type: "object",
    required: ["worker_id", "active_job_count"],
    properties: {
      worker_id: { type: "string" },
      last_heartbeat_at: { type: ["string", "null"], format: "date-time" },
      active_job_count: { type: "integer" },
    },
  },
  AuditEntry: {
    type: "object",
    required: ["id", "action", "actor_role", "created_at"],
    properties: {
      id: uuid,
      action: { type: "string" },
      actor_role: { type: "string" },
      actor_user_id: { type: ["string", "null"], format: "uuid" },
      target_type: { type: ["string", "null"] },
      target_id: { type: ["string", "null"] },
      reason: { type: ["string", "null"] },
      correlation_id: { type: ["string", "null"] },
      created_at: ts,
    },
  },
  LicensingStatus: {
    type: "object",
    required: ["as_of", "datasets"],
    properties: {
      as_of: dateStr,
      datasets: {
        type: "array",
        items: {
          type: "object",
          required: ["dataset_id", "use_kind", "state", "covered"],
          properties: {
            dataset_id: { type: "string" },
            use_kind: { type: "string" },
            state: { type: "string", enum: ["PENDING", "ACTIVE", "EXPIRED", "REVOKED"] },
            effective_from: { type: ["string", "null"], pattern: "^\\d{4}-\\d{2}-\\d{2}$" },
            effective_until: { type: ["string", "null"], pattern: "^\\d{4}-\\d{2}-\\d{2}$" },
            covered: { type: "boolean" },
          },
        },
      },
    },
  },
  Session: {
    type: "object",
    required: [
      "user_id",
      "role",
      "expires_at_secs",
      "owner_beta_access_mode",
      "owner_beta_paper_mode",
    ],
    properties: {
      user_id: { type: "string", format: "uuid" },
      role: { type: "string", enum: ["owner", "member"] },
      expires_at_secs: { type: "integer" },
      auth_time_secs: { type: "integer" },
      owner_beta_access_mode: { type: "string", enum: ["disabled", "owner_only"] },
      owner_beta_paper_mode: { type: "string", enum: ["disabled", "enabled"] },
      owner_beta_paper_off_consent_enabled: { type: "boolean" },
      owner_vts_paper_balance_enabled: { type: "boolean", description: "True only for the configured Owner session when the private VTS balance service is enabled." },
    },
  },
  OwnerVtsPaperBalance: {
    type: "object",
    required: ["state", "source", "lastSuccess"],
    additionalProperties: false,
    properties: {
      state: { type: "string", enum: ["current", "stale", "unavailable"] },
      source: { type: "string", enum: ["fixture", "kis-vts"] },
      lastSuccess: {
        oneOf: [
          { type: "null" },
          {
            type: "object",
            required: ["observedAt", "depositKrw", "holdings"],
            additionalProperties: false,
            properties: {
              observedAt: { type: "string", format: "date-time", pattern: "^\\d{4}-\\d{2}-\\d{2}T.*(?:Z|[+-]\\d{2}:\\d{2})$" },
              depositKrw: { type: "string", pattern: "^(?:0|-[1-9][0-9]*|[1-9][0-9]*)$" },
              holdings: {
                type: "array",
                maxItems: 200,
                items: {
                  type: "object",
                  required: ["code", "name", "quantity", "orderableQuantity"],
                  additionalProperties: false,
                  properties: {
                    code: { type: "string", pattern: "^[A-Za-z0-9]{6}$" },
                    name: { type: "string", maxLength: 80 },
                    quantity: { type: "string", pattern: "^(?:0|[1-9][0-9]*)$" },
                    orderableQuantity: { type: "string", pattern: "^(?:0|[1-9][0-9]*)$" },
                  },
                },
              },
            },
          },
        ],
        description: "Must be present for every state; unavailable requires null and current/stale require a full snapshot.",
      },
    },
  },
  EmptyBody: { type: "object", additionalProperties: false },
};

function build() {
  const paths = {};
  for (const route of ROUTES) {
    const [method, path] = route;
    paths[path] = paths[path] || {};
    paths[path][method.toLowerCase()] = operation(route);
  }

  const responses = {};
  for (const code of ["400", "401", "403", "404", "409", "413", "422", "429", "500", "501", "503"]) {
    responses[`Error${code}`] = {
      description: `${code} typed error envelope`,
      content: {
        "application/json": { schema: ENVELOPE },
      },
    };
  }

  return {
    openapi: "3.1.0",
    info: {
      title: "Lagrange Station API",
      version: "1.0.0",
      description:
        "Versioned REST/OpenAPI contract for Lagrange Station. Common rules (design §12.1): `/api/v1` prefix, JSON bodies, cursor pagination, `X-Request-Id` correlation in/out, the typed `{error:{code,message,request_id,details?}}` envelope, and Idempotency-Key on every mutating route. No database/NT/provider models leak into payloads.",
    },
    servers: [{ url: "/" }],
    tags: [
      { name: "auth", description: "Session, CSRF, and Owner step-up" },
      { name: "strategies", description: "Strategy catalog and schema-bound user configs" },
      { name: "recommendations", description: "Recommendation runs (entitlement-gated)" },
      { name: "research", description: "Owner-only equity price/volume research signals" },
      { name: "candidates", description: "Common point-in-time stock research feed" },
      { name: "stocks", description: "Point-in-time deep stock analysis" },
      { name: "screener", description: "Candidate screening and actor-owned saved criteria" },
      { name: "backtests", description: "Backtest orchestration and results" },
      { name: "paper", description: "Paper accounts and ledger views" },
      { name: "admin", description: "Owner-only operational surface (audited)" },
      { name: "licensing", description: "KR data entitlement status" },
      { name: "artifacts", description: "Authorized result artifacts" },
    ],
    paths,
    components: {
      schemas: SCHEMAS,
      responses,
      securitySchemes: {
        sessionCookie: {
          type: "apiKey",
          in: "cookie",
          name: "__Host-lagrange_session",
          description: "Opaque first-party session cookie issued by the auth router",
        },
      },
    },
    security: [{ sessionCookie: [] }],
  };
}

export { ROUTES, ERROR_CODES, build };
