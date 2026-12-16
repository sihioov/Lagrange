"use client";

import { useCallback, useEffect, useId, useRef, useState } from "react";
import { StatusPill, type StatusTone } from "@/components/states/status-pill";
import { WidgetFrame } from "@/components/stock-beta/shared/widget-frame";
import { ApiContractError, ApiProblem } from "@/lib/api/response";
import {
  type OwnerEquityDailyDictionary,
  ownerEquityDailyDictionary,
} from "@/lib/i18n/dictionaries/owner-equity-daily";
import { stockBetaDictionary } from "@/lib/i18n/dictionaries/stock-beta";
import type { Locale } from "@/lib/i18n/locale";
import type { OwnerEquityV2MembershipModel } from "@/lib/products/equity-signals-contracts";
import {
  getOwnerEquityDailyPublication,
  getOwnerEquityDailyPublications,
  getOwnerEquityDailyState,
  putOwnerEquityDailySettings,
} from "@/lib/products/owner-equity-daily-client";
import type {
  OwnerEquityDailyItemModel,
  OwnerEquityDailyPublicationDetailModel,
  OwnerEquityDailyPublicationSummaryModel,
  OwnerEquityDailyStateModel,
} from "@/lib/products/owner-equity-daily-contracts";
import styles from "./owner-equity-daily-panel.module.css";
import { formatStockBetaNumber, formatStockBetaPercent } from "./shared/formatters";

type OwnerEquityDailyPanelProps = {
  readonly locale: Locale;
  readonly memberships: readonly OwnerEquityV2MembershipModel[];
  readonly sessionKey: string;
};

type PanelFailure = {
  readonly blocked: boolean;
  readonly entitlement: boolean;
  readonly message: string;
};

type DailyDetailRequest = {
  readonly controller: AbortController;
  readonly promise: Promise<OwnerEquityDailyPublicationDetailModel>;
};

function failureFor(error: unknown, t: OwnerEquityDailyDictionary): PanelFailure {
  if (error instanceof ApiProblem) {
    if (
      error.code === "DATA_ENTITLEMENT_REQUIRED" ||
      error.code === "OWNER_EQUITY_ENTITLEMENT_UNAVAILABLE"
    ) {
      return { blocked: true, entitlement: true, message: t.entitlementExpired };
    }
    if (
      error.code === "FORBIDDEN" ||
      error.code === "SESSION_UNKNOWN" ||
      error.code === "SESSION_EXPIRED"
    ) {
      return { blocked: true, entitlement: false, message: t.accessDenied };
    }
    return { blocked: false, entitlement: false, message: t.requestFailure(error.code) };
  }
  if (error instanceof ApiContractError) {
    return { blocked: false, entitlement: false, message: t.contractFailure };
  }
  return { blocked: false, entitlement: false, message: t.genericFailure };
}

export function formatSessionDate(value: string, locale: Locale): string {
  const date = new Date(`${value}T00:00:00+09:00`);
  return new Intl.DateTimeFormat(locale === "ko" ? "ko-KR" : "en-US", {
    dateStyle: "medium",
    timeZone: "Asia/Seoul",
  }).format(date);
}

function formatPublishedAt(value: string, locale: Locale): string {
  return new Intl.DateTimeFormat(locale === "ko" ? "ko-KR" : "en-US", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: "Asia/Seoul",
  }).format(new Date(value));
}

export function formatAllocationPercent(value: number, locale: Locale): string {
  return new Intl.NumberFormat(locale === "ko" ? "ko-KR" : "en-US", {
    maximumFractionDigits: 2,
    minimumFractionDigits: 2,
    style: "percent",
  }).format(value);
}

export function statusText(state: OwnerEquityDailyStateModel, locale: Locale): string {
  const t = ownerEquityDailyDictionary[locale];
  switch (state.status) {
    case "off":
      return t.statusOff;
    case "no_instruments":
      return t.statusNoInstruments;
    case "no_ready_instruments":
      return t.statusNoReady;
    case "rights_unavailable":
      return t.statusRightsUnavailable;
    case "market_holiday":
      return t.statusHoliday;
    case "calendar_unverified":
      return t.statusCalendarUnverified;
    case "outside_window":
      return t.statusOutsideWindow;
    case "waiting_for_inputs":
      return t.statusWaiting;
    case "published":
      return state.session_date === null
        ? t.statusUnknown
        : t.statusPublished(formatSessionDate(state.session_date, locale));
    case "missed":
      return state.session_date === null
        ? t.statusUnknown
        : t.statusMissed(formatSessionDate(state.session_date, locale));
  }
}

export function statusTone(status: OwnerEquityDailyStateModel["status"]): StatusTone {
  switch (status) {
    case "published":
      return "success";
    case "rights_unavailable":
      return "error";
    case "no_instruments":
    case "no_ready_instruments":
    case "calendar_unverified":
    case "outside_window":
    case "waiting_for_inputs":
    case "missed":
      return "warning";
    case "off":
    case "market_holiday":
      return "neutral";
  }
}

function reasonText(item: OwnerEquityDailyItemModel, locale: Locale): string {
  const t = ownerEquityDailyDictionary[locale];
  switch (item.reason) {
    case "SELECTED":
      return t.reasonSelected;
    case "CONDITION_NOT_BULLISH":
      return t.reasonNotBullish;
    case "SELECTION_LIMIT_REACHED":
      return t.reasonLimit;
  }
}

function conditionText(item: OwnerEquityDailyItemModel, locale: Locale): string {
  const t = stockBetaDictionary[locale];
  switch (item.condition) {
    case "Bullish":
      return t.bullishLabel;
    case "Neutral":
      return t.neutralLabel;
    case "Bearish":
      return t.bearishLabel;
  }
}

function mergeSummaries(
  ...groups: readonly (readonly OwnerEquityDailyPublicationSummaryModel[] | null)[]
): OwnerEquityDailyPublicationSummaryModel[] {
  const unique = new Map<string, OwnerEquityDailyPublicationSummaryModel>();
  for (const group of groups) {
    for (const summary of group ?? []) unique.set(summary.publication_id, summary);
  }
  return [...unique.values()].sort((left, right) => {
    const dateOrder = right.session_date.localeCompare(left.session_date);
    return dateOrder === 0 ? right.published_at.localeCompare(left.published_at) : dateOrder;
  });
}

function DailyItemRow({
  item,
  locale,
}: {
  readonly item: OwnerEquityDailyItemModel;
  readonly locale: Locale;
}) {
  const t = ownerEquityDailyDictionary[locale];
  const selected = item.reason === "SELECTED";
  const label = item.display_name ?? item.instrument_id;
  const displayNumber = (value: number) => formatStockBetaNumber(value, locale).text;
  const displayPercent = (value: number) => formatAllocationPercent(value, locale);
  return (
    <tr data-selected={selected ? "true" : "false"}>
      <td className={styles["numericCell"]}>{item.rank}</td>
      <th scope="row">
        <span className={styles["instrumentName"]}>{label}</span>
        <code className={styles["instrumentCode"]}>{item.instrument_id}</code>
        <details className={styles["provenance"]}>
          <summary>{t.provenanceLabel}</summary>
          <dl>
            <dt>{t.membershipIdLabel}</dt>
            <dd>
              <code>{item.membership_id}</code>
            </dd>
            <dt>{t.generationLabel}</dt>
            <dd>{item.generation}</dd>
            <dt>{t.generationIdLabel}</dt>
            <dd>
              <code>{item.generation_id}</code>
            </dd>
          </dl>
        </details>
      </th>
      <td className={styles["numericCell"]}>
        {item.recommendation_order === null ? "—" : `#${item.recommendation_order}`}
      </td>
      <td className={styles["numericCell"]}>{displayPercent(item.target_weight_bps / 10_000)}</td>
      <td>{conditionText(item, locale)}</td>
      <td>{reasonText(item, locale)}</td>
      <td className={styles["numericCell"]}>
        {formatStockBetaPercent(item.return_20, locale).text}
      </td>
      <td className={styles["numericCell"]}>{displayNumber(item.sma_20)}</td>
      <td className={styles["numericCell"]}>{displayNumber(item.sma_60)}</td>
      <td className={styles["numericCell"]}>{displayPercent(item.volatility_120)}</td>
    </tr>
  );
}

export function DailyItemsTable({
  items,
  locale,
  title,
}: {
  readonly items: readonly OwnerEquityDailyItemModel[];
  readonly locale: Locale;
  readonly title: string;
}) {
  const t = ownerEquityDailyDictionary[locale];
  return (
    <div className={styles["tableScroll"]}>
      <table className={styles["dailyTable"]}>
        <caption>{title}</caption>
        <thead>
          <tr>
            <th scope="col">{t.rankLabel}</th>
            <th scope="col">{t.instrumentLabel}</th>
            <th scope="col">{t.orderLabel}</th>
            <th scope="col">{t.weightLabel}</th>
            <th scope="col">{t.conditionLabel}</th>
            <th scope="col">{t.reasonLabel}</th>
            <th scope="col">{t.return20Label}</th>
            <th scope="col">{t.sma20Label}</th>
            <th scope="col">{t.sma60Label}</th>
            <th scope="col">{t.volatility120Label}</th>
          </tr>
        </thead>
        <tbody>
          {items.map((item) => (
            <DailyItemRow item={item} key={item.membership_id} locale={locale} />
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function OwnerEquityDailyPanel({
  locale,
  memberships,
  sessionKey,
}: OwnerEquityDailyPanelProps) {
  const t = ownerEquityDailyDictionary[locale];
  const selectId = useId();
  const [dailyState, setDailyState] = useState<OwnerEquityDailyStateModel | null>(null);
  const [publications, setPublications] = useState<OwnerEquityDailyPublicationSummaryModel[]>([]);
  const [selectedPublicationId, setSelectedPublicationId] = useState<string | null>(null);
  const [detailRefreshRevision, setDetailRefreshRevision] = useState(0);
  const [selectedSummary, setSelectedSummary] =
    useState<OwnerEquityDailyPublicationSummaryModel | null>(null);
  const [detail, setDetail] = useState<OwnerEquityDailyPublicationDetailModel | null>(null);
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [hasMoreHistory, setHasMoreHistory] = useState(false);
  const [stateLoading, setStateLoading] = useState(true);
  const [historyLoading, setHistoryLoading] = useState(true);
  const [historyPageLoading, setHistoryPageLoading] = useState(false);
  const [detailLoading, setDetailLoading] = useState(false);
  const [settingsSaving, setSettingsSaving] = useState(false);
  const [accessBlocked, setAccessBlocked] = useState(false);
  const [entitlementOffAvailable, setEntitlementOffAvailable] = useState(false);
  const [entitlementOffConfirmed, setEntitlementOffConfirmed] = useState(false);
  const [stateError, setStateError] = useState<string | null>(null);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);
  const [settingsError, setSettingsError] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const stateRequestRef = useRef<AbortController | null>(null);
  const historyPageRequestRef = useRef<AbortController | null>(null);
  const mutationRequestRef = useRef<AbortController | null>(null);
  const refreshRequestIdRef = useRef(0);
  const userSelectedPublicationRef = useRef(false);
  const selectedPublicationIdRef = useRef<string | null>(null);
  const detailRequestsRef = useRef(new Map<string, DailyDetailRequest>());
  const sessionKeyRef = useRef(sessionKey);
  const detailDisplayEpochRef = useRef(0);

  const clearProtectedData = useCallback(() => {
    detailDisplayEpochRef.current += 1;
    setAccessBlocked(true);
    setDailyState(null);
    setPublications([]);
    setSelectedPublicationId(null);
    selectedPublicationIdRef.current = null;
    userSelectedPublicationRef.current = false;
    setSelectedSummary(null);
    setDetail(null);
    setNextCursor(null);
    setHasMoreHistory(false);
    historyPageRequestRef.current?.abort();
    historyPageRequestRef.current = null;
    setHistoryPageLoading(false);
    for (const request of detailRequestsRef.current.values()) request.controller.abort();
    detailRequestsRef.current.clear();
  }, []);

  const refresh = useCallback(async () => {
    detailDisplayEpochRef.current += 1;
    stateRequestRef.current?.abort();
    historyPageRequestRef.current?.abort();
    historyPageRequestRef.current = null;
    setHistoryPageLoading(false);
    const request = new AbortController();
    stateRequestRef.current = request;
    const requestId = ++refreshRequestIdRef.current;
    const requestedSessionKey = sessionKeyRef.current;
    setStateLoading(true);
    setHistoryLoading(true);
    setStateError(null);
    setHistoryError(null);
    setSettingsError(null);
    setFeedback(null);
    setEntitlementOffAvailable(false);
    setEntitlementOffConfirmed(false);
    setDetail(null);
    setDetailError(null);

    const [stateResult, historyResult] = await Promise.allSettled([
      getOwnerEquityDailyState({ signal: request.signal }),
      getOwnerEquityDailyPublications(null, { signal: request.signal }),
    ]);
    if (
      request.signal.aborted ||
      stateRequestRef.current !== request ||
      sessionKeyRef.current !== requestedSessionKey ||
      refreshRequestIdRef.current !== requestId
    ) {
      return;
    }

    let blocked = false;
    if (stateResult.status === "fulfilled") {
      const nextState = stateResult.value;
      setAccessBlocked(false);
      setEntitlementOffAvailable(false);
      setDailyState(nextState);
      setStateError(null);
    } else {
      const failure = failureFor(stateResult.reason, t);
      if (failure.blocked) {
        blocked = true;
        clearProtectedData();
      }
      setEntitlementOffAvailable(failure.entitlement);
      setStateError(failure.message);
    }

    if (!blocked && historyResult.status === "fulfilled") {
      const nextPage = historyResult.value;
      setPublications(nextPage.items);
      setNextCursor(nextPage.next_cursor);
      setHasMoreHistory(nextPage.has_more);
      setHistoryError(null);
      const nextState = stateResult.status === "fulfilled" ? stateResult.value : null;
      if (!userSelectedPublicationRef.current) {
        const latest = nextState?.latest_publication ?? nextPage.items[0] ?? null;
        setSelectedSummary(latest);
        selectedPublicationIdRef.current = latest?.publication_id ?? null;
        setSelectedPublicationId(latest?.publication_id ?? null);
      } else if (selectedPublicationIdRef.current !== null) {
        const selected = nextPage.items.find(
          (summary) => summary.publication_id === selectedPublicationIdRef.current,
        );
        if (selected !== undefined) setSelectedSummary(selected);
      }
    } else if (!blocked) {
      const failure = failureFor(
        historyResult.status === "rejected"
          ? historyResult.reason
          : new Error("Daily history unavailable"),
        t,
      );
      if (failure.blocked) {
        clearProtectedData();
        setEntitlementOffAvailable(failure.entitlement);
        setStateError(failure.message);
      }
      setHistoryError(failure.blocked ? null : t.historyFailure);
    }

    setStateLoading(false);
    setHistoryLoading(false);
    if (!blocked) setDetailRefreshRevision((current) => current + 1);
  }, [clearProtectedData, t]);

  useEffect(() => {
    sessionKeyRef.current = sessionKey;
    void refresh();
    return () => {
      stateRequestRef.current?.abort();
      historyPageRequestRef.current?.abort();
      mutationRequestRef.current?.abort();
      for (const request of detailRequestsRef.current.values()) request.controller.abort();
      detailRequestsRef.current.clear();
    };
  }, [refresh, sessionKey]);

  // biome-ignore lint/correctness/useExhaustiveDependencies: Refresh completion must re-fetch the selected publication even when its summary is unchanged.
  useEffect(() => {
    if (selectedPublicationId === null || accessBlocked) {
      setDetail(null);
      setDetailError(null);
      setDetailLoading(false);
      return;
    }

    let active = true;
    const requestedSessionKey = sessionKeyRef.current;
    const requestedDetailEpoch = detailDisplayEpochRef.current;
    const expectedSummary =
      selectedSummary?.publication_id === selectedPublicationId ? selectedSummary : null;
    setDetail(null);
    setDetailError(null);
    setDetailLoading(true);

    let request = detailRequestsRef.current.get(selectedPublicationId);
    if (request === undefined) {
      const controller = new AbortController();
      const promise = getOwnerEquityDailyPublication(selectedPublicationId, {
        signal: controller.signal,
      }).then((next) => {
        if (next.publication_id !== selectedPublicationId) {
          throw new ApiContractError(200, "Daily detail did not match the requested publication.");
        }
        return next;
      });
      request = { controller, promise };
      detailRequestsRef.current.set(selectedPublicationId, request);
    }

    const selectedRequest = request;
    void selectedRequest.promise
      .then((next) => {
        if (
          !active ||
          sessionKeyRef.current !== requestedSessionKey ||
          detailDisplayEpochRef.current !== requestedDetailEpoch
        ) {
          return;
        }
        if (
          expectedSummary === null ||
          next.session_date !== expectedSummary.session_date ||
          next.published_at !== expectedSummary.published_at ||
          next.evaluated_count !== expectedSummary.evaluated_count ||
          next.selected_count !== expectedSummary.selected_count ||
          next.cash_weight_bps !== expectedSummary.cash_weight_bps
        ) {
          throw new ApiContractError(200, "Daily detail did not match its publication summary.");
        }
        setDetail(next);
        setDetailError(null);
      })
      .catch((error: unknown) => {
        if (
          !active ||
          sessionKeyRef.current !== requestedSessionKey ||
          detailDisplayEpochRef.current !== requestedDetailEpoch
        ) {
          return;
        }
        if (error instanceof ApiProblem && error.status === 404) {
          setPublications((current) =>
            current.filter((p) => p.publication_id !== selectedPublicationId),
          );
          setDailyState((current) =>
            current?.latest_publication?.publication_id === selectedPublicationId
              ? { ...current, latest_publication: null }
              : current,
          );
          setSelectedSummary(null);
          selectedPublicationIdRef.current = null;
          userSelectedPublicationRef.current = false;
          setSelectedPublicationId(null);
          setHistoryError(t.detailFailure);
          return;
        }
        const failure = failureFor(error, t);
        if (failure.blocked) {
          clearProtectedData();
          setEntitlementOffAvailable(failure.entitlement);
          setStateError(failure.message);
        }
        setDetail(null);
        setDetailError(failure.blocked ? null : t.detailFailure);
      })
      .finally(() => {
        if (detailRequestsRef.current.get(selectedPublicationId) === selectedRequest) {
          detailRequestsRef.current.delete(selectedPublicationId);
        }
        if (active) setDetailLoading(false);
      });

    return () => {
      active = false;
    };
  }, [
    accessBlocked,
    clearProtectedData,
    detailRefreshRevision,
    selectedPublicationId,
    selectedSummary,
    t,
  ]);

  async function loadOlder(): Promise<void> {
    if (!hasMoreHistory || nextCursor === null || historyPageLoading || accessBlocked) return;
    historyPageRequestRef.current?.abort();
    const request = new AbortController();
    historyPageRequestRef.current = request;
    setHistoryPageLoading(true);
    setHistoryError(null);
    try {
      const page = await getOwnerEquityDailyPublications(nextCursor, { signal: request.signal });
      if (request.signal.aborted || historyPageRequestRef.current !== request) return;
      setPublications((current) => mergeSummaries(current, page.items));
      setNextCursor(page.next_cursor);
      setHasMoreHistory(page.has_more);
    } catch (error) {
      if (request.signal.aborted || historyPageRequestRef.current !== request) return;
      const failure = failureFor(error, t);
      if (failure.blocked) {
        clearProtectedData();
        setEntitlementOffAvailable(failure.entitlement);
        setStateError(failure.message);
      }
      setHistoryError(failure.blocked ? null : t.historyFailure);
    } finally {
      if (historyPageRequestRef.current === request) {
        historyPageRequestRef.current = null;
        setHistoryPageLoading(false);
      }
    }
  }

  async function changeEnabled(enabled: boolean): Promise<void> {
    const entitlementOffOnly = accessBlocked && entitlementOffAvailable && !enabled;
    if (settingsSaving || (!entitlementOffOnly && (dailyState === null || accessBlocked))) {
      return;
    }
    const request = new AbortController();
    mutationRequestRef.current = request;
    setSettingsSaving(true);
    setSettingsError(null);
    setFeedback(null);
    try {
      const result = await putOwnerEquityDailySettings(enabled, crypto.randomUUID(), {
        signal: request.signal,
      });
      if (request.signal.aborted || mutationRequestRef.current !== request) return;
      if (entitlementOffOnly) {
        setEntitlementOffAvailable(false);
        setEntitlementOffConfirmed(true);
        setFeedback(t.settingsSaved(false));
        return;
      }
      setDailyState((current) =>
        current === null ? current : { ...current, enabled: result.enabled },
      );
      await refresh();
      if (!request.signal.aborted && mutationRequestRef.current === request) {
        setFeedback(t.settingsSaved(result.enabled));
      }
    } catch (error) {
      if (request.signal.aborted || mutationRequestRef.current !== request) return;
      const failure = failureFor(error, t);
      if (failure.blocked) {
        clearProtectedData();
        setEntitlementOffAvailable(failure.entitlement);
      }
      setSettingsError(failure.message);
    } finally {
      if (mutationRequestRef.current === request) {
        mutationRequestRef.current = null;
        setSettingsSaving(false);
      }
    }
  }

  const visiblePublications = mergeSummaries(
    publications,
    dailyState?.latest_publication === null || dailyState === null
      ? null
      : [dailyState.latest_publication],
    selectedSummary === null ? null : [selectedSummary],
  );
  const selectedRows = (
    detail?.publication_id === selectedPublicationId ? detail.items : []
  ).filter((item) => item.reason === "SELECTED");
  const excludedRows = (
    detail?.publication_id === selectedPublicationId ? detail.items : []
  ).filter((item) => item.reason !== "SELECTED");
  const busy = stateLoading || historyLoading || settingsSaving;
  const status =
    dailyState === null
      ? t.statusUnknown
      : dailyState.status === "rights_unavailable"
        ? t.statusRightsUnavailable
        : statusText(dailyState, locale);
  const tone = dailyState === null ? "neutral" : statusTone(dailyState.status);
  const preparingCount = memberships.filter(
    (membership) =>
      membership.lifecycle === "REQUESTED" ||
      membership.lifecycle === "VALIDATING" ||
      membership.lifecycle === "BACKFILLING" ||
      membership.lifecycle === "MATERIALIZING",
  ).length;
  const insufficientHistoryCount = memberships.filter(
    (membership) => membership.lifecycle === "INSUFFICIENT_HISTORY",
  ).length;
  const failedMemberships = memberships.filter((membership) => membership.lifecycle === "FAILED");

  return (
    <div className={styles["panel"]} aria-busy={busy || detailLoading}>
      <WidgetFrame
        description={t.description}
        status={<StatusPill label={status} tone={tone} />}
        title={t.heading}
      >
        <div className={styles["controls"]}>
          <label className={styles["toggleLabel"]} htmlFor={`${selectId}-enabled`}>
            <input
              checked={dailyState?.enabled ?? false}
              disabled={dailyState === null || settingsSaving || accessBlocked}
              id={`${selectId}-enabled`}
              onChange={(event) => void changeEnabled(event.currentTarget.checked)}
              type="checkbox"
            />
            <span>{t.enabledLabel}</span>
          </label>
          <button
            className={styles["button"]}
            disabled={stateLoading || historyLoading || settingsSaving}
            onClick={() => void refresh()}
            type="button"
          >
            {stateLoading || historyLoading ? t.refreshingLabel : t.refreshLabel}
          </button>
          {settingsSaving ? <span role="status">{t.savingLabel}</span> : null}
        </div>

        <p className={styles["policyNotice"]}>{t.modelOnlyNotice}</p>

        {dailyState === null && stateLoading ? <p role="status">{t.refreshingLabel}</p> : null}
        {dailyState !== null ? (
          <div className={styles["statusContent"]}>
            <p className={styles["statusMessage"]} role="status">
              <strong>{t.statusLabel}:</strong> {status}
            </p>
            {dailyState.session_date === null ? null : (
              <p className={styles["supportingText"]}>
                {t.dateLabel}:{" "}
                <time dateTime={dailyState.session_date}>
                  {formatSessionDate(dailyState.session_date, locale)}
                </time>
              </p>
            )}
            <p className={styles["supportingText"]}>
              {t.countsLabel(dailyState.active_count, dailyState.ready_count)}
            </p>
            {dailyState.status === "no_ready_instruments" ? (
              <ul className={styles["lifecycleCounts"]}>
                <li>
                  {t.preparingLabel}: {preparingCount}
                </li>
                <li>
                  {t.insufficientHistoryLabel}: {insufficientHistoryCount}
                </li>
                <li>
                  {t.failedLabel}: {failedMemberships.length}
                  {failedMemberships.some((membership) => membership.failure !== undefined) ? (
                    <ul className={styles["failureReasons"]}>
                      <li>{t.failureReasonLabel}</li>
                      {failedMemberships.map((membership) =>
                        membership.failure === undefined ? null : (
                          <li key={membership.id}>
                            {membership.instrument_id}: <code>{membership.failure.code}</code>
                          </li>
                        ),
                      )}
                    </ul>
                  ) : null}
                </li>
              </ul>
            ) : null}
            {dailyState.waiting_reason === null ? null : (
              <p className={styles["supportingText"]}>
                {t.waitingReasonLabel}: {t.waitingReasonMessages[dailyState.waiting_reason]} (
                <code>{dailyState.waiting_reason}</code>)
              </p>
            )}
            {dailyState.cutoff_at === null ? null : (
              <p className={styles["supportingText"]}>
                {t.cutoffLabel}:{" "}
                <time dateTime={dailyState.cutoff_at}>
                  {formatPublishedAt(dailyState.cutoff_at, locale)}
                </time>
              </p>
            )}
            {dailyState.status !== "published" && dailyState.latest_publication !== null ? (
              <p className={styles["priorPublication"]}>
                {t.lastPublicationLabel(
                  formatSessionDate(dailyState.latest_publication.session_date, locale),
                )}
              </p>
            ) : null}
          </div>
        ) : null}

        {stateError === null ? null : (
          <p className={styles["error"]} role="alert">
            {stateError}
          </p>
        )}
        {settingsError === null ? null : (
          <p className={styles["error"]} role="alert">
            {settingsError}
          </p>
        )}
        {feedback === null ? null : (
          <p className={styles["feedback"]} role="status">
            {feedback}
          </p>
        )}
        {accessBlocked && entitlementOffAvailable && !entitlementOffConfirmed ? (
          <button
            className={styles["button"]}
            disabled={settingsSaving}
            onClick={() => void changeEnabled(false)}
            type="button"
          >
            {settingsSaving ? t.savingLabel : t.entitlementOffActionLabel}
          </button>
        ) : null}

        {accessBlocked ? null : (
          <div className={styles["historySection"]}>
            <div className={styles["historyControls"]}>
              <label htmlFor={`${selectId}-publication`}>{t.historyLabel}</label>
              <select
                disabled={stateLoading || historyLoading || visiblePublications.length === 0}
                id={`${selectId}-publication`}
                onChange={(event) => {
                  const id = event.currentTarget.value || null;
                  userSelectedPublicationRef.current = true;
                  selectedPublicationIdRef.current = id;
                  setSelectedPublicationId(id);
                  setSelectedSummary(
                    id === null
                      ? null
                      : (visiblePublications.find(
                          (publication) => publication.publication_id === id,
                        ) ?? null),
                  );
                }}
                value={selectedPublicationId ?? ""}
              >
                <option value="">{t.choosePublication}</option>
                {visiblePublications.map((publication) => (
                  <option key={publication.publication_id} value={publication.publication_id}>
                    {formatSessionDate(publication.session_date, locale)} ·{" "}
                    {formatPublishedAt(publication.published_at, locale)}
                  </option>
                ))}
              </select>
              {!hasMoreHistory || nextCursor === null ? null : (
                <button
                  className={styles["button"]}
                  disabled={historyPageLoading}
                  onClick={() => void loadOlder()}
                  type="button"
                >
                  {historyPageLoading ? t.loadingOlderLabel : t.loadOlderLabel}
                </button>
              )}
            </div>
            {historyError === null ? null : (
              <p className={styles["error"]} role="alert">
                {historyError}
              </p>
            )}
            {visiblePublications.length === 0 && !historyLoading ? (
              <p className={styles["supportingText"]}>{t.noHistory}</p>
            ) : null}
            {detailError === null ? null : (
              <p className={styles["error"]} role="alert">
                {detailError}
              </p>
            )}
            {detailLoading && selectedPublicationId !== null ? (
              <p role="status">{t.refreshingLabel}</p>
            ) : null}
            {detail !== null && detail.publication_id === selectedPublicationId ? (
              <section
                className={styles["publication"]}
                aria-labelledby={`${selectId}-publication-heading`}
              >
                <h3 id={`${selectId}-publication-heading`}>
                  {t.viewPublicationLabel}: {formatSessionDate(detail.session_date, locale)}
                </h3>
                <p className={styles["supportingText"]}>
                  {t.dateLabel}:{" "}
                  <time dateTime={detail.session_date}>
                    {formatSessionDate(detail.session_date, locale)}
                  </time>
                  {" · "}
                  {t.publishedAtLabel}:{" "}
                  <time dateTime={detail.published_at}>
                    {formatPublishedAt(detail.published_at, locale)}
                  </time>
                </p>
                <dl className={styles["summaryStrip"]}>
                  <div>
                    <dt>{t.evaluatedCountLabel}</dt>
                    <dd>{detail.evaluated_count}</dd>
                  </div>
                  <div>
                    <dt>{t.selectedCountLabel}</dt>
                    <dd>{detail.selected_count}</dd>
                  </div>
                  <div>
                    <dt>{t.cashLabel}</dt>
                    <dd>{formatAllocationPercent(detail.cash_weight_bps / 10_000, locale)}</dd>
                  </div>
                </dl>
                {selectedRows.length === 0 ? (
                  <p className={styles["emptySelection"]}>{t.noSelection}</p>
                ) : null}
                {selectedRows.length === 0 ? null : (
                  <DailyItemsTable items={selectedRows} locale={locale} title={t.selectedHeading} />
                )}
                <h4 className={styles["subheading"]}>{t.excludedHeading}</h4>
                {excludedRows.length === 0 ? (
                  <p className={styles["supportingText"]}>{t.noExclusions}</p>
                ) : (
                  <DailyItemsTable items={excludedRows} locale={locale} title={t.excludedHeading} />
                )}
                <p className={styles["membershipNote"]}>{t.membershipSnapshotNote}</p>
              </section>
            ) : null}
          </div>
        )}
      </WidgetFrame>
    </div>
  );
}
