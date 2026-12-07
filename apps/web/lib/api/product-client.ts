import type { KyInstance } from "ky";
import type { z } from "zod";
import {
  type BacktestReportModel,
  type BacktestRunModel,
  backtestEquitySchema,
  backtestMetricsSchema,
  backtestPageSchema,
  backtestProvenance,
  backtestTradesSchema,
} from "@/lib/products/backtest-contracts";
import {
  type CandidateFeed,
  candidateFeedSchema,
  DEFAULT_UNIVERSE,
  type SavedScreen,
  type ScreenerQuery,
  type ScreenerResult,
  type StockAnalysisResponse,
  savedScreenListSchema,
  screenerResultSchema,
  stockAnalysisResponseSchema,
  type UniverseKey,
} from "@/lib/products/candidate-contracts";
import {
  type LicensingStatusModel,
  latestRecommendationSchema,
  licensingStatusSchema,
  type PageResult,
  pageSchema,
  type RecommendationLatestModel,
  type RecommendationRunModel,
  recommendationRunSchema,
  type StrategyCatalogItem,
  strategySchema,
} from "@/lib/products/contracts";
import {
  OWNER_BETA_EQUITY_SIGNALS_LATEST_PATH,
  OWNER_BETA_EQUITY_SIGNALS_SCREEN_PATH,
  OWNER_EQUITY_V2_MEMBERSHIPS_PATH,
  OWNER_EQUITY_V2_OVERLAP_DETAILS_PREFERENCE,
  OWNER_EQUITY_V2_SIGNALS_LATEST_PATH,
  OWNER_EQUITY_V2_SIGNALS_SCREEN_PATH,
  type OwnerBetaEquitySignalsDetailModel,
  type OwnerBetaEquitySignalsLatestModel,
  type OwnerBetaEquitySignalsScreenBody,
  type OwnerBetaEquitySignalsScreenModel,
  OwnerEquityV2ChartIntegrityError,
  type OwnerEquityV2ChartModel,
  type OwnerEquityV2ChartRange,
  type OwnerEquityV2LatestSignalsModel,
  type OwnerEquityV2MembershipListModel,
  type OwnerEquityV2MembershipStatusModel,
  type OwnerEquityV2ScreenBody,
  type OwnerEquityV2ScreenSignalsModel,
  type OwnerEquityV2SignalDetailModel,
  ownerBetaEquitySignalsDetailPath,
  ownerBetaEquitySignalsDetailSchema,
  ownerBetaEquitySignalsLatestSchema,
  ownerBetaEquitySignalsScreenBodySchema,
  ownerBetaEquitySignalsScreenSchema,
  ownerEquityV2ChartErrorEnvelopeSchema,
  ownerEquityV2ChartPath,
  ownerEquityV2ChartRequestMatches,
  ownerEquityV2ChartSchema,
  ownerEquityV2LatestSignalsSchema,
  ownerEquityV2MembershipListSchema,
  ownerEquityV2MembershipStatusSchema,
  ownerEquityV2ScreenBodySchema,
  ownerEquityV2ScreenSignalsSchema,
  ownerEquityV2SignalDetailPath,
  ownerEquityV2SignalDetailSchema,
} from "@/lib/products/equity-signals-contracts";
import { type LiveConnectionModel, liveConnectionSchema } from "@/lib/products/live-contracts";
import {
  OWNER_BETA_PRICE_ONLY_RUNS_PATH,
  OWNER_BETA_PRICE_ONLY_SUPPORTED_AS_OF_PATH,
  type OwnerBetaRunModel,
  type OwnerBetaRunPageModel,
  type OwnerBetaSupportedAsOfModel,
  ownerBetaRunPageSchema,
  ownerBetaRunPath,
  ownerBetaRunSchema,
  ownerBetaSupportedAsOfSchema,
} from "@/lib/products/owner-beta-contracts";
import {
  type OwnerBetaDailyStateModel,
  ownerBetaDailyStatePath,
  ownerBetaDailyStateSchema,
} from "@/lib/products/owner-beta-daily-contracts";
import {
  type OwnerBetaHistoryQuery,
  ownerBetaHistoryQueryString,
} from "@/lib/products/owner-beta-history";
import {
  type OwnerBetaSimulationPage,
  type OwnerBetaSimulationRunsQuery,
  type OwnerBetaSimulationVersionedRun,
  ownerBetaSimulationPageSchema,
  ownerBetaSimulationPairPath,
  ownerBetaSimulationPairSchema,
  ownerBetaSimulationRunPath,
  ownerBetaSimulationRunsPath,
  ownerBetaSimulationVersionedRunSchema,
} from "@/lib/products/owner-beta-simulation-contracts";
import {
  type NotificationModel,
  notificationSchema,
  OWNER_BETA_PAPER_STATE_PATH,
  type OwnerBetaPaperStateModel,
  ownerBetaPaperStateSchema,
  type PaperAccountModel,
  type PaperLineageModel,
  type PaperParityModel,
  type PaperPerformanceModel,
  paperAccountSchema,
  paperLineageSchema,
  paperOrderSchema,
  paperParitySchema,
  paperPerformanceSchema,
  paperPositionSchema,
  type RebalancePreviewModel,
  rebalancePreviewSchema,
  type StrategyConfigModel,
  strategyConfigSchema,
} from "@/lib/products/paper-contracts";
import { ApiProblem, parseApiResponse } from "./response";
import { createServerTransport, type ServerApiClientOptions } from "./server-client";

export type ProductApiClient = {
  readonly getBacktestReport: (run: BacktestRunModel) => Promise<BacktestReportModel>;
  readonly getBacktestRuns: () => Promise<z.infer<typeof backtestPageSchema>>;
  readonly getOwnerBetaSimulationRuns: (
    query?: OwnerBetaSimulationRunsQuery,
  ) => Promise<OwnerBetaSimulationPage>;
  readonly getOwnerBetaSimulationRun: (runId: string) => Promise<OwnerBetaSimulationVersionedRun>;
  readonly getOwnerBetaSimulationPair: (
    runId: string,
  ) => Promise<z.infer<typeof ownerBetaSimulationPairSchema>>;
  readonly getLatestRecommendation: () => Promise<RecommendationLatestModel>;
  readonly getRecommendationRun: (runId: string) => Promise<RecommendationRunModel>;
  readonly getLicensingStatus: () => Promise<LicensingStatusModel>;
  readonly getRecommendationRuns: () => Promise<PageResult<RecommendationRunModel>>;
  readonly getOwnerBetaRecommendationRuns: (
    query?: OwnerBetaHistoryQuery,
  ) => Promise<OwnerBetaRunPageModel>;
  readonly getOwnerBetaDailyState: (configId: string) => Promise<OwnerBetaDailyStateModel>;
  readonly getOwnerBetaRecommendationRun: (runId: string) => Promise<OwnerBetaRunModel>;
  readonly getOwnerBetaSupportedAsOf: () => Promise<OwnerBetaSupportedAsOfModel>;
  readonly getOwnerBetaEquitySignalsLatest: () => Promise<OwnerBetaEquitySignalsLatestModel>;
  readonly screenOwnerBetaEquitySignals: (
    body: OwnerBetaEquitySignalsScreenBody,
  ) => Promise<OwnerBetaEquitySignalsScreenModel>;
  readonly getOwnerBetaEquitySignalDetail: (
    instrumentId: string,
  ) => Promise<OwnerBetaEquitySignalsDetailModel>;
  readonly getOwnerEquityV2Memberships: () => Promise<OwnerEquityV2MembershipListModel>;
  readonly getOwnerEquityV2MembershipStatus: (
    membershipId: string,
  ) => Promise<OwnerEquityV2MembershipStatusModel>;
  readonly getOwnerEquityV2LatestSignals: () => Promise<OwnerEquityV2LatestSignalsModel>;
  readonly screenOwnerEquityV2Signals: (
    body: OwnerEquityV2ScreenBody,
  ) => Promise<OwnerEquityV2ScreenSignalsModel>;
  readonly getOwnerEquityV2SignalDetail: (
    instrumentId: string,
  ) => Promise<OwnerEquityV2SignalDetailModel>;
  readonly getOwnerEquityV2Chart: (
    instrumentId: string,
    snapshotId: string,
    range: OwnerEquityV2ChartRange,
  ) => Promise<OwnerEquityV2ChartModel>;
  readonly getStrategies: () => Promise<PageResult<StrategyCatalogItem>>;
  readonly getPaperAccounts: () => Promise<PageResult<PaperAccountModel>>;
  readonly getOwnerBetaPaperState: () => Promise<OwnerBetaPaperStateModel>;
  readonly getPaperAccount: (accountId: string) => Promise<PaperAccountModel>;
  readonly getNotifications: () => Promise<PageResult<NotificationModel>>;
  readonly getStrategyConfigs: () => Promise<PageResult<StrategyConfigModel>>;
  readonly getLiveConnections: () => Promise<PageResult<LiveConnectionModel>>;
  readonly getCandidateFeed: (asOf?: string, universe?: UniverseKey) => Promise<CandidateFeed>;
  readonly getSavedScreens: () => Promise<{ readonly items: readonly SavedScreen[] }>;
  readonly getStockAnalysis: (
    instrumentId: string,
    asOf?: string,
    universe?: UniverseKey,
  ) => Promise<StockAnalysisResponse>;
  readonly queryScreener: (query: ScreenerQuery) => Promise<ScreenerResult>;
  readonly getPaperPerformance: (accountId: string) => Promise<PaperPerformanceModel>;
  readonly getPaperLineage: (accountId: string) => Promise<PaperLineageModel>;
  readonly getPaperParity: (accountId: string, asOf: string) => Promise<PaperParityModel>;
  readonly getPaperPositions: (
    accountId: string,
  ) => Promise<PageResult<z.infer<typeof paperPositionSchema>>>;
  readonly getPaperOrders: (
    accountId: string,
  ) => Promise<PageResult<z.infer<typeof paperOrderSchema>>>;
  readonly getRebalancePreview: (
    accountId: string,
    previewId: string,
  ) => Promise<RebalancePreviewModel>;
};

const paperAccountPageSchema = pageSchema(paperAccountSchema);
const paperPositionPageSchema = pageSchema(paperPositionSchema);
const paperOrderPageSchema = pageSchema(paperOrderSchema);
const notificationPageSchema = pageSchema(notificationSchema);
const strategyConfigPageSchema = pageSchema(strategyConfigSchema);
const liveConnectionPageSchema = pageSchema(liveConnectionSchema);

const strategyPageSchema = pageSchema(strategySchema);
const recommendationPageSchema = pageSchema(recommendationRunSchema);

async function getParsed<Output>(
  client: KyInstance,
  path: string,
  schema: z.ZodType<Output>,
  headers?: Record<string, string>,
): Promise<Output> {
  const response =
    headers === undefined
      ? await client.get(path.slice(1))
      : await client.get(path.slice(1), { headers });
  return parseApiResponse(response, schema);
}

async function getOwnerEquityV2ChartParsed(
  client: KyInstance,
  instrumentId: string,
  snapshotId: string,
  range: OwnerEquityV2ChartRange,
): Promise<OwnerEquityV2ChartModel> {
  const response = await client.get(
    ownerEquityV2ChartPath(instrumentId, snapshotId, range).slice(1),
  );
  if (!response.ok) {
    const body = await response
      .clone()
      .json()
      .catch(() => undefined);
    const envelope = ownerEquityV2ChartErrorEnvelopeSchema.safeParse(body);
    if (envelope.success) throw new ApiProblem(response.status, envelope.data);
  }
  const chart = await parseApiResponse(response, ownerEquityV2ChartSchema);
  if (!ownerEquityV2ChartRequestMatches(chart, { instrumentId, snapshotId, range }))
    throw new OwnerEquityV2ChartIntegrityError();
  return chart;
}

export function createProductApiClient(options: ServerApiClientOptions): ProductApiClient {
  const client = createServerTransport(options);
  return {
    getBacktestReport: async (run) => {
      const encodedRunId = encodeURIComponent(run.id);
      const [metrics, equity, trades] = await Promise.all([
        getParsed(client, `/api/v1/backtests/${encodedRunId}/metrics`, backtestMetricsSchema),
        getParsed(client, `/api/v1/backtests/${encodedRunId}/equity`, backtestEquitySchema),
        getParsed(client, `/api/v1/backtests/${encodedRunId}/trades`, backtestTradesSchema),
      ]);
      return { equity, metrics, provenance: backtestProvenance(run), run, trades };
    },
    getBacktestRuns: () => getParsed(client, "/api/v1/backtests", backtestPageSchema),
    getOwnerBetaSimulationRuns: (query) =>
      getParsed(client, ownerBetaSimulationRunsPath(query), ownerBetaSimulationPageSchema),
    getOwnerBetaSimulationRun: (runId) =>
      getParsed(client, ownerBetaSimulationRunPath(runId), ownerBetaSimulationVersionedRunSchema),
    getOwnerBetaSimulationPair: (runId) =>
      getParsed(client, ownerBetaSimulationPairPath(runId), ownerBetaSimulationPairSchema),
    getCandidateFeed: (asOf, universe = DEFAULT_UNIVERSE) => {
      const path =
        asOf === undefined
          ? "/api/v1/candidates/feed/latest"
          : `/api/v1/candidates/feed/${encodeURIComponent(asOf)}`;
      const params = new URLSearchParams({ universe });
      return getParsed(client, `${path}?${params.toString()}`, candidateFeedSchema);
    },
    getLatestRecommendation: () =>
      getParsed(client, "/api/v1/recommendations/latest", latestRecommendationSchema),
    getLicensingStatus: () => getParsed(client, "/api/v1/licensing-status", licensingStatusSchema),
    getRecommendationRuns: () =>
      getParsed(client, "/api/v1/recommendations/runs", recommendationPageSchema),
    getOwnerBetaRecommendationRuns: (query) =>
      getParsed(
        client,
        OWNER_BETA_PRICE_ONLY_RUNS_PATH + ownerBetaHistoryQueryString(query),
        ownerBetaRunPageSchema,
      ),
    getOwnerBetaDailyState: (configId) =>
      getParsed(client, ownerBetaDailyStatePath(configId), ownerBetaDailyStateSchema),
    getOwnerBetaRecommendationRun: (runId) =>
      getParsed(client, ownerBetaRunPath(runId), ownerBetaRunSchema),
    getOwnerBetaSupportedAsOf: () =>
      getParsed(client, OWNER_BETA_PRICE_ONLY_SUPPORTED_AS_OF_PATH, ownerBetaSupportedAsOfSchema),
    getOwnerBetaEquitySignalsLatest: () =>
      getParsed(client, OWNER_BETA_EQUITY_SIGNALS_LATEST_PATH, ownerBetaEquitySignalsLatestSchema),
    screenOwnerBetaEquitySignals: async (body) => {
      const requestBody = ownerBetaEquitySignalsScreenBodySchema.parse(body);
      const response = await client.post(OWNER_BETA_EQUITY_SIGNALS_SCREEN_PATH.slice(1), {
        json: requestBody,
      });
      return parseApiResponse(response, ownerBetaEquitySignalsScreenSchema);
    },
    getOwnerBetaEquitySignalDetail: (instrumentId) =>
      getParsed(
        client,
        ownerBetaEquitySignalsDetailPath(instrumentId),
        ownerBetaEquitySignalsDetailSchema,
      ),
    getOwnerEquityV2Memberships: () =>
      getParsed(
        client,
        OWNER_EQUITY_V2_MEMBERSHIPS_PATH,
        ownerEquityV2MembershipListSchema,
        { Prefer: OWNER_EQUITY_V2_OVERLAP_DETAILS_PREFERENCE },
      ),
    getOwnerEquityV2MembershipStatus: (membershipId) =>
      getParsed(
        client,
        `${OWNER_EQUITY_V2_MEMBERSHIPS_PATH}/${encodeURIComponent(membershipId)}`,
        ownerEquityV2MembershipStatusSchema,
        { Prefer: OWNER_EQUITY_V2_OVERLAP_DETAILS_PREFERENCE },
      ),
    getOwnerEquityV2LatestSignals: () =>
      getParsed(client, OWNER_EQUITY_V2_SIGNALS_LATEST_PATH, ownerEquityV2LatestSignalsSchema),
    screenOwnerEquityV2Signals: async (body) => {
      const requestBody = ownerEquityV2ScreenBodySchema.parse(body);
      const response = await client.post(OWNER_EQUITY_V2_SIGNALS_SCREEN_PATH.slice(1), {
        json: requestBody,
      });
      return parseApiResponse(response, ownerEquityV2ScreenSignalsSchema);
    },
    getOwnerEquityV2SignalDetail: (instrumentId) =>
      getParsed(
        client,
        ownerEquityV2SignalDetailPath(instrumentId),
        ownerEquityV2SignalDetailSchema,
      ),
    getOwnerEquityV2Chart: (instrumentId, snapshotId, range) =>
      getOwnerEquityV2ChartParsed(client, instrumentId, snapshotId, range),
    getRecommendationRun: (runId) =>
      getParsed(
        client,
        `/api/v1/recommendations/runs/${encodeURIComponent(runId)}`,
        recommendationRunSchema,
      ),
    getStrategies: () => getParsed(client, "/api/v1/strategies", strategyPageSchema),
    getPaperAccounts: () => getParsed(client, "/api/v1/paper/accounts", paperAccountPageSchema),
    getOwnerBetaPaperState: () =>
      getParsed(client, OWNER_BETA_PAPER_STATE_PATH, ownerBetaPaperStateSchema),
    getNotifications: () => getParsed(client, "/api/v1/notifications", notificationPageSchema),
    getStrategyConfigs: () =>
      getParsed(client, "/api/v1/strategy-configs", strategyConfigPageSchema),
    getLiveConnections: () =>
      getParsed(client, "/api/v1/admin/live/connections", liveConnectionPageSchema),
    getSavedScreens: () => getParsed(client, "/api/v1/screener/screens", savedScreenListSchema),
    getStockAnalysis: (instrumentId, asOf, universe = DEFAULT_UNIVERSE) => {
      const params = new URLSearchParams({ universe });
      if (asOf !== undefined) params.set("date", asOf);
      return getParsed(
        client,
        `/api/v1/stocks/${encodeURIComponent(instrumentId)}/analysis?${params.toString()}`,
        stockAnalysisResponseSchema,
      );
    },
    getPaperAccount: (accountId) =>
      getParsed(
        client,
        `/api/v1/paper/accounts/${encodeURIComponent(accountId)}`,
        paperAccountSchema,
      ),
    getPaperPerformance: (accountId) =>
      getParsed(
        client,
        `/api/v1/paper/accounts/${encodeURIComponent(accountId)}/performance`,
        paperPerformanceSchema,
      ),
    getPaperLineage: (accountId) =>
      getParsed(
        client,
        `/api/v1/paper/accounts/${encodeURIComponent(accountId)}/lineage`,
        paperLineageSchema,
      ),
    getPaperParity: (accountId, asOf) =>
      getParsed(
        client,
        `/api/v1/paper/accounts/${encodeURIComponent(accountId)}/parity?as_of=${encodeURIComponent(asOf)}`,
        paperParitySchema,
      ),
    getPaperPositions: (accountId) =>
      getParsed(
        client,
        `/api/v1/paper/accounts/${encodeURIComponent(accountId)}/positions`,
        paperPositionPageSchema,
      ),
    getPaperOrders: (accountId) =>
      getParsed(
        client,
        `/api/v1/paper/accounts/${encodeURIComponent(accountId)}/orders`,
        paperOrderPageSchema,
      ),
    getRebalancePreview: (accountId, previewId) =>
      getParsed(
        client,
        `/api/v1/paper/accounts/${encodeURIComponent(accountId)}/recommendation-previews/${encodeURIComponent(previewId)}`,
        rebalancePreviewSchema,
      ),
    queryScreener: async (query) => {
      const response = await client.post("api/v1/screener/query", { json: query });
      return parseApiResponse(response, screenerResultSchema);
    },
  };
}
