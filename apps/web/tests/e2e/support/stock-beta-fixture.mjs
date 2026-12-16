import { createHash } from "node:crypto";

const MEMBERSHIPS_PATH = "/api/v1/research/owner-beta/equity-universe-v2/memberships";
const MEMBERSHIP_ADVANCE_PATH = "/__test/stock-beta/membership-advance";
const LATEST_PATH = "/api/v1/research/owner-beta/equity-universe-v2/signals/latest";
const SCREEN_PATH = "/api/v1/research/owner-beta/equity-universe-v2/signals/screen";
const DETAIL_PATH = "/api/v1/research/owner-beta/equity-universe-v2/signals/instruments";
const DAILY_BASE_PATH = "/api/v1/research/owner-beta/equity-universe-v2/daily";
const DAILY_STATE_PATH = `${DAILY_BASE_PATH}/state`;
const DAILY_SETTINGS_PATH = `${DAILY_BASE_PATH}/settings`;
const DAILY_PUBLICATIONS_PATH = `${DAILY_BASE_PATH}/publications`;
const DAILY_SESSION_DATE = "2026-12-16";
const DAILY_PRIOR_SESSION_DATE = "2026-12-15";
const DAILY_CUTOFF_AT = "2026-12-16T09:30:00Z";
const DAILY_PUBLISHED_AT = "2026-12-16T07:45:00Z";
const DAILY_PRIOR_PUBLISHED_AT = "2026-12-15T07:45:00Z";
const DAILY_FACTOR_VERSION = "owner-equity-v2-price-volume-factors-v1";
const DAILY_RULE_VERSION = "owner-equity-daily-v1";
const DAILY_WAITING_REASONS = new Set([
  "evaluation_pending",
  "ready_bars_pending",
  "snapshot_missing",
  "snapshot_generation_mismatch",
  "snapshot_version_unsupported",
  "snapshot_verification_failed",
]);
export const DAILY_PUB_BCF_ID = "00000000-0000-4000-8000-000000008001";
export const DAILY_PUB_ZERO_ID = "00000000-0000-4000-8000-000000008002";
export const DAILY_PUB_PRIOR_ID = "00000000-0000-4000-8000-000000008003";
export const DAILY_PUB_RACE_A_ID = "00000000-0000-4000-8000-000000008011";
export const DAILY_PUB_RACE_B_ID = "00000000-0000-4000-8000-000000008012";
export const DAILY_PUB_SCALE_1_ID = "00000000-0000-4000-8000-000000008021";
export const DAILY_PUB_SCALE_100_ID = "00000000-0000-4000-8000-000000008022";
const BASE_TIME = "2026-08-30T06:00:00Z";
const AS_OF = "2026-08-28";
const UPDATED_AS_OF = "2026-08-31";
const SESSION_COUNT = 261;
const CHART_RANGES = ["1m", "3m", "6m", "1y"];
const CHART_CHANGES = [80, -50, 0, 120, -90, 45, -35, 0, 60, -70, 25];
const JOB_ID = "00000000-0000-4000-8000-000000000701";
const REQUEST_ID = "request-synthetic-stock-beta-v2";
const MEMBERSHIP_LIFECYCLES = new Set([
  "REQUESTED",
  "VALIDATING",
  "BACKFILLING",
  "MATERIALIZING",
  "READY",
  "INSUFFICIENT_HISTORY",
  "FAILED",
  "DISABLED",
]);
const NEXT_MEMBERSHIP_LIFECYCLE = {
  REQUESTED: "VALIDATING",
  VALIDATING: "BACKFILLING",
  BACKFILLING: "MATERIALIZING",
  MATERIALIZING: "READY",
};

function createDailyRuntime(scenario = {}) {
  const mode = typeof scenario.stockBetaDaily === "string" ? scenario.stockBetaDaily : "off";
  const entitlementExpired = scenario.stockBetaDailyEntitlement === "expired";
  const base = {
    counters: {
      detailGets: 0,
      detailGetsById: new Map(),
      instrumentDetailGets: 0,
      otherDailyWrites: 0,
      publicationsGets: 0,
      settingsPuts: 0,
      stateGets: 0,
    },
    enabled: false,
    entitlementExpired,
    idempotencyReceipts: new Map(),
    latestPublicationId: null,
    publications: new Map(),
    publishOnEnable: false,
    status: "off",
    waitingReason: null,
  };

  const addPublications = (list) => {
    for (const publication of list) {
      base.publications.set(publication.publication_id, publication);
    }
  };

  if (mode === "off_then_publish_bcf") {
    base.publishOnEnable = true;
    return base;
  }
  if (mode === "bcf_published") {
    const publication = bcfDailyPublication();
    addPublications([publication]);
    base.enabled = true;
    base.status = "published";
    base.latestPublicationId = publication.publication_id;
    return base;
  }
  if (mode === "zero_selected") {
    const publication = zeroSelectedDailyPublication();
    addPublications([publication]);
    base.enabled = true;
    base.status = "published";
    base.latestPublicationId = publication.publication_id;
    return base;
  }
  if (mode === "waiting_with_prior") {
    const prior = priorDailyPublication();
    addPublications([prior]);
    base.enabled = true;
    base.status = "waiting_for_inputs";
    base.waitingReason = DAILY_WAITING_REASONS.has(scenario.stockBetaDailyWaitingReason)
      ? scenario.stockBetaDailyWaitingReason
      : "snapshot_missing";
    base.latestPublicationId = prior.publication_id;
    return base;
  }
  if (mode === "race_history") {
    const pubA = raceADailyPublication();
    const pubB = raceBDailyPublication();
    addPublications([pubA, pubB]);
    base.enabled = true;
    base.status = "published";
    base.latestPublicationId = pubA.publication_id;
    return base;
  }
  if (mode === "scale_1") {
    const pub = scaleDailyPublication(1, DAILY_PUB_SCALE_1_ID);
    addPublications([pub]);
    base.enabled = true;
    base.status = "published";
    base.latestPublicationId = pub.publication_id;
    return base;
  }
  if (mode === "scale_100") {
    const pub = scaleDailyPublication(100, DAILY_PUB_SCALE_100_ID);
    addPublications([pub]);
    base.enabled = true;
    base.status = "published";
    base.latestPublicationId = pub.publication_id;
    return base;
  }
  return base;
}

function createRuntime(controlledLifecycle = false, dataRevision = "initial", scenario = {}) {
  return {
    asOf: dataRevision === "updated" ? UPDATED_AS_OF : AS_OF,
    controlledLifecycle,
    daily: createDailyRuntime(scenario),
    signalRevision: dataRevision === "updated" ? 1 : 0,
    disabledInstrumentIds: new Set(),
    isolatedInstrumentIds: new Set(),
    memberships: [],
    nextMembershipNumber: 1,
    pollCount: 0,
  };
}

let runtime = createRuntime();

function rowCountFor(scenario) {
  const count = Number(scenario.stockBetaRows ?? 31);
  return Number.isInteger(count) && count >= 0 ? count : 31;
}

function normalizeCode(value) {
  const code = String(value ?? "000001");
  return /^\d{6}$/.test(code) ? code : code.padStart(6, "0").slice(-6);
}

function instrumentIdForCode(code) {
  return `${code}.KRX`;
}

function generatedCode(index) {
  return String(index + 1).padStart(6, "0");
}

function membershipIdFor(code) {
  const numeric = Number.parseInt(code, 10);
  return `00000000-0000-4000-8000-${String(600 + numeric).padStart(12, "0")}`;
}

function generationIdFor(code) {
  const numeric = Number.parseInt(code, 10);
  return `00000000-0000-4000-8000-${String(800_000 + numeric).padStart(12, "0")}`;
}

function dailyItem({
  code,
  condition,
  displayName,
  generation = 1,
  rank,
  reason,
  recommendationOrder,
  return20,
  sma20,
  sma60,
  targetWeightBps,
  volatility120,
}) {
  return {
    condition,
    display_name: displayName,
    generation,
    generation_id: generationIdFor(code),
    instrument_id: instrumentIdForCode(code),
    membership_id: membershipIdFor(code),
    rank,
    reason,
    recommendation_order: recommendationOrder,
    return_20: return20,
    sma_20: sma20,
    sma_60: sma60,
    target_weight_bps: targetWeightBps,
    volatility_120: volatility120,
  };
}

function dailyPublication({
  items,
  publicationId,
  publishedAt = DAILY_PUBLISHED_AT,
  sessionDate = DAILY_SESSION_DATE,
  snapshotSuffix,
}) {
  const selectedCount = items.filter((item) => item.reason === "SELECTED").length;
  return {
    cash_weight_bps: 10_000 - selectedCount * 2_000,
    evaluated_count: items.length,
    factor_version: DAILY_FACTOR_VERSION,
    items,
    publication_id: publicationId,
    published_at: publishedAt,
    rule_version: DAILY_RULE_VERSION,
    selected_count: selectedCount,
    session_date: sessionDate,
    signal_snapshot_id: `00000000-0000-4000-8000-${String(snapshotSuffix).padStart(12, "0")}`,
  };
}

function dailyPublicationSummary(publication) {
  return {
    cash_weight_bps: publication.cash_weight_bps,
    evaluated_count: publication.evaluated_count,
    publication_id: publication.publication_id,
    published_at: publication.published_at,
    selected_count: publication.selected_count,
    session_date: publication.session_date,
  };
}

function bcfDailyPublication() {
  return dailyPublication({
    publicationId: DAILY_PUB_BCF_ID,
    snapshotSuffix: 8101,
    items: [
      dailyItem({
        code: "000001",
        displayName: "Synthetic Stock A",
        rank: 1,
        condition: "Neutral",
        reason: "CONDITION_NOT_BULLISH",
        recommendationOrder: null,
        targetWeightBps: 0,
        return20: 0.015,
        sma20: 100.5,
        sma60: 101.2,
        volatility120: 0.24,
      }),
      dailyItem({
        code: "000002",
        displayName: "Synthetic Stock B",
        rank: 2,
        condition: "Bullish",
        reason: "SELECTED",
        recommendationOrder: 1,
        targetWeightBps: 2_000,
        return20: 0.095,
        sma20: 112.4,
        sma60: 104.1,
        volatility120: 0.21,
      }),
      dailyItem({
        code: "000003",
        displayName: "Synthetic Stock C",
        rank: 3,
        condition: "Bullish",
        reason: "SELECTED",
        recommendationOrder: 2,
        targetWeightBps: 2_000,
        return20: 0.072,
        sma20: 109.2,
        sma60: 103.4,
        volatility120: 0.26,
      }),
      dailyItem({
        code: "000004",
        displayName: "Synthetic Stock D",
        rank: 4,
        condition: "Bearish",
        reason: "CONDITION_NOT_BULLISH",
        recommendationOrder: null,
        targetWeightBps: 0,
        return20: -0.04,
        sma20: 95.0,
        sma60: 102.0,
        volatility120: 0.34,
      }),
      dailyItem({
        code: "000005",
        displayName: "Synthetic Stock E",
        rank: 5,
        condition: "Neutral",
        reason: "CONDITION_NOT_BULLISH",
        recommendationOrder: null,
        targetWeightBps: 0,
        return20: 0.018,
        sma20: 101.0,
        sma60: 101.5,
        volatility120: 0.29,
      }),
      dailyItem({
        code: "000006",
        displayName: "Synthetic Stock F",
        rank: 6,
        condition: "Bullish",
        reason: "SELECTED",
        recommendationOrder: 3,
        targetWeightBps: 2_000,
        return20: 0.044,
        sma20: 106.8,
        sma60: 102.0,
        volatility120: 0.31,
      }),
    ],
  });
}

function zeroSelectedDailyPublication() {
  return dailyPublication({
    publicationId: DAILY_PUB_ZERO_ID,
    snapshotSuffix: 8102,
    items: [
      dailyItem({
        code: "000001",
        displayName: "Synthetic Neutral One",
        rank: 1,
        condition: "Neutral",
        reason: "CONDITION_NOT_BULLISH",
        recommendationOrder: null,
        targetWeightBps: 0,
        return20: 0.01,
        sma20: 100.0,
        sma60: 101.0,
        volatility120: 0.25,
      }),
      dailyItem({
        code: "000002",
        displayName: "Synthetic Bearish Two",
        rank: 2,
        condition: "Bearish",
        reason: "CONDITION_NOT_BULLISH",
        recommendationOrder: null,
        targetWeightBps: 0,
        return20: -0.03,
        sma20: 97.0,
        sma60: 103.0,
        volatility120: 0.33,
      }),
    ],
  });
}

function priorDailyPublication() {
  return dailyPublication({
    publicationId: DAILY_PUB_PRIOR_ID,
    publishedAt: DAILY_PRIOR_PUBLISHED_AT,
    sessionDate: DAILY_PRIOR_SESSION_DATE,
    snapshotSuffix: 8103,
    items: [
      dailyItem({
        code: "000001",
        displayName: "Prior Session Alpha",
        rank: 1,
        condition: "Bullish",
        reason: "SELECTED",
        recommendationOrder: 1,
        targetWeightBps: 2_000,
        return20: 0.06,
        sma20: 108.0,
        sma60: 102.0,
        volatility120: 0.22,
      }),
      dailyItem({
        code: "000002",
        displayName: "Prior Session Beta",
        rank: 2,
        condition: "Neutral",
        reason: "CONDITION_NOT_BULLISH",
        recommendationOrder: null,
        targetWeightBps: 0,
        return20: 0.01,
        sma20: 100.0,
        sma60: 101.0,
        volatility120: 0.28,
      }),
    ],
  });
}

function raceADailyPublication() {
  return dailyPublication({
    publicationId: DAILY_PUB_RACE_A_ID,
    publishedAt: DAILY_PUBLISHED_AT,
    sessionDate: DAILY_SESSION_DATE,
    snapshotSuffix: 8111,
    items: [
      dailyItem({
        code: "000001",
        displayName: "Race Candidate A",
        rank: 1,
        condition: "Bullish",
        reason: "SELECTED",
        recommendationOrder: 1,
        targetWeightBps: 2_000,
        return20: 0.085,
        sma20: 111.0,
        sma60: 103.0,
        volatility120: 0.2,
      }),
    ],
  });
}

function raceBDailyPublication() {
  return dailyPublication({
    publicationId: DAILY_PUB_RACE_B_ID,
    publishedAt: DAILY_PRIOR_PUBLISHED_AT,
    sessionDate: DAILY_PRIOR_SESSION_DATE,
    snapshotSuffix: 8112,
    items: [
      dailyItem({
        code: "000002",
        displayName: "Race Candidate B1",
        rank: 1,
        condition: "Bullish",
        reason: "SELECTED",
        recommendationOrder: 1,
        targetWeightBps: 2_000,
        return20: 0.075,
        sma20: 110.0,
        sma60: 104.0,
        volatility120: 0.22,
      }),
      dailyItem({
        code: "000003",
        displayName: "Race Candidate B2",
        rank: 2,
        condition: "Bullish",
        reason: "SELECTED",
        recommendationOrder: 2,
        targetWeightBps: 2_000,
        return20: 0.055,
        sma20: 107.0,
        sma60: 102.0,
        volatility120: 0.25,
      }),
    ],
  });
}

function scaleDailyPublication(count, publicationId) {
  const items = Array.from({ length: count }, (_, index) => {
    const rank = index + 1;
    const code = generatedCode(index);
    const selected = rank <= Math.min(5, count);
    const limitReached = !selected && rank === 6;
    return dailyItem({
      code,
      displayName: `Scale Instrument ${rank}`,
      rank,
      condition: selected || limitReached ? "Bullish" : rank % 2 === 0 ? "Neutral" : "Bearish",
      reason: selected
        ? "SELECTED"
        : limitReached
          ? "SELECTION_LIMIT_REACHED"
          : "CONDITION_NOT_BULLISH",
      recommendationOrder: selected ? rank : null,
      targetWeightBps: selected ? 2_000 : 0,
      return20: selected ? 0.08 - index * 0.002 : -0.01,
      sma20: 110 - index * 0.1,
      sma60: 102 - index * 0.05,
      volatility120: 0.2 + (index % 10) * 0.01,
    });
  });
  return dailyPublication({
    publicationId,
    snapshotSuffix: 8120 + count,
    items,
  });
}

function sortedDailyPublications() {
  return [...runtime.daily.publications.values()].sort((left, right) => {
    const dateOrder = right.session_date.localeCompare(left.session_date);
    return dateOrder === 0 ? right.published_at.localeCompare(left.published_at) : dateOrder;
  });
}

function isDailyPath(pathname) {
  return pathname === DAILY_BASE_PATH || pathname.startsWith(`${DAILY_BASE_PATH}/`);
}

function dailyDetailDelayFor(scenario, publicationId) {
  const configured = scenario.stockBetaDailyDetailDelays;
  if (configured === null || typeof configured !== "object" || Array.isArray(configured)) return 0;
  const value = configured[publicationId] ?? 0;
  return Number.isInteger(value) && value > 0 && value <= 5_000 ? value : 0;
}

function exactDailySettingsBody(body) {
  if (body === null || typeof body !== "object" || Array.isArray(body)) return false;
  const keys = Reflect.ownKeys(body);
  return keys.length === 1 && keys[0] === "enabled" && typeof body.enabled === "boolean";
}

function dailyResponse(request) {
  const { body, headers, method, pathname, query, scenario } = request;
  const daily = runtime.daily;

  if (method === "GET" && pathname === DAILY_STATE_PATH) {
    daily.counters.stateGets += 1;
    const activeCount = runtime.memberships.filter((item) => item.lifecycle !== "DISABLED").length;
    const readyCount = runtime.memberships.filter((item) => item.lifecycle === "READY").length;
    const latest =
      daily.entitlementExpired || daily.latestPublicationId === null
        ? null
        : (daily.publications.get(daily.latestPublicationId) ?? null);
    let status = daily.status;
    let waitingReason = daily.waitingReason;
    if (
      daily.entitlementExpired &&
      (status === "waiting_for_inputs" || status === "published" || status === "rights_unavailable")
    ) {
      status = "rights_unavailable";
      waitingReason = null;
    }
    return {
      body: {
        active_count: activeCount,
        cutoff_at: DAILY_CUTOFF_AT,
        enabled: daily.enabled,
        latest_publication: latest === null ? null : dailyPublicationSummary(latest),
        ready_count: readyCount,
        session_date: DAILY_SESSION_DATE,
        status,
        waiting_reason: waitingReason,
      },
      status: 200,
    };
  }

  if (method === "PUT" && pathname === DAILY_SETTINGS_PATH) {
    daily.counters.settingsPuts += 1;
    if (!headers["x-csrf-token"]) return responseError(403, "CSRF_DENIED");
    const idempotencyKey = headers["idempotency-key"];
    if (typeof idempotencyKey !== "string" || idempotencyKey.trim() === "") {
      return responseError(400, "IDEMPOTENCY_KEY_REQUIRED");
    }
    if (!exactDailySettingsBody(body)) return responseError(422, "INVALID_PARAMETER");

    const previous = daily.idempotencyReceipts.get(idempotencyKey);
    if (previous !== undefined) {
      if (previous.enabled !== body.enabled) {
        return responseError(409, "IDEMPOTENCY_KEY_MISMATCH");
      }
      return { body: previous.body, status: previous.status };
    }

    if (daily.entitlementExpired && body.enabled) {
      return responseError(403, "DATA_ENTITLEMENT_REQUIRED");
    }

    daily.enabled = body.enabled;
    if (body.enabled) {
      if (daily.publishOnEnable) {
        if (!daily.publications.has(DAILY_PUB_BCF_ID)) {
          daily.publications.set(DAILY_PUB_BCF_ID, bcfDailyPublication());
        }
        daily.latestPublicationId = DAILY_PUB_BCF_ID;
        daily.status = "published";
        daily.waitingReason = null;
      } else if (daily.status === "off") {
        daily.status = daily.latestPublicationId !== null ? "published" : "waiting_for_inputs";
        daily.waitingReason = daily.status === "waiting_for_inputs" ? "evaluation_pending" : null;
      }
    } else {
      daily.status = "off";
      daily.waitingReason = null;
    }

    const response = { body: { enabled: daily.enabled }, status: 200 };
    daily.idempotencyReceipts.set(idempotencyKey, {
      body: response.body,
      enabled: body.enabled,
      status: response.status,
    });
    return response;
  }

  if (method === "GET" && pathname === DAILY_PUBLICATIONS_PATH) {
    daily.counters.publicationsGets += 1;
    if (daily.entitlementExpired) return responseError(403, "DATA_ENTITLEMENT_REQUIRED");
    const params = new URLSearchParams(query ?? "");
    const rawLimit = params.get("limit");
    let limit = 20;
    if (rawLimit !== null) {
      if (!/^\d+$/.test(rawLimit)) return responseError(400, "INVALID_PARAMETER");
      limit = Number.parseInt(rawLimit, 10);
      if (limit < 1 || limit > 50) return responseError(400, "INVALID_PARAMETER");
    }
    const cursor = params.get("cursor");
    let offset = 0;
    if (cursor !== null) {
      const match = /^offset:(\d+)$/.exec(cursor);
      if (match === null) return responseError(400, "INVALID_CURSOR");
      offset = Number.parseInt(match[1], 10);
    }
    const ordered = sortedDailyPublications();
    const slice = ordered.slice(offset, offset + limit);
    const hasMore = offset + slice.length < ordered.length;
    return {
      body: {
        has_more: hasMore,
        items: slice.map(dailyPublicationSummary),
        next_cursor: hasMore ? `offset:${offset + slice.length}` : null,
      },
      status: 200,
    };
  }

  if (method === "GET" && pathname.startsWith(`${DAILY_PUBLICATIONS_PATH}/`)) {
    const id = decodeURIComponent(pathname.slice(`${DAILY_PUBLICATIONS_PATH}/`.length));
    daily.counters.detailGets += 1;
    daily.counters.detailGetsById.set(id, (daily.counters.detailGetsById.get(id) ?? 0) + 1);
    // Enforce entitlement before resource existence so expired sessions cannot probe IDs.
    if (daily.entitlementExpired) return responseError(403, "DATA_ENTITLEMENT_REQUIRED");
    const publication = daily.publications.get(id);
    if (publication === undefined) return responseError(404, "RESOURCE_NOT_FOUND");
    const result = { body: publication, status: 200 };
    const delayMs = dailyDetailDelayFor(scenario, id);
    return delayMs === 0 ? result : { ...result, delayMs };
  }

  if (method !== "GET") {
    daily.counters.otherDailyWrites += 1;
  }
  return null;
}

export function stockBetaDailyTestState() {
  const daily = runtime.daily;
  return {
    detail_gets: daily.counters.detailGets,
    detail_gets_by_id: Object.fromEntries(
      [...daily.counters.detailGetsById.entries()].sort(([left], [right]) =>
        left.localeCompare(right),
      ),
    ),
    enabled: daily.enabled,
    entitlement_expired: daily.entitlementExpired,
    instrument_detail_gets: daily.counters.instrumentDetailGets,
    latest_publication_id: daily.latestPublicationId,
    other_daily_writes: daily.counters.otherDailyWrites,
    publications_gets: daily.counters.publicationsGets,
    settings_puts: daily.counters.settingsPuts,
    state_gets: daily.counters.stateGets,
    status: daily.status,
    waiting_reason: daily.waitingReason,
  };
}

function lifecycleCoverage(lifecycle, asOf = runtime.asOf) {
  const observed = {
    REQUESTED: 0,
    VALIDATING: 20,
    BACKFILLING: 80,
    MATERIALIZING: 200,
    READY: 261,
    INSUFFICIENT_HISTORY: 40,
    FAILED: 40,
    DISABLED: 261,
  }[lifecycle];
  return {
    ...(observed >= SESSION_COUNT
      ? { first_session: sessionDates(asOf)[0] ?? asOf, last_session: asOf }
      : {}),
    minimum_observed_sessions: 121,
    observed_sessions: observed,
    target_observed_sessions: 261,
  };
}

function membership(code, lifecycle, failure, id = membershipIdFor(code)) {
  return {
    coverage: lifecycleCoverage(lifecycle),
    ...(failure === undefined ? {} : { failure }),
    generation: ["READY", "DISABLED"].includes(lifecycle) ? 1 : 0,
    id,
    instrument_id: instrumentIdForCode(code),
    lifecycle,
    requested_at: BASE_TIME,
    updated_at: BASE_TIME,
  };
}

function membershipForRead(item, headers = {}) {
  if (headers["prefer"] === 'include="overlap-details"' || item.refresh_failure === undefined) {
    return item;
  }
  const legacyFailure = { ...item.refresh_failure };
  delete legacyFailure.first_conflict;
  delete legacyFailure.overlap_failure_count;
  return { ...item, refresh_failure: legacyFailure };
}

function policy() {
  const active = runtime.memberships.filter((item) => item.lifecycle !== "DISABLED").length;
  return {
    active_instruments: active,
    max_active_instruments: 100,
    minimum_observed_sessions: 121,
    remaining_capacity: 100 - active,
    target_observed_sessions: 261,
  };
}

function pending(lifecycle) {
  return ["REQUESTED", "VALIDATING", "BACKFILLING", "MATERIALIZING"].includes(lifecycle);
}

function advancePendingMemberships() {
  if (runtime.controlledLifecycle) return;
  if (!runtime.memberships.some((item) => pending(item.lifecycle))) return;

  runtime.pollCount += 1;
  const nextLifecycle = ["VALIDATING", "BACKFILLING", "MATERIALIZING", "READY"][
    Math.min(runtime.pollCount - 1, 3)
  ];
  runtime.memberships = runtime.memberships.map((item) => {
    if (!pending(item.lifecycle)) return item;
    return {
      ...item,
      coverage: lifecycleCoverage(nextLifecycle),
      failure: undefined,
      generation: nextLifecycle === "READY" ? 1 : item.generation,
      lifecycle: nextLifecycle,
      updated_at: BASE_TIME,
    };
  });
}

function seededCodes(count, seedCode) {
  const codes = [seedCode];
  for (let index = 0; codes.length < count; index += 1) {
    const code = generatedCode(index);
    if (!codes.includes(code)) codes.push(code);
  }
  return codes;
}

function freshMembershipId() {
  const suffix = String(999_000_000_000 + runtime.nextMembershipNumber).padStart(12, "0");
  runtime.nextMembershipNumber += 1;
  return `00000000-0000-4000-8000-${suffix}`;
}

export function resetStockBetaFixture(scenario = {}) {
  const seed = scenario.stockBetaSeed ?? "ready";
  const seedCode = normalizeCode(scenario.stockBetaSeedCode ?? "000001");
  const count = rowCountFor(scenario);
  const controlledLifecycle = scenario.stockBetaLifecycle === "controlled";
  const dataRevision = scenario.stockBetaDataRevision === "updated" ? "updated" : "initial";

  if (seed === "empty" || count === 0) {
    runtime = createRuntime(controlledLifecycle, dataRevision, scenario);
    return;
  }

  if (seed === "failed") {
    runtime = createRuntime(controlledLifecycle, dataRevision, scenario);
    runtime.memberships = [
      membership(seedCode, "FAILED", {
        code: "OWNER_EQUITY_BACKFILL_RETRYABLE",
        retryable: true,
      }),
    ];
    return;
  }

  if (seed === "overlap-isolated") {
    runtime = createRuntime(controlledLifecycle, dataRevision, scenario);
    runtime.asOf = "2026-12-15";
    const healthy = membership("005380", "READY");
    const isolated = {
      ...membership("005930", "READY"),
      coverage: lifecycleCoverage("READY", "2026-12-14"),
      refresh_failure: {
        code: "INCREMENTAL_OVERLAP_CHANGED",
        requested_through: "2026-12-15",
        failed_at: "2026-12-16T06:00:00Z",
        overlap_failure_count: 2,
        first_conflict: {
          session_date: "2026-12-14",
          changed_fields: ["close", "volume"],
        },
      },
    };
    runtime.memberships = [healthy, isolated];
    runtime.isolatedInstrumentIds.add(isolated.instrument_id);
    return;
  }

  runtime = createRuntime(controlledLifecycle, dataRevision, scenario);
  runtime.memberships = seededCodes(count, seedCode).map((code) => membership(code, "READY"));
  if (seed === "refresh-overlap-failed") {
    runtime.memberships[0].refresh_failure = {
      code: "INCREMENTAL_OVERLAP_CHANGED",
      requested_through: "2026-08-30",
      failed_at: "2026-08-30T06:00:00Z",
      overlap_failure_count: 3,
      first_conflict: { session_date: runtime.asOf, changed_fields: ["close", "volume"] },
    };
  }
}

export function stockBetaMembershipForIntraday(membershipId) {
  const item = runtime.memberships.find((candidate) => candidate.id === membershipId);
  if (
    item === undefined ||
    item.lifecycle !== "READY" ||
    runtime.disabledInstrumentIds.has(item.instrument_id)
  ) {
    return null;
  }
  return {
    generation: item.generation,
    instrument_id: item.instrument_id,
    membership_id: item.id,
  };
}

function responseError(status, code) {
  return {
    body: { error: { code, message: code, request_id: REQUEST_ID } },
    status,
  };
}

function exactMembershipAdvanceBody(body) {
  if (body === null || typeof body !== "object" || Array.isArray(body)) return false;
  const keys = Reflect.ownKeys(body);
  return (
    keys.length === 3 &&
    keys.every((key) => typeof key === "string") &&
    keys.includes("membership_id") &&
    keys.includes("expected_generation") &&
    keys.includes("expected_lifecycle")
  );
}

function advanceControlledMembership(body) {
  if (
    !exactMembershipAdvanceBody(body) ||
    typeof body.membership_id !== "string" ||
    !Number.isSafeInteger(body.expected_generation) ||
    body.expected_generation < 0 ||
    typeof body.expected_lifecycle !== "string" ||
    !MEMBERSHIP_LIFECYCLES.has(body.expected_lifecycle)
  ) {
    return responseError(422, "INVALID_PARAMETER");
  }

  const existing = runtime.memberships.find((item) => item.id === body.membership_id);
  if (existing === undefined) return responseError(404, "OWNER_EQUITY_MEMBERSHIP_NOT_FOUND");
  if (
    !pending(existing.lifecycle) ||
    existing.lifecycle !== body.expected_lifecycle ||
    existing.generation !== body.expected_generation
  ) {
    return responseError(409, "OWNER_EQUITY_INVALID_STATE");
  }

  const nextLifecycle = NEXT_MEMBERSHIP_LIFECYCLE[existing.lifecycle];
  if (nextLifecycle === undefined) return responseError(409, "OWNER_EQUITY_INVALID_STATE");
  const resource = {
    ...existing,
    coverage: lifecycleCoverage(nextLifecycle),
    failure: undefined,
    generation: nextLifecycle === "READY" ? 1 : existing.generation,
    lifecycle: nextLifecycle,
    updated_at: BASE_TIME,
  };
  runtime.memberships = runtime.memberships.map((item) =>
    item.id === existing.id ? resource : item,
  );
  return { body: { membership: resource, policy: policy() }, status: 200 };
}

function mutationAuthorized(headers = {}) {
  return Boolean(headers["x-csrf-token"] && headers["idempotency-key"]);
}

function signal(index, instrumentId) {
  return {
    average_trading_value_20: 1_000_000 + index,
    average_volume_20: 100_000 + index,
    condition: index % 3 === 0 ? "BULLISH" : index % 3 === 1 ? "NEUTRAL" : "BEARISH",
    generation: 1,
    instrument_id: instrumentId,
    max_drawdown_120: -0.1 - index / 1_000,
    rank: index + 1,
    return_120: 0.4 - index / 100,
    return_20: 0.1 - index / 1_000,
    return_60: 0.2 - index / 1_000,
    score: 100 + runtime.signalRevision - index,
    sma_20: 100 + index,
    sma_60: 99 + index,
    volatility_120: 0.2 + index / 1_000,
    volatility_20: 0.1 + index / 1_000,
    volatility_60: 0.15 + index / 1_000,
    volume_ratio_20_60: 1.2 + index / 1_000,
  };
}

function signalRows() {
  return runtime.memberships
    .filter((item) => item.lifecycle === "READY")
    .filter((item) => !runtime.disabledInstrumentIds.has(item.instrument_id))
    .filter((item) => !runtime.isolatedInstrumentIds.has(item.instrument_id))
    .map((item, index) => signal(index, item.instrument_id));
}

function isChartPath(pathname) {
  return new RegExp(`^${DETAIL_PATH}/[^/]+/chart$`).test(pathname);
}

function chartInstrumentId(pathname) {
  const prefix = `${DETAIL_PATH}/`;
  const encoded = pathname.slice(prefix.length, -"/chart".length);
  return decodeURIComponent(encoded);
}

function chartQuery(request) {
  return new URLSearchParams(request.query ?? "");
}

function sessionDates(asOf = AS_OF) {
  const dates = [];
  const cursor = new Date(`${asOf}T00:00:00Z`);
  while (dates.length < SESSION_COUNT) {
    const day = cursor.getUTCDay();
    if (day !== 0 && day !== 6) dates.push(cursor.toISOString().slice(0, 10));
    cursor.setUTCDate(cursor.getUTCDate() - 1);
  }
  return dates.reverse();
}

function fullChartBars(instrumentId) {
  const code = Number.parseInt(instrumentId.slice(0, 6), 10);
  let previousClose = 10_000 + code * 100;
  const bars = [];
  const dates = sessionDates(runtime.asOf);

  for (let index = 0; index < SESSION_COUNT; index += 1) {
    const open = previousClose;
    const change =
      index === 0
        ? 0
        : index === SESSION_COUNT - 1
          ? 75
          : (CHART_CHANGES[index % CHART_CHANGES.length] ?? 0);
    const close = Math.max(1, open + change);
    const wick = 20 + (index % 4) * 10;
    const volume = index % 47 === 0 ? 0 : 100_000 + code * 1_000 + (index % 17) * 1_000;
    bars.push({
      close,
      high: Math.max(open, close) + wick,
      low: Math.max(1, Math.min(open, close) - wick),
      open,
      session_date: dates[index] ?? runtime.asOf,
      sma_20: null,
      sma_60: null,
      volume,
    });
    previousClose = close;
  }

  return bars.map((bar, index) => ({
    ...bar,
    sma_20:
      index < 19
        ? null
        : Number(
            (
              bars.slice(index - 19, index + 1).reduce((sum, item) => sum + item.close, 0) / 20
            ).toFixed(2),
          ),
    sma_60:
      index < 59
        ? null
        : Number(
            (
              bars.slice(index - 59, index + 1).reduce((sum, item) => sum + item.close, 0) / 60
            ).toFixed(2),
          ),
  }));
}

function chartBarsForRange(bars, range, asOf) {
  const months = { "1m": 1, "3m": 3, "6m": 6, "1y": 12 }[range];
  const boundary = new Date(`${asOf}T00:00:00Z`);
  boundary.setUTCMonth(boundary.getUTCMonth() - months);
  const boundaryDate = boundary.toISOString().slice(0, 10);
  return bars.filter((bar) => bar.session_date >= boundaryDate);
}

function chartDelayFor(scenario, instrumentId, range) {
  const configured = scenario.stockBetaChartDelays;
  if (configured === null || typeof configured !== "object" || Array.isArray(configured)) return 0;
  const value = configured[`${instrumentId}:${range}`] ?? configured[instrumentId] ?? 0;
  return Number.isInteger(value) && value > 0 && value <= 2_000 ? value : 0;
}

function chartPayload(signalRow, snapshotData, range, scenario) {
  const allBars = fullChartBars(signalRow.instrument_id);
  const rangedBars = chartBarsForRange(allBars, range, runtime.asOf);
  const bars =
    scenario.stockBetaChartSmaNullGap === true
      ? rangedBars.map((bar, index) =>
          index >= 120 && index <= 124 ? { ...bar, sma_20: null } : bar,
        )
      : rangedBars;
  const latestBar = allBars[allBars.length - 1];
  const previousBar = allBars[allBars.length - 2];
  const freshness = ["CURRENT", "STALE", "UNVERIFIABLE"].includes(scenario.stockBetaChartFreshness)
    ? scenario.stockBetaChartFreshness
    : "CURRENT";
  return {
    as_of: runtime.asOf,
    bars,
    expected_as_of:
      freshness === "UNVERIFIABLE" ? null : freshness === "STALE" ? UPDATED_AS_OF : runtime.asOf,
    freshness,
    generation: signalRow.generation,
    instrument_id: signalRow.instrument_id,
    latest: {
      change: latestBar.close - previousBar.close,
      change_rate: (latestBar.close - previousBar.close) / previousBar.close,
      close: latestBar.close,
      session_date: runtime.asOf,
      volume: latestBar.volume,
    },
    price_semantics: "ORIGINAL_UNADJUSTED",
    range,
    snapshot_id: snapshotData.snapshot_id,
    warnings: ["NOT_REALTIME", "CORPORATE_ACTIONS_NOT_ADJUSTED", "RESEARCH_ONLY"],
  };
}

function universeHash(rows) {
  const bytes = rows.map((row) => row.instrument_id).join("\n");
  return `sha256:${createHash("sha256").update(bytes).digest("hex")}`;
}

function snapshot(rows) {
  const hash = universeHash(rows);
  const snapshotHash = createHash("sha256")
    .update(JSON.stringify({ as_of: runtime.asOf, rows }))
    .digest("hex");
  return {
    as_of: runtime.asOf,
    published_at: BASE_TIME,
    row_count: rows.length,
    snapshot_id: `00000000-0000-4000-8000-${snapshotHash.slice(-12)}`,
    universe_sha256: hash,
  };
}

function signalPayload() {
  const rows = signalRows();
  return { rows, snapshot: snapshot(rows), top5: rows.slice(0, 5) };
}

function isSignalPath(pathname) {
  return (
    pathname === LATEST_PATH || pathname === SCREEN_PATH || pathname.startsWith(`${DETAIL_PATH}/`)
  );
}

function scenarioSignalError(scenario, pathname) {
  if (!isSignalPath(pathname)) return null;
  if (scenario.stockBeta === "unavailable") {
    return responseError(503, "OWNER_EQUITY_SNAPSHOT_UNAVAILABLE");
  }
  if (scenario.stockBeta === "integrity") {
    return responseError(503, "OWNER_EQUITY_INTEGRITY_FAILED");
  }
  if (scenario.stockBeta === "generic") return responseError(500, "INTERNAL");
  if (isChartPath(pathname)) {
    if (scenario.stockBetaChartState === "unavailable") {
      return responseError(503, "OWNER_EQUITY_CHART_UNAVAILABLE");
    }
    if (scenario.stockBetaChartState === "integrity") {
      return responseError(503, "OWNER_EQUITY_INTEGRITY_FAILED");
    }
    if (scenario.stockBetaChartState === "forbidden") {
      return responseError(403, "FORBIDDEN");
    }
    if (scenario.stockBetaChartState === "not_found") {
      return responseError(404, "RESOURCE_NOT_FOUND");
    }
  }
  return null;
}

function snapshotUnavailableIfNeeded(scenario) {
  const ready = runtime.memberships.some((item) => item.lifecycle === "READY");
  if (!ready && scenario.stockBetaSnapshot !== "empty") {
    return responseError(404, "OWNER_EQUITY_SNAPSHOT_UNAVAILABLE");
  }
  return null;
}

export function stockBetaResponse(request) {
  const { body, headers, method, pathname, scenario } = request;
  if (pathname === MEMBERSHIP_ADVANCE_PATH) {
    if (method !== "POST" || !runtime.controlledLifecycle) return null;
    if (scenario.role !== "owner") return responseError(403, "FORBIDDEN");
    return advanceControlledMembership(body);
  }

  const isMembershipPath =
    pathname === MEMBERSHIPS_PATH || pathname.startsWith(`${MEMBERSHIPS_PATH}/`);
  const isDaily = isDailyPath(pathname);
  if (!isMembershipPath && !isSignalPath(pathname) && !isDaily) return null;
  if (scenario.role !== "owner") return responseError(403, "FORBIDDEN");

  if (isDaily) return dailyResponse(request);

  const scenarioError = scenarioSignalError(scenario, pathname);
  if (scenarioError !== null) return scenarioError;

  if (method === "GET" && pathname === MEMBERSHIPS_PATH) {
    advancePendingMemberships();
    return {
      body: {
        memberships: runtime.memberships.map((item) => membershipForRead(item, headers)),
        policy: policy(),
      },
      status: 200,
    };
  }

  if (method === "GET" && pathname.startsWith(`${MEMBERSHIPS_PATH}/`)) {
    const id = decodeURIComponent(pathname.slice(`${MEMBERSHIPS_PATH}/`.length));
    advancePendingMemberships();
    const resource = runtime.memberships.find((item) => item.id === id);
    return resource === undefined
      ? responseError(404, "OWNER_EQUITY_MEMBERSHIP_NOT_FOUND")
      : {
          body: { membership: membershipForRead(resource, headers), policy: policy() },
          status: 200,
        };
  }

  if (method === "POST" && pathname === MEMBERSHIPS_PATH) {
    if (!mutationAuthorized(headers)) return responseError(403, "CSRF_DENIED");
    if (typeof body?.instrument_code !== "string" || !/^\d{6}$/.test(body.instrument_code)) {
      return responseError(422, "INVALID_PARAMETER");
    }
    const instrumentId = instrumentIdForCode(body.instrument_code);
    const existing = runtime.memberships.find(
      (item) => item.instrument_id === instrumentId && item.lifecycle !== "DISABLED",
    );
    if (existing !== undefined) {
      return { body: { duplicate_active: true, job_id: JOB_ID, resource: existing }, status: 200 };
    }
    const resource = membership(body.instrument_code, "REQUESTED", undefined, freshMembershipId());
    runtime.disabledInstrumentIds.delete(instrumentId);
    runtime.memberships = [...runtime.memberships, resource];
    runtime.pollCount = 0;
    return { body: { duplicate_active: false, job_id: JOB_ID, resource }, status: 202 };
  }

  if (method === "POST" && pathname.endsWith("/retry")) {
    if (!mutationAuthorized(headers)) return responseError(403, "CSRF_DENIED");
    const id = decodeURIComponent(pathname.slice(`${MEMBERSHIPS_PATH}/`.length, -"/retry".length));
    const existing = runtime.memberships.find((item) => item.id === id);
    if (existing === undefined) return responseError(404, "OWNER_EQUITY_MEMBERSHIP_NOT_FOUND");
    if (
      existing.lifecycle !== "INSUFFICIENT_HISTORY" &&
      !(existing.lifecycle === "FAILED" && existing.failure?.retryable)
    ) {
      return responseError(409, "OWNER_EQUITY_INVALID_STATE");
    }
    const resource = {
      ...existing,
      coverage: lifecycleCoverage("REQUESTED"),
      failure: undefined,
      lifecycle: "REQUESTED",
      updated_at: BASE_TIME,
    };
    runtime.memberships = runtime.memberships.map((item) => (item.id === id ? resource : item));
    runtime.pollCount = 0;
    return { body: { duplicate_active: false, job_id: JOB_ID, resource }, status: 202 };
  }

  if (method === "POST" && pathname.endsWith("/disable")) {
    if (!mutationAuthorized(headers)) return responseError(403, "CSRF_DENIED");
    const id = decodeURIComponent(
      pathname.slice(`${MEMBERSHIPS_PATH}/`.length, -"/disable".length),
    );
    const existing = runtime.memberships.find((item) => item.id === id);
    if (existing === undefined) return responseError(404, "OWNER_EQUITY_MEMBERSHIP_NOT_FOUND");
    const resource = { ...existing, disabled_at: BASE_TIME, lifecycle: "DISABLED" };
    runtime.memberships = runtime.memberships.map((item) => (item.id === id ? resource : item));
    runtime.disabledInstrumentIds.add(existing.instrument_id);
    return { body: { duplicate_active: false, job_id: JOB_ID, resource }, status: 202 };
  }

  if (method === "GET" && pathname === LATEST_PATH) {
    const unavailable = snapshotUnavailableIfNeeded(scenario);
    if (unavailable !== null) return unavailable;
    return { body: signalPayload(), status: 200 };
  }

  if (method === "GET" && isChartPath(pathname)) {
    const unavailable = snapshotUnavailableIfNeeded(scenario);
    if (unavailable !== null) return unavailable;
    const instrumentId = chartInstrumentId(pathname);
    const payload = signalPayload();
    const signalRow = payload.rows.find((row) => row.instrument_id === instrumentId);
    if (signalRow === undefined) return responseError(404, "RESOURCE_NOT_FOUND");

    const query = chartQuery(request);
    const snapshotId = query.get("snapshot_id");
    const range = query.get("range");
    if (snapshotId === null || !CHART_RANGES.includes(range)) {
      return responseError(400, "INVALID_PARAMETER");
    }
    if (snapshotId !== payload.snapshot.snapshot_id) {
      return responseError(503, "OWNER_EQUITY_INTEGRITY_FAILED");
    }
    const result = {
      body: chartPayload(signalRow, payload.snapshot, range, scenario),
      status: 200,
    };
    const delayMs = chartDelayFor(scenario, instrumentId, range);
    return delayMs === 0 ? result : { ...result, delayMs };
  }

  if (method === "POST" && pathname === SCREEN_PATH) {
    const unavailable = snapshotUnavailableIfNeeded(scenario);
    if (unavailable !== null) return unavailable;
    const payload = signalPayload();
    const conditions = Array.isArray(body?.conditions) ? new Set(body.conditions) : null;
    const ids = Array.isArray(body?.instrument_ids) ? new Set(body.instrument_ids) : null;
    const rows = payload.rows.filter(
      (row) =>
        (conditions === null || conditions.has(row.condition)) &&
        (ids === null || ids.has(row.instrument_id)),
    );
    return { body: { rows, snapshot: snapshot(rows) }, status: 200 };
  }

  if (method === "GET" && pathname.startsWith(`${DETAIL_PATH}/`)) {
    runtime.daily.counters.instrumentDetailGets += 1;
    const unavailable = snapshotUnavailableIfNeeded(scenario);
    if (unavailable !== null) return unavailable;
    const instrumentId = decodeURIComponent(pathname.slice(`${DETAIL_PATH}/`.length));
    const payload = signalPayload();
    const signalRow = payload.rows.find((row) => row.instrument_id === instrumentId);
    return signalRow === undefined
      ? responseError(404, "RESOURCE_NOT_FOUND")
      : { body: { signal: signalRow, snapshot: payload.snapshot }, status: 200 };
  }

  return null;
}

resetStockBetaFixture({ stockBetaRows: 31, stockBetaSeed: "ready" });
