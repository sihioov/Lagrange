import type { LocaleDictionary } from "@/lib/i18n/locale";

export type InvitedEtfDictionary = {
  readonly accessError: string;
  readonly asOf: string;
  readonly baseline: string;
  readonly benchmark: string;
  readonly benchmarkName: string;
  readonly strategyName: string;
  readonly commission: string;
  readonly costAssumptions: string;
  readonly executionAssumptions: string;
  readonly datasetVersion: string;
  readonly dateRangeError: string;
  readonly endDate: string;
  readonly earliestStart: string;
  readonly failedRun: string;
  readonly genericError: string;
  readonly lastSuccessful: string;
  readonly noLastSuccess: string;
  readonly noPublication: string;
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
  readonly statusPendingClose: string;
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
  readonly bpsUnit: string;
  readonly krwUnit: string;
};

export const invitedEtfDictionary: LocaleDictionary<InvitedEtfDictionary> = {
  en: {
    accessError: "This account cannot read the invited synthetic ETF workspace.",
    asOf: "Recommendation data date",
    baseline: "Default baseline",
    benchmark: "Benchmark",
    benchmarkName: "Buy and hold an equal initial weight in each synthetic ETF",
    strategyName: "Inverse volatility",
    commission: "Commission rate",
    costAssumptions: "Fixed cost assumptions",
    executionAssumptions:
      "The simulation starts with ₩100 million. It sets targets at the first close and at month-end, then trades in lots of 100 from the next open as cash permits.",
    datasetVersion: "Dataset version",
    dateRangeError:
      "Choose a period with at least two synthetic trading days within the available history.",
    endDate: "End date",
    earliestStart: "Earliest available date",
    failedRun: "The calculation failed. There is no result for this period.",
    genericError: "The result could not be loaded. Please try again.",
    lastSuccessful: "Last successful publication",
    noLastSuccess: "No successful publication date was returned.",
    noPublication: "No recommendation is available for this status.",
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
    statusPendingClose: "Awaiting today’s close",
    statusClosed: "Market closed",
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
    percentagePoints:
      "Maximum drawdown is the largest percentage fall from a previous portfolio high during the period.",
    targetHeading: "Recommended holdings",
    targetSymbol: "Synthetic instrument",
    todayStatus: "Status",
    totalCostNote: "One basis point (bp) is 0.01%.",
    weight: "Target weight",
    drawdownLabel: "Maximum drawdown",
    minimumCommission: "Minimum commission",
    queued: "Your period is queued.",
    requestStatus: "Check status",
    bpsUnit: "bps",
    krwUnit: "KRW",
  },
  ko: {
    accessError: "이 계정은 초대 회원용 합성 ETF 화면을 조회할 수 없습니다.",
    asOf: "추천 자료 기준일",
    baseline: "기본 기간 결과",
    benchmark: "비교 기준",
    benchmarkName: "합성 ETF에 같은 금액을 투자한 뒤 보유",
    strategyName: "변동성이 낮은 종목에 높은 비중 배정",
    commission: "수수료율",
    costAssumptions: "고정 비용 가정",
    executionAssumptions:
      "모의 투자금은 1억 원입니다. 기간 첫 거래일과 매월 마지막 거래일의 종가로 목표 비중을 정하고, 다음 시가부터 보유 현금 안에서 100주 단위로 거래합니다.",
    datasetVersion: "데이터 버전",
    dateRangeError: "조회 가능한 범위에서 합성 거래일이 이틀 이상 포함된 기간을 선택하세요.",
    endDate: "종료일",
    earliestStart: "가장 이른 사용 가능일",
    failedRun: "계산에 실패해 이 기간의 결과가 없습니다.",
    genericError: "결과를 불러오지 못했습니다. 다시 시도해 주세요.",
    lastSuccessful: "마지막 성공 발행",
    noLastSuccess: "성공한 발행 기준일이 반환되지 않았습니다.",
    noPublication: "이 상태에서는 추천을 사용할 수 없습니다.",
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
    statusPendingClose: "오늘 장 마감 대기",
    statusClosed: "장 운영 전·휴장",
    statusCurrent: "최신",
    statusHeading: "오늘 추천 상태",
    statusStale: "지연",
    statusUnavailable: "확인 불가",
    staleStatus: "마지막 성공 발행이 오늘 자료를 반영하지 않을 수 있습니다.",
    strategyVersion: "전략 버전",
    slippage: "슬리피지",
    syntheticBadge: "합성 · 시험 데이터",
    syntheticDisclaimer: "합성 시험 결과입니다. 실제 시장 기록이나 예측 또는 투자 조언이 아닙니다.",
    percentagePoints:
      "최대 낙폭은 선택한 기간에 자산 가치가 이전 고점에서 가장 크게 하락한 비율입니다.",
    targetHeading: "추천 종목과 목표 비중",
    targetSymbol: "합성 종목",
    todayStatus: "상태",
    totalCostNote: "1bp는 0.01%입니다.",
    weight: "목표 비중",
    drawdownLabel: "최대 낙폭",
    minimumCommission: "최소 수수료",
    queued: "선택한 기간이 대기 중입니다.",
    requestStatus: "상태 확인",
    bpsUnit: "bps",
    krwUnit: "원",
  },
};
