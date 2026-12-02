"use client";

import { type FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { StatePanel } from "@/components/states/state-panel";
import { onBrowserLogout } from "@/lib/api/browser-lifecycle";
import { ApiProblem } from "@/lib/api/response";
import { invitedEtfDictionary } from "@/lib/i18n/dictionaries/invited-etf";
import type { Locale } from "@/lib/i18n/locale";
import {
  createInvitedEtfRun,
  getInvitedEtfRun,
  getInvitedEtfToday,
} from "@/lib/products/invited-etf-client";
import {
  type InvitedEtfBaseline,
  type InvitedEtfPublication,
  type InvitedEtfRun,
  type InvitedEtfRunId,
  type InvitedEtfToday,
  invitedEtfRunInputSchema,
} from "@/lib/products/invited-etf-contracts";
import styles from "./invited-etf-workspace.module.css";

type TodayState =
  | { readonly kind: "loading" }
  | { readonly kind: "error"; readonly message: string }
  | { readonly kind: "ready"; readonly value: InvitedEtfToday };

type RunState =
  | { readonly kind: "idle" }
  | { readonly kind: "submitting" }
  | {
      readonly kind: "active";
      readonly id: InvitedEtfRunId;
      readonly issue: string | null;
      readonly status: "queued" | "running";
    }
  | { readonly kind: "completed"; readonly result: InvitedEtfBaseline }
  | { readonly kind: "failed" }
  | { readonly kind: "error"; readonly message: string };

type Period = {
  readonly endDate: string;
  readonly startDate: string;
};

function errorMessage(error: unknown, locale: Locale): string {
  const copy = invitedEtfDictionary[locale];
  if (error instanceof ApiProblem) {
    switch (error.code) {
      case "DATA_ENTITLEMENT_REQUIRED":
      case "FORBIDDEN":
        return copy.accessError;
      default:
        return copy.genericError;
    }
  }
  return copy.genericError;
}

function nextRunState(run: InvitedEtfRun, locale: Locale): RunState {
  switch (run.status) {
    case "queued":
    case "running":
      return { id: run.id, issue: null, kind: "active", status: run.status };
    case "completed":
      return run.result === null
        ? { kind: "error", message: invitedEtfDictionary[locale].noResult }
        : { kind: "completed", result: run.result };
    case "failed":
      return { kind: "failed" };
    default: {
      const _exhaustive: never = run.status;
      return _exhaustive;
    }
  }
}

function statusLabel(status: InvitedEtfToday["status"], locale: Locale): string {
  const copy = invitedEtfDictionary[locale];
  switch (status) {
    case "current":
      return copy.statusCurrent;
    case "stale":
      return copy.statusStale;
    case "unavailable":
      return copy.statusUnavailable;
    case "closed":
      return copy.statusClosed;
    default: {
      const _exhaustive: never = status;
      return _exhaustive;
    }
  }
}

function formatNumber(value: number, locale: Locale): string {
  return new Intl.NumberFormat(locale === "ko" ? "ko-KR" : "en-US", {
    maximumFractionDigits: 2,
    minimumFractionDigits: 2,
  }).format(value);
}

function formatPercentagePoints(value: number, locale: Locale): string {
  const prefix = value > 0 ? "+" : "";
  return `${prefix}${formatNumber(value, locale)}%`;
}

function formatRateBps(rate: number, locale: Locale): string {
  return `${formatNumber(rate * 10_000, locale)} ${invitedEtfDictionary[locale].bpsUnit}`;
}

function formatKrw(value: number, locale: Locale): string {
  return `${new Intl.NumberFormat(locale === "ko" ? "ko-KR" : "en-US", {
    maximumFractionDigits: 0,
  }).format(value)} ${invitedEtfDictionary[locale].krwUnit}`;
}

function isValidPeriod(period: Period, publication: InvitedEtfPublication): boolean {
  const parsed = invitedEtfRunInputSchema.safeParse({
    end_date: period.endDate,
    start_date: period.startDate,
  });
  return (
    parsed.success &&
    parsed.data.start_date <= parsed.data.end_date &&
    parsed.data.start_date >= publication.earliest_start &&
    parsed.data.end_date <= publication.as_of
  );
}

export type InvitedEtfWorkspaceProps = {
  readonly locale: Locale;
};

export function InvitedEtfWorkspace({ locale }: InvitedEtfWorkspaceProps) {
  const copy = invitedEtfDictionary[locale];
  const [today, setToday] = useState<TodayState>({ kind: "loading" });
  const [period, setPeriod] = useState<Period | null>(null);
  const [run, setRun] = useState<RunState>({ kind: "idle" });
  const todayRequest = useRef<AbortController | null>(null);
  const runRequest = useRef<AbortController | null>(null);

  const loadToday = useCallback(async () => {
    todayRequest.current?.abort();
    runRequest.current?.abort();
    runRequest.current = null;
    const controller = new AbortController();
    todayRequest.current = controller;
    setToday({ kind: "loading" });
    setPeriod(null);
    setRun({ kind: "idle" });
    try {
      const value = await getInvitedEtfToday({ signal: controller.signal });
      if (controller.signal.aborted) return;
      setToday({ kind: "ready", value });
      setPeriod(
        value.publication === null
          ? null
          : {
              endDate: value.publication.baseline.end_date,
              startDate: value.publication.baseline.start_date,
            },
      );
    } catch (error) {
      if (!controller.signal.aborted) {
        setToday({ kind: "error", message: errorMessage(error, locale) });
      }
    } finally {
      if (todayRequest.current === controller) todayRequest.current = null;
    }
  }, [locale]);

  useEffect(() => {
    void loadToday();
    return () => todayRequest.current?.abort();
  }, [loadToday]);

  useEffect(
    () =>
      onBrowserLogout(() => {
        todayRequest.current?.abort();
        runRequest.current?.abort();
        todayRequest.current = null;
        runRequest.current = null;
        setToday({ kind: "loading" });
        setPeriod(null);
        setRun({ kind: "idle" });
      }),
    [],
  );

  useEffect(
    () => () => {
      todayRequest.current?.abort();
      runRequest.current?.abort();
    },
    [],
  );

  const checkRunStatus = useCallback(
    async (runId: InvitedEtfRunId, signal: AbortSignal): Promise<InvitedEtfRun | null> => {
      try {
        return await getInvitedEtfRun({ runId, signal });
      } catch {
        if (!signal.aborted) {
          setRun((current) =>
            current.kind === "active" && current.id === runId
              ? { ...current, issue: copy.resultLoadError }
              : current,
          );
        }
        return null;
      }
    },
    [copy.resultLoadError],
  );

  const submitRun = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (today.kind !== "ready" || today.value.publication === null || period === null) return;

    if (!isValidPeriod(period, today.value.publication)) {
      return;
    }

    setRun({ kind: "submitting" });
    runRequest.current?.abort();
    const controller = new AbortController();
    runRequest.current = controller;
    try {
      const input = {
        end_date: period.endDate,
        start_date: period.startDate,
      };
      const created = await createInvitedEtfRun({
        input,
        publicationId: today.value.publication.id,
        signal: controller.signal,
      });
      if (controller.signal.aborted) return;

      let next = nextRunState(created, locale);
      setRun(next);
      for (let attempt = 0; next.kind === "active" && attempt < 30; attempt += 1) {
        await new Promise<void>((resolve) => setTimeout(resolve, 800));
        if (controller.signal.aborted) return;
        const latest = await checkRunStatus(next.id, controller.signal);
        if (latest === null) return;
        if (controller.signal.aborted) return;
        next = nextRunState(latest, locale);
        setRun(next);
      }
    } catch (error) {
      if (!controller.signal.aborted) {
        setRun({ kind: "error", message: errorMessage(error, locale) });
      }
    } finally {
      if (runRequest.current === controller) runRequest.current = null;
    }
  };

  const refreshRun = async () => {
    if (run.kind !== "active") return;
    const controller = new AbortController();
    runRequest.current?.abort();
    runRequest.current = controller;
    setRun({ ...run, issue: null });
    const latest = await checkRunStatus(run.id, controller.signal);
    if (latest !== null && !controller.signal.aborted) setRun(nextRunState(latest, locale));
    if (runRequest.current === controller) runRequest.current = null;
  };

  const publication = today.kind === "ready" ? today.value.publication : null;
  const canEditPeriod = run.kind !== "submitting" && run.kind !== "active";
  const periodIsValid =
    publication !== null && period !== null && isValidPeriod(period, publication);
  const periodIssue =
    publication !== null && period !== null && !periodIsValid ? copy.dateRangeError : null;
  const runStatusMessage =
    run.kind === "submitting"
      ? copy.running
      : run.kind === "active"
        ? run.status === "queued"
          ? copy.queued
          : copy.running
        : run.kind === "failed"
          ? copy.failedRun
          : run.kind === "error"
            ? run.message
            : null;

  return (
    <div className={styles["workspace"]} data-testid="invited-etf-workspace">
      <aside aria-label={copy.syntheticBadge} className={styles["syntheticBanner"]} role="note">
        <strong>{copy.syntheticBadge}</strong>
        <p>{copy.syntheticDisclaimer}</p>
      </aside>

      {today.kind === "loading" ? (
        <StatePanel kind="loading" message={copy.notLoaded} title={copy.statusHeading} />
      ) : today.kind === "error" ? (
        <StatePanel
          action={
            <button className="secondary-action" onClick={() => void loadToday()} type="button">
              {copy.requestStatus}
            </button>
          }
          kind="error"
          message={today.message}
          title={copy.genericError}
        />
      ) : publication === null ? (
        <>
          <section
            aria-label={copy.statusHeading}
            className={styles["statusCard"]}
            data-status={today.value.status}
            role="status"
          >
            <strong>{copy.todayStatus}</strong>
            <span>{statusLabel(today.value.status, locale)}</span>
            <span>{copy.noLastSuccess}</span>
          </section>
          <StatePanel kind="empty" message={copy.noPublication} title={copy.notLoaded} />
        </>
      ) : (
        <>
          <section
            aria-label={copy.statusHeading}
            className={styles["statusCard"]}
            data-status={today.value.status}
            role="status"
          >
            <div>
              <strong>{copy.statusHeading}</strong>
              <span className={styles["statusValue"]} data-status={today.value.status}>
                {statusLabel(today.value.status, locale)}
              </span>
            </div>
            <p>
              <span>{copy.lastSuccessful}:</span>{" "}
              <time dateTime={publication.as_of}>{publication.as_of}</time>
            </p>
            {today.value.status === "current" ? null : <p>{copy.staleStatus}</p>}
          </section>

          <section aria-labelledby="invited-etf-publication" className={styles["section"]}>
            <div className={styles["sectionHeading"]}>
              <div>
                <p className={styles["eyebrow"]}>{copy.syntheticBadge}</p>
                <h2 id="invited-etf-publication">{copy.targetHeading}</h2>
              </div>
              <p>
                <span>{copy.asOf}:</span> {publication.as_of}
              </p>
            </div>

            <dl className={styles["metadata"]}>
              <div>
                <dt>{copy.datasetVersion}</dt>
                <dd>{publication.dataset_version}</dd>
              </div>
              <div>
                <dt>{copy.strategyVersion}</dt>
                <dd>{publication.strategy_version}</dd>
              </div>
              <div>
                <dt>{copy.benchmark}</dt>
                <dd>{publication.benchmark}</dd>
              </div>
              <div>
                <dt>{copy.earliestStart}</dt>
                <dd>{publication.earliest_start}</dd>
              </div>
            </dl>

            <div>
              {publication.targets.length === 0 ? (
                <p>{copy.noTargets}</p>
              ) : (
                <ul className={styles["targets"]}>
                  {publication.targets.map((target) => (
                    <li key={target.symbol}>
                      <div className={styles["targetHeading"]}>
                        <strong>
                          {copy.targetSymbol}: {target.symbol}
                        </strong>
                        <span>
                          {copy.weight}: {formatPercentagePoints(target.weight_pct, locale)}
                        </span>
                      </div>
                      <p>
                        <span>{copy.reason}:</span> {target.reason}
                      </p>
                    </li>
                  ))}
                </ul>
              )}
            </div>

            <div className={styles["costBlock"]}>
              <div>
                <h3>{copy.costAssumptions}</h3>
                <p>{copy.totalCostNote}</p>
              </div>
              <dl className={styles["costGrid"]}>
                <div>
                  <dt>{copy.profileId}</dt>
                  <dd>
                    {publication.cost_assumption.profile_id}@{publication.cost_assumption.version}
                  </dd>
                </div>
                <div>
                  <dt>{copy.commission}</dt>
                  <dd>{formatRateBps(publication.cost_assumption.commission_rate, locale)}</dd>
                </div>
                <div>
                  <dt>{copy.minimumCommission}</dt>
                  <dd>{formatKrw(publication.cost_assumption.min_commission_krw, locale)}</dd>
                </div>
                <div>
                  <dt>{copy.sellTax}</dt>
                  <dd>{formatRateBps(publication.cost_assumption.sell_tax_rate, locale)}</dd>
                </div>
                <div>
                  <dt>{copy.slippage}</dt>
                  <dd>
                    {publication.cost_assumption.slippage_bps} {copy.bpsUnit}
                  </dd>
                </div>
              </dl>
            </div>
          </section>

          <section aria-labelledby="invited-etf-rerun" className={styles["section"]}>
            <div className={styles["sectionHeading"]}>
              <div>
                <p className={styles["eyebrow"]}>{copy.baseline}</p>
                <h2 id="invited-etf-rerun">{copy.resultHeading}</h2>
              </div>
              <p>{copy.periodOnly}</p>
            </div>

            <div className={styles["compareTableWrap"]}>
              <table className={styles["compareTable"]} data-testid="invited-etf-results">
                <thead>
                  <tr>
                    <th scope="col">{copy.resultLabel}</th>
                    <th scope="col">
                      {copy.startDate} – {copy.endDate}
                    </th>
                    <th scope="col">{copy.returnLabel}</th>
                    <th scope="col">{copy.drawdownLabel}</th>
                  </tr>
                </thead>
                <tbody>
                  <ResultRow
                    baseline={publication.baseline}
                    label={copy.baseline}
                    locale={locale}
                  />
                  {run.kind === "completed" ? (
                    <ResultRow baseline={run.result} label={copy.rerun} locale={locale} />
                  ) : null}
                </tbody>
              </table>
            </div>
            <p className={styles["unitNote"]}>{copy.percentagePoints}</p>

            <form aria-label={copy.rerun} className={styles["periodForm"]} onSubmit={submitRun}>
              <div className={styles["dateFields"]}>
                <label className="form-field" htmlFor="invited-etf-start-date">
                  {copy.startDate}
                  <input
                    aria-describedby={periodIssue === null ? undefined : "invited-etf-period-error"}
                    aria-invalid={periodIssue !== null}
                    disabled={!canEditPeriod}
                    id="invited-etf-start-date"
                    max={publication.as_of}
                    min={publication.earliest_start}
                    onChange={(event) => {
                      setPeriod((current) =>
                        current === null ? null : { ...current, startDate: event.target.value },
                      );
                      setRun({ kind: "idle" });
                    }}
                    required
                    type="date"
                    value={period?.startDate ?? ""}
                  />
                </label>
                <label className="form-field" htmlFor="invited-etf-end-date">
                  {copy.endDate}
                  <input
                    aria-describedby={periodIssue === null ? undefined : "invited-etf-period-error"}
                    aria-invalid={periodIssue !== null}
                    disabled={!canEditPeriod}
                    id="invited-etf-end-date"
                    max={publication.as_of}
                    min={publication.earliest_start}
                    onChange={(event) => {
                      setPeriod((current) =>
                        current === null ? null : { ...current, endDate: event.target.value },
                      );
                      setRun({ kind: "idle" });
                    }}
                    required
                    type="date"
                    value={period?.endDate ?? ""}
                  />
                </label>
              </div>
              {periodIssue === null ? null : (
                <p className="form-result" id="invited-etf-period-error" role="alert">
                  {periodIssue}
                </p>
              )}
              <button
                className="primary-action"
                disabled={!periodIsValid || !canEditPeriod}
                type="submit"
              >
                {copy.rerun}
              </button>
            </form>

            {runStatusMessage === null ? null : (
              <div
                className={styles["runStatus"]}
                role={run.kind === "error" || run.kind === "failed" ? "alert" : "status"}
              >
                <p>{runStatusMessage}</p>
                {run.kind === "active" && run.issue !== null ? (
                  <p role="alert">{run.issue}</p>
                ) : null}
                {run.kind === "active" ? (
                  <button
                    className="secondary-action"
                    onClick={() => void refreshRun()}
                    type="button"
                  >
                    {copy.requestStatus}
                  </button>
                ) : null}
              </div>
            )}
          </section>
        </>
      )}
    </div>
  );
}

function ResultRow({
  baseline,
  label,
  locale,
}: {
  readonly baseline: InvitedEtfBaseline;
  readonly label: string;
  readonly locale: Locale;
}) {
  return (
    <tr>
      <th scope="row">{label}</th>
      <td>
        {baseline.start_date} – {baseline.end_date}
      </td>
      <td>{formatPercentagePoints(baseline.total_return_pct, locale)}</td>
      <td>{formatPercentagePoints(baseline.max_drawdown_pct, locale)}</td>
    </tr>
  );
}
