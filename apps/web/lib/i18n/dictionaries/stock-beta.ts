import type { LocaleDictionary } from "@/lib/i18n/locale";
import type {
  OwnerEquityV2ChartRange,
  OwnerEquityV2OverlapConflict,
} from "@/lib/products/equity-signals-contracts";

export type StockBetaIsolatedConflictDetails = {
  readonly admittedDate: string | undefined;
  readonly firstConflict: OwnerEquityV2OverlapConflict | undefined;
  readonly requestedThrough: string;
};

export type StockBetaDictionary = {
  readonly activityDescription: string;
  readonly activityHeading: string;
  readonly activityPolicy: string;
  readonly activityProxyLabel: string;
  readonly activityTabLabel: string;
  readonly betaLabel: string;
  readonly columnViewHeading: string;
  readonly columnViewLabel: string;
  readonly addInstrument: string;
  readonly addInstrumentDescription: string;
  readonly addInstrumentHeading: string;
  readonly addInstrumentSuccess: string;
  readonly addingInstrument: string;
  readonly activeInstrumentsLabel: string;
  readonly asOfLabel: string;
  readonly averageVolumeLabel: string;
  readonly backToWorkspace: string;
  readonly bearishLabel: string;
  readonly bullishLabel: string;
  readonly cancel: string;
  readonly capacityLabel: string;
  readonly changeLabel: string;
  readonly chartIntegrityMessage: string;
  readonly chartKeyboardInstructions: string;
  readonly chartLoadingMessage: string;
  readonly chartNetworkMessage: string;
  readonly chartNoDataLabel: string;
  readonly chartNotReadyMessage: string;
  readonly chartPreparingMessage: string;
  readonly chartRangeLabel: string;
  readonly chartRangeOption: (range: OwnerEquityV2ChartRange) => string;
  readonly chartUpdatingLabel: string;
  readonly chartResetLabel: string;
  readonly chartRendererLoadingLabel: string;
  readonly chartRendererFailureLabel: string;
  readonly chartAttributionLabel: string;
  readonly closeLabel: string;
  readonly conditionLabel: string;
  readonly conditionMatrixDescription: string;
  readonly conditionMatrixHeading: string;
  readonly conditionPolicy: string;
  readonly configuredResultsLabel: string;
  readonly contractFailureMessage: string;
  readonly coverageLabel: string;
  readonly coverageTargetLabel: string;
  readonly currentResultsDescription: string;
  readonly currentSnapshotLabel: string;
  readonly corporateActionCaveat: string;
  readonly dateLabel: string;
  readonly detailLinkLabel: string;
  readonly filtersEyebrow: string;
  readonly detailDescription: string;
  readonly detailEyebrow: string;
  readonly detailFreshnessHeading: string;
  readonly detailFreshnessStatusLabel: string;
  readonly detailRefreshLabel: string;
  readonly detailRefreshingLabel: string;
  readonly currentDetailFreshnessMessage: (asOf: string, expectedAsOf: string) => string;
  readonly staleDetailFreshnessMessage: (asOf: string, expectedAsOf: string) => string;
  readonly expectedAsOfLabel: string;
  readonly detailTitle: (instrument: string) => string;
  readonly disable: string;
  readonly disableConfirmation: string;
  readonly disablePrompt: string;
  readonly disableSuccess: string;
  readonly disabling: string;
  readonly drawdown120Label: string;
  readonly downLabel: string;
  readonly eodCloseLabel: string;
  readonly emptyMembershipsMessage: string;
  readonly emptyMembershipsTitle: string;
  readonly failureCodeLabel: string;
  readonly admittedDataDateLabel: string;
  readonly unknownDataDate: string;
  readonly refreshFailed: string;
  readonly refreshOverlapFailureCountLabel: string;
  readonly refreshRequestedThroughLabel: string;
  readonly refreshPreservedData: string;
  readonly refreshOverlapChanged: string;
  readonly refreshConflictSessionLabel: string;
  readonly refreshConflictFieldsLabel: string;
  readonly refreshConflictDetailsUnavailable: string;
  readonly firstSessionLabel: string;
  readonly generationLabel: string;
  readonly highLabel: string;
  readonly genericUnavailableMessage: string;
  readonly genericUnavailableTitle: string;
  readonly instrumentCodeHint: string;
  readonly instrumentCodeLabel: string;
  readonly instrumentDetailLink: string;
  readonly instrumentHeaderDescription: string;
  readonly instrumentLabel: string;
  readonly instrumentNotFoundMessage: string;
  readonly instrumentNotFoundTitle: string;
  readonly isolatedConflictMessage: (details: StockBetaIsolatedConflictDetails) => string;
  readonly isolatedConflictTitle: string;
  readonly overlapIsolatedLabel: string;
  readonly overlapIsolatedNotice: string;
  readonly intradayQuoteBasePriceLabel: string;
  readonly intradayQuoteBasePricePolicy: string;
  readonly intradayQuoteChangeLabel: string;
  readonly intradayQuoteChangePercentLabel: string;
  readonly intradayQuoteClosed: string;
  readonly intradayQuoteDemanding: string;
  readonly intradayQuoteDescription: string;
  readonly intradayDisabledNotice: string;
  readonly intradayQuoteDirectionDown: string;
  readonly intradayQuoteDirectionFlat: string;
  readonly intradayQuoteDirectionLabel: string;
  readonly intradayQuoteDirectionLimitDown: string;
  readonly intradayQuoteDirectionLimitUp: string;
  readonly intradayQuoteDirectionUp: string;
  readonly intradayQuoteHalted: string;
  readonly intradayQuoteHeading: string;
  readonly intradayQuoteLastSuccessLabel: string;
  readonly intradayQuoteNoActiveDemand: string;
  readonly intradayQuoteOffline: string;
  readonly intradayQuotePolling: string;
  readonly intradayQuotePriceLabel: string;
  readonly intradayQuoteRefreshFailed: string;
  readonly intradayQuoteReady: string;
  readonly intradayQuoteStale: string;
  readonly intradayQuoteUnknown: string;
  readonly intradayQuoteUnavailable: string;
  readonly integrityMessage: string;
  readonly integrityTitle: string;
  readonly invalidInstrumentCode: string;
  readonly lastSessionLabel: string;
  readonly latestCloseLabel: string;
  readonly lowLabel: string;
  readonly lifecycleLabel: string;
  readonly lifecycleBackfilling: string;
  readonly lifecycleDisabled: string;
  readonly lifecycleFailed: string;
  readonly lifecycleInsufficientHistory: string;
  readonly lifecycleMaterializing: string;
  readonly lifecycleReady: string;
  readonly lifecycleRequested: string;
  readonly lifecycleValidating: string;
  readonly membershipStatusHeading: string;
  readonly minimumCoverageLabel: string;
  readonly neutralLabel: string;
  readonly nonPitPolicy: string;
  readonly noResultsMessage: string;
  readonly noSearchResultsMessage: string;
  readonly notAvailableLabel: string;
  readonly notReadyMessage: string;
  readonly notReadyTitle: string;
  readonly previewEmptyMessage: string;
  readonly observedCoverageLabel: string;
  readonly openDetailLabel: string;
  readonly originalPricePolicy: string;
  readonly originalUnadjustedLabel: string;
  readonly openLabel: string;
  readonly ownerOnlyPolicy: string;
  readonly pageDescription: string;
  readonly pageTitle: string;
  readonly policyAriaLabel: string;
  readonly policyBoundaryDescription: string;
  readonly policyBoundaryDetailsLabel: string;
  readonly policyBoundaryHeading: string;
  readonly policyBoundarySummary: string;
  readonly policyMaxActiveLabel: string;
  readonly priceAxisLabel: string;
  readonly priceChartLabel: string;
  readonly priceTabLabel: string;
  readonly pollErrorMessage: string;
  readonly pollingMessage: string;
  readonly provenanceDescription: string;
  readonly provenanceDisclosureLabel: string;
  readonly provenanceHeading: string;
  readonly publishedAtLabel: string;
  readonly rankLabel: string;
  readonly rankTableCaption: string;
  readonly rankTableHeading: string;
  readonly rawValueLabel: string;
  readonly readOnlyBadgeLabel: string;
  readonly remainingCapacityLabel: string;
  readonly requestFailure: (code: string) => string;
  readonly resultCountLabel: string;
  readonly retry: string;
  readonly retrying: string;
  readonly retrySuccess: string;
  readonly return120Label: string;
  readonly return20Label: string;
  readonly return60Label: string;
  readonly returnsDescription: string;
  readonly returnsHeading: string;
  readonly returnsTabLabel: string;
  readonly riskDescription: string;
  readonly riskHeading: string;
  readonly scoreLabel: string;
  readonly searchHint: string;
  readonly searchLabel: string;
  readonly searchMatchesLabel: string;
  readonly searchPlaceholder: string;
  readonly selectForPreview: string;
  readonly selectedObservationLabel: string;
  readonly signalDecompositionDescription: string;
  readonly signalDecompositionHeading: string;
  readonly signalMetricsHeading: string;
  readonly signalProfileDescription: string;
  readonly signalProfileHeading: string;
  readonly signalUnavailableMessage: string;
  readonly signalUnavailableTitle: string;
  readonly signalsHeading: string;
  readonly sma20Label: string;
  readonly sma60Label: string;
  readonly staleChartMessage: (asOf: string, expectedAsOf: string) => string;
  readonly snapshotDescription: string;
  readonly snapshotHeading: string;
  readonly snapshotIdLabel: string;
  readonly snapshotRowsLabel: string;
  readonly snapshotTapeDescription: string;
  readonly snapshotTapeHeading: string;
  readonly tableConditionLabel: string;
  readonly targetCoverageLabel: string;
  readonly terminalContextLabel: string;
  readonly topFiveHeading: string;
  readonly topFiveInTableLabel: string;
  readonly totalMembershipsLabel: string;
  readonly unchangedLabel: string;
  readonly universeHashLabel: string;
  readonly universeLabel: string;
  readonly unverifiableChartMessage: string;
  readonly upLabel: string;
  readonly trendGroupHeading: string;
  readonly volatility120Label: string;
  readonly volatility20Label: string;
  readonly volatility60Label: string;
  readonly volatilityGroupHeading: string;
  readonly volatilityTabLabel: string;
  readonly volumeRatioLabel: string;
  readonly volumeAxisLabel: string;
  readonly volumeLabel: string;
  readonly vendorSnapshotPolicy: string;
  readonly warningLabel: string;
  readonly zeroAxisLabel: string;
};

export const stockBetaDictionary: LocaleDictionary<StockBetaDictionary> = {
  en: {
    activityDescription:
      "Moving averages, volume, volume ratio, and trading-value activity from the V2 signal row.",
    activityHeading: "Trend and activity",
    activityPolicy:
      "Volume and trading value are activity/liquidity proxies, not execution liquidity.",
    activityProxyLabel: "20-session trading-value activity",
    activityTabLabel: "Activity",
    betaLabel: "BETA",
    columnViewHeading: "Visible ranking columns",
    columnViewLabel: "Columns",
    addInstrument: "Add instrument",
    addInstrumentDescription:
      "Enter one exact six-digit KRX code; capacity and preparation are server-managed.",
    addInstrumentHeading: "V2 universe management",
    addInstrumentSuccess: "The instrument was accepted and preparation has started.",
    addingInstrument: "Adding…",
    activeInstrumentsLabel: "Active",
    asOfLabel: "As of",
    averageVolumeLabel: "20-session average volume",
    backToWorkspace: "Back to stock signal beta",
    bearishLabel: "Bearish",
    bullishLabel: "Bullish",
    cancel: "Cancel",
    capacityLabel: "Policy capacity",
    changeLabel: "Change",
    chartIntegrityMessage: "Chart integrity could not be verified. No price data is shown.",
    chartKeyboardInstructions:
      "Focus the chart, then use ArrowLeft or ArrowRight to move one observation, or Home and End to jump.",
    chartLoadingMessage: "Loading EOD chart data…",
    chartNetworkMessage: "The EOD chart could not be loaded. No previous price data is shown.",
    chartNoDataLabel: "No valid EOD price observations are available.",
    chartNotReadyMessage: "EOD chart data is not ready for this selected instrument.",
    chartPreparingMessage: "The EOD chart is being prepared or is unavailable.",
    chartRangeLabel: "EOD chart range",
    chartRangeOption: (range) => range.toUpperCase(),
    chartUpdatingLabel: "Updating EOD chart…",
    chartResetLabel: "Reset zoom",
    chartRendererLoadingLabel: "Loading interactive chart…",
    chartRendererFailureLabel: "Interactive chart unavailable. The price values are hidden.",
    chartAttributionLabel: "Chart attribution",
    closeLabel: "Close",
    conditionLabel: "Condition",
    conditionMatrixDescription:
      "Equal-area tiles preserve server order and the returned condition.",
    conditionMatrixHeading: "Condition matrix",
    conditionPolicy:
      "BULLISH / NEUTRAL / BEARISH are conditions, not probabilities, target prices, buy/sell calls, weights, or orders.",
    configuredResultsLabel: "Current V2 snapshot",
    contractFailureMessage:
      "The server returned data outside the approved V2 contract. No unverified content is shown.",
    coverageLabel: "Coverage",
    coverageTargetLabel: "target",
    currentResultsDescription: "Current V2 rows in server order.",
    currentSnapshotLabel: "Current snapshot",
    corporateActionCaveat:
      "Corporate actions are not adjusted and can create discontinuities or distort returns.",
    dateLabel: "Date",
    detailLinkLabel: "Detail",
    filtersEyebrow: "V2 universe",
    detailDescription: "Inspect one V2 price-and-volume signal without V1 fallback data.",
    detailEyebrow: "V2 signal",
    detailFreshnessHeading: "Latest EOD data",
    detailFreshnessStatusLabel: "Status",
    detailRefreshLabel: "Refresh",
    detailRefreshingLabel: "Refreshing…",
    currentDetailFreshnessMessage: (asOf, expectedAsOf) =>
      `EOD data is current: as of ${asOf}; latest confirmed trading date ${expectedAsOf}.`,
    staleDetailFreshnessMessage: (asOf, expectedAsOf) =>
      `EOD data is stale: as of ${asOf}; latest confirmed trading date ${expectedAsOf}.`,
    expectedAsOfLabel: "Latest confirmed trading date",
    detailTitle: (instrument) => `Stock signal beta · ${instrument}`,
    disable: "Disable",
    disableConfirmation: "Confirm disable",
    disablePrompt:
      "Soft-disable this membership? Its evidence remains retained while its signal is hidden.",
    disableSuccess: "The membership was disabled.",
    disabling: "Disabling…",
    drawdown120Label: "120-session maximum drawdown",
    downLabel: "Down",
    eodCloseLabel: "Completed EOD close",
    emptyMembershipsMessage:
      "No research instruments are configured. Add an exact six-digit KRX code.",
    emptyMembershipsTitle: "No configured instruments",
    failureCodeLabel: "Typed failure",
    admittedDataDateLabel: "Data through",
    unknownDataDate: "Not yet available",
    refreshFailed: "Update failed",
    refreshOverlapFailureCountLabel: "Overlap failure jobs in this admitted generation",
    refreshRequestedThroughLabel: "Requested through",
    refreshPreservedData: "Showing the last approved data.",
    refreshOverlapChanged: "The new daily bars differ from the approved data.",
    refreshConflictSessionLabel: "First conflicting session",
    refreshConflictFieldsLabel: "Changed fields",
    refreshConflictDetailsUnavailable:
      "The first conflicting session and changed fields are unavailable for this failure.",
    firstSessionLabel: "First session",
    generationLabel: "Generation",
    highLabel: "High",
    genericUnavailableMessage:
      "Stock signal beta is unavailable. No stale, synthetic, or V1 fallback data is shown.",
    genericUnavailableTitle: "Stock signal beta unavailable",
    instrumentCodeHint: "Exactly six ASCII digits; names and arbitrary URLs are not accepted.",
    instrumentCodeLabel: "KRX code",
    instrumentDetailLink: "Open detail",
    instrumentHeaderDescription:
      "Server-supplied V2 instrument ID, generation, rank, score, condition, and as-of.",
    instrumentLabel: "Instrument ID",
    instrumentNotFoundMessage: "No current V2 signal matches this membership.",
    instrumentNotFoundTitle: "Instrument signal not found",
    isolatedConflictMessage: ({ admittedDate, firstConflict, requestedThrough }) => {
      const admitted = admittedDate ?? "not yet available";
      const base = `This READY membership is isolated from the latest V2 signal snapshot while an overlap conflict remains unresolved (admitted data through ${admitted}; failed refresh requested through ${requestedThrough}).`;
      if (firstConflict === undefined) {
        return `${base} Healthy READY stocks continue updating. Return to the workspace to inspect or disable this membership.`;
      }
      return `${base} First conflicting session: ${firstConflict.session_date} (changed fields: ${firstConflict.changed_fields.join(", ")}). Healthy READY stocks continue updating.`;
    },
    isolatedConflictTitle: "Instrument isolated due to overlap conflict",
    overlapIsolatedLabel: "Isolated from latest snapshot",
    overlapIsolatedNotice:
      "Isolated from the latest signal snapshot while this overlap conflict is unresolved; healthy READY stocks continue updating.",
    intradayQuoteBasePriceLabel: "Base price",
    intradayQuoteBasePricePolicy: "Not previous close",
    intradayQuoteChangeLabel: "Change from previous day",
    intradayQuoteChangePercentLabel: "Change percent",
    intradayQuoteClosed: "Market closed",
    intradayQuoteDemanding: "Starting periodic quote demand…",
    intradayQuoteDescription: "Owner-only current KRX quote cache; separate from the EOD signal.",
    intradayDisabledNotice: "Intraday quote collection is not enabled.",
    intradayQuoteDirectionDown: "Down",
    intradayQuoteDirectionFlat: "Flat",
    intradayQuoteDirectionLabel: "Direction",
    intradayQuoteDirectionLimitDown: "Limit down",
    intradayQuoteDirectionLimitUp: "Limit up",
    intradayQuoteDirectionUp: "Up",
    intradayQuoteHalted: "Instrument halted",
    intradayQuoteHeading: "Intraday price · periodic refresh",
    intradayQuoteLastSuccessLabel: "Last successful quote",
    intradayQuoteNoActiveDemand:
      "Quote collection is paused because there is no active demand; the last quote is retained.",
    intradayQuoteOffline: "Updates paused while offline or hidden.",
    intradayQuotePolling: "Waiting for the next validated quote…",
    intradayQuotePriceLabel: "Current price",
    intradayQuoteRefreshFailed: "Quote refresh failed; the last successful quote is retained.",
    intradayQuoteReady: "Validated cache",
    intradayQuoteStale: "Quote is stale; last successful value retained.",
    intradayQuoteUnknown: "Market state unknown",
    intradayQuoteUnavailable: "Current quote is unavailable. EOD data is unchanged.",
    integrityMessage: "The V2 snapshot failed its integrity boundary. No rows are shown.",
    integrityTitle: "Signal snapshot integrity failed",
    invalidInstrumentCode: "Enter exactly six ASCII digits.",
    lastSessionLabel: "Last session",
    latestCloseLabel: "Latest EOD close",
    lowLabel: "Low",
    lifecycleLabel: "Lifecycle",
    lifecycleBackfilling: "Backfilling",
    lifecycleDisabled: "Disabled",
    lifecycleFailed: "Failed",
    lifecycleInsufficientHistory: "Insufficient history",
    lifecycleMaterializing: "Materializing",
    lifecycleReady: "Ready",
    lifecycleRequested: "Requested",
    lifecycleValidating: "Validating",
    membershipStatusHeading: "Membership status",
    minimumCoverageLabel: "minimum",
    neutralLabel: "Neutral",
    nonPitPolicy: "This is not strict point-in-time evidence; dates identify the current snapshot.",
    noResultsMessage: "The current V2 snapshot has no signal rows.",
    noSearchResultsMessage: "No instrument ID in this response matches the search.",
    notAvailableLabel: "not available",
    notReadyMessage: "Manage memberships while the first READY universe snapshot is prepared.",
    notReadyTitle: "Signals are not ready",
    observedCoverageLabel: "observed",
    openDetailLabel: "Open detail",
    originalPricePolicy:
      "Original/unadjusted prices are used; corporate actions can distort returns and drawdowns.",
    originalUnadjustedLabel: "Original / unadjusted price",
    openLabel: "Open",
    ownerOnlyPolicy:
      "Owner-only managed KRX research instruments; this is not index membership or the whole market.",
    previewEmptyMessage: "Select a V2 signal row to inspect its returned metrics.",
    pageDescription: "Private Owner-managed V2 price-and-volume research workspace.",
    pageTitle: "Stock signal beta",
    policyAriaLabel: "Stock signal beta policy boundary",
    policyBoundaryDescription: "Read-only V2 price-and-volume evidence.",
    policyBoundaryDetailsLabel: "Read the complete policy boundary",
    policyBoundaryHeading: "Research policy boundary",
    policyBoundarySummary: "Owner only · Read only · Original price · No account or order actions",
    policyMaxActiveLabel: "Maximum",
    priceAxisLabel: "Price",
    priceChartLabel: "EOD price chart",
    priceTabLabel: "Price",
    pollErrorMessage: "Status refresh failed; the last validated membership state remains visible.",
    pollingMessage: "Refreshing lifecycle and snapshot state…",
    provenanceDescription: "Only the actual V2 snapshot identifiers returned by the API.",
    provenanceDisclosureLabel: "Show V2 snapshot fields",
    provenanceHeading: "V2 snapshot",
    publishedAtLabel: "Published",
    rankLabel: "Rank",
    rankTableCaption: "V2 ranked price-and-volume signal table",
    rankTableHeading: "Ranked signals",
    rawValueLabel: "API value",
    readOnlyBadgeLabel: "READ ONLY",
    remainingCapacityLabel: "Remaining",
    requestFailure: (code) => `Request failed with typed code ${code}.`,
    resultCountLabel: "Rows",
    retry: "Retry",
    retrying: "Retrying…",
    retrySuccess: "A new preparation request was accepted.",
    return120Label: "120-session return",
    return20Label: "20-session return",
    return60Label: "60-session return",
    returnsDescription: "Raw 20-, 60-, and 120-session returns from this V2 row.",
    returnsHeading: "Returns",
    returnsTabLabel: "Returns",
    riskDescription: "Raw volatility, drawdown, and moving-average values from this V2 row.",
    riskHeading: "Risk and price levels",
    scoreLabel: "Score",
    searchHint: "Instrument IDs in this response only",
    searchLabel: "Search signals",
    searchMatchesLabel: "matches",
    searchPlaceholder: "Instrument ID",
    selectForPreview: "Select signal",
    selectedObservationLabel: "Selected observation",
    signalDecompositionDescription:
      "Returned score, condition, generation, and numeric row fields—without inferred factors.",
    signalDecompositionHeading: "Signal decomposition",
    signalMetricsHeading: "Signal metrics",
    signalProfileDescription: "Compare the exact V2 row values by horizon.",
    signalProfileHeading: "Selected signal profile",
    signalUnavailableMessage:
      "No current V2 snapshot is available. Manage memberships; no stale signals are shown.",
    signalUnavailableTitle: "Signal snapshot unavailable",
    signalsHeading: "Latest V2 signals",
    sma20Label: "20-session moving average",
    sma60Label: "60-session moving average",
    staleChartMessage: (asOf, expectedAsOf) =>
      `EOD data is stale: as of ${asOf}; expected ${expectedAsOf}.`,
    snapshotDescription: "Actual V2 snapshot identity and publication fields.",
    snapshotHeading: "Snapshot",
    snapshotIdLabel: "Snapshot ID",
    snapshotRowsLabel: "Rows",
    snapshotTapeDescription: "Current V2 leaders in the server-supplied order.",
    snapshotTapeHeading: "Current snapshot tape",
    tableConditionLabel: "Condition",
    targetCoverageLabel: "Target",
    terminalContextLabel: "OWNER ONLY · READ ONLY · ORIGINAL PRICE",
    topFiveHeading: "Top 5",
    topFiveInTableLabel: "API top-five rows are emphasized without reranking.",
    totalMembershipsLabel: "Memberships",
    unchangedLabel: "Unchanged",
    trendGroupHeading: "Drawdown and moving averages",
    universeHashLabel: "Universe SHA-256",
    universeLabel: "Universe",
    unverifiableChartMessage:
      "The latest EOD close cannot be verified against the expected market date.",
    upLabel: "Up",
    volatility120Label: "120-session volatility",
    volatility20Label: "20-session volatility",
    volatility60Label: "60-session volatility",
    volatilityGroupHeading: "Volatility",
    volatilityTabLabel: "Volatility",
    volumeRatioLabel: "20/60 volume ratio",
    volumeAxisLabel: "Volume",
    volumeLabel: "Volume",
    vendorSnapshotPolicy: "Signals are shown only from the current published V2 snapshot.",
    warningLabel: "Boundary",
    zeroAxisLabel: "Zero axis",
  },
  ko: {
    activityDescription: "V2 신호 행의 이동평균, 거래량, 거래량 비율 및 거래대금 활동성입니다.",
    activityHeading: "추세와 활동성",
    activityPolicy: "거래량과 거래대금은 활동성·유동성 프록시이며 체결 유동성이 아닙니다.",
    activityProxyLabel: "20거래일 거래대금 활동성",
    activityTabLabel: "활동성",
    betaLabel: "BETA",
    columnViewHeading: "표시할 순위 열",
    columnViewLabel: "열",
    addInstrument: "종목 추가",
    addInstrumentDescription:
      "정확한 KRX 코드 6자리 하나를 입력하세요. 용량과 준비 과정은 서버가 관리합니다.",
    addInstrumentHeading: "V2 유니버스 관리",
    addInstrumentSuccess: "종목을 접수했고 준비를 시작했습니다.",
    addingInstrument: "추가 중…",
    activeInstrumentsLabel: "활성",
    asOfLabel: "기준일",
    averageVolumeLabel: "20거래일 평균 거래량",
    backToWorkspace: "종목 신호 베타로 돌아가기",
    bearishLabel: "하락",
    bullishLabel: "상승",
    cancel: "취소",
    capacityLabel: "정책 용량",
    changeLabel: "등락",
    chartIntegrityMessage: "차트 무결성을 확인할 수 없습니다. 가격 데이터는 표시하지 않습니다.",
    chartKeyboardInstructions:
      "차트에 초점을 둔 뒤 왼쪽/오른쪽 화살표로 관측치를 이동하거나 Home/End로 처음과 끝으로 이동하세요.",
    chartLoadingMessage: "EOD 차트 데이터를 불러오는 중…",
    chartNetworkMessage: "EOD 차트를 불러올 수 없습니다. 이전 가격 데이터는 표시하지 않습니다.",
    chartNoDataLabel: "유효한 EOD 가격 관측치가 없습니다.",
    chartNotReadyMessage: "선택한 종목의 EOD 차트 데이터가 아직 준비되지 않았습니다.",
    chartPreparingMessage: "EOD 차트를 준비 중이거나 사용할 수 없습니다.",
    chartRangeLabel: "EOD 차트 기간",
    chartRangeOption: (range) => range.toUpperCase(),
    chartUpdatingLabel: "EOD 차트 갱신 중…",
    chartResetLabel: "확대/축소 초기화",
    chartRendererLoadingLabel: "대화형 차트를 불러오는 중…",
    chartRendererFailureLabel: "대화형 차트를 사용할 수 없습니다. 가격 값은 숨겨집니다.",
    chartAttributionLabel: "차트 출처",
    closeLabel: "종가",
    conditionLabel: "조건",
    conditionMatrixDescription: "동일 면적 타일이 서버 순서와 반환 조건을 보존합니다.",
    conditionMatrixHeading: "조건 매트릭스",
    conditionPolicy:
      "BULLISH/NEUTRAL/BEARISH는 조건이며 확률, 목표가, 매수·매도, 비중 또는 주문이 아닙니다.",
    configuredResultsLabel: "현재 V2 스냅샷",
    contractFailureMessage:
      "서버가 승인된 V2 계약 밖의 데이터를 반환했습니다. 검증되지 않은 내용은 표시하지 않습니다.",
    coverageLabel: "커버리지",
    coverageTargetLabel: "목표",
    currentResultsDescription: "서버 순서를 보존한 현재 V2 행입니다.",
    currentSnapshotLabel: "현재 스냅샷",
    corporateActionCaveat:
      "기업행동은 조정하지 않아 차트 단절 또는 수익률 왜곡이 생길 수 있습니다.",
    dateLabel: "날짜",
    detailLinkLabel: "상세",
    filtersEyebrow: "V2 유니버스",
    detailDescription: "V1 대체 데이터 없이 한 V2 가격·거래량 신호를 확인합니다.",
    detailEyebrow: "V2 신호",
    detailFreshnessHeading: "일봉 데이터",
    detailFreshnessStatusLabel: "상태",
    detailRefreshLabel: "새로고침",
    detailRefreshingLabel: "새로고침 중…",
    currentDetailFreshnessMessage: (asOf, expectedAsOf) =>
      `일봉 데이터가 최신입니다. 기준일 ${asOf}, 확인된 최신 거래일 ${expectedAsOf}.`,
    staleDetailFreshnessMessage: (asOf, expectedAsOf) =>
      `일봉 데이터가 오래되었습니다. 기준일 ${asOf}, 확인된 최신 거래일 ${expectedAsOf}.`,
    expectedAsOfLabel: "확인된 최신 거래일",
    detailTitle: (instrument) => `종목 신호 베타 · ${instrument}`,
    disable: "비활성화",
    disableConfirmation: "비활성화 확인",
    disablePrompt: "이 멤버십을 소프트 비활성화할까요? 근거는 보존되고 신호는 즉시 숨깁니다.",
    disableSuccess: "멤버십을 비활성화했습니다.",
    disabling: "비활성화 중…",
    drawdown120Label: "120거래일 최대 낙폭",
    downLabel: "하락",
    eodCloseLabel: "완료 EOD 종가",
    emptyMembershipsMessage: "구성된 연구 종목이 없습니다. 정확한 KRX 코드 6자리를 추가하세요.",
    emptyMembershipsTitle: "구성 종목 없음",
    failureCodeLabel: "유형화된 실패",
    admittedDataDateLabel: "데이터 기준일",
    unknownDataDate: "아직 없음",
    refreshFailed: "갱신 실패",
    refreshOverlapFailureCountLabel: "현재 승인 세대의 겹침 충돌 실패 작업 수",
    refreshRequestedThroughLabel: "갱신 대상일",
    refreshPreservedData: "마지막 승인 데이터를 표시하고 있습니다.",
    refreshOverlapChanged: "기존 일봉과 새 응답의 값이 달라 갱신을 중단했습니다.",
    refreshConflictSessionLabel: "첫 충돌 거래일",
    refreshConflictFieldsLabel: "변경 필드",
    refreshConflictDetailsUnavailable:
      "이 실패 기록에는 충돌 거래일과 변경 필드가 남아 있지 않습니다.",
    firstSessionLabel: "첫 세션",
    generationLabel: "세대",
    highLabel: "고가",
    genericUnavailableMessage:
      "종목 신호 베타를 사용할 수 없습니다. 오래된·합성·V1 대체 데이터는 표시하지 않습니다.",
    genericUnavailableTitle: "종목 신호 베타 사용 불가",
    instrumentCodeHint: "ASCII 숫자 6자리만 허용하며 이름이나 임의 URL은 받지 않습니다.",
    instrumentCodeLabel: "KRX 코드",
    instrumentDetailLink: "상세 열기",
    instrumentHeaderDescription:
      "서버가 반환한 V2 종목 ID, 세대, 순위, 점수, 조건 및 기준일입니다.",
    instrumentLabel: "종목 ID",
    instrumentNotFoundMessage: "이 멤버십과 일치하는 현재 V2 신호가 없습니다.",
    instrumentNotFoundTitle: "종목 신호 없음",
    isolatedConflictMessage: ({ admittedDate, firstConflict, requestedThrough }) => {
      const admitted = admittedDate ?? "아직 없음";
      const base = `이 READY 멤버십은 겹침 충돌이 해결될 때까지 최신 V2 신호 스냅샷에서 격리되었습니다(승인 데이터 기준일: ${admitted}, 실패한 갱신 대상일: ${requestedThrough}).`;
      if (firstConflict === undefined) {
        return `${base} 정상 READY 종목은 계속 갱신됩니다. 워크스페이스로 돌아가 상태를 확인하거나 비활성화하세요.`;
      }
      return `${base} 첫 충돌 거래일: ${firstConflict.session_date}(변경 필드: ${firstConflict.changed_fields.join(", ")}). 정상 READY 종목은 계속 갱신됩니다.`;
    },
    isolatedConflictTitle: "겹침 충돌로 격리된 종목",
    overlapIsolatedLabel: "최신 스냅샷에서 격리됨",
    overlapIsolatedNotice:
      "겹침 충돌이 해결될 때까지 최신 신호 스냅샷에서 격리되었으며, 정상 READY 종목은 계속 갱신됩니다.",
    intradayQuoteBasePriceLabel: "기준 가격",
    intradayQuoteBasePricePolicy: "전일 종가 아님",
    intradayQuoteChangeLabel: "전일 대비 변동",
    intradayQuoteChangePercentLabel: "변동률",
    intradayQuoteClosed: "장 마감",
    intradayQuoteDemanding: "장중 현재가 조회를 시작하는 중…",
    intradayQuoteDescription: "EOD 신호와 분리된 Owner 전용 KRX 현재가 캐시입니다.",
    intradayDisabledNotice: "장중 현재가 수집이 활성화되지 않았습니다.",
    intradayQuoteDirectionDown: "하락",
    intradayQuoteDirectionFlat: "보합",
    intradayQuoteDirectionLabel: "방향",
    intradayQuoteDirectionLimitDown: "하한가",
    intradayQuoteDirectionLimitUp: "상한가",
    intradayQuoteDirectionUp: "상승",
    intradayQuoteHalted: "종목 거래 정지",
    intradayQuoteHeading: "장중 현재가 · 주기적 조회",
    intradayQuoteLastSuccessLabel: "마지막 성공 조회",
    intradayQuoteNoActiveDemand:
      "활성 수요가 없어 현재가 수집을 일시 중지했으며 마지막 현재가를 유지합니다.",
    intradayQuoteOffline: "오프라인이거나 화면이 숨겨져 있어 조회를 멈췄습니다.",
    intradayQuotePolling: "다음 검증된 현재가를 기다리는 중…",
    intradayQuotePriceLabel: "현재가",
    intradayQuoteRefreshFailed: "현재가 새로고침에 실패했습니다. 마지막 성공 현재가를 유지합니다.",
    intradayQuoteReady: "검증된 캐시",
    intradayQuoteStale: "현재가가 오래되어 마지막 성공 값을 유지합니다.",
    intradayQuoteUnknown: "시장 상태 확인 불가",
    intradayQuoteUnavailable: "현재가를 사용할 수 없습니다. EOD 데이터는 변경되지 않습니다.",
    integrityMessage: "V2 스냅샷이 무결성 경계를 통과하지 못했습니다. 행을 표시하지 않습니다.",
    integrityTitle: "신호 스냅샷 무결성 실패",
    invalidInstrumentCode: "ASCII 숫자 6자리를 정확히 입력하세요.",
    lastSessionLabel: "마지막 세션",
    latestCloseLabel: "최신 EOD 종가",
    lowLabel: "저가",
    lifecycleLabel: "수명주기",
    lifecycleBackfilling: "백필 중",
    lifecycleDisabled: "비활성",
    lifecycleFailed: "실패",
    lifecycleInsufficientHistory: "이력 부족",
    lifecycleMaterializing: "구체화 중",
    lifecycleReady: "준비됨",
    lifecycleRequested: "요청됨",
    lifecycleValidating: "검증 중",
    membershipStatusHeading: "멤버십 상태",
    minimumCoverageLabel: "최소",
    neutralLabel: "중립",
    nonPitPolicy: "엄격한 PIT 근거가 아니며 날짜는 현재 스냅샷을 식별합니다.",
    noResultsMessage: "현재 V2 스냅샷에 신호 행이 없습니다.",
    noSearchResultsMessage: "현재 응답에서 검색어와 일치하는 종목 ID가 없습니다.",
    notAvailableLabel: "확인 불가",
    notReadyMessage: "첫 READY 유니버스 스냅샷이 준비되는 동안 멤버십을 관리하세요.",
    notReadyTitle: "신호 준비 중",
    observedCoverageLabel: "관측",
    openDetailLabel: "상세 열기",
    originalPricePolicy:
      "원주가(비조정 가격)를 사용하며 기업행사로 수익률과 낙폭이 왜곡될 수 있습니다.",
    originalUnadjustedLabel: "원주가 / 비조정 가격",
    openLabel: "시가",
    ownerOnlyPolicy:
      "오너 전용 관리형 KRX 연구 종목이며 지수 편입이나 전체 시장을 뜻하지 않습니다.",
    previewEmptyMessage: "반환 지표를 보려면 V2 신호 행을 선택하세요.",
    pageDescription: "오너 관리형 V2 가격·거래량 비공개 연구 워크스페이스입니다.",
    pageTitle: "종목 신호 베타",
    policyAriaLabel: "종목 신호 베타 정책 경계",
    policyBoundaryDescription: "읽기 전용 V2 가격·거래량 근거입니다.",
    policyBoundaryDetailsLabel: "전체 정책 경계 읽기",
    policyBoundaryHeading: "연구 정책 경계",
    policyBoundarySummary: "오너 전용 · 읽기 전용 · 원주가 · 계좌/주문 없음",
    policyMaxActiveLabel: "최대",
    priceAxisLabel: "가격",
    priceChartLabel: "EOD 가격 차트",
    priceTabLabel: "가격",
    pollErrorMessage: "상태 갱신에 실패해 마지막으로 검증된 멤버십 상태를 표시합니다.",
    pollingMessage: "수명주기와 스냅샷 상태 갱신 중…",
    provenanceDescription: "API가 반환한 실제 V2 스냅샷 식별자만 표시합니다.",
    provenanceDisclosureLabel: "V2 스냅샷 필드 보기",
    provenanceHeading: "V2 스냅샷",
    publishedAtLabel: "발행",
    rankLabel: "순위",
    rankTableCaption: "V2 가격·거래량 신호 순위 표",
    rankTableHeading: "신호 순위",
    rawValueLabel: "API 값",
    readOnlyBadgeLabel: "읽기 전용",
    remainingCapacityLabel: "잔여",
    requestFailure: (code) => `유형화된 코드 ${code}로 요청이 실패했습니다.`,
    resultCountLabel: "행",
    retry: "재시도",
    retrying: "재시도 중…",
    retrySuccess: "새 준비 요청을 접수했습니다.",
    return120Label: "120거래일 수익률",
    return20Label: "20거래일 수익률",
    return60Label: "60거래일 수익률",
    returnsDescription: "이 V2 행의 원본 20·60·120거래일 수익률입니다.",
    returnsHeading: "수익률",
    returnsTabLabel: "수익률",
    riskDescription: "이 V2 행의 원본 변동성, 낙폭 및 이동평균 값입니다.",
    riskHeading: "위험과 가격 수준",
    scoreLabel: "점수",
    searchHint: "현재 응답의 종목 ID만",
    searchLabel: "신호 검색",
    searchMatchesLabel: "개 일치",
    searchPlaceholder: "종목 ID",
    selectForPreview: "신호 선택",
    selectedObservationLabel: "선택한 관측치",
    signalDecompositionDescription: "추론 팩터 없이 반환된 점수, 조건, 세대 및 숫자 행 필드입니다.",
    signalDecompositionHeading: "신호 분해",
    signalMetricsHeading: "신호 지표",
    signalProfileDescription: "정확한 V2 행 값을 기간별로 비교합니다.",
    signalProfileHeading: "선택 신호 프로필",
    signalUnavailableMessage:
      "현재 V2 스냅샷이 없습니다. 멤버십을 관리할 수 있으며 오래된 신호는 표시하지 않습니다.",
    signalUnavailableTitle: "신호 스냅샷 없음",
    signalsHeading: "최신 V2 신호",
    sma20Label: "20거래일 이동평균",
    sma60Label: "60거래일 이동평균",
    staleChartMessage: (asOf, expectedAsOf) =>
      `EOD 데이터가 오래되었습니다: 기준일 ${asOf}; 예상 기준일 ${expectedAsOf}.`,
    snapshotDescription: "실제 V2 스냅샷 식별 및 발행 필드입니다.",
    snapshotHeading: "스냅샷",
    snapshotIdLabel: "스냅샷 ID",
    snapshotRowsLabel: "행 수",
    snapshotTapeDescription: "서버가 제공한 순서의 현재 V2 선두 행입니다.",
    snapshotTapeHeading: "현재 스냅샷 테이프",
    tableConditionLabel: "조건",
    targetCoverageLabel: "목표",
    terminalContextLabel: "오너 전용 · 읽기 전용 · 원주가",
    topFiveHeading: "Top 5",
    topFiveInTableLabel: "API Top 5 행을 재순위 없이 강조합니다.",
    totalMembershipsLabel: "멤버십",
    unchangedLabel: "보합",
    trendGroupHeading: "낙폭과 이동평균",
    universeHashLabel: "유니버스 SHA-256",
    universeLabel: "유니버스",
    unverifiableChartMessage: "최신 EOD 종가의 예상 시장 기준일을 확인할 수 없습니다.",
    upLabel: "상승",
    volatility120Label: "120거래일 변동성",
    volatility20Label: "20거래일 변동성",
    volatility60Label: "60거래일 변동성",
    volatilityGroupHeading: "변동성",
    volatilityTabLabel: "변동성",
    volumeRatioLabel: "20/60 거래량 비율",
    volumeAxisLabel: "거래량",
    volumeLabel: "거래량",
    vendorSnapshotPolicy: "현재 발행된 V2 스냅샷의 신호만 표시합니다.",
    warningLabel: "경계",
    zeroAxisLabel: "0축",
  },
};
