import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { OwnerBetaProductRoute } from "@/components/pages/owner-beta-product-route";
import { RoutePage } from "@/components/pages/route-page";
import { OwnerBetaDailyPanel } from "@/components/recommendations/owner-beta-daily-panel";
import { OwnerBetaHistory } from "@/components/recommendations/owner-beta-history";
import { OwnerBetaReport } from "@/components/recommendations/owner-beta-report";
import { OwnerBetaRunForm } from "@/components/recommendations/owner-beta-run-form";
import { OwnerBetaRunStatus } from "@/components/recommendations/owner-beta-run-status";
import { OwnerPaperBalancePanel } from "@/components/recommendations/owner-paper-balance-panel";
import { RecommendationHistory } from "@/components/recommendations/recommendation-history";
import { RecommendationReport } from "@/components/recommendations/recommendation-report";
import { RecommendationRunForm } from "@/components/recommendations/recommendation-run-form";
import { RecommendationRunStatus } from "@/components/recommendations/recommendation-run-status";
import { StatePanel } from "@/components/states/state-panel";
import { StrategyDailyControl } from "@/components/strategies/strategy-daily-control";
import type { ApiSession } from "@/lib/api/contracts";
import { ApiProblem, isLoginRequiredError } from "@/lib/api/response";
import { getProductApi } from "@/lib/api/server-products";
import {
  type RecommendationsDictionary,
  recommendationsDictionary,
} from "@/lib/i18n/dictionaries/recommendations";
import { getLocale } from "@/lib/i18n/server";
import { type LicensingStatusModel, permitsUse } from "@/lib/products/contracts";
import type { OwnerBetaRunModel } from "@/lib/products/owner-beta-contracts";
import type { OwnerBetaDailyStateModel } from "@/lib/products/owner-beta-daily-contracts";
import { ownerBetaDailyConfigPath } from "@/lib/products/owner-beta-daily-contracts";
import { retainOwnerBetaHistory } from "@/lib/products/owner-beta-history";

export const dynamic = "force-dynamic";
export const fetchCache = "force-no-store";
export const revalidate = 0;

export const metadata: Metadata = {
  title: "Recommendations",
};

type RecommendationsPageProps = {
  readonly searchParams?: Promise<{
    readonly daily_config_id?: string | string[];
    readonly history_cursor?: string | string[];
    readonly run_id?: string | string[];
  }>;
};

function recommendationLicenseState(status: LicensingStatusModel): string {
  return (
    status.datasets.find((dataset) => dataset.use_kind === "recommendation")?.state ??
    "NOT REPORTED"
  );
}

function blockedPage(message: string, t: RecommendationsDictionary) {
  return (
    <RoutePage description={t.routeDescription} title={t.routeTitle}>
      <StatePanel kind="blocked" message={message} title={t.blockedDataTitle} />
    </RoutePage>
  );
}

function ownerBetaBlockedPage(
  message: string,
  t: RecommendationsDictionary,
  balanceEnabled: boolean,
  balanceIdentity: string,
) {
  return (
    <RoutePage description={t.ownerBetaRouteDescription} title={t.ownerBetaRouteTitle}>
      <aside aria-label={t.warningsAriaLabel} className="warning-strip" role="status">
        <strong>{t.warningsLabel}</strong>
        <p>{t.ownerBetaInputWarning}</p>
        <p>
          {t.ownerBetaAudienceValue} · {t.ownerBetaCapabilityValue} ·{" "}
          {t.ownerBetaVendorSnapshotValue} · {t.ownerBetaStrictPitValue}
        </p>
      </aside>
      <OwnerPaperBalancePanel
        enabled={balanceEnabled}
        key={`${balanceIdentity}:${balanceEnabled}`}
      />
      <StatePanel kind="blocked" message={message} title={t.blockedDataTitle} />
    </RoutePage>
  );
}

function ownerBetaUnavailablePage(
  t: RecommendationsDictionary,
  balanceEnabled: boolean,
  balanceIdentity: string,
) {
  return (
    <RoutePage description={t.ownerBetaRouteDescription} title={t.ownerBetaRouteTitle}>
      <aside aria-label={t.warningsAriaLabel} className="warning-strip" role="status">
        <strong>{t.warningsLabel}</strong>
        <p>{t.ownerBetaInputWarning}</p>
        <p>
          {t.ownerBetaAudienceValue} · {t.ownerBetaCapabilityValue} ·{" "}
          {t.ownerBetaVendorSnapshotValue} · {t.ownerBetaStrictPitValue}
        </p>
      </aside>
      <OwnerPaperBalancePanel
        enabled={balanceEnabled}
        key={`${balanceIdentity}:${balanceEnabled}`}
      />
      <StatePanel kind="error" message={t.unavailableMessage} title={t.unavailableTitle} />
    </RoutePage>
  );
}

function configLabel(config: {
  readonly id: string;
  readonly strategy_id: string;
  readonly strategy_version: string;
}): string {
  return `${config.strategy_id}@${config.strategy_version} (${config.id})`;
}

function noRun(error: unknown): boolean {
  return error instanceof ApiProblem && error.code === "RESOURCE_NOT_FOUND";
}

function matchesDailyPublication({
  configId,
  run,
  state,
}: {
  readonly configId: string;
  readonly run: OwnerBetaRunModel;
  readonly state: OwnerBetaDailyStateModel;
}): boolean {
  return (
    run.id === state.published_run_id &&
    run.strategy_config_id === configId &&
    run.status === "SUCCEEDED" &&
    run.trigger_kind === "DAILY" &&
    run.input_kind === "owner_beta_daily_etf11_price_only_v1" &&
    run.input?.kind === "daily" &&
    run.as_of === state.recommendation_as_of &&
    run.published_at === state.published_at
  );
}

function matchesDailyReservation({
  configId,
  run,
  state,
}: {
  readonly configId: string;
  readonly run: OwnerBetaRunModel;
  readonly state: OwnerBetaDailyStateModel;
}): boolean {
  return (
    run.id === state.current_reservation_run_id &&
    run.strategy_config_id === configId &&
    run.trigger_kind === "DAILY" &&
    run.input_kind === "owner_beta_daily_etf11_price_only_v1" &&
    run.input?.kind === "daily" &&
    run.as_of === state.expected_session
  );
}

async function optionalOwnerBetaRead<T>(read: () => Promise<T>): Promise<T | null> {
  try {
    return await read();
  } catch (error) {
    if (
      isLoginRequiredError(error) ||
      (error instanceof ApiProblem &&
        ["DATASET_BLOCKED", "DATA_ENTITLEMENT_REQUIRED", "FORBIDDEN"].includes(error.code))
    ) {
      throw error;
    }
    return null;
  }
}

async function OwnerBetaRecommendationsProductPage(
  { searchParams }: RecommendationsPageProps,
  t: RecommendationsDictionary,
  balanceEnabled: boolean,
  balanceIdentity: string,
) {
  const query = await searchParams;
  const requestedRunId = query?.run_id;
  const requestedConfigId = query?.daily_config_id;
  const historyCursor = query?.history_cursor;
  if (
    Array.isArray(requestedRunId) ||
    Array.isArray(requestedConfigId) ||
    Array.isArray(historyCursor)
  ) {
    return ownerBetaUnavailablePage(t, balanceEnabled, balanceIdentity);
  }
  const api = await getProductApi();
  try {
    if (requestedConfigId !== undefined) {
      ownerBetaDailyConfigPath(requestedConfigId);
    }
    const licensing = await api.getLicensingStatus();
    if (!permitsUse(licensing, "recommendation")) {
      return ownerBetaBlockedPage(t.entitlementInactiveMessage, t, balanceEnabled, balanceIdentity);
    }

    const [discovery, configs, firstHistory] = await Promise.all([
      optionalOwnerBetaRead(() => api.getOwnerBetaSupportedAsOf()),
      api.getStrategyConfigs(),
      api.getOwnerBetaRecommendationRuns({
        ...(historyCursor === undefined ? {} : { cursor: historyCursor }),
        limit: 100,
      }),
    ]);
    const requestedRun =
      requestedRunId === undefined || requestedRunId === ""
        ? null
        : await api.getOwnerBetaRecommendationRun(requestedRunId);
    if (
      requestedConfigId !== undefined &&
      requestedRun !== null &&
      requestedRun.strategy_config_id !== requestedConfigId
    ) {
      return ownerBetaUnavailablePage(t, balanceEnabled, balanceIdentity);
    }
    const dailyEnabledConfigs = configs.items.filter(
      (config) => config.is_active && config.owner_beta_daily_enabled === true,
    );
    const uniqueDailyEnabledConfigId =
      dailyEnabledConfigs.length === 1 ? dailyEnabledConfigs[0]?.id : undefined;
    const preferredConfigId =
      requestedConfigId ??
      requestedRun?.strategy_config_id ??
      uniqueDailyEnabledConfigId ??
      firstHistory.items[0]?.strategy_config_id;
    const selectedConfig =
      configs.items.find((config) => config.id === preferredConfigId) ??
      (preferredConfigId === undefined ? configs.items[0] : undefined);
    if (requestedConfigId !== undefined && selectedConfig === undefined) {
      return ownerBetaUnavailablePage(t, balanceEnabled, balanceIdentity);
    }
    const configId = selectedConfig?.id ?? preferredConfigId;
    const history = await retainOwnerBetaHistory(
      api.getOwnerBetaRecommendationRuns,
      firstHistory,
      configId,
      historyCursor,
    );
    const selectedRunId = history.runs[0]?.id;
    const dailyState =
      selectedConfig === undefined
        ? null
        : await optionalOwnerBetaRead(() => api.getOwnerBetaDailyState(selectedConfig.id));
    const isOverview = requestedRun === null && historyCursor === undefined;
    if (isOverview && selectedConfig !== undefined && dailyState === null) {
      return ownerBetaUnavailablePage(t, balanceEnabled, balanceIdentity);
    }
    const publishedRunId = isOverview ? (dailyState?.published_run_id ?? null) : null;
    const dailyPublication =
      publishedRunId === null ? null : await api.getOwnerBetaRecommendationRun(publishedRunId);
    if (
      dailyPublication !== null &&
      (selectedConfig === undefined ||
        dailyState === null ||
        !matchesDailyPublication({
          configId: selectedConfig.id,
          run: dailyPublication,
          state: dailyState,
        }))
    ) {
      return ownerBetaUnavailablePage(t, balanceEnabled, balanceIdentity);
    }
    const reservationRunId = isOverview ? (dailyState?.current_reservation_run_id ?? null) : null;
    const reservationRun =
      reservationRunId === null
        ? null
        : reservationRunId === dailyPublication?.id
          ? dailyPublication
          : await api.getOwnerBetaRecommendationRun(reservationRunId);
    if (
      reservationRun !== null &&
      (selectedConfig === undefined ||
        dailyState === null ||
        !matchesDailyReservation({
          configId: selectedConfig.id,
          run: reservationRun,
          state: dailyState,
        }))
    ) {
      return ownerBetaUnavailablePage(t, balanceEnabled, balanceIdentity);
    }
    const selected =
      requestedRun ??
      (isOverview && dailyPublication !== null
        ? null
        : selectedRunId === undefined
          ? null
          : await api.getOwnerBetaRecommendationRun(selectedRunId));
    const successful = history.runs.find((run) => run.status === "SUCCEEDED");
    const report =
      dailyPublication ??
      (selected?.status === "SUCCEEDED"
        ? selected
        : successful === undefined
          ? null
          : await api.getOwnerBetaRecommendationRun(successful.id));
    if (
      (selected !== null && selected.strategy_config_id !== configId) ||
      (report !== null && (report.strategy_config_id !== configId || report.status !== "SUCCEEDED"))
    ) {
      return ownerBetaUnavailablePage(t, balanceEnabled, balanceIdentity);
    }
    const activeConfigs = configs.items.filter((config) => config.is_active);
    const inFlight =
      reservationRun !== null && reservationRun.status !== "SUCCEEDED"
        ? reservationRun
        : selected === null || selected.status === "SUCCEEDED"
          ? null
          : selected;
    const showPreviousResult =
      report !== null &&
      ((selected !== null && report.id !== selected.id) ||
        (dailyPublication !== null &&
          reservationRun !== null &&
          reservationRun.status !== "SUCCEEDED"));
    const olderQuery = new URLSearchParams();
    if (configId !== undefined) {
      olderQuery.set("daily_config_id", configId);
    }
    if (history.nextCursor !== null) {
      olderQuery.set("history_cursor", history.nextCursor);
    }

    return (
      <RoutePage description={t.ownerBetaRouteDescription} title={t.ownerBetaRouteTitle}>
        <aside aria-label={t.warningsAriaLabel} className="warning-strip" role="status">
          <strong>{t.warningsLabel}</strong>
          <p>{t.ownerBetaInputWarning}</p>
          <p>
            {t.ownerBetaAudienceValue} · {t.ownerBetaCapabilityValue} ·{" "}
            {t.ownerBetaVendorSnapshotValue} · {t.ownerBetaStrictPitValue}
          </p>
        </aside>
        <OwnerPaperBalancePanel
          enabled={balanceEnabled}
          key={`${balanceIdentity}:${balanceEnabled}`}
        />
        {configs.items.length === 0 ? null : (
          <section aria-labelledby="owner-beta-config-title" className="workflow-panel">
            <h2 id="owner-beta-config-title">{t.dailyConfigHeading}</h2>
            <form action="/recommendations" className="config-form" method="GET">
              <label className="form-field" htmlFor="daily-config-id">
                <span>{t.selectStrategyConfig}</span>
                <select defaultValue={configId} id="daily-config-id" name="daily_config_id">
                  {configs.items.map((config) => (
                    <option key={config.id} value={config.id}>
                      {configLabel(config)}
                    </option>
                  ))}
                </select>
              </label>
              <button type="submit">{t.dailySelectConfig}</button>
            </form>
            {selectedConfig === undefined ? null : (
              <StrategyDailyControl
                configId={selectedConfig.id}
                enabled={selectedConfig.owner_beta_daily_enabled}
                key={selectedConfig.id}
              />
            )}
          </section>
        )}
        {selectedConfig?.owner_beta_daily_enabled === undefined ? null : (
          <OwnerBetaDailyPanel
            configId={selectedConfig.id}
            initialState={dailyState}
            isOverview={isOverview}
            key={JSON.stringify([
              selectedConfig.id,
              isOverview,
              dailyState?.published_run_id,
              dailyState?.recommendation_as_of,
              dailyState?.published_at,
            ])}
          />
        )}
        {discovery === null || discovery.supported_as_of.length === 0 ? (
          <StatePanel
            kind="error"
            message={t.dailyManualUnavailableMessage}
            title={t.dailyManualUnavailableTitle}
          />
        ) : activeConfigs.length === 0 ? (
          <StatePanel kind="empty" message={t.noConfigMessage} title={t.noConfigTitle} />
        ) : (
          <section aria-labelledby="owner-beta-run-title" className="workflow-panel">
            <div className="section-heading">
              <div>
                <p className="eyebrow">{t.newRunEyebrow}</p>
                <h2 id="owner-beta-run-title">{t.ownerBetaSubmit}</h2>
              </div>
              <p>{t.ownerBetaInputWarning}</p>
            </div>
            <OwnerBetaRunForm
              configs={activeConfigs.map((config) => ({
                id: config.id,
                label: configLabel(config),
              }))}
              defaultAsOf={discovery.default_as_of}
              supportedAsOf={discovery.supported_as_of}
            />
          </section>
        )}
        {inFlight === null ? null : (
          <OwnerBetaRunStatus
            initialStatus={inFlight.status}
            key={inFlight.id}
            runId={inFlight.id}
          />
        )}
        {showPreviousResult ? (
          <aside className="warning-strip" role="status">
            <strong>{t.dailyPreviousResult}</strong>
            <p>{t.dailyPreviousResultHelp}</p>
          </aside>
        ) : null}
        {report === null ? null : <OwnerBetaReport run={report} t={t} />}
        {report === null &&
        inFlight === null &&
        selected === null &&
        history.runs.length === 0 &&
        !history.hasMore ? (
          <StatePanel
            kind="empty"
            message={t.ownerBetaNoRunsMessage}
            title={t.noRecommendationTitle}
          />
        ) : null}
        {history.previousResultSearchIncomplete ? (
          <p role="status">{t.dailyHistoryIncomplete}</p>
        ) : null}
        {history.runs.length === 0 ? null : <OwnerBetaHistory runs={history.runs} t={t} />}
        {history.hasMore ? (
          <Link href={`/recommendations?${olderQuery.toString()}`}>{t.dailyOlderRuns}</Link>
        ) : null}
      </RoutePage>
    );
  } catch (error) {
    if (isLoginRequiredError(error)) {
      redirect("/login");
    }
    if (
      error instanceof ApiProblem &&
      ["DATASET_BLOCKED", "DATA_ENTITLEMENT_REQUIRED", "FORBIDDEN"].includes(error.code)
    ) {
      return ownerBetaBlockedPage(t.entitlementBlockedMessage, t, balanceEnabled, balanceIdentity);
    }
    return ownerBetaUnavailablePage(t, balanceEnabled, balanceIdentity);
  }
}

export default async function RecommendationsPage(props: RecommendationsPageProps) {
  const locale = await getLocale();
  return OwnerBetaProductRoute({
    product: "recommendations",
    renderProduct: (session) => RecommendationsProductPage(props, session),
    title: recommendationsDictionary[locale].routeTitle,
  });
}

async function RecommendationsProductPage(
  { searchParams }: RecommendationsPageProps = {},
  session?: ApiSession,
) {
  const locale = await getLocale();
  const t = recommendationsDictionary[locale];
  if (session?.role === "owner" && session.owner_beta_access_mode === "owner_only") {
    return OwnerBetaRecommendationsProductPage(
      searchParams === undefined ? {} : { searchParams },
      t,
      session.owner_vts_paper_balance_enabled === true,
      session.user_id,
    );
  }
  const requestedRunId = (await searchParams)?.run_id;
  if (Array.isArray(requestedRunId)) {
    return (
      <RoutePage description={t.routeDescription} title={t.routeTitle}>
        <StatePanel kind="error" message={t.unavailableMessage} title={t.unavailableTitle} />
      </RoutePage>
    );
  }
  const api = await getProductApi();
  try {
    const licensing = await api.getLicensingStatus();
    if (!permitsUse(licensing, "recommendation")) {
      return blockedPage(t.entitlementInactiveMessage, t);
    }

    const [configs, latest, history] = await Promise.all([
      api.getStrategyConfigs(),
      api.getLatestRecommendation().catch((error: unknown) => {
        if (noRun(error)) {
          return null;
        }
        throw error;
      }),
      api.getRecommendationRuns(),
    ]);
    const selected =
      requestedRunId === undefined || requestedRunId === ""
        ? null
        : await api.getRecommendationRun(requestedRunId);
    const activeConfigs = configs.items.filter((config) => config.is_active);
    const latestSuccessful = latest?.run ?? null;
    const activeRun = selected ?? latest?.latest_run ?? null;
    const reportRun = selected?.status === "SUCCEEDED" ? selected : latestSuccessful;

    return (
      <RoutePage description={t.routeDescription} title={t.routeTitle}>
        {activeConfigs.length === 0 ? (
          <StatePanel kind="empty" message={t.noConfigMessage} title={t.noConfigTitle} />
        ) : (
          <section aria-labelledby="recommendation-run-title" className="workflow-panel">
            <div className="section-heading">
              <div>
                <p className="eyebrow">{t.newRunEyebrow}</p>
                <h2 id="recommendation-run-title">{t.generateRecommendation}</h2>
              </div>
              <p>{t.newRunHelp}</p>
            </div>
            <RecommendationRunForm
              configs={activeConfigs.map((config) => ({
                id: config.id,
                label: configLabel(config),
              }))}
              defaultAsOf={licensing.as_of}
            />
          </section>
        )}
        {activeRun === null || activeRun.status === "SUCCEEDED" ? null : (
          <RecommendationRunStatus run={activeRun} />
        )}
        {reportRun === null ? (
          activeRun === null && activeConfigs.length > 0 ? (
            <StatePanel
              kind="empty"
              message={t.noRecommendationMessage}
              title={t.noRecommendationTitle}
            />
          ) : null
        ) : (
          <RecommendationReport
            licenseState={recommendationLicenseState(licensing)}
            run={reportRun}
            t={t}
          />
        )}
        <RecommendationHistory runs={history.items} t={t} />
      </RoutePage>
    );
  } catch (error) {
    if (isLoginRequiredError(error)) {
      redirect("/login");
    }
    if (
      error instanceof ApiProblem &&
      ["DATASET_BLOCKED", "DATA_ENTITLEMENT_REQUIRED", "FORBIDDEN"].includes(error.code)
    ) {
      return blockedPage(t.entitlementBlockedMessage, t);
    }
    return (
      <RoutePage description={t.routeDescription} title={t.routeTitle}>
        <StatePanel kind="error" message={t.unavailableMessage} title={t.unavailableTitle} />
      </RoutePage>
    );
  }
}
