import type { LocaleDictionary } from "@/lib/i18n/locale";

export type InvitedEtfDictionary = {
  readonly accessError: string;
  readonly asOf: string;
  readonly baseline: string;
  readonly benchmark: string;
  readonly commission: string;
  readonly costAssumptions: string;
  readonly datasetVersion: string;
  readonly dateRangeError: string;
  readonly endDate: string;
  readonly earliestStart: string;
  readonly failedRun: string;
  readonly genericError: string;
  readonly lastSuccessful: string;
  readonly noLastSuccess: string;
  readonly noPublication: string;
  readonly noTargets: string;
  readonly notLoaded: string;
  readonly pageDescription: string;
  readonly pageTitle: string;
  readonly periodOnly: string;
  readonly profileId: string;
  readonly reason: string;
  readonly resultLabel: string;
  readonly rerun: string;
  readonly resultHeading: string;
  readonly resultLoadError: string;
  readonly returnLabel: string;
  readonly running: string;
  readonly sellTax: string;
  readonly startDate: string;
  readonly statusClosed: string;
  readonly statusCurrent: string;
  readonly statusHeading: string;
  readonly statusStale: string;
  readonly statusUnavailable: string;
  readonly staleStatus: string;
  readonly strategyVersion: string;
  readonly slippage: string;
  readonly syntheticBadge: string;
  readonly syntheticDisclaimer: string;
  readonly percentagePoints: string;
  readonly targetHeading: string;
  readonly targetSymbol: string;
  readonly todayStatus: string;
  readonly totalCostNote: string;
  readonly weight: string;
  readonly drawdownLabel: string;
  readonly minimumCommission: string;
  readonly queued: string;
  readonly requestStatus: string;
  readonly noResult: string;
  readonly bpsUnit: string;
  readonly krwUnit: string;
};

export const invitedEtfDictionary: LocaleDictionary<InvitedEtfDictionary> = {
  en: {
    accessError: "This account cannot read the invited synthetic ETF workspace.",
    asOf: "Recommendation data date",
    baseline: "Default baseline",
    benchmark: "Benchmark",
    commission: "Commission rate",
    costAssumptions: "Fixed cost assumptions",
    datasetVersion: "Dataset version",
    dateRangeError: "Choose a valid period within the available dates.",
    endDate: "End date",
    earliestStart: "Earliest available date",
    failedRun: "This rerun did not complete. You can try again with the same period.",
    genericError: "We could not load this result. Retry without using a cached response.",
    lastSuccessful: "Last successful publication",
    noLastSuccess: "No successful publication date was returned.",
    noPublication: "No recommendation is available for this status.",
    noTargets: "This publication has no target holdings.",
    notLoaded: "No recommendation data is available yet.",
    pageDescription:
      "Review today's synthetic ETF recommendation and baseline, then rerun the same strategy for another date period.",
    pageTitle: "Invited ETF research",
    periodOnly:
      "Change only the start and end dates. The strategy, dataset, benchmark, and cost assumptions stay fixed.",
    profileId: "Cost profile",
    reason: "Why it is included",
    resultLabel: "Result",
    rerun: "Run this period",
    resultHeading: "Compare results",
    resultLoadError: "The run status could not be confirmed. Try checking it again.",
    returnLabel: "Total return",
    running: "Your period is being calculated.",
    sellTax: "Sell tax rate",
    startDate: "Start date",
    statusClosed: "Closed",
    statusCurrent: "Current",
    statusHeading: "Today's recommendation status",
    statusStale: "Stale",
    statusUnavailable: "Unavailable",
    staleStatus: "The latest successful publication may not reflect today's data.",
    strategyVersion: "Strategy version",
    slippage: "Slippage",
    syntheticBadge: "Synthetic · test data",
    syntheticDisclaimer:
      "Synthetic test output only. It is not real market history, a forecast, or investment advice.",
    percentagePoints: "Returns and drawdown are shown in percentage points, not ratios.",
    targetHeading: "Recommended holdings",
    targetSymbol: "Synthetic instrument",
    todayStatus: "Status",
    totalCostNote: "Rates are shown in basis points; minimum commission is in KRW.",
    weight: "Target weight",
    drawdownLabel: "Maximum drawdown",
    minimumCommission: "Minimum commission",
    queued: "Your period is queued.",
    requestStatus: "Check status",
    noResult: "The run completed without a result.",
    bpsUnit: "bps",
    krwUnit: "KRW",
  },
  ko: {
    accessError: "이 계정은 초대 회원용 합성 ETF 화면을 조회할 수 없습니다.",
    asOf: "추천 자료 기준일",
    baseline: "기본 기준 결과",
    benchmark: "비교 기준",
    commission: "수수료율",
    costAssumptions: "고정 비용 가정",
    datasetVersion: "데이터 버전",
    dateRangeError: "사용 가능한 날짜 안에서 올바른 기간을 선택하세요.",
    endDate: "종료일",
    earliestStart: "가장 이른 사용 가능일",
    failedRun: "기간 재실행이 끝나지 않았습니다. 같은 기간으로 다시 시도할 수 있습니다.",
    genericError: "결과를 불러오지 못했습니다. 저장된 응답을 쓰지 않고 다시 시도하세요.",
    lastSuccessful: "마지막 성공 발행",
    noLastSuccess: "성공한 발행 기준일이 반환되지 않았습니다.",
    noPublication: "이 상태에서는 추천을 사용할 수 없습니다.",
    noTargets: "이 발행에는 목표 보유 종목이 없습니다.",
    notLoaded: "아직 추천 자료가 없습니다.",
    pageDescription:
      "오늘의 합성 ETF 추천과 기준 결과를 확인하고 같은 전략으로 다른 기간을 다시 계산합니다.",
    pageTitle: "초대 회원 ETF 연구",
    periodOnly: "시작일과 종료일만 바꿀 수 있습니다. 전략·데이터·비교 기준·비용 가정은 고정됩니다.",
    profileId: "비용 프로필",
    reason: "선정 이유",
    resultLabel: "결과",
    rerun: "이 기간 계산",
    resultHeading: "결과 비교",
    resultLoadError: "실행 상태를 확인하지 못했습니다. 다시 확인해 주세요.",
    returnLabel: "총수익률",
    running: "선택한 기간을 계산하고 있습니다.",
    sellTax: "매도 세율",
    startDate: "시작일",
    statusClosed: "마감",
    statusCurrent: "최신",
    statusHeading: "오늘 추천 상태",
    statusStale: "지연",
    statusUnavailable: "확인 불가",
    staleStatus: "마지막 성공 발행이 오늘 자료를 반영하지 않을 수 있습니다.",
    strategyVersion: "전략 버전",
    slippage: "슬리피지",
    syntheticBadge: "합성 · 시험 데이터",
    syntheticDisclaimer: "합성 시험 결과입니다. 실제 시장 기록이나 예측 또는 투자 조언이 아닙니다.",
    percentagePoints: "수익률과 낙폭은 비율이 아닌 퍼센트 포인트로 표시합니다.",
    targetHeading: "추천 목표 보유",
    targetSymbol: "합성 종목",
    todayStatus: "상태",
    totalCostNote: "비율은 베이시스 포인트(bps), 최소 수수료는 원화(KRW)입니다.",
    weight: "목표 비중",
    drawdownLabel: "최대 낙폭",
    minimumCommission: "최소 수수료",
    queued: "선택한 기간이 대기 중입니다.",
    requestStatus: "상태 확인",
    noResult: "실행은 끝났지만 결과가 없습니다.",
    bpsUnit: "bps",
    krwUnit: "원",
  },
};
