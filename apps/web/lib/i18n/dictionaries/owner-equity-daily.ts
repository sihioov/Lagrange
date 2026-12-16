import type { LocaleDictionary } from "@/lib/i18n/locale";
import type { OwnerEquityDailyWaitingReasonModel } from "@/lib/products/owner-equity-daily-contracts";

export type OwnerEquityDailyDictionary = {
  readonly heading: string;
  readonly description: string;
  readonly modelOnlyNotice: string;
  readonly enabledLabel: string;
  readonly savingLabel: string;
  readonly refreshLabel: string;
  readonly refreshingLabel: string;
  readonly statusLabel: string;
  readonly statusOff: string;
  readonly statusNoInstruments: string;
  readonly statusNoReady: string;
  readonly statusRightsUnavailable: string;
  readonly statusHoliday: string;
  readonly statusCalendarUnverified: string;
  readonly statusOutsideWindow: string;
  readonly statusWaiting: string;
  readonly statusPublished: (date: string) => string;
  readonly statusMissed: (date: string) => string;
  readonly statusUnknown: string;
  readonly countsLabel: (active: number, ready: number) => string;
  readonly preparingLabel: string;
  readonly insufficientHistoryLabel: string;
  readonly failedLabel: string;
  readonly failureReasonLabel: string;
  readonly waitingReasonLabel: string;
  readonly waitingReasonMessages: Readonly<Record<OwnerEquityDailyWaitingReasonModel, string>>;
  readonly cutoffLabel: string;
  readonly lastPublicationLabel: (date: string) => string;
  readonly historyLabel: string;
  readonly choosePublication: string;
  readonly loadOlderLabel: string;
  readonly loadingOlderLabel: string;
  readonly noHistory: string;
  readonly viewPublicationLabel: string;
  readonly dateLabel: string;
  readonly publishedAtLabel: string;
  readonly evaluatedCountLabel: string;
  readonly selectedCountLabel: string;
  readonly cashLabel: string;
  readonly selectedHeading: string;
  readonly excludedHeading: string;
  readonly noSelection: string;
  readonly noExclusions: string;
  readonly rankLabel: string;
  readonly instrumentLabel: string;
  readonly orderLabel: string;
  readonly weightLabel: string;
  readonly conditionLabel: string;
  readonly reasonLabel: string;
  readonly return20Label: string;
  readonly sma20Label: string;
  readonly sma60Label: string;
  readonly volatility120Label: string;
  readonly reasonSelected: string;
  readonly reasonNotBullish: string;
  readonly reasonLimit: string;
  readonly provenanceLabel: string;
  readonly membershipIdLabel: string;
  readonly generationLabel: string;
  readonly generationIdLabel: string;
  readonly membershipSnapshotNote: string;
  readonly entitlementExpired: string;
  readonly accessDenied: string;
  readonly entitlementOffActionLabel: string;
  readonly contractFailure: string;
  readonly requestFailure: (code: string) => string;
  readonly genericFailure: string;
  readonly historyFailure: string;
  readonly detailFailure: string;
  readonly settingsSaved: (enabled: boolean) => string;
};

export const ownerEquityDailyDictionary: LocaleDictionary<OwnerEquityDailyDictionary> = {
  en: {
    heading: "Daily recommendation",
    description: "Owner-only allocations from the saved ranking of your READY registered stocks.",
    modelOnlyNotice:
      "Research model only · unadjusted prices · no account access or orders. Corporate actions can distort returns.",
    enabledLabel: "Enable automatic Daily evaluations",
    savingLabel: "Saving setting…",
    refreshLabel: "Refresh status and history",
    refreshingLabel: "Refreshing…",
    statusLabel: "Today’s status",
    statusOff: "Automatic evaluations are off. Existing publications remain available in history.",
    statusNoInstruments:
      "No active registered stocks. Add a stock before enabling Daily evaluations.",
    statusNoReady:
      "Registered stocks are still preparing. No allocation is available until at least one is READY.",
    statusRightsUnavailable:
      "The recommendation data entitlement is unavailable. Results and history are blocked.",
    statusHoliday: "The KRX calendar confirms that this is not a trading day.",
    statusCalendarUnverified: "The KRX trading date could not be confirmed. No date was assumed.",
    statusOutsideWindow: "This date is outside today’s evaluation window.",
    statusWaiting:
      "Waiting for verified inputs through the latest settled trading session (T-1) for your registered READY stocks.",
    statusPublished: (date) => `A publication is available for ${date}.`,
    statusMissed: (date) =>
      `No publication was completed for ${date}. No late result will be backfilled.`,
    statusUnknown: "Daily status is unavailable.",
    countsLabel: (active, ready) => `${active} active · ${ready} READY`,
    preparingLabel: "Preparing",
    insufficientHistoryLabel: "Insufficient history",
    failedLabel: "Failed",
    failureReasonLabel: "Failure codes",
    waitingReasonLabel: "Waiting reason",
    waitingReasonMessages: {
      evaluation_pending:
        "Waiting for the worker's first evaluation pass inside today's publication window.",
      ready_bars_pending:
        "Waiting for approved bars through the latest settled trading session (T-1). Stocks with unresolved overlap conflicts are isolated; Daily waits when every READY stock is still pending or isolated.",
      snapshot_missing:
        "Eligible READY stocks have approved bars through the latest settled trading session (T-1), but the V2 signal snapshot for that session has not been published yet.",
      snapshot_generation_mismatch:
        "The V2 signal snapshot for the latest settled trading session (T-1) arrived, but its eligible stocks or approved generations no longer match your current READY list.",
      snapshot_version_unsupported:
        "The V2 signal snapshot for the latest settled trading session (T-1) uses a missing or unsupported factor version.",
      snapshot_verification_failed:
        "The V2 signal snapshot or bar provenance for the latest settled trading session (T-1) failed integrity verification.",
    },
    cutoffLabel: "Evaluation cutoff",
    lastPublicationLabel: (date) =>
      `Latest available publication: ${date}. Its saved date is shown below.`,
    historyLabel: "Publication history",
    choosePublication: "Choose a publication",
    loadOlderLabel: "Load older publications",
    loadingOlderLabel: "Loading older publications…",
    noHistory: "No Daily publications are available yet.",
    viewPublicationLabel: "Viewing saved publication",
    dateLabel: "Evaluation date",
    publishedAtLabel: "Published at (KST)",
    evaluatedCountLabel: "Evaluated",
    selectedCountLabel: "Selected",
    cashLabel: "Residual cash",
    selectedHeading: "Selected stocks",
    excludedHeading: "Evaluated exclusions",
    noSelection: "No stocks met the selection conditions. The allocation remains 100% cash.",
    noExclusions: "Every evaluated stock was selected.",
    rankLabel: "Rank",
    instrumentLabel: "Registered stock",
    orderLabel: "Recommendation order",
    weightLabel: "Target weight",
    conditionLabel: "Condition",
    reasonLabel: "Reason",
    return20Label: "20-session return",
    sma20Label: "20-session average",
    sma60Label: "60-session average",
    volatility120Label: "120-session volatility",
    reasonSelected: "Selected by the v1 ranking rule",
    reasonNotBullish: "Did not meet the bullish conditions",
    reasonLimit: "Bullish, beyond the five-stock selection limit",
    provenanceLabel: "Saved input provenance",
    membershipIdLabel: "Membership ID",
    generationLabel: "Generation",
    generationIdLabel: "Generation ID",
    membershipSnapshotNote:
      "Rows use the membership and approved generation saved with this publication. Later registration changes apply to a future publication.",
    entitlementExpired:
      "The recommendation use entitlement has expired or is unavailable. The API blocked publication and history access.",
    accessDenied: "This Owner-only recommendation view is not available to this session.",
    entitlementOffActionLabel: "Turn off automatic recommendations",
    contractFailure:
      "The server response did not match the approved Daily contract. No unverified rows are shown.",
    requestFailure: (code) => `The request failed with typed code ${code}.`,
    genericFailure: "Daily recommendations are temporarily unavailable.",
    historyFailure: "Publication history could not be loaded.",
    detailFailure: "The selected publication could not be loaded.",
    settingsSaved: (enabled) =>
      enabled ? "Automatic Daily evaluations are enabled." : "Automatic Daily evaluations are off.",
  },
  ko: {
    heading: "등록 종목 Daily 추천",
    description: "READY 등록 종목의 저장된 순위를 바탕으로 오너 전용 목표 비중을 표시합니다.",
    modelOnlyNotice:
      "연구용 모형 · 비조정 원주가 · 계좌 접근 및 주문 없음. 기업행사로 수익률이 왜곡될 수 있습니다.",
    enabledLabel: "Daily 자동 평가 사용",
    savingLabel: "설정 저장 중…",
    refreshLabel: "상태와 이력 새로고침",
    refreshingLabel: "새로고침 중…",
    statusLabel: "오늘 상태",
    statusOff: "자동 평가가 꺼져 있습니다. 기존 발행은 이력에서 계속 볼 수 있습니다.",
    statusNoInstruments: "활성 등록 종목이 없습니다. Daily 평가 전에 종목을 등록하세요.",
    statusNoReady: "등록 종목을 준비하고 있습니다. READY 종목이 있어야 비중을 계산할 수 있습니다.",
    statusRightsUnavailable:
      "추천 데이터 사용 권리를 확인할 수 없습니다. 결과와 이력을 차단했습니다.",
    statusHoliday: "KRX 달력에서 휴장일로 확인했습니다.",
    statusCalendarUnverified: "KRX 거래일을 확인할 수 없습니다. 기준일을 추정하지 않았습니다.",
    statusOutsideWindow: "오늘의 평가 시간 범위가 아닙니다.",
    statusWaiting:
      "등록된 READY 종목의 직전 확정 거래일(T-1) 기준 검증된 입력이 준비되기를 기다리고 있습니다.",
    statusPublished: (date) => `${date} 기준 발행 결과가 있습니다.`,
    statusMissed: (date) =>
      `${date} 발행을 완료하지 못했습니다. 늦은 자료로 과거 결과를 만들지 않습니다.`,
    statusUnknown: "Daily 상태를 확인할 수 없습니다.",
    countsLabel: (active, ready) => `활성 ${active}개 · READY ${ready}개`,
    preparingLabel: "준비 중",
    insufficientHistoryLabel: "이력 부족",
    failedLabel: "실패",
    failureReasonLabel: "실패 코드",
    waitingReasonLabel: "대기 사유",
    waitingReasonMessages: {
      evaluation_pending: "오늘 발행 시간창 안에서 워커의 첫 평가 실행을 기다리고 있습니다.",
      ready_bars_pending:
        "직전 확정 거래일(T-1) 일봉 승인을 기다리고 있습니다. 겹침 충돌 종목은 격리되며, 모든 READY 종목이 대기 중이거나 격리된 경우 Daily 평가가 대기합니다.",
      snapshot_missing:
        "대상 READY 종목의 직전 확정 거래일(T-1) 일봉은 준비됐으나 해당 거래일 기준 V2 신호 스냅숏이 아직 발행되지 않았습니다.",
      snapshot_generation_mismatch:
        "직전 확정 거래일(T-1) 기준 V2 신호 스냅숏이 도착했으나 대상 종목 목록이나 승인 세대가 현재 READY 상태와 일치하지 않습니다.",
      snapshot_version_unsupported:
        "직전 확정 거래일(T-1) 기준 V2 신호 스냅숏의 팩터 버전이 누락되었거나 지원되지 않습니다.",
      snapshot_verification_failed:
        "직전 확정 거래일(T-1) 기준 V2 신호 스냅숏 또는 일봉 출처 검증을 통과하지 못했습니다.",
    },
    cutoffLabel: "평가 마감",
    lastPublicationLabel: (date) =>
      `가장 최근 발행: ${date}. 아래 결과에도 저장된 기준일을 표시합니다.`,
    historyLabel: "발행 이력",
    choosePublication: "발행 선택",
    loadOlderLabel: "이전 발행 더 보기",
    loadingOlderLabel: "이전 발행을 불러오는 중…",
    noHistory: "아직 Daily 발행 이력이 없습니다.",
    viewPublicationLabel: "조회 중인 저장 발행",
    dateLabel: "평가 기준일",
    publishedAtLabel: "발행 시각 (KST)",
    evaluatedCountLabel: "평가",
    selectedCountLabel: "선정",
    cashLabel: "잔여 현금",
    selectedHeading: "선정 종목",
    excludedHeading: "평가 후 제외된 종목",
    noSelection: "선정 조건을 통과한 종목이 없습니다. 목표 비중은 현금 100%입니다.",
    noExclusions: "평가한 모든 종목을 선정했습니다.",
    rankLabel: "전체 순위",
    instrumentLabel: "등록 종목",
    orderLabel: "추천 순번",
    weightLabel: "목표 비중",
    conditionLabel: "신호 조건",
    reasonLabel: "선정 근거",
    return20Label: "20거래일 수익률",
    sma20Label: "20거래일 이동평균",
    sma60Label: "60거래일 이동평균",
    volatility120Label: "120거래일 변동성",
    reasonSelected: "v1 순위 규칙에 따라 선정",
    reasonNotBullish: "상승 조건을 통과하지 못함",
    reasonLimit: "상승 조건은 통과했으나 5종목 한도를 초과함",
    provenanceLabel: "저장된 입력 근거",
    membershipIdLabel: "멤버십 ID",
    generationLabel: "세대 번호",
    generationIdLabel: "세대 ID",
    membershipSnapshotNote:
      "발행 당시 저장된 멤버십과 승인 세대를 사용합니다. 이후 등록 목록 변경은 다음 발행에 반영됩니다.",
    entitlementExpired:
      "추천 데이터 사용 권리가 만료되었거나 확인되지 않습니다. API가 발행과 이력 접근을 차단했습니다.",
    accessDenied: "이 오너 전용 추천 화면을 현재 세션에서 사용할 수 없습니다.",
    entitlementOffActionLabel: "자동 추천 끄기",
    contractFailure:
      "서버 응답이 승인된 Daily 계약과 다릅니다. 검증되지 않은 행은 표시하지 않습니다.",
    requestFailure: (code) => `유형화된 코드 ${code}로 요청이 실패했습니다.`,
    genericFailure: "Daily 추천을 일시적으로 사용할 수 없습니다.",
    historyFailure: "발행 이력을 불러오지 못했습니다.",
    detailFailure: "선택한 발행을 불러오지 못했습니다.",
    settingsSaved: (enabled) =>
      enabled ? "Daily 자동 평가를 켰습니다." : "Daily 자동 평가를 껐습니다.",
  },
};
